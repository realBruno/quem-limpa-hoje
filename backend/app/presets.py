"""Modelos prontos para começar um apartamento sem configurar tudo do zero."""

from datetime import date, timedelta

from sqlalchemy.orm import Session

from .models import (
    ChecklistItem,
    ChecklistTemplate,
    Membership,
    RotationUnit,
    RuleMode,
    RuleSlot,
    ScheduleRule,
)

PRESETS = {
    "pronto": {
        "label": "Modelo pronto (limpeza da semana + fim de semana + banheiro)",
        "templates": {
            "semanal": (
                "Limpeza da semana",
                [
                    "Varrer a casa",
                    "Varrer o banheiro",
                    "Tirar poeira dos móveis",
                    "Limpar balcões e pias",
                    "Tirar o lixo (se precisar)",
                ],
            ),
            "fds": (
                "Faxina de fim de semana",
                [
                    "Varrer a casa (chão e teto)",
                    "Passar pano",
                    "Limpar estante, balcões, bancadas e pias",
                    "Lavar ou trocar os panos de chão",
                    "Limpar armário e fogão",
                    "Limpar ou varrer as janelas",
                    "Tirar o lixo",
                    "Limpar a lavanderia",
                ],
            ),
            "banheiro": (
                "Lavar banheiro",
                [
                    "Lavar o chão",
                    "Lavar o vaso",
                    "Lavar o box",
                    "Lavar as paredes",
                    "Limpar o espelho",
                ],
            ),
        },
        "rules": [
            # Cada um escolhe o seu dia útil
            dict(name="Limpeza da semana", template="semanal", mode=RuleMode.fixed),
            # Fim de semana em rodízio: sábado + domingo
            dict(
                name="Fim de semana",
                template="fds",
                mode=RuleMode.rotation,
                days_of_week=[5],
                duration_days=2,
            ),
            # Banheiro na quarta: quem pega o fim de semana SEGUINTE (offset 1)
            dict(
                name="Banheiro",
                template="banheiro",
                mode=RuleMode.rotation,
                days_of_week=[2],
                offset=1,
            ),
        ],
    },
    "vazio": {"label": "Começar do zero", "templates": {}, "rules": []},
}


# Nome antigo do modelo pronto, aceito para não quebrar quem ainda manda "republica"
ALIASES = {"republica": "pronto"}


def apply_preset(db: Session, preset: str, apartment_id: int, admin: Membership, today: date) -> None:
    spec = PRESETS[ALIASES.get(preset, preset)]
    templates: dict[str, ChecklistTemplate] = {}
    for key, (name, items) in spec["templates"].items():
        t = ChecklistTemplate(apartment_id=apartment_id, name=name)
        t.items = [ChecklistItem(text=text, position=i) for i, text in enumerate(items)]
        db.add(t)
        templates[key] = t
    db.flush()

    monday = today - timedelta(days=today.weekday())
    for r in spec["rules"]:
        rule = ScheduleRule(
            apartment_id=apartment_id,
            name=r["name"],
            template_ids=[templates[r["template"]].id],
            mode=r["mode"],
            days_of_week=r.get("days_of_week", []),
            duration_days=r.get("duration_days", 1),
            rotation_unit=RotationUnit.week,
            period=1,
            offset=r.get("offset", 0),
            anchor_date=monday,
            valid_from=today,
        )
        rule.slots = [RuleSlot(membership_id=admin.id, position=0, weekday=None)]
        db.add(rule)
    db.flush()
