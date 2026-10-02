from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..deps import admin_membership, apartment_today, current_membership
from ..models import ChecklistItem, ChecklistTemplate, Membership
from ..schemas import ItemOut, TemplateIn, TemplateOut
from ..services import current_rules, replace_items
from ..views import bad_request

router = APIRouter(prefix="/api/apartments/{apartment_id}/checklists", tags=["checklists"])


def _out(t: ChecklistTemplate) -> TemplateOut:
    return TemplateOut(
        id=t.id,
        name=t.name,
        items=[ItemOut(id=i.id, text=i.text) for i in t.items if i.active],
    )


def _get(db: Session, apartment_id: int, template_id: int) -> ChecklistTemplate:
    t = db.get(ChecklistTemplate, template_id)
    if t is None or t.apartment_id != apartment_id or not t.active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Checklist não encontrado.")
    return t


@router.get("", response_model=list[TemplateOut])
def list_templates(me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    ts = db.scalars(
        select(ChecklistTemplate)
        .where(ChecklistTemplate.apartment_id == me.apartment_id, ChecklistTemplate.active.is_(True))
        .options(selectinload(ChecklistTemplate.items))
        .order_by(ChecklistTemplate.name)
    )
    return [_out(t) for t in ts]


@router.post("", response_model=TemplateOut, status_code=status.HTTP_201_CREATED)
def create_template(
    data: TemplateIn, me: Membership = Depends(admin_membership), db: Session = Depends(get_db)
):
    t = ChecklistTemplate(apartment_id=me.apartment_id, name=data.name)
    t.items = [ChecklistItem(text=i.text, position=p) for p, i in enumerate(data.items)]
    db.add(t)
    db.commit()
    return _out(t)


@router.put("/{template_id}", response_model=TemplateOut)
def update_template(
    template_id: int,
    data: TemplateIn,
    me: Membership = Depends(admin_membership),
    db: Session = Depends(get_db),
):
    t = _get(db, me.apartment_id, template_id)
    t.name = data.name
    replace_items(db, t, [i.model_dump() for i in data.items])
    db.commit()
    db.refresh(t)
    return _out(t)


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(
    template_id: int, me: Membership = Depends(admin_membership), db: Session = Depends(get_db)
):
    t = _get(db, me.apartment_id, template_id)
    in_use = [r.name for r in current_rules(db, me.apartment_id, apartment_today(me.apartment)) if t.id in r.template_ids]
    if in_use:
        raise bad_request(f"Este checklist é usado em: {', '.join(in_use)}.")
    t.active = False
    db.commit()
