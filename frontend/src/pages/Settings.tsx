import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  DndContext,
  KeyboardSensor,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type Announcements,
  type DragEndEvent,
} from '@dnd-kit/core'
import { SortableContext, arrayMove, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { ArrowDown, ArrowUp, Copy, GripVertical, Plane, Plus, RefreshCw, Trash2, X } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, type Apartment, type Duty, type JoinRequest, type Member, type Recurrence, type Rule, type RuleMode, type Scoreboard, type Template } from '../api'
import { WEEKDAYS, WEEKDAYS_SHORT, addDays, awayLabel, everyWeekday, joinPt, nthWeekday, onWeekdays, shortDay, since, spanLabel, spansOverlap } from '../dates'
import { useApartment, useAptId, useRules } from '../hooks'
import { Avatar, ErrorBox, Loading, useConfirm, useToast, useWho } from '../ui'
import { useContactEnabled } from './Contact'

function useInvalidate() {
  const id = useAptId()
  const qc = useQueryClient()
  return () => qc.invalidateQueries({ queryKey: ['apt', id] })
}

function useAction<T = unknown>(fn: (body?: unknown) => Promise<T>, okText?: string) {
  const toast = useToast()
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: fn,
    onSuccess: () => { if (okText) toast(okText); invalidate() },
    onError: (e) => toast(e.message, 'error'),
  })
}

function move<T>(list: T[], i: number, dir: -1 | 1): T[] {
  const j = i + dir
  if (j < 0 || j >= list.length) return list
  const copy = [...list]
  ;[copy[i], copy[j]] = [copy[j], copy[i]]
  return copy
}

// ---------- Convite ----------

function Invite({ apt }: { apt: Apartment }) {
  const toast = useToast()
  const regen = useAction(() => api.post(`/apartments/${apt.id}/invite-code`), 'Código novo gerado. O antigo parou de funcionar.')
  if (!apt.invite_code) return null
  return (
    <section className="panel stack">
      <h2>Convidar moradores</h2>
      <p className="muted small">
        {apt.locked
          ? 'Apartamento trancado: ninguém entra, nem com o código. Destranque em "Apartamento", mais abaixo.'
          : apt.join_approval
            ? 'Quem usar este código vira um pedido de entrada, que você aprova aqui em Ajustes.'
            : 'Quem tiver este código entra no apartamento.'}{' '}
        Ele muda sozinho quando alguém sai; se vazar, gere um novo.
      </p>
      <div className="row-between wrap">
        <span className="code">{apt.invite_code}</span>
        <div className="row">
          <button className="icon-btn" aria-label="Copiar código" onClick={() => { navigator.clipboard?.writeText(apt.invite_code!); toast('Código copiado') }}>
            <Copy size={18} />
          </button>
          <button className="icon-btn" aria-label="Gerar novo código" onClick={() => regen.mutate(undefined)} disabled={regen.isPending}>
            <RefreshCw size={18} />
          </button>
        </div>
      </div>
    </section>
  )
}

// ---------- Pedidos de entrada ----------

function JoinRequests({ apt }: { apt: Apartment }) {
  const isAdmin = apt.me.role === 'admin'
  const list = useQuery({
    queryKey: ['apt', apt.id, 'requests'],
    enabled: isAdmin,
    queryFn: () => api.get<JoinRequest[]>(`/apartments/${apt.id}/requests`),
  })
  const approve = useAction((rid) => api.post(`/apartments/${apt.id}/requests/${rid}/approve`), 'Morador aprovado')
  const decline = useAction((rid) => api.post(`/apartments/${apt.id}/requests/${rid}/decline`), 'Pedido recusado')
  if (!isAdmin || !list.data?.length) return null
  return (
    <section className="panel stack">
      <h2>Pedidos para entrar</h2>
      <div className="list">
        {list.data.map((r) => (
          <div key={r.id} className="list-row">
            <Avatar name={r.name} id={r.id} />
            <div className="grow">
              <p style={{ fontWeight: 600 }}>{r.name}</p>
              <p className="muted small">{r.email}</p>
            </div>
            <div className="row" style={{ gap: 4 }}>
              <button className="btn primary sm" disabled={approve.isPending} onClick={() => approve.mutate(r.id)}>Aprovar</button>
              <button className="btn ghost sm" disabled={decline.isPending} onClick={() => decline.mutate(r.id)}>Recusar</button>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}

// ---------- Seu dia ----------

function MyDays({ apt, rules }: { apt: Apartment; rules: Rule[] }) {
  const pick = useAction((body) => {
    const { rule, weekdays } = body as { rule: number; weekdays: number[] }
    return api.put(`/apartments/${apt.id}/rules/${rule}/my-day`, { weekdays })
  }, 'Dias atualizados')
  const fixed = rules.filter((r) => r.mode === 'fixed' && (r.self_pick || apt.me.role === 'admin'))
  if (!fixed.length) return null
  return (
    <section className="stack">
      <h2>Seus dias de limpeza</h2>
      {fixed.map((r) => {
        const mine = r.slots.filter((s) => s.membership_id === apt.me.id && s.weekday !== null).map((s) => s.weekday!)
        const taken = new Map(r.slots.filter((s) => s.weekday !== null && s.membership_id !== apt.me.id).map((s) => [s.weekday!, s.name]))
        return (
          <div key={r.id} className="panel stack">
            <p style={{ fontWeight: 600 }}>{r.name}</p>
            <div className="chips" role="group" aria-label={`Seus dias em ${r.name}`}>
              {WEEKDAYS_SHORT.map((label, wd) => (
                <button
                  key={wd}
                  type="button"
                  className="chip"
                  aria-pressed={mine.includes(wd)}
                  disabled={taken.has(wd) || pick.isPending}
                  title={taken.has(wd) ? `Dia de ${taken.get(wd)}` : WEEKDAYS[wd]}
                  onClick={() => pick.mutate({ rule: r.id, weekdays: mine.includes(wd) ? mine.filter((x) => x !== wd) : [...mine, wd] })}
                >
                  {label}
                </button>
              ))}
            </div>
            <p className="hint">
              {mine.length === 0 ? 'Você ainda não escolheu um dia.' : `Você limpa ${everyWeekday(mine)}.`} Toque para marcar ou
              desmarcar; dá para escolher mais de um. Dias riscados já são de alguém.
            </p>
          </div>
        )
      })}
    </section>
  )
}

// ---------- Ausências ----------

function AbsenceForm({ apt, member, onDone }: { apt: Apartment; member: Member; onDone?: () => void }) {
  const [open, setOpen] = useState(false)
  const add = useAction((body) => api.post(`/apartments/${apt.id}/members/${member.id}/absences`, body), 'Ausência marcada')
  const remove = useAction((aid) => api.del(`/apartments/${apt.id}/members/${member.id}/absences/${aid}`), 'Pronto')

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    const end = form.get('open') ? null : String(form.get('end') || '') || null
    add.mutate({ start: String(form.get('start')), end }, { onSuccess: () => { setOpen(false); onDone?.() } })
  }

  return (
    <div className="stack" style={{ gap: 8 }}>
      {member.absences.map((a) => (
        <div key={a.id} className="row-between wrap">
          <span className="badge soft"><Plane size={12} aria-hidden /> {awayLabel(a, apt.today)}</span>
          <button type="button" className="btn ghost sm" disabled={remove.isPending} onClick={() => remove.mutate(a.id)}>
            {a.start > apt.today ? 'Cancelar' : 'Já voltou'}
          </button>
        </div>
      ))}
      {open ? (
        <form className="stack" style={{ gap: 8 }} onSubmit={submit}>
          <div className="row wrap" style={{ alignItems: 'flex-end' }}>
            <label className="field grow">
              Sai em
              <input className="input" name="start" type="date" required min={apt.today} defaultValue={apt.today} />
            </label>
            <label className="field grow">
              Volta em
              <input className="input" name="end" type="date" min={apt.today} />
            </label>
          </div>
          <label className="row small"><input type="checkbox" name="open" /> Ainda não sei quando volta</label>
          <div className="row">
            <button className="btn primary sm" disabled={add.isPending}>Marcar ausência</button>
            <button type="button" className="btn ghost sm" onClick={() => setOpen(false)}>Cancelar</button>
          </div>
        </form>
      ) : (
        <button type="button" className="btn sm" onClick={() => setOpen(true)}>
          <Plane size={16} aria-hidden /> {member.id === apt.me.id ? 'Vou ficar fora' : `Suspender ${member.name}`}
        </button>
      )}
    </div>
  )
}

function Away({ apt }: { apt: Apartment }) {
  return (
    <section className="panel stack">
      <h2>Vai viajar?</h2>
      <p className="muted small">
        Enquanto você estiver fora, seus dias saem da escala e os revezamentos passam a girar entre quem ficou.
        Você continua no apartamento e volta para os ciclos sozinho no dia da volta.
      </p>
      <AbsenceForm apt={apt} member={apt.me} />
    </section>
  )
}

// ---------- Moradores ----------

function Members({ apt }: { apt: Apartment }) {
  const isAdmin = apt.me.role === 'admin'
  const ask = useConfirm()
  const board = useQuery({
    queryKey: ['apt', apt.id, 'scoreboard'],
    queryFn: () => api.get<Scoreboard>(`/apartments/${apt.id}/scoreboard`),
  })
  const scores = new Map(board.data?.scores.map((s) => [s.membership_id, s]))
  const [suspending, setSuspending] = useState<number | null>(null)
  const setRole = useAction((b) => {
    const { m, role } = b as { m: number; role: string }
    return api.put(`/apartments/${apt.id}/members/${m}/role`, { role })
  }, 'Permissão atualizada')
  const remove = useAction((m) => api.del(`/apartments/${apt.id}/members/${m}`), 'Morador removido. O código de convite mudou.')
  return (
    <section className="stack">
      <h2>Moradores</h2>
      <div className="list">
        {apt.members.map((m: Member) => (
          <div key={m.id} className="list-row">
            <Avatar name={m.name} id={m.id} />
            <div className="grow">
              <p style={{ fontWeight: 600 }}>{m.id === apt.me.id ? `${m.name} (você)` : m.name}</p>
              {scores.get(m.id) && (
                <p className="small">
                  <strong>{scores.get(m.id)!.points} {scores.get(m.id)!.points === 1 ? 'ponto' : 'pontos'}</strong>
                  <span className="muted">
                    {' '}nos últimos {board.data!.days} dias · {scores.get(m.id)!.done} {scores.get(m.id)!.done === 1 ? 'limpeza feita' : 'limpezas feitas'}
                    {scores.get(m.id)!.missed > 0 && `, ${scores.get(m.id)!.missed} sem concluir`}
                  </span>
                </p>
              )}
              <p className="muted small">
                {m.role === 'admin' ? 'Admin. ' : ''}
                {m.covered_for_others || m.was_covered
                  ? `Cobriu ${m.covered_for_others}, foi coberto ${m.was_covered}`
                  : 'Nenhuma cobertura ainda'}
              </p>
              {m.absences.length > 0 && <p className="small">{m.absences.map((a) => awayLabel(a, apt.today)).join('; ')}</p>}
              {suspending === m.id && <div style={{ marginTop: 8 }}><AbsenceForm apt={apt} member={m} onDone={() => setSuspending(null)} /></div>}
            </div>
            {isAdmin && m.id !== apt.me.id && (
              <div className="row" style={{ gap: 4 }}>
                <button
                  className="icon-btn"
                  aria-label={`Ausências de ${m.name}`}
                  aria-pressed={suspending === m.id}
                  onClick={() => setSuspending(suspending === m.id ? null : m.id)}
                >
                  <Plane size={16} />
                </button>
                <button className="btn ghost sm" onClick={() => setRole.mutate({ m: m.id, role: m.role === 'admin' ? 'member' : 'admin' })}>
                  {m.role === 'admin' ? 'Tirar admin' : 'Tornar admin'}
                </button>
                <button
                  className="icon-btn"
                  aria-label={`Remover ${m.name}`}
                  onClick={async () => {
                    const ok = await ask({
                      title: `Remover ${m.name}?`,
                      message: 'Sai do apartamento e da escala a partir de hoje. O código de convite muda.',
                      confirmText: 'Remover',
                      danger: true,
                    })
                    if (ok) remove.mutate(m.id)
                  }}
                >
                  <Trash2 size={16} />
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    </section>
  )
}

// ---------- Regras ----------

/** Uma frase do jeito que se explicaria para alguém da casa. */
const TEAM_UNIT = ['', 'uma pessoa', 'uma dupla', 'um trio', 'um grupo de 4']
const TEAM_LABEL = ['', '1 pessoa', '2 pessoas (dupla)', '3 pessoas (trio)', '4 pessoas']

function ruleSentence(r: Rule): string {
  if (r.mode === 'fixed') return 'Cada pessoa tem os seus dias da semana, sempre os mesmos.'
  if (r.mode === 'on_demand') return 'Sem dia marcado: quem fizer aperta "Eu fiz" na tela Hoje. A vez é de quem fez menos nos últimos 30 dias.'
  const unit = TEAM_UNIT[r.team_size] ?? 'uma pessoa'
  if (r.recurrence !== 'weekly') {
    const often = r.every === 1 ? 'Todo mês' : `A cada ${r.every} meses`
    const when = r.recurrence === 'monthly_day'
      ? r.month_day === 31 ? 'no último dia do mês' : `no dia ${r.month_day}`
      : nthWeekday(r.month_week ?? 1, r.days_of_week[0] ?? 5)
    return `${often}, ${when}: cada vez é de ${unit} diferente.`
  }
  if (r.every > 1) {
    const turn = r.rotation_unit === 'week' ? `${unit} por vez, revezando` : `cada vez é de ${unit} diferente`
    return `A cada ${r.every} semanas, ${onWeekdays(r.days_of_week)}: ${turn}.`
  }
  const isWeekend = (r.days_of_week.join() === '5' && r.duration_days === 2) || (r.days_of_week.join() === '5,6' && r.duration_days === 1)
  const every = everyWeekday(r.days_of_week)
  const single = r.days_of_week.length === 1 && r.duration_days > 1
  // "Todo fim de semana", "De segunda a quarta", "Toda segunda e quinta, cada vez por 2 dias"
  const when = isWeekend
    ? 'Todo fim de semana (sábado e domingo)'
    : single
      ? `Toda semana, de ${spanLabel(r.days_of_week[0], r.duration_days)}`
      : every.charAt(0).toUpperCase() + every.slice(1)
  const span = r.duration_days > 1 && !isWeekend && !single ? `, cada vez por ${r.duration_days} dias` : ''
  const turn = r.rotation_unit === 'occurrence'
    ? `cada vez é de ${unit} diferente`
    : r.period === 1 ? `${unit} por semana, revezando` : `${unit} a cada ${r.period} semanas, revezando`
  return `${when}${span}: ${turn}.`
}

function RuleCard({ apt, rule, upcoming, onEdit }: { apt: Apartment; rule: Rule; upcoming: Duty[]; onEdit?: () => void }) {
  const who = useWho()
  const fixedDays = rule.slots.filter((s) => s.weekday !== null).sort((a, b) => a.weekday! - b.weekday!)
  const noDay = rule.slots.filter((s) => s.weekday === null).map((s) => s.name)
  return (
    <div className="panel stack" style={{ gap: 8 }}>
      <div className="row-between">
        <h3>{rule.name}</h3>
        {onEdit && <button className="btn ghost sm" onClick={onEdit}>Editar</button>}
      </div>
      <p className="small">{ruleSentence(rule)}</p>
      {rule.mode === 'fixed' ? (
        <p className="small">
          {fixedDays.length ? fixedDays.map((s) => `${WEEKDAYS_SHORT[s.weekday!]}: ${s.membership_id === apt.me.id ? 'você' : s.name}`).join(' · ') : 'Ninguém escolheu dia ainda.'}
          {noDay.length > 0 && <span className="muted"> · sem dia: {joinPt(noDay)}</span>}
        </p>
      ) : rule.on_demand ? (
        <>
          <p className="small">
            {rule.on_demand.counts.length
              ? <>Nos últimos 30 dias: {rule.on_demand.counts.map((c) => `${c.membership_id === apt.me.id ? 'você' : c.name} ${c.count}×`).join(' · ')}</>
              : 'Ninguém participa ainda.'}
          </p>
          {rule.on_demand.suggested && (
            <p className="small">
              Vez de: <strong>{rule.on_demand.suggested.membership_id === apt.me.id ? 'você' : rule.on_demand.suggested.name}</strong>
              {rule.on_demand.last_at && <span className="muted"> · última vez: {rule.on_demand.last_name}, {since(rule.on_demand.last_at, apt.today)}</span>}
            </p>
          )}
        </>
      ) : (
        <p className="small">
          Ordem: {rule.slots.map((s) => s.name).join(' → ') || 'ninguém ainda'} → e volta ao começo
          {rule.team_size > 1 && <span className="muted"> · de {rule.team_size} em {rule.team_size}</span>}
        </p>
      )}
      {upcoming.length === 0 && rule.next_date && (
        <p className="small">
          Próxima vez: <strong>{shortDay(rule.next_date)}</strong>{rule.next_person ? ` · ${rule.next_person}` : ''}
        </p>
      )}
      {upcoming.length > 0 && (
        <div className="stack" style={{ gap: 4 }}>
          <span className="muted small">Próximas vezes</span>
          <div className="chips">
            {upcoming.map((d) => (
              <span key={d.date} className={`badge ${d.is_mine ? 'done' : 'soft'}`}>
                {shortDay(d.date)} · {who(d, false)}
              </span>
            ))}
          </div>
        </div>
      )}
      <p className="muted small">
        {rule.templates.length > 0 && `${rule.templates.length === 1 ? 'Checklist' : 'Checklists'}: ${rule.templates.map((t) => t.name).join(' + ')} · `}
        {rule.on_demand ? 'cada vez vale' : 'vale'} {rule.weight} {rule.weight === 1 ? 'ponto' : 'pontos'}
      </p>
    </div>
  )
}

type Draft = {
  name: string
  template_ids: number[]
  mode: RuleMode
  days_of_week: number[]
  duration_days: number
  recurrence: Recurrence
  every: number
  month_day: number | null
  month_week: number | null
  rotation_unit: 'week' | 'occurrence'
  period: number
  self_pick: boolean
  auto_include_new: boolean
  weight: number
  team_size: number
  slots: { membership_id: number; weekday: number | null }[]
}

function draftFrom(r: Rule | null, templates: Template[], mode: RuleMode): Draft {
  if (r) {
    return {
      name: r.name, template_ids: r.template_ids, mode: r.mode, days_of_week: r.days_of_week,
      duration_days: r.duration_days, rotation_unit: r.rotation_unit, period: r.period,
      recurrence: r.recurrence, every: r.every, month_day: r.month_day, month_week: r.month_week,
      self_pick: r.self_pick, auto_include_new: r.auto_include_new, weight: r.weight, team_size: r.team_size,
      slots: r.slots.map((s) => ({ membership_id: s.membership_id, weekday: s.weekday })),
    }
  }
  return {
    name: '', template_ids: templates[0] ? [templates[0].id] : [], mode, days_of_week: [], duration_days: 1,
    rotation_unit: 'week', period: 1, self_pick: true, auto_include_new: true, weight: 1, team_size: 1, slots: [],
    recurrence: 'weekly', every: 1, month_day: null, month_week: null,
  }
}

// ---------- Ordem do revezamento (arrastar) ----------

type Slot = Draft['slots'][number]

const dragAnnouncements = (names: Map<number, string>): Announcements => {
  const who = (id: string | number) => names.get(Number(id)) ?? 'Pessoa'
  return {
    onDragStart: ({ active }) => `${who(active.id)} selecionado. Use as setas para mover e Espaço para soltar.`,
    onDragOver: ({ active, over }) => (over ? `${who(active.id)} agora está no lugar de ${who(over.id)}.` : `${who(active.id)} fora da lista.`),
    onDragEnd: ({ active, over }) => (over ? `${who(active.id)} solto no lugar de ${who(over.id)}.` : `${who(active.id)} solto.`),
    onDragCancel: ({ active }) => `Movimento cancelado. ${who(active.id)} voltou ao lugar.`,
  }
}

function SortableOrder({ slots, names, onChange }: { slots: Slot[]; names: Map<number, string>; onChange: (slots: Slot[]) => void }) {
  const sensors = useSensors(
    // distance: um toque ou clique simples não vira arraste
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )
  function onDragEnd({ active, over }: DragEndEvent) {
    if (!over || active.id === over.id) return
    const from = slots.findIndex((s) => s.membership_id === active.id)
    const to = slots.findIndex((s) => s.membership_id === over.id)
    onChange(arrayMove(slots, from, to))
  }
  if (slots.length === 0) return <div className="list"><p className="empty">Ninguém na lista ainda.</p></div>
  return (
    <DndContext
      sensors={sensors}
      collisionDetection={closestCenter}
      onDragEnd={onDragEnd}
      accessibility={{
        announcements: dragAnnouncements(names),
        screenReaderInstructions: { draggable: 'Para mover, aperte Espaço, use as setas e aperte Espaço de novo para soltar. Esc cancela.' },
      }}
    >
      <SortableContext items={slots.map((s) => s.membership_id)} strategy={verticalListSortingStrategy}>
        <div className="list">
          {slots.map((s, i) => (
            <SortableRow
              key={s.membership_id}
              id={s.membership_id}
              name={names.get(s.membership_id) ?? 'Ex-morador'}
              onUp={() => onChange(move(slots, i, -1))}
              onDown={() => onChange(move(slots, i, 1))}
              onRemove={() => onChange(slots.filter((x) => x !== s))}
            />
          ))}
        </div>
      </SortableContext>
    </DndContext>
  )
}

function SortableRow({ id, name, onUp, onDown, onRemove }: { id: number; name: string; onUp: () => void; onDown: () => void; onRemove: () => void }) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({ id })
  return (
    <div
      ref={setNodeRef}
      className={`list-row ${isDragging ? 'dragging' : ''}`}
      style={{ padding: '8px 12px', transform: CSS.Transform.toString(transform), transition }}
    >
      <button type="button" ref={setActivatorNodeRef} className="icon-btn drag-handle" aria-label={`Arrastar ${name}`} {...attributes} {...listeners}>
        <GripVertical size={16} />
      </button>
      <Avatar name={name} id={id} size="sm" />
      <span className="grow">{name}</span>
      <button type="button" className="icon-btn" aria-label={`Subir ${name}`} onClick={onUp}><ArrowUp size={16} /></button>
      <button type="button" className="icon-btn" aria-label={`Descer ${name}`} onClick={onDown}><ArrowDown size={16} /></button>
      <button type="button" className="icon-btn" aria-label={`Tirar ${name} do revezamento`} onClick={onRemove}><X size={16} /></button>
    </div>
  )
}

// ---------- Frequência (revezamento) ----------

type Freq = 'semanal' | 'semanas' | 'mes-dia' | 'mes-semana'

function Frequency({ d, setD }: { d: Draft; setD: (f: (prev: Draft) => Draft) => void }) {
  const freq: Freq = d.recurrence === 'monthly_day' ? 'mes-dia' : d.recurrence === 'monthly_weekday' ? 'mes-semana' : d.every > 1 ? 'semanas' : 'semanal'
  function choose(f: Freq) {
    setD((p) => {
      if (f === 'semanal') return { ...p, recurrence: 'weekly', every: 1 }
      if (f === 'semanas') return { ...p, recurrence: 'weekly', every: Math.max(p.every, 2), rotation_unit: 'occurrence', period: 1 }
      if (f === 'mes-dia') return { ...p, recurrence: 'monthly_day', month_day: p.month_day ?? 1, rotation_unit: 'occurrence', period: 1 }
      // Mês, num dia da semana: um dia só (o primeiro marcado, ou sábado)
      return { ...p, recurrence: 'monthly_weekday', month_week: p.month_week ?? 1, days_of_week: [p.days_of_week[0] ?? 5], rotation_unit: 'occurrence', period: 1 }
    })
  }
  const monthly = d.recurrence !== 'weekly'
  return (
    <div className="stack" style={{ gap: 8 }}>
      <label className="field">
        Com que frequência
        <select className="input" value={freq} onChange={(e) => choose(e.target.value as Freq)}>
          <option value="semanal">Toda semana</option>
          <option value="semanas">A cada algumas semanas (quinzenal…)</option>
          <option value="mes-dia">Todo mês, num dia do mês</option>
          <option value="mes-semana">Todo mês, num dia da semana (ex.: primeiro sábado)</option>
        </select>
      </label>
      {freq === 'semanas' && (
        <label className="field">
          A cada quantas semanas
          <select className="input" value={d.every} onChange={(e) => setD((p) => ({ ...p, every: Number(e.target.value) }))}>
            {[2, 3, 4, 5, 6, 8, 12].map((n) => <option key={n} value={n}>{n === 2 ? 'a cada 2 semanas (quinzenal)' : `a cada ${n} semanas`}</option>)}
          </select>
        </label>
      )}
      {freq === 'mes-dia' && (
        <label className="field">
          Dia do mês
          <select className="input" value={d.month_day ?? 1} onChange={(e) => setD((p) => ({ ...p, month_day: Number(e.target.value) }))}>
            {Array.from({ length: 31 }, (_, i) => i + 1).map((n) => <option key={n} value={n}>{n === 31 ? 'último dia do mês' : `dia ${n}`}</option>)}
          </select>
          {(d.month_day ?? 1) > 28 && (d.month_day ?? 1) < 31 && <span className="hint">Nos meses mais curtos, cai no último dia.</span>}
        </label>
      )}
      {freq === 'mes-semana' && (
        <div className="row wrap" style={{ alignItems: 'flex-end' }}>
          <label className="field grow">
            Qual
            <select className="input" value={d.month_week ?? 1} onChange={(e) => setD((p) => ({ ...p, month_week: Number(e.target.value) }))}>
              <option value={1}>primeiro(a)</option>
              <option value={2}>segundo(a)</option>
              <option value={3}>terceiro(a)</option>
              <option value={4}>quarto(a)</option>
              <option value={-1}>último(a)</option>
            </select>
          </label>
          <label className="field grow">
            Dia da semana
            <select className="input" value={d.days_of_week[0] ?? 5} onChange={(e) => setD((p) => ({ ...p, days_of_week: [Number(e.target.value)] }))}>
              {WEEKDAYS.map((w, wd) => <option key={wd} value={wd}>{w}</option>)}
            </select>
          </label>
        </div>
      )}
      {monthly && (
        <label className="field">
          Repete
          <select className="input" value={d.every} onChange={(e) => setD((p) => ({ ...p, every: Number(e.target.value) }))}>
            {[1, 2, 3, 4, 6, 12].map((n) => <option key={n} value={n}>{n === 1 ? 'todo mês' : n === 12 ? 'uma vez por ano' : `a cada ${n} meses`}</option>)}
          </select>
        </label>
      )}
      {monthly && (
        <p className="hint">
          {d.every === 1 ? 'Todo mês' : `A cada ${d.every} meses`}, {d.recurrence === 'monthly_day'
            ? (d.month_day ?? 1) === 31 ? 'no último dia do mês' : `no dia ${d.month_day ?? 1}`
            : nthWeekday(d.month_week ?? 1, d.days_of_week[0] ?? 5)}. A primeira vez é a próxima data possível a partir de hoje.
        </p>
      )}
    </div>
  )
}

/** "Ana e Bia, depois Carla e Davi, e assim por diante" (as primeiras vezes, para quem monta a ordem). */
function teamsPreview(order: string[], size: number): string {
  const turns: string[] = []
  for (let i = 0; turns.length < 3; i += size) {
    turns.push(joinPt(Array.from({ length: Math.min(size, order.length) }, (_, j) => order[(i + j) % order.length])))
    if ((i + size) % order.length === 0) break // voltou ao começo
  }
  return `${turns.join(', depois ')}, e assim por diante`
}

const MODE_LABEL: Record<RuleMode, string> = { rotation: 'Revezamento', fixed: 'Dia fixo por pessoa', on_demand: 'Quando precisar' }
const MODE_HINT: Record<RuleMode, string> = {
  rotation: 'A tarefa passa de uma pessoa para a próxima, numa ordem. Bom para lixo, fim de semana, banheiro.',
  fixed: 'Cada pessoa tem o seu dia da semana, sempre o mesmo. Bom para a limpeza geral.',
  on_demand: 'Sem dia marcado: quando alguém faz, aperta "Eu fiz". Bom para comprar papel higiênico, trocar o filtro, descongelar a geladeira.',
}
const MODE_EXAMPLE: Record<RuleMode, string> = { rotation: 'Lixo', fixed: 'Limpeza da semana', on_demand: 'Comprar papel higiênico' }

function RuleEditor({ apt, rule, templates, rules, onClose }: { apt: Apartment; rule: Rule | null; templates: Template[]; rules: Rule[]; onClose: () => void }) {
  const toast = useToast()
  const ask = useConfirm()
  const invalidate = useInvalidate()
  const [mode, setMode] = useState<RuleMode>(rule?.mode ?? 'rotation')
  const [d, setD] = useState<Draft>(() => draftFrom(rule, templates, mode))
  const [error, setError] = useState('')
  const names = new Map(apt.members.map((m) => [m.id, m.name]))
  const outside = apt.members.filter((m) => !d.slots.some((s) => s.membership_id === m.id))

  const save = useMutation({
    mutationFn: () => {
      const body: Record<string, unknown> = { ...d, mode }
      if (mode === 'on_demand') body.template_ids = [] // sem checklist
      if (!rule) return api.post(`/apartments/${apt.id}/rules`, body)
      const orig = draftFrom(rule, templates, rule.mode) as Record<string, unknown>
      const diff = Object.fromEntries(
        Object.entries(body).filter(([k, v]) => k !== 'mode' && JSON.stringify(v) !== JSON.stringify(orig[k])),
      )
      return api.patch(`/apartments/${apt.id}/rules/${rule.id}`, diff)
    },
    onSuccess: () => { toast(rule ? 'Tarefa salva. Vale a partir de hoje.' : 'Tarefa criada'); invalidate(); onClose() },
    onError: (e) => setError(e.message),
  })
  const end = useMutation({
    mutationFn: () => api.del(`/apartments/${apt.id}/rules/${rule!.id}`),
    onSuccess: () => { toast('Tarefa encerrada'); invalidate(); onClose() },
  })

  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((p) => ({ ...p, [k]: v }))

  function submit(e: FormEvent) {
    e.preventDefault()
    setError('')
    save.mutate()
  }

  return (
    <form className="panel stack" onSubmit={submit}>
      <div className="row-between">
        <h3>{rule ? `Editar ${rule.name}` : 'Nova tarefa'}</h3>
        <button type="button" className="icon-btn" aria-label="Fechar" onClick={onClose}><X size={16} /></button>
      </div>
      {!rule && (
        <div className="stack" style={{ gap: 6 }}>
          <div className="segmented" role="group" aria-label="Tipo de tarefa">
            {(['rotation', 'fixed', 'on_demand'] as const).map((m) => (
              <button key={m} type="button" aria-pressed={mode === m} onClick={() => {
                setMode(m)
                // Revezamento e "quando precisar": cada pessoa uma vez, sem dia
                if (m !== 'fixed') set('slots', [...new Set(d.slots.map((s) => s.membership_id))].map((membership_id) => ({ membership_id, weekday: null })))
              }}>
                {MODE_LABEL[m]}
              </button>
            ))}
          </div>
          <p className="hint">{MODE_HINT[mode]}</p>
        </div>
      )}
      <label className="field">
        Nome
        <input className="input" required maxLength={80} value={d.name} onChange={(e) => set('name', e.target.value)} placeholder={MODE_EXAMPLE[mode]} />
      </label>
      {mode !== 'on_demand' && (
      <div className="stack" style={{ gap: 8 }}>
        <span style={{ fontWeight: 600, fontSize: '0.92rem' }}>Checklists</span>
        <div className="chips" role="group" aria-label="Checklists da tarefa">
          {templates.map((t) => {
            const on = d.template_ids.includes(t.id)
            return (
              <button
                key={t.id}
                type="button"
                className="chip"
                aria-pressed={on}
                // Pelo menos uma: não deixa desmarcar a última
                onClick={() => set('template_ids', on ? (d.template_ids.length > 1 ? d.template_ids.filter((x) => x !== t.id) : d.template_ids) : [...d.template_ids, t.id])}
              >
                {t.name}
              </button>
            )
          })}
        </div>
        <p className="hint">Escolha uma ou mais. No dia da limpeza, os itens aparecem juntos, na ordem em que você marcou.</p>
      </div>
      )}

      {mode === 'rotation' ? (
        <>
          <Frequency d={d} setD={setD} />
          {d.recurrence === 'weekly' && (
          <div className="stack" style={{ gap: 8 }}>
            <span style={{ fontWeight: 600, fontSize: '0.92rem' }}>Em quais dias</span>
            <div className="chips">
              {WEEKDAYS_SHORT.map((label, wd) => (
                <button key={wd} type="button" className="chip" aria-pressed={d.days_of_week.includes(wd)}
                  onClick={() => set('days_of_week', d.days_of_week.includes(wd) ? d.days_of_week.filter((x) => x !== wd) : [...d.days_of_week, wd].sort())}>
                  {label}
                </button>
              ))}
            </div>
          </div>
          )}
          <div className="row wrap" style={{ alignItems: 'flex-end' }}>
            <label className="field grow">
              Cada vez dura
              <select className="input" value={d.duration_days} onChange={(e) => set('duration_days', Number(e.target.value))}>
                {[1, 2, 3, 4, 5, 6, 7].map((n) => <option key={n} value={n}>{n === 1 ? '1 dia' : `${n} dias seguidos`}</option>)}
              </select>
            </label>
            {d.recurrence === 'weekly' && (
            <label className="field grow">
              Passa para a próxima pessoa
              <select className="input" value={`${d.rotation_unit}:${d.period}`} onChange={(e) => {
                const [u, p] = e.target.value.split(':')
                setD((prev) => ({ ...prev, rotation_unit: u as Draft['rotation_unit'], period: Number(p) }))
              }}>
                {d.every === 1 ? (
                  <>
                    <option value="week:1">toda semana</option>
                    <option value="week:2">a cada 2 semanas</option>
                    <option value="occurrence:1">a cada vez</option>
                  </>
                ) : (
                  <>
                    <option value="occurrence:1">a cada vez</option>
                    <option value="week:1">a cada semana em que acontece</option>
                  </>
                )}
              </select>
            </label>
            )}
          </div>
          <p className="hint">
            {d.recurrence !== 'weekly'
              ? 'Cada vez que acontece, passa para a próxima pessoa da ordem.'
              : d.rotation_unit === 'occurrence'
                ? 'Cada dia marcado é de uma pessoa diferente (ex.: lixo seg, qua e sex: três pessoas na semana).'
                : 'A mesma pessoa cuida de todos os dias marcados naquela semana; na vez seguinte, passa para a próxima.'}
          </p>
          {d.recurrence === 'weekly' && d.days_of_week.length > 0 && (
            <p className="hint">
              Cada vez cobre: <strong>{[...d.days_of_week].sort((a, b) => a - b).map((wd) => spanLabel(wd, d.duration_days)).join('; ')}</strong>.
              {d.days_of_week.length === 1 && d.days_of_week[0] === 5 && d.duration_days === 1 && ' Para o fim de semana inteiro numa vez só, escolha 2 dias.'}
            </p>
          )}
          {d.recurrence === 'weekly' && spansOverlap(d.days_of_week, d.duration_days) && (
            <p className="error-text">As vezes se sobrepõem: uma começa antes da anterior terminar. Diminua a duração ou os dias.</p>
          )}
          <label className="field">
            Pessoas por vez
            <select className="input" value={d.team_size} onChange={(e) => set('team_size', Number(e.target.value))}>
              {[1, 2, 3, 4].map((n) => <option key={n} value={n}>{TEAM_LABEL[n]}</option>)}
            </select>
            {d.team_size > 1 && (
              <span className="hint">
                Fazem juntas e qualquer uma marca a checklist. A ordem anda de {d.team_size} em {d.team_size}
                {d.slots.length > d.team_size && <>: {teamsPreview(d.slots.map((s) => names.get(s.membership_id) ?? '?'), d.team_size)}</>}.
                Trocas são pedidas pela primeira pessoa da vez.
              </span>
            )}
          </label>
          <div className="stack" style={{ gap: 8 }}>
            <span style={{ fontWeight: 600, fontSize: '0.92rem' }}>Ordem do revezamento</span>
            <span className="hint">Depois do último, volta para o primeiro. Segure e arraste pelo ⠿ (ou use as setas) para mudar a ordem.</span>
            <SortableOrder slots={d.slots} names={names} onChange={(slots) => set('slots', slots)} />
          </div>
        </>
      ) : mode === 'fixed' ? (
        <div className="stack" style={{ gap: 8 }}>
          <span style={{ fontWeight: 600, fontSize: '0.92rem' }}>Dias de cada um</span>
          <span className="hint">Cada pessoa pode ter um ou mais dias; um dia é de uma pessoa só.</span>
          <div className="list">
            {[...new Set(d.slots.map((s) => s.membership_id))].map((mid) => {
              const days = d.slots.filter((s) => s.membership_id === mid && s.weekday !== null).map((s) => s.weekday!)
              const toggle = (wd: number) => {
                const next = days.includes(wd) ? days.filter((x) => x !== wd) : [...days, wd]
                const others = d.slots.filter((s) => s.membership_id !== mid)
                const own = next.length ? next.map((weekday) => ({ membership_id: mid, weekday })) : [{ membership_id: mid, weekday: null }]
                set('slots', [...others, ...own])
              }
              const name = names.get(mid) ?? 'Ex-morador'
              return (
                <div key={mid} className="list-row" style={{ padding: '8px 12px', flexWrap: 'wrap' }}>
                  <Avatar name={name} id={mid} size="sm" />
                  <span className="grow">{name}</span>
                  <button type="button" className="icon-btn" aria-label={`Tirar ${name} da tarefa`} onClick={() => set('slots', d.slots.filter((x) => x.membership_id !== mid))}><X size={16} /></button>
                  <div className="chips" role="group" aria-label={`Dias de ${name}`} style={{ width: '100%' }}>
                    {WEEKDAYS_SHORT.map((label, wd) => {
                      const owner = d.slots.find((o) => o.weekday === wd && o.membership_id !== mid)
                      return (
                        <button
                          key={wd}
                          type="button"
                          className="chip"
                          aria-pressed={days.includes(wd)}
                          disabled={!!owner}
                          title={owner ? `Dia de ${names.get(owner.membership_id) ?? 'outra pessoa'}` : WEEKDAYS[wd]}
                          onClick={() => toggle(wd)}
                        >
                          {label}
                        </button>
                      )
                    })}
                  </div>
                </div>
              )
            })}
          </div>
          <label className="row small"><input type="checkbox" checked={d.self_pick} onChange={(e) => set('self_pick', e.target.checked)} /> Cada morador pode escolher o próprio dia</label>
        </div>
      ) : (
        <div className="stack" style={{ gap: 8 }}>
          <span style={{ fontWeight: 600, fontSize: '0.92rem' }}>Quem participa</span>
          <span className="hint">A vez sugerida é de quem fez menos vezes nos últimos 30 dias. No empate, de quem fez há mais tempo e, depois, esta ordem.</span>
          <SortableOrder slots={d.slots} names={names} onChange={(slots) => set('slots', slots)} />
        </div>
      )}

      {outside.length > 0 && (
        <div className="chips">
          {outside.map((m) => (
            <button key={m.id} type="button" className="chip" onClick={() => set('slots', [...d.slots, { membership_id: m.id, weekday: null }])}>
              <Plus size={14} aria-hidden style={{ verticalAlign: -2 }} /> {m.name}
            </button>
          ))}
        </div>
      )}
      <label className="row small"><input type="checkbox" checked={d.auto_include_new} onChange={(e) => set('auto_include_new', e.target.checked)} /> Incluir automaticamente quem entrar no apartamento</label>
      <label className="field">
        Quanto vale no placar
        <select className="input" value={d.weight} onChange={(e) => set('weight', Number(e.target.value))}>
          {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n === 1 ? '1 ponto' : `${n} pontos`}</option>)}
        </select>
        <span className="hint">
          Tarefas mais pesadas valem mais (ex.: banheiro 3, lixo 1). O placar soma {mode === 'on_demand' ? 'cada "Eu fiz"' : 'as limpezas concluídas'} dos últimos 30 dias.
        </span>
      </label>

      {rule && <p className="hint">Mudanças valem a partir de hoje. O histórico fica como estava.</p>}
      {error && <p className="error-text" role="alert">{error}</p>}
      <div className="row wrap">
        <button className="btn primary" disabled={save.isPending || (mode !== 'on_demand' && !d.template_ids.length)}>{rule ? 'Salvar' : 'Criar tarefa'}</button>
        {rule && (
          <button type="button" className="btn ghost danger" onClick={async () => {
            const ok = await ask({ title: `Encerrar ${rule.name}?`, message: 'A tarefa some da escala a partir de hoje. O histórico continua.', confirmText: 'Encerrar', danger: true })
            if (ok) end.mutate()
          }}>
            Encerrar tarefa
          </button>
        )}
      </div>
      {rule && rule.mode === 'rotation' && rule.slots.length > 1 && <WhoIsNext apt={apt} rule={rule} rules={rules} />}
    </form>
  )
}

function WhoIsNext({ apt, rule, rules }: { apt: Apartment; rule: Rule; rules: Rule[] }) {
  const toast = useToast()
  const invalidate = useInvalidate()
  const linkable = rules.filter((r) => r.id !== rule.id && r.mode === 'rotation')
  const [who, setWho] = useState('')
  const [linked, setLinked] = useState<number[]>(linkable.filter((r) => r.slots.length === rule.slots.length).map((r) => r.id))
  const go = useMutation({
    mutationFn: () => api.post(`/apartments/${apt.id}/rules/${rule.id}/current-person`, { membership_id: Number(who), linked_rule_ids: linked }),
    onSuccess: () => { toast('Revezamento ajustado'); invalidate() },
    onError: (e) => toast(e.message, 'error'),
  })
  return (
    <div className="stack" style={{ borderTop: '1px solid var(--linha)', paddingTop: 14 }}>
      <p style={{ fontWeight: 600 }}>De quem é a próxima vez?</p>
      <p className="hint">
        Pela ordem, a próxima vez é de {rule.next_person ?? 'ninguém'}{rule.next_date ? ` (${shortDay(rule.next_date)})` : ''}.
        Se a vez ficou com a pessoa errada (alguém entrou ou saiu, por exemplo), escolha quem deve ser o próximo: a ordem continua a partir dele.
      </p>
      <div className="row">
        <select className="input grow" value={who} onChange={(e) => setWho(e.target.value)}>
          <option value="" disabled>Escolha</option>
          {rule.slots.map((s) => {
            // Quem está fora na próxima vez não pode ser escolhido
            const member = apt.members.find((m) => m.id === s.membership_id)
            const away = !!rule.next_date && !!member?.absences.some((a) => a.start <= rule.next_date! && (!a.end || rule.next_date! <= a.end))
            return <option key={s.membership_id} value={s.membership_id} disabled={away}>{s.name}{away ? ' (fora)' : ''}</option>
          })}
        </select>
        <button type="button" className="btn sm" disabled={!who || go.isPending} onClick={() => go.mutate()}>Ajustar</button>
      </div>
      {linkable.length > 0 && (
        <div className="stack" style={{ gap: 6 }}>
          <span className="hint">Mudar junto, mantendo a combinação entre elas (ex.: o banheiro fica com quem pega o fim de semana seguinte):</span>
          {linkable.map((r) => (
            <label key={r.id} className="row small">
              <input type="checkbox" checked={linked.includes(r.id)} onChange={(e) => setLinked(e.target.checked ? [...linked, r.id] : linked.filter((x) => x !== r.id))} />
              {r.name}
            </label>
          ))}
        </div>
      )}
    </div>
  )
}

function Rules({ apt, templates }: { apt: Apartment; templates: Template[] }) {
  const rules = useRules()
  const [editing, setEditing] = useState<number | 'new' | null>(null)
  const isAdmin = apt.me.role === 'admin'
  const schedule = useQuery({
    queryKey: ['apt', apt.id, 'schedule', 'upcoming', apt.today],
    queryFn: () => api.get<Duty[]>(`/apartments/${apt.id}/schedule?start=${apt.today}&end=${addDays(apt.today, 41)}`),
  })
  const upcoming = (ruleId: number) =>
    (schedule.data ?? []).filter((d) => d.rule_id === ruleId && !d.cancelled).slice(0, 4)
  if (rules.isPending) return <Loading />
  if (rules.error) return <ErrorBox error={rules.error} />
  return (
    <section className="stack">
      <div className="section-title">
        <h2>Tarefas da casa</h2>
        {isAdmin && editing === null && (
          <button className="btn ghost sm" onClick={() => setEditing('new')}><Plus size={16} aria-hidden /> Nova tarefa</button>
        )}
      </div>
      <p className="muted small">
        Cada tarefa tem um checklist e um jeito de dividir: <strong>dia fixo</strong> (cada pessoa tem o seu dia da semana)
        ou <strong>revezamento</strong> (a tarefa passa de uma pessoa para a próxima, numa ordem). Abaixo, quem faz nas próximas vezes.
      </p>
      {editing === 'new' && <RuleEditor apt={apt} rule={null} templates={templates} rules={rules.data} onClose={() => setEditing(null)} />}
      {rules.data.length === 0 && editing === null && <p className="muted">Ainda não há tarefas. {isAdmin ? 'Crie a primeira para montar a escala.' : 'Quem administra o apartamento monta a escala.'}</p>}
      {rules.data.map((r) =>
        editing === r.id ? (
          <RuleEditor key={r.id} apt={apt} rule={r} templates={templates} rules={rules.data} onClose={() => setEditing(null)} />
        ) : (
          <RuleCard key={r.id} apt={apt} rule={r} upcoming={upcoming(r.id)} onEdit={isAdmin ? () => setEditing(r.id) : undefined} />
        ),
      )}
    </section>
  )
}

// ---------- Checklists ----------

function TemplateEditor({ aptId, t, onClose }: { aptId: string; t: Template | null; onClose: () => void }) {
  const toast = useToast()
  const ask = useConfirm()
  const invalidate = useInvalidate()
  const [name, setName] = useState(t?.name ?? '')
  const [items, setItems] = useState<{ id?: number; text: string; key: string }[]>(
    t ? t.items.map((i) => ({ ...i, key: String(i.id) })) : [{ text: '', key: 'n0' }],
  )
  const [error, setError] = useState('')
  const save = useMutation({
    mutationFn: () => {
      const body = { name, items: items.filter((i) => i.text.trim()).map(({ id, text }) => ({ id, text })) }
      return t ? api.put(`/apartments/${aptId}/checklists/${t.id}`, body) : api.post(`/apartments/${aptId}/checklists`, body)
    },
    onSuccess: () => { toast('Checklist salvo'); invalidate(); onClose() },
    onError: (e) => setError(e.message),
  })
  const del = useMutation({
    mutationFn: () => api.del(`/apartments/${aptId}/checklists/${t!.id}`),
    onSuccess: () => { toast('Checklist apagado'); invalidate(); onClose() },
    onError: (e) => setError(e.message),
  })
  return (
    <form className="panel stack" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <label className="field">
        Nome do checklist
        <input className="input" required maxLength={80} value={name} onChange={(e) => setName(e.target.value)} placeholder="Faxina de fim de semana" />
      </label>
      <div className="stack" style={{ gap: 6 }}>
        {items.map((it, i) => (
          <div key={it.key} className="row" style={{ gap: 6 }}>
            <input className="input grow" maxLength={160} value={it.text} aria-label={`Item ${i + 1}`}
              onChange={(e) => setItems(items.map((x) => (x === it ? { ...x, text: e.target.value } : x)))} placeholder="Passar pano na cozinha" />
            <button type="button" className="icon-btn" aria-label="Subir" onClick={() => setItems(move(items, i, -1))}><ArrowUp size={16} /></button>
            <button type="button" className="icon-btn" aria-label="Remover item" onClick={() => setItems(items.filter((x) => x !== it))}><X size={16} /></button>
          </div>
        ))}
        <button type="button" className="btn ghost sm" style={{ alignSelf: 'flex-start' }} onClick={() => setItems([...items, { text: '', key: `n${Date.now()}` }])}>
          <Plus size={16} aria-hidden /> Adicionar item
        </button>
      </div>
      {error && <p className="error-text" role="alert">{error}</p>}
      <div className="row wrap">
        <button className="btn primary" disabled={save.isPending}>Salvar checklist</button>
        <button type="button" className="btn ghost" onClick={onClose}>Cancelar</button>
        {t && (
          <button type="button" className="btn ghost danger" onClick={async () => {
            if (await ask({ title: `Apagar o checklist ${t.name}?`, confirmText: 'Apagar', danger: true })) del.mutate()
          }}>Apagar</button>
        )}
      </div>
    </form>
  )
}

function Checklists({ apt, templates }: { apt: Apartment; templates: Template[] }) {
  const [editing, setEditing] = useState<number | 'new' | null>(null)
  const isAdmin = apt.me.role === 'admin'
  return (
    <section className="stack">
      <div className="section-title">
        <h2>Checklists</h2>
        {isAdmin && editing === null && <button className="btn ghost sm" onClick={() => setEditing('new')}><Plus size={16} aria-hidden /> Novo checklist</button>}
      </div>
      {editing === 'new' && <TemplateEditor aptId={apt.id} t={null} onClose={() => setEditing(null)} />}
      {templates.map((t) =>
        editing === t.id ? (
          <TemplateEditor key={t.id} aptId={apt.id} t={t} onClose={() => setEditing(null)} />
        ) : (
          <details key={t.id} className="panel">
            <summary className="row-between">
              <span>{t.name}</span>
              <span className="muted small">{t.items.length} itens</span>
            </summary>
            <ul style={{ margin: '12px 0 0', paddingLeft: 20 }}>
              {t.items.map((i) => <li key={i.id}>{i.text}</li>)}
            </ul>
            {isAdmin && <button className="btn ghost sm" style={{ marginTop: 8 }} onClick={() => setEditing(t.id)}>Editar</button>}
          </details>
        ),
      )}
    </section>
  )
}

// ---------- Apartamento ----------

function ApartmentSettings({ apt }: { apt: Apartment }) {
  const save = useAction((b) => api.patch(`/apartments/${apt.id}`, b), 'Apartamento atualizado')
  const [anonymous, setAnonymous] = useState(apt.feedback_anonymous)
  const [approval, setApproval] = useState(apt.join_approval)
  const [locked, setLocked] = useState(apt.locked)
  if (apt.me.role !== 'admin') return null
  return (
    <form
      className="panel stack"
      onSubmit={(e) => {
        e.preventDefault()
        const f = new FormData(e.currentTarget)
        save.mutate({
          name: f.get('name'),
          feedback_anonymous: anonymous,
          join_approval: approval,
          locked,
          ...(anonymous ? { feedback_publish_hour: Number(f.get('hour')) } : {}),
        })
      }}
    >
      <h2>Apartamento</h2>
      <label className="field">
        Nome
        <input className="input" name="name" required maxLength={80} defaultValue={apt.name} />
      </label>
      <div className="stack" style={{ gap: 6 }}>
        <span style={{ fontWeight: 600, fontSize: '0.92rem' }}>Quem pode entrar</span>
        <label className="row small"><input type="checkbox" checked={approval} onChange={(e) => setApproval(e.target.checked)} /> Aprovar pedidos de entrada</label>
        <label className="row small"><input type="checkbox" checked={locked} onChange={(e) => setLocked(e.target.checked)} /> Trancar apartamento</label>
        <span className="hint">
          {locked
            ? 'Trancado: ninguém entra, nem com o código, até destrancar.'
            : approval
              ? 'Quem usar o código vira um pedido, que você aprova ou recusa.'
              : 'Quem tiver o código entra direto.'}
        </span>
      </div>
      <div className="stack" style={{ gap: 6 }}>
        <span style={{ fontWeight: 600, fontSize: '0.92rem' }}>Apontamentos</span>
        <div className="segmented" role="group" aria-label="Tipo de apontamento">
          <button type="button" aria-pressed={anonymous} onClick={() => setAnonymous(true)}>Anônimos</button>
          <button type="button" aria-pressed={!anonymous} onClick={() => setAnonymous(false)}>Com nome</button>
        </div>
        <span className="hint">
          {anonymous
            ? 'Ninguém sabe quem escreveu, nem o admin. Só vale com 3 moradores ou mais.'
            : 'Os apontamentos mostram quem escreveu e aparecem na hora.'}
          {anonymous !== apt.feedback_anonymous && ' A mudança vale para os próximos apontamentos: os já feitos continuam como foram.'}
        </span>
      </div>
      {anonymous && (
        <label className="field">
          Horário de publicar os apontamentos
          <select className="input" name="hour" defaultValue={apt.feedback_publish_hour}>
            {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{h}h</option>)}
          </select>
          <span className="hint">Os apontamentos do dia saem todos juntos nesse horário, para ninguém deduzir quem escreveu pela hora.</span>
        </label>
      )}
      <button className="btn" disabled={save.isPending}>Salvar</button>
    </form>
  )
}

export default function Settings() {
  const apt = useApartment()
  const contact = useContactEnabled()
  const ask = useConfirm()
  const rules = useRules()
  const id = useAptId()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()
  const templates = useQuery({ queryKey: ['apt', id, 'checklists'], queryFn: () => api.get<Template[]>(`/apartments/${id}/checklists`) })
  const leave = useMutation({
    mutationFn: () => api.post(`/apartments/${id}/leave`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['apartments'] }); navigate('/') },
    onError: (e) => toast(e.message, 'error'),
  })

  if (apt.isPending || templates.isPending) return <Loading />
  if (apt.error) return <ErrorBox error={apt.error} />
  if (templates.error) return <ErrorBox error={templates.error} />

  return (
    <div className="stack-lg">
      <h1>Ajustes</h1>
      <JoinRequests apt={apt.data} />
      <Invite apt={apt.data} />
      {rules.data && <MyDays apt={apt.data} rules={rules.data} />}
      <Away apt={apt.data} />
      <Members apt={apt.data} />
      <Rules apt={apt.data} templates={templates.data} />
      <Checklists apt={apt.data} templates={templates.data} />
      <ApartmentSettings apt={apt.data} />
      <div className="row wrap" style={{ gap: 8 }}>
        <Link to="/ajuda" className="btn ghost">Perguntas frequentes</Link>
        {contact.data?.enabled && <Link to="/sugestoes" className="btn ghost">Sugestões e comentários</Link>}
      </div>
      <button className="btn ghost danger" onClick={async () => {
        const ok = await ask({ title: 'Sair deste apartamento?', message: 'Você sai da escala a partir de hoje. Para voltar, vai precisar de um código de convite novo.', confirmText: 'Sair', danger: true })
        if (ok) leave.mutate()
      }}>
        Sair do apartamento
      </button>
    </div>
  )
}
