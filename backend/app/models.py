"""Modelo de dados.

Ideia central: a escala NÃO é salva dia a dia. Ela é calculada a partir das
regras (ScheduleRule + RuleSlot). O banco guarda só o que foge da regra:
reatribuições (DutyOverride), itens marcados (DutyCheck), trocas e apontamentos.
Uma "ocorrência" (dia de limpeza) é identificada por (rule_id, data).
"""

import enum
import secrets
import uuid
import datetime as dt
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from . import clock
from .db import Base


def utcnow() -> datetime:
    """Datas-hora sempre em UTC, sem fuso (naive), para funcionar igual em qualquer banco."""
    return clock.utcnow_naive()


class Role(str, enum.Enum):
    admin = "admin"
    member = "member"


class RuleMode(str, enum.Enum):
    fixed = "fixed"  # cada pessoa tem o seu dia da semana
    rotation = "rotation"  # rodízio entre pessoas numa ordem
    on_demand = "on_demand"  # sem dia marcado: quem fizer registra ("eu fiz")


class RotationUnit(str, enum.Enum):
    week = "week"  # passa para a próxima pessoa a cada N semanas
    occurrence = "occurrence"  # passa a cada ocorrência (ex.: lixo diário)


class Recurrence(str, enum.Enum):
    weekly = "weekly"  # nos dias da semana marcados, a cada `every` semanas
    monthly_day = "monthly_day"  # a cada `every` meses, no dia `month_day` (31 = último dia)
    monthly_weekday = "monthly_weekday"  # a cada `every` meses, no `month_week`-ésimo dia da semana (-1 = último)


class SwapKind(str, enum.Enum):
    swap = "swap"  # troca de dias entre duas pessoas
    cover = "cover"  # alguém cobre o dia de outra pessoa


class SwapStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    declined = "declined"
    cancelled = "cancelled"


def _enum(e: type[enum.Enum]) -> Enum:
    return Enum(e, native_enum=False, length=20)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    # Vai no token. Aumentar invalida todas as sessões abertas (troca de senha,
    # "sair de todos os aparelhos")
    session_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Identificador da conta Google ligada (login com Google), se houver
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None

    @property
    def google_linked(self) -> bool:
        return self.google_sub is not None


def new_public_id() -> str:
    """Id público aleatório (12 caracteres, 72 bits): não dá para adivinhar nem contar."""
    return secrets.token_urlsafe(9)


class Apartment(Base):
    __tablename__ = "apartments"

    id: Mapped[int] = mapped_column(primary_key=True)
    # O que aparece na URL e na API. O id numérico fica só dentro do banco.
    public_id: Mapped[str] = mapped_column(String(16), unique=True, index=True, default=new_public_id)
    name: Mapped[str] = mapped_column(String(80))
    invite_code: Mapped[str] = mapped_column(String(9), unique=True, index=True)
    timezone: Mapped[str] = mapped_column(String(64), default="America/Sao_Paulo")
    # Hora local em que os apontamentos anônimos do dia são publicados em lote
    feedback_publish_hour: Mapped[int] = mapped_column(Integer, default=20)
    # Apontamentos anônimos (padrão) ou com o nome de quem escreveu
    feedback_anonymous: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Quem usa o código vira um pedido que o admin aprova
    join_approval: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Trancado: ninguém entra, nem com o código
    locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    memberships: Mapped[list["Membership"]] = relationship(back_populates="apartment")


class JoinStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    declined = "declined"
    cancelled = "cancelled"


class JoinRequest(Base):
    """Pedido para entrar num apartamento que exige aprovação do admin."""

    __tablename__ = "join_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[JoinStatus] = mapped_column(_enum(JoinStatus), default=JoinStatus.pending)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_by_id: Mapped[int | None] = mapped_column(ForeignKey("memberships.id"), nullable=True)

    apartment: Mapped["Apartment"] = relationship()
    user: Mapped[User] = relationship()


class Membership(Base):
    """Usuário ↔ apartamento (muitos para muitos). Quem sai fica inativo, para manter o histórico."""

    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "apartment_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"), index=True)
    role: Mapped[Role] = mapped_column(_enum(Role), default=Role.member)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user: Mapped[User] = relationship()
    apartment: Mapped[Apartment] = relationship(back_populates="memberships")


class Absence(Base):
    """Período em que o morador está fora (viagem, férias).

    Ele continua no apartamento, mas sai dos ciclos: os rodízios recalculam
    entre os outros e o dia fixo dele não acontece. end_date nulo = até voltar.
    """

    __tablename__ = "absences"

    id: Mapped[int] = mapped_column(primary_key=True)
    membership_id: Mapped[int] = mapped_column(ForeignKey("memberships.id"), index=True)
    start_date: Mapped[dt.date] = mapped_column(Date)
    end_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ChecklistTemplate(Base):
    __tablename__ = "checklist_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    items: Mapped[list["ChecklistItem"]] = relationship(
        back_populates="template", order_by="ChecklistItem.position"
    )


class ChecklistItem(Base):
    """Itens nunca são apagados de verdade (active=False), para não quebrar o histórico."""

    __tablename__ = "checklist_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("checklist_templates.id"), index=True)
    text: Mapped[str] = mapped_column(String(160))
    position: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    template: Mapped[ChecklistTemplate] = relationship(back_populates="items")


class ScheduleRule(Base):
    """Uma regra de escala. Editar uma regra já em vigor cria uma nova versão
    (a antiga ganha valid_until = ontem), assim o passado não muda."""

    __tablename__ = "schedule_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    # Checklists da tarefa, na ordem em que aparecem no dia (ex.: [Cozinha, Banheiro]).
    # Checklists nunca são apagadas de verdade (active=False), então os ids não ficam órfãos.
    template_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    mode: Mapped[RuleMode] = mapped_column(_enum(RuleMode))
    # Dias da semana (0 = segunda ... 6 = domingo). No modo fixed vem dos slots.
    days_of_week: Mapped[list[int]] = mapped_column(JSON, default=list)
    # Quantos dias a ocorrência cobre (ex.: fim de semana = sábado + domingo = 2)
    duration_days: Mapped[int] = mapped_column(Integer, default=1)
    # Com que frequência acontece (ver Recurrence). Semanal, a cada `every` semanas, é o padrão
    recurrence: Mapped[Recurrence] = mapped_column(_enum(Recurrence), default=Recurrence.weekly, server_default="weekly")
    every: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    month_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    month_week: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rotation_unit: Mapped[RotationUnit] = mapped_column(
        _enum(RotationUnit), default=RotationUnit.week
    )
    period: Mapped[int] = mapped_column(Integer, default=1)  # a cada N semanas/ocorrências
    offset: Mapped[int] = mapped_column(Integer, default=0)  # adianta o rodízio N passos
    anchor_date: Mapped[dt.date] = mapped_column(Date)  # referência do rodízio (posição 0)
    valid_from: Mapped[dt.date] = mapped_column(Date)
    valid_until: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    # Se membros podem escolher o próprio dia (modo fixed)
    self_pick: Mapped[bool] = mapped_column(Boolean, default=True)
    # Se quem entra no apartamento é incluído no fim do rodízio automaticamente
    auto_include_new: Mapped[bool] = mapped_column(Boolean, default=True)
    # Quanto a tarefa vale no placar (ex.: banheiro 3, lixo 1)
    weight: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # Revezamento: quantas pessoas fazem juntas cada vez (2 = em dupla)
    team_size: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    slots: Mapped[list["RuleSlot"]] = relationship(
        back_populates="rule", order_by="RuleSlot.position", cascade="all, delete-orphan"
    )


class TaskLog(Base):
    """Registro de "eu fiz" numa tarefa sem dia marcado (quando precisar)."""

    __tablename__ = "task_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("schedule_rules.id"), index=True)
    membership_id: Mapped[int] = mapped_column(ForeignKey("memberships.id"))
    done_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RuleSlot(Base):
    """Quem participa de uma regra: posição no rodízio, ou dia da semana no modo fixed."""

    __tablename__ = "rule_slots"

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("schedule_rules.id"), index=True)
    membership_id: Mapped[int] = mapped_column(ForeignKey("memberships.id"))
    position: Mapped[int] = mapped_column(Integer, default=0)
    weekday: Mapped[int | None] = mapped_column(Integer, nullable=True)

    rule: Mapped[ScheduleRule] = relationship(back_populates="slots")
    membership: Mapped[Membership] = relationship()


class DutyOverride(Base):
    """Exceção à regra numa data: outra pessoa assume, o dia é cancelado, ou a
    limpeza muda de dia só naquela semana (moved_to)."""

    __tablename__ = "duty_overrides"
    __table_args__ = (UniqueConstraint("rule_id", "date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("schedule_rules.id"), index=True)
    date: Mapped[dt.date] = mapped_column(Date)
    membership_id: Mapped[int | None] = mapped_column(ForeignKey("memberships.id"), nullable=True)
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    # A ocorrência desta data acontece em outro dia (da mesma semana), com a mesma pessoa
    moved_to: Mapped[dt.date | None] = mapped_column(Date, nullable=True, index=True)
    swap_id: Mapped[int | None] = mapped_column(ForeignKey("swap_requests.id"), nullable=True)
    note: Mapped[str | None] = mapped_column(String(280), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DutyCheck(Base):
    __tablename__ = "duty_checks"
    __table_args__ = (UniqueConstraint("rule_id", "date", "item_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("schedule_rules.id"), index=True)
    date: Mapped[dt.date] = mapped_column(Date)
    item_id: Mapped[int] = mapped_column(ForeignKey("checklist_items.id"))
    membership_id: Mapped[int] = mapped_column(ForeignKey("memberships.id"))
    checked_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SwapRequest(Base):
    __tablename__ = "swap_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"), index=True)
    kind: Mapped[SwapKind] = mapped_column(_enum(SwapKind))
    requester_id: Mapped[int] = mapped_column(ForeignKey("memberships.id"))
    # Dia que quem pede quer passar adiante
    rule_id: Mapped[int] = mapped_column(ForeignKey("schedule_rules.id"))
    date: Mapped[dt.date] = mapped_column(Date)
    # Para quem é o pedido (None = aberto para qualquer um; só vale para cover)
    target_id: Mapped[int | None] = mapped_column(ForeignKey("memberships.id"), nullable=True)
    # Na troca: o dia da outra pessoa que quem pede assume em troca
    counter_rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("schedule_rules.id"), nullable=True
    )
    counter_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(280), nullable=True)
    status: Mapped[SwapStatus] = mapped_column(_enum(SwapStatus), default=SwapStatus.pending)
    resolved_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Feedback(Base):
    """Apontamento sobre um dia de limpeza.

    Anônimo (padrão do apartamento): author_id fica NULO, sem exceção, e NÃO
    guardamos o horário de criação, só quando será publicado (em lote, no
    horário do apartamento). O id é UUID aleatório para que a ordem de criação
    também não vaze. Como o autor nunca é gravado, um apontamento anônimo
    continua anônimo mesmo que o apartamento passe a usar apontamentos com nome.

    Com nome (se o apartamento escolher): author_id = quem escreveu, publicado na hora.
    """

    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"), index=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("schedule_rules.id"))
    date: Mapped[dt.date] = mapped_column(Date)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("checklist_items.id"), nullable=True)
    # Quem estava na vez quando o apontamento foi feito (NÃO é o autor). Fica gravado
    # para uma troca ou ajuste posterior não passar o apontamento para outra pessoa.
    about_id: Mapped[int | None] = mapped_column(ForeignKey("memberships.id"), nullable=True)
    # Só nos apartamentos com apontamentos com nome; nos anônimos, sempre NULO
    author_id: Mapped[int | None] = mapped_column(ForeignKey("memberships.id"), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    publish_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
