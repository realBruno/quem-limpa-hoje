import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api, type Swap } from '../api'
import { shortDay } from '../dates'
import { useApartment, useAptId, useBase } from '../hooks'
import { Avatar, ErrorBox, Loading, useToast } from '../ui'

const STATUS: Record<Swap['status'], { label: string; cls: string }> = {
  pending: { label: 'Esperando', cls: 'pending' },
  accepted: { label: 'Aceito', cls: 'done' },
  declined: { label: 'Recusado', cls: 'late' },
  cancelled: { label: 'Cancelado', cls: 'anon' },
}

function describe(s: Swap, meId: number): string {
  const who = (p: { membership_id: number; name: string } | null) => (p ? (p.membership_id === meId ? 'você' : p.name) : '')
  const day = `${s.rule_name} de ${shortDay(s.date)}`
  if (s.kind === 'cover') {
    if (s.status === 'accepted') return `${cap(who(s.resolved_by))} cobriu ${who(s.requester)} em ${day}`
    return s.target
      ? `${cap(who(s.requester))} pediu para ${who(s.target)} cobrir ${day}`
      : `${cap(who(s.requester))} precisa de alguém para ${day}`
  }
  return `${cap(who(s.requester))} quer trocar ${day} por ${s.counter_rule_name} de ${shortDay(s.counter_date!)} com ${who(s.target)}`
}
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

function SwapItem({ s, meId }: { s: Swap; meId: number }) {
  const id = useAptId()
  const qc = useQueryClient()
  const toast = useToast()
  const act = useMutation({
    mutationFn: (action: 'accept' | 'decline' | 'cancel') => api.post<Swap>(`/apartments/${id}/swaps/${s.id}/${action}`),
    onSuccess: (_d, action) => {
      toast(action === 'accept' ? 'Troca aceita. A escala já foi atualizada.' : action === 'decline' ? 'Pedido recusado' : 'Pedido cancelado')
      qc.invalidateQueries({ queryKey: ['apt', id] })
    },
    onError: (e) => { toast(e.message, 'error'); qc.invalidateQueries({ queryKey: ['apt', id] }) },
  })
  const st = STATUS[s.status]
  return (
    <div className="list-row" style={{ alignItems: 'flex-start' }}>
      <Avatar name={s.requester.name} id={s.requester.membership_id} size="sm" />
      <div className="grow stack" style={{ gap: 6 }}>
        <p>{describe(s, meId)}</p>
        {s.reason && <p className="muted small">"{s.reason}"</p>}
        {(s.can_accept || s.can_cancel) && (
          <div className="row wrap" style={{ gap: 6 }}>
            {s.can_accept && (
              <button className="btn primary sm" disabled={act.isPending} onClick={() => act.mutate('accept')}>
                {s.kind === 'cover' ? 'Eu cubro' : 'Aceitar troca'}
              </button>
            )}
            {s.can_accept && s.target?.membership_id === meId && (
              <button className="btn sm" disabled={act.isPending} onClick={() => act.mutate('decline')}>Recusar</button>
            )}
            {s.can_cancel && (
              <button className="btn ghost sm" disabled={act.isPending} onClick={() => act.mutate('cancel')}>Cancelar pedido</button>
            )}
          </div>
        )}
      </div>
      <span className={`badge ${st.cls}`}>{st.label}</span>
    </div>
  )
}

export default function Swaps() {
  const id = useAptId()
  const base = useBase()
  const apt = useApartment()
  const q = useQuery({ queryKey: ['apt', id, 'swaps'], queryFn: () => api.get<Swap[]>(`/apartments/${id}/swaps`) })
  if (q.isPending || !apt.data) return <Loading />
  if (q.error) return <ErrorBox error={q.error} />
  const meId = apt.data.me.id

  const forMe = q.data.filter((s) => s.can_accept)
  const mine = q.data.filter((s) => s.can_cancel)
  const history = q.data.filter((s) => s.status !== 'pending')
  const others = q.data.filter((s) => s.status === 'pending' && !s.can_accept && !s.can_cancel)

  const block = (title: string, list: Swap[], empty?: string) =>
    (list.length > 0 || empty) && (
      <section className="stack">
        <h2>{title}</h2>
        {list.length ? (
          <div className="list">{list.map((s) => <SwapItem key={s.id} s={s} meId={meId} />)}</div>
        ) : (
          <p className="muted">{empty}</p>
        )}
      </section>
    )

  return (
    <div className="stack-lg">
      <div className="row-between">
        <h1>Trocas</h1>
        <Link to={`${base}/trocas/nova`} className="btn primary sm"><Plus size={16} aria-hidden /> Pedir troca</Link>
      </div>
      {block('Esperando você', forMe, 'Nenhum pedido para você agora.')}
      {block('Seus pedidos', mine)}
      {block('Pedidos entre outras pessoas', others)}
      {block('Histórico', history)}
    </div>
  )
}
