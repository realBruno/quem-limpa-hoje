import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api, type Duty, type Feedback } from '../api'
import { addDays, dutyWhen, shortDay } from '../dates'
import { useApartment, useAptId, useBase } from '../hooks'
import { ErrorBox, Loading, useWho } from '../ui'
import { FeedbackNote } from './Duty'

export default function FeedbackPage() {
  const who = useWho()
  const id = useAptId()
  const base = useBase()
  const qc = useQueryClient()
  const apt = useApartment()
  const today = apt.data?.today
  const list = useQuery({ queryKey: ['apt', id, 'feedback'], queryFn: () => api.get<Feedback[]>(`/apartments/${id}/feedback`) })
  const recent = useQuery({
    queryKey: ['apt', id, 'schedule-recent', today],
    enabled: !!today,
    queryFn: () => api.get<Duty[]>(`/apartments/${id}/schedule?start=${addDays(today!, -7)}&end=${today}`),
  })

  if (!apt.data || list.isPending) return <Loading />
  if (list.error) return <ErrorBox error={list.error} />

  const meId = apt.data.me.id
  const others = (recent.data ?? [])
    .filter((d) => !d.is_mine && !d.cancelled && d.assignee && d.date <= today!)
    .reverse()

  return (
    <div className="stack-lg">
      <div className="stack">
        <h1>Apontamentos</h1>
        <p className="muted">
          {apt.data.feedback_anonymous
            ? `Algo ficou por fazer numa limpeza? Aponte sem se identificar. Os apontamentos saem juntos, todo dia às ${apt.data.feedback_publish_hour}h, e quem estava na vez pode responder.`
            : 'Algo ficou por fazer numa limpeza? Aponte com o seu nome: o apontamento aparece na hora, e quem estava na vez pode responder.'}
        </p>
      </div>

      {others.length > 0 && (
        <details className="panel">
          <summary>Apontar algo sobre uma limpeza recente</summary>
          <div className="list" style={{ marginTop: 14 }}>
            {others.map((d) => (
              <Link key={`${d.rule_id}-${d.date}`} to={`${base}/dia/${d.rule_id}/${d.date}#apontar`} className="list-row">
                <span className="grow">
                  <span style={{ fontWeight: 600, display: 'block' }}>{d.rule_name}</span>
                  <span className="muted small">{who(d)}, {dutyWhen(d.date, d.end_date)}</span>
                </span>
              </Link>
            ))}
          </div>
        </details>
      )}

      {list.data.length === 0 ? (
        <p className="empty">Nenhum apontamento publicado nos últimos 60 dias.</p>
      ) : (
        <div className="stack-lg">
          {list.data.map((f) => (
            <div key={f.id} className="stack" style={{ gap: 8 }}>
              <Link to={`${base}/dia/${f.rule_id}/${f.date}`} className="small" style={{ fontWeight: 600 }}>
                {f.rule_name} de {shortDay(f.date)}{f.about ? `, ${f.about.membership_id === meId ? 'sua' : `de ${f.about.name}`}` : ''}
              </Link>
              <FeedbackNote
                f={f}
                canReply={f.about?.membership_id === meId}
                onChange={() => qc.invalidateQueries({ queryKey: ['apt', id] })}
              />
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
