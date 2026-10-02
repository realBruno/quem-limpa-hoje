import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeftRight, MessageSquareText, Plane, UserPlus } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api, type Duty, type Rule } from '../api'
import { awayLabel, dutyWhen, relative, since } from '../dates'
import { useApartment, useAptId, useBase, useRules, useToday } from '../hooks'
import { DutyRow, ErrorBox, Loading, ProgressRing, useToast } from '../ui'

function TodayCard({ duty, today, base, secondary }: { duty: Duty; today: string; base: string; secondary?: boolean }) {
  const multiDay = duty.end_date !== duty.date
  const kicker = multiDay ? `${duty.rule_name}, ${dutyWhen(duty.date, duty.end_date)}` : 'Hoje quem limpa é'
  return (
    <section className={`today ${secondary ? 'secondary' : ''}`} aria-label={`${duty.rule_name} de hoje`}>
      <div>
        <p className="today-kicker">{duty.cancelled ? 'Cancelado hoje' : kicker}</p>
        <p className="today-name">{duty.is_mine ? 'Você' : duty.assignee?.name ?? 'Ninguém'}</p>
        {duty.reassigned && duty.original_assignee && (
          <p className="small" style={{ marginTop: 6 }}>no lugar de {duty.original_assignee.name}</p>
        )}
      </div>
      <div className="today-task">
        <ProgressRing done={duty.checked} total={duty.total} size={secondary ? 52 : 64} />
        <div className="grow">
          <p>{duty.rule_name}</p>
          <p className="small" style={{ opacity: 0.8 }}>
            {duty.total && duty.checked >= duty.total ? 'Tudo feito' : `Faltam ${duty.total - duty.checked}`}
          </p>
        </div>
        <Link to={`${base}/dia/${duty.rule_id}/${duty.date}`} className={`btn ${duty.is_mine ? 'primary' : ''}`}>
          {duty.is_mine ? 'Checklist' : 'Ver'}
        </Link>
      </div>
      {relative(duty.date, today) !== 'hoje' && <span className="sr-only">Começou {relative(duty.date, today)}</span>}
    </section>
  )
}

/** Tarefa sem dia marcado: de quem é a vez e o botão "Eu fiz". */
function OnDemandRow({ rule, meId, today }: { rule: Rule; meId: number; today: string }) {
  const aptId = useAptId()
  const qc = useQueryClient()
  const toast = useToast()
  const info = rule.on_demand!
  const refresh = () => qc.invalidateQueries({ queryKey: ['apt', aptId] })
  const done = useMutation({
    mutationFn: () => api.post<Rule>(`/apartments/${aptId}/rules/${rule.id}/done`),
    onSuccess: () => { toast('Registrado. Valeu!'); refresh() },
    onError: (e) => toast(e.message, 'error'),
  })
  const undo = useMutation({
    mutationFn: () => api.del<Rule>(`/apartments/${aptId}/rules/${rule.id}/done/${info.my_recent_log_id}`),
    onSuccess: () => { toast('Registro desfeito'); refresh() },
    onError: (e) => toast(e.message, 'error'),
  })
  const participates = rule.slots.some((s) => s.membership_id === meId)
  const myTurn = info.suggested?.membership_id === meId
  return (
    <div className={`list-row ${myTurn ? 'mine' : ''}`} style={{ flexWrap: 'wrap' }}>
      <div className="grow" style={{ minWidth: 0 }}>
        <p style={{ fontWeight: 650 }}>{rule.name}</p>
        <p className="small muted">
          {info.suggested ? <>Vez de {myTurn ? <strong>você</strong> : info.suggested.name}</> : 'Ninguém participa'}
          {info.last_at && ` · última vez: ${info.last_name}, ${since(info.last_at, today)}`}
        </p>
      </div>
      {info.my_recent_log_id ? (
        <button className="btn ghost sm" disabled={undo.isPending} onClick={() => undo.mutate()}>Desfazer</button>
      ) : participates && (
        <button className={`btn sm ${myTurn ? 'primary' : ''}`} disabled={done.isPending} onClick={() => done.mutate()}>Eu fiz</button>
      )}
    </div>
  )
}

export default function Today() {
  const q = useToday()
  const apt = useApartment()
  const rules = useRules()
  const base = useBase()
  if (q.isPending) return <Loading />
  if (q.error) return <ErrorBox error={q.error} />
  const t = q.data
  const [main, ...others] = t.duties
  const upcoming = t.week.filter((d) => d.date > t.today)
  // Só mostra "Sua próxima vez" se ela não aparece já em hoje ou nos próximos dias
  const nextIsToday = t.my_next && [...t.duties, ...upcoming].some((d) => d.rule_id === t.my_next!.rule_id && d.date === t.my_next!.date)

  const away = apt.data?.me.absences.find((a) => a.start <= t.today)
  const onDemand = (rules.data ?? []).filter((r) => r.on_demand)

  return (
    <div className="stack-lg">
      {away && (
        <Link to={`${base}/ajustes`} className="notice info">
          <Plane size={20} aria-hidden />
          {awayLabel(away, t.today)}. Seus dias não entram na escala enquanto isso.
        </Link>
      )}
      <div className="stack">
        {main ? (
          <>
            <TodayCard duty={main} today={t.today} base={base} />
            {others.map((d) => <TodayCard key={`${d.rule_id}-${d.date}`} duty={d} today={t.today} base={base} secondary />)}
          </>
        ) : (
          <section className="today empty">
            <p className="today-kicker">Hoje</p>
            <p className="today-name">Ninguém está escalado</p>
          </section>
        )}
      </div>

      {(t.pending_swaps_for_me > 0 || t.new_feedback > 0 || t.pending_join_requests > 0) && (
        <div className="stack">
          {t.pending_join_requests > 0 && (
            <Link to={`${base}/ajustes`} className="notice warn">
              <UserPlus size={20} aria-hidden />
              {t.pending_join_requests === 1 ? '1 pessoa pediu para entrar no apartamento' : `${t.pending_join_requests} pessoas pediram para entrar no apartamento`}
            </Link>
          )}
          {t.pending_swaps_for_me > 0 && (
            <Link to={`${base}/trocas`} className="notice warn">
              <ArrowLeftRight size={20} aria-hidden />
              {t.pending_swaps_for_me === 1 ? 'Tem 1 pedido de troca esperando você' : `Tem ${t.pending_swaps_for_me} pedidos de troca esperando você`}
            </Link>
          )}
          {t.new_feedback > 0 && (
            <Link to={`${base}/apontamentos`} className="notice info">
              <MessageSquareText size={20} aria-hidden />
              {t.new_feedback === 1 ? 'Há 1 apontamento sobre uma limpeza sua' : `Há ${t.new_feedback} apontamentos sobre limpezas suas`}
            </Link>
          )}
        </div>
      )}

      {onDemand.length > 0 && apt.data && (
        <section className="stack">
          <h2>Quando precisar</h2>
          <div className="list">
            {onDemand.map((r) => <OnDemandRow key={r.id} rule={r} meId={apt.data.me.id} today={t.today} />)}
          </div>
        </section>
      )}

      {t.my_next && !nextIsToday && (
        <section className="stack">
          <h2>Sua próxima vez</h2>
          <div className="list">
            <DutyRow duty={t.my_next} today={t.today} base={base} />
          </div>
        </section>
      )}

      <section className="stack">
        <div className="section-title">
          <h2>Próximos dias</h2>
          <Link to={`${base}/escala`} className="small">Ver escala</Link>
        </div>
        {upcoming.length ? (
          <div className="list">
            {upcoming.map((d) => <DutyRow key={`${d.rule_id}-${d.date}`} duty={d} today={t.today} base={base} />)}
          </div>
        ) : (
          <p className="empty">Nada marcado para esta semana. A escala é montada em Ajustes.</p>
        )}
      </section>
    </div>
  )
}
