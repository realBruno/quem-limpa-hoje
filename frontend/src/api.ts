// Cliente da API e tipos (espelham app/schemas.py)

export type Role = 'admin' | 'member'
export type RuleMode = 'fixed' | 'rotation' | 'on_demand'
export type RotationUnit = 'week' | 'occurrence'
export type Recurrence = 'weekly' | 'monthly_day' | 'monthly_weekday'
export type SwapKind = 'swap' | 'cover'
export type SwapStatus = 'pending' | 'accepted' | 'declined' | 'cancelled'

export interface User { name: string; email: string; email_verified: boolean; google_linked: boolean }
export interface Absence { id: number; start: string; end: string | null }
export interface Member {
  id: number
  name: string
  absences: Absence[]
  role: Role
  covered_for_others: number
  was_covered: number
}
export interface ApartmentSummary { id: string; name: string; role: Role; members: number }
export interface Apartment {
  id: string
  name: string
  timezone: string
  feedback_publish_hour: number
  feedback_anonymous: boolean
  join_approval: boolean
  locked: boolean
  invite_code: string | null
  me: Member
  members: Member[]
  today: string
}
export interface Person { membership_id: number; name: string }
export interface Duty {
  rule_id: number
  rule_name: string
  template_names: string[]
  date: string
  end_date: string
  assignee: Person | null
  partners: Person[] // quem faz junto (tarefas em dupla, trio...)
  original_assignee: Person | null
  reassigned: boolean
  cancelled: boolean
  note: string | null
  checked: number
  total: number
  is_mine: boolean // estou nesta vez (sozinho ou junto)
  is_partner: boolean // estou junto, mas a vez (e a troca) é de outra pessoa
  moved_to: string | null
  moved_from: string | null
}
export interface TodayView {
  today: string
  duties: Duty[]
  my_next: Duty | null
  week: Duty[]
  pending_swaps_for_me: number
  new_feedback: number
  pending_join_requests: number
}
export interface JoinResult { status: 'joined' | 'pending'; apartment_name: string; apartment: ApartmentSummary | null }
export interface JoinRequest { id: number; name: string; email: string; created_at: string }
export interface MyJoinRequest { id: number; apartment_name: string; created_at: string }
export interface Feedback {
  id: string
  rule_id: number
  rule_name: string
  date: string
  item_text: string | null
  text: string
  published_on: string
  reply: string | null
  hidden: boolean
  about: Person | null
  author: Person | null
}
export interface DutyItem { id: number; template_id: number; template_name: string; text: string; checked: boolean; checked_by: string | null }
export interface DutyDetail {
  duty: Duty
  items: DutyItem[]
  can_check: boolean
  can_give_feedback: boolean
  feedback: Feedback[]
  move_options: string[]
}
export interface Template { id: number; name: string; items: { id: number; text: string }[] }
export interface Slot { membership_id: number; name: string; weekday: number | null }
export interface Rule {
  id: number
  name: string
  template_ids: number[]
  templates: { id: number; name: string }[]
  mode: RuleMode
  days_of_week: number[]
  duration_days: number
  recurrence: Recurrence
  every: number
  month_day: number | null
  month_week: number | null
  rotation_unit: RotationUnit
  period: number
  offset: number
  anchor_date: string
  valid_from: string
  self_pick: boolean
  auto_include_new: boolean
  weight: number
  team_size: number
  slots: Slot[]
  next_date: string | null
  next_person: string | null
  on_demand: OnDemand | null
}
/** Tarefa sem dia marcado: quem fizer aperta "Eu fiz". */
export interface OnDemand {
  suggested: { membership_id: number; name: string } | null
  last_name: string | null
  last_at: string | null // UTC, sem fuso
  counts: { membership_id: number; name: string; count: number }[]
  my_recent_log_id: number | null
}
export interface Swap {
  id: number
  kind: SwapKind
  status: SwapStatus
  requester: Person
  target: Person | null
  rule_name: string
  rule_id: number
  date: string
  counter_rule_name: string | null
  counter_rule_id: number | null
  counter_date: string | null
  reason: string | null
  created_at: string
  resolved_by: Person | null
  can_accept: boolean
  can_cancel: boolean
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

function errorMessage(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0] as { msg?: string; loc?: string[] }
    const field = first.loc?.at(-1)
    const msg = (first.msg ?? 'Dados inválidos').replace(/^Value error, /, '')
    if (field === 'password') return 'A senha precisa ter pelo menos 8 caracteres.'
    if (field === 'email') return 'Confira o e-mail.'
    return msg
  }
  return 'Algo deu errado. Tente de novo.'
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      method,
      credentials: 'include',
      headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(0, 'Sem conexão com o servidor.')
  }
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(res.status, errorMessage(data?.detail))
  return data as T
}

export const api = {
  get: <T>(path: string) => request<T>('GET', path),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body ?? {}),
  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, body ?? {}),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, body ?? {}),
  del: <T>(path: string) => request<T>('DELETE', path),
}

export interface Score { membership_id: number; name: string; points: number; done: number; missed: number }
export interface Scoreboard { days: number; scores: Score[] }
