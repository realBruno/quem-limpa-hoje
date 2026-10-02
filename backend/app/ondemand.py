"""Tarefas sem dia marcado ("quando precisar").

Não entram na escala: quem fizer aperta "eu fiz" e o app registra. A vez
sugerida é de quem fez menos vezes nos últimos 30 dias (empate: quem fez há
mais tempo, depois a ordem da lista).
"""

from datetime import date, datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from .models import ScheduleRule, TaskLog, utcnow
from .scheduling import Away, never_away
from .schemas import DoneCount, OnDemandOut, PersonRef

WINDOW_DAYS = 30
UNDO_HOURS = 24
# Dois toques seguidos (ou duas pessoas ao mesmo tempo) não viram dois registros
COOLDOWN = timedelta(minutes=10)


def on_demand_info(
    db: Session,
    rule: ScheduleRule,
    names: dict[int, str],
    today: date,
    me_id: int | None = None,
    away: Away = never_away,
) -> OnDemandOut:
    now = utcnow()
    rows = db.execute(
        select(
            TaskLog.membership_id,
            func.sum(case((TaskLog.done_at >= now - timedelta(days=WINDOW_DAYS), 1), else_=0)),
            func.max(TaskLog.done_at),
        )
        .where(TaskLog.rule_id == rule.id)
        .group_by(TaskLog.membership_id)
    ).all()
    counts = {mid: int(n or 0) for mid, n, _ in rows}
    last_at = {mid: at for mid, _, at in rows}

    participants = [s.membership_id for s in sorted(rule.slots, key=lambda s: s.position)]
    home = [m for m in participants if not away(m, today)]
    suggested = min(
        home,
        key=lambda m: (counts.get(m, 0), last_at.get(m) or datetime.min, participants.index(m)),
        default=None,
    )
    last = max(rows, key=lambda r: r[2], default=None)
    mine = None
    if me_id is not None:
        mine = db.scalar(
            select(TaskLog.id)
            .where(
                TaskLog.rule_id == rule.id,
                TaskLog.membership_id == me_id,
                TaskLog.done_at >= now - timedelta(hours=UNDO_HOURS),
            )
            .order_by(TaskLog.done_at.desc(), TaskLog.id.desc())
            .limit(1)
        )
    return OnDemandOut(
        suggested=PersonRef(membership_id=suggested, name=names.get(suggested, "?")) if suggested else None,
        last_name=names.get(last[0], "?") if last else None,
        last_at=last[2] if last else None,
        counts=[DoneCount(membership_id=m, name=names.get(m, "?"), count=counts.get(m, 0)) for m in participants],
        my_recent_log_id=mine,
    )
