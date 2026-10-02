import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from .models import Recurrence, Role, RotationUnit, RuleMode, SwapKind, SwapStatus

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=280)]
Weekday = Annotated[int, Field(ge=0, le=6)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Autenticação ----------


Captcha = Annotated[str, Field(max_length=4096)] | None  # token do Turnstile


class RegisterIn(BaseModel):
    name: Name
    email: EmailStr
    password: Annotated[str, Field(min_length=8, max_length=128)]
    captcha: Captcha = None


class LoginIn(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(max_length=128)]
    captcha: Captcha = None


class PasswordChangeIn(BaseModel):
    current_password: Annotated[str, Field(max_length=128)]
    new_password: Annotated[str, Field(min_length=8, max_length=128)]


class AccountDeleteIn(BaseModel):
    password: Annotated[str, Field(max_length=128)]


class ForgotIn(BaseModel):
    email: EmailStr
    captcha: Captcha = None


class ResetIn(BaseModel):
    token: Annotated[str, Field(max_length=2000)]
    new_password: Annotated[str, Field(min_length=8, max_length=128)]


class VerifyIn(BaseModel):
    token: Annotated[str, Field(max_length=2000)]


class ContactIn(BaseModel):
    kind: Literal["sugestao", "problema", "outro"]
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=2000)]
    reply_to: EmailStr | None = None
    captcha: Captcha = None


class ContactStatus(BaseModel):
    enabled: bool


class CaptchaConfig(BaseModel):
    site_key: str | None  # None = captcha desligado


class UserOut(ORM):
    name: str
    email: str
    email_verified: bool
    google_linked: bool = False


class ProvidersOut(BaseModel):
    google: bool


# ---------- Apartamentos e membros ----------


class ApartmentCreate(BaseModel):
    name: Name
    timezone: str = "America/Sao_Paulo"  # o front manda o fuso do navegador de quem cria
    preset: Literal["pronto", "vazio", "republica"] = "pronto"  # "republica" = nome antigo de "pronto"
    feedback_anonymous: bool = True
    join_approval: bool = False

    @field_validator("timezone")
    @classmethod
    def valid_tz(cls, v: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as e:
            raise ValueError("Fuso horário inválido.") from e
        return v


class ApartmentUpdate(BaseModel):
    name: Name | None = None
    feedback_publish_hour: Annotated[int, Field(ge=0, le=23)] | None = None
    feedback_anonymous: bool | None = None
    join_approval: bool | None = None
    locked: bool | None = None


class JoinIn(BaseModel):
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=20)]


class AbsenceIn(BaseModel):
    start: date
    end: date | None = None  # None = até voltar


class AbsenceOut(BaseModel):
    id: int
    start: date
    end: date | None


class MemberOut(BaseModel):
    id: int  # membership id (só vale dentro do apartamento)
    name: str
    absences: list[AbsenceOut] = []  # atuais e futuras
    role: Role
    covered_for_others: int = 0
    was_covered: int = 0


class ApartmentSummary(BaseModel):
    id: str  # public_id
    name: str
    role: Role
    members: int


class ApartmentOut(BaseModel):
    id: str  # public_id
    name: str
    timezone: str
    feedback_publish_hour: int
    feedback_anonymous: bool
    join_approval: bool
    locked: bool
    invite_code: str | None  # só para admins
    me: MemberOut
    members: list[MemberOut]
    today: date


class JoinOut(BaseModel):
    status: Literal["joined", "pending"]
    apartment_name: str
    apartment: ApartmentSummary | None = None  # só quando entrou


class JoinRequestOut(BaseModel):
    id: int
    name: str
    email: str
    created_at: datetime


class MyJoinRequestOut(BaseModel):
    id: int
    apartment_name: str
    created_at: datetime


class ScoreOut(BaseModel):
    membership_id: int
    name: str
    points: int  # soma do peso das limpezas concluídas no período
    done: int  # limpezas concluídas
    missed: int  # limpezas que passaram sem o checklist completo


class ScoreboardOut(BaseModel):
    days: int
    scores: list[ScoreOut]


class RoleIn(BaseModel):
    role: Role


# ---------- Checklists ----------


class ItemIn(BaseModel):
    id: int | None = None
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class TemplateIn(BaseModel):
    name: Name
    items: Annotated[list[ItemIn], Field(max_length=50)] = []


class ItemOut(ORM):
    id: int
    text: str


class TemplateOut(BaseModel):
    id: int
    name: str
    items: list[ItemOut]


# ---------- Regras ----------


class SlotIn(BaseModel):
    membership_id: int
    weekday: Weekday | None = None


class RuleIn(BaseModel):
    name: Name
    # Pelo menos uma, menos nas tarefas sem dia marcado (que não têm checklist)
    template_ids: Annotated[list[int], Field(max_length=10)] = []
    mode: RuleMode
    days_of_week: list[Weekday] = []
    duration_days: Annotated[int, Field(ge=1, le=7)] = 1
    recurrence: Recurrence = Recurrence.weekly
    every: Annotated[int, Field(ge=1, le=12)] = 1
    month_day: Annotated[int, Field(ge=1, le=31)] | None = None
    month_week: Literal[1, 2, 3, 4, -1] | None = None
    rotation_unit: RotationUnit = RotationUnit.week
    period: Annotated[int, Field(ge=1, le=12)] = 1
    offset: Annotated[int, Field(ge=0, le=50)] = 0
    anchor_date: date | None = None
    self_pick: bool = True
    auto_include_new: bool = True
    weight: Annotated[int, Field(ge=1, le=5)] = 1
    team_size: Annotated[int, Field(ge=1, le=4)] = 1
    slots: list[SlotIn] = []


class RuleUpdate(BaseModel):
    """Só os campos enviados são alterados."""

    name: Name | None = None
    template_ids: Annotated[list[int], Field(min_length=1, max_length=10)] | None = None
    days_of_week: list[Weekday] | None = None
    duration_days: Annotated[int, Field(ge=1, le=7)] | None = None
    recurrence: Recurrence | None = None
    every: Annotated[int, Field(ge=1, le=12)] | None = None
    month_day: Annotated[int, Field(ge=1, le=31)] | None = None
    month_week: Literal[1, 2, 3, 4, -1] | None = None
    rotation_unit: RotationUnit | None = None
    period: Annotated[int, Field(ge=1, le=12)] | None = None
    offset: Annotated[int, Field(ge=0, le=50)] | None = None
    self_pick: bool | None = None
    auto_include_new: bool | None = None
    weight: Annotated[int, Field(ge=1, le=5)] | None = None
    team_size: Annotated[int, Field(ge=1, le=4)] | None = None
    slots: list[SlotIn] | None = None


class SlotOut(BaseModel):
    membership_id: int
    name: str
    weekday: int | None


class TemplateRef(BaseModel):
    id: int
    name: str


class RuleOut(BaseModel):
    id: int
    name: str
    template_ids: list[int]
    templates: list[TemplateRef]
    mode: RuleMode
    days_of_week: list[int]
    duration_days: int
    recurrence: Recurrence
    every: int
    month_day: int | None
    month_week: int | None
    rotation_unit: RotationUnit
    period: int
    offset: int
    anchor_date: date
    valid_from: date
    self_pick: bool
    auto_include_new: bool
    weight: int
    team_size: int
    slots: list[SlotOut]
    next_date: date | None
    next_person: str | None  # em dupla: "Ana e Bia"
    on_demand: "OnDemandOut | None" = None  # só nas tarefas sem dia marcado


class MyDayIn(BaseModel):
    weekdays: Annotated[list[Weekday], Field(max_length=7)] | None = None  # um ou mais dias; [] = nenhum
    weekday: Weekday | None = None  # formato antigo, um dia só


class CurrentPersonIn(BaseModel):
    membership_id: int
    linked_rule_ids: list[int] = []


# ---------- Escala e dias de limpeza ----------


class PersonRef(BaseModel):
    membership_id: int
    name: str


class DoneCount(BaseModel):
    membership_id: int
    name: str
    count: int  # vezes nos últimos 30 dias


class OnDemandOut(BaseModel):
    suggested: PersonRef | None  # quem fez menos vezes (empate: há mais tempo)
    last_name: str | None
    last_at: datetime | None
    counts: list[DoneCount]
    my_recent_log_id: int | None  # meu último "eu fiz" das últimas 24 h (para desfazer)


RuleOut.model_rebuild()


class DutyOut(BaseModel):
    rule_id: int
    rule_name: str
    template_names: list[str]
    date: date
    end_date: date
    assignee: PersonRef | None
    partners: list[PersonRef] = []  # quem faz junto (tarefas em dupla, trio...)
    original_assignee: PersonRef | None
    reassigned: bool
    cancelled: bool
    note: str | None
    checked: int
    total: int
    is_mine: bool  # estou nesta vez (sozinho ou junto)
    is_partner: bool = False  # estou junto, mas a vez (e a troca) é de outra pessoa
    moved_to: date | None = None  # esta data foi mudada para outro dia
    moved_from: date | None = None  # este dia veio de outra data


class TodayOut(BaseModel):
    today: date
    duties: list[DutyOut]
    my_next: DutyOut | None
    week: list[DutyOut]
    pending_swaps_for_me: int
    new_feedback: int
    pending_join_requests: int = 0  # só para admins


class DutyItemOut(BaseModel):
    id: int
    template_id: int
    template_name: str
    text: str
    checked: bool
    checked_by: str | None


class FeedbackOut(BaseModel):
    id: uuid.UUID
    rule_id: int
    rule_name: str
    date: date
    item_text: str | None
    text: str
    published_on: date
    reply: str | None
    hidden: bool
    about: PersonRef | None
    author: PersonRef | None = None  # só em apontamentos com nome


class DutyDetailOut(BaseModel):
    duty: DutyOut
    items: list[DutyItemOut]
    can_check: bool
    can_give_feedback: bool
    feedback: list[FeedbackOut]
    # Dias livres da mesma semana para onde dá para mudar (vazio = não dá)
    move_options: list[date] = []


class MoveIn(BaseModel):
    to: date


class CheckIn(BaseModel):
    checked: bool


class OverrideIn(BaseModel):
    """Ajuste manual do admin num dia específico."""

    membership_id: int | None = None
    cancelled: bool = False
    note: ShortText | None = None


# ---------- Trocas ----------


class SwapIn(BaseModel):
    kind: SwapKind
    rule_id: int
    date: date
    target_id: int | None = None
    counter_rule_id: int | None = None
    counter_date: date | None = None
    reason: ShortText | None = None


class SwapOut(BaseModel):
    id: int
    kind: SwapKind
    status: SwapStatus
    requester: PersonRef
    target: PersonRef | None
    rule_name: str
    rule_id: int
    date: date
    counter_rule_name: str | None
    counter_rule_id: int | None
    counter_date: date | None
    reason: str | None
    created_at: datetime
    resolved_by: PersonRef | None
    can_accept: bool
    can_cancel: bool


# ---------- Apontamentos ----------


class FeedbackIn(BaseModel):
    rule_id: int
    date: date
    item_id: int | None = None
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class FeedbackCreated(BaseModel):
    publish_at: datetime
    message: str


class ReplyIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class HideIn(BaseModel):
    hidden: bool
