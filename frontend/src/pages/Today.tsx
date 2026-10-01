import { ArrowLeftRight, MessageSquareText, Plane, UserPlus } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { Duty } from '../api'
import { awayLabel, dutyWhen, relative } from '../dates'
import { useApartment, useBase, useToday } from '../hooks'
import { DutyRow, ErrorBox, Loading, ProgressRing } from '../ui'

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

export default function Today() {
  const q = useToday()
  const apt = useApartment()
  const base = useBase()
  if (q.isPending) return <Loading />
  if (q.error) return <ErrorBox error={q.error} />
  const t = q.data
  const [main, ...others] = t.duties
  const upcoming = t.week.filter((d) => d.date > t.today)
  // Só mostra "Sua próxima vez" se ela não aparece já em hoje ou nos próximos dias
  const nextIsToday = t.my_next && [...t.duties, ...upcoming].some((d) => d.rule_id === t.my_next!.rule_id && d.date === t.my_next!.date)

  const away = apt.data?.me.absences.find((a) => a.start <= t.today)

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
