import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api, type Duty, type SwapKind } from '../api'
import { addDays, dutyWhen } from '../dates'
import { useApartment, useAptId, useBase } from '../hooks'
import { ErrorBox, Loading, useToast } from '../ui'

const key = (d: Duty) => `${d.rule_id}|${d.date}`

export default function NewSwap() {
  const id = useAptId()
  const base = useBase()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()
  const apt = useApartment()
  const [params] = useSearchParams()
  const today = apt.data?.today

  const schedule = useQuery({
    queryKey: ['apt', id, 'schedule-ahead', today],
    enabled: !!today,
    queryFn: () => api.get<Duty[]>(`/apartments/${id}/schedule?start=${today}&end=${addDays(today!, 55)}`),
  })

  const initial = params.get('rule') && params.get('date') ? `${params.get('rule')}|${params.get('date')}` : ''
  const [mine, setMine] = useState(initial)
  const [kind, setKind] = useState<SwapKind>('cover')
  const [target, setTarget] = useState('')
  const [counter, setCounter] = useState('')
  const [error, setError] = useState('')

  const create = useMutation({
    mutationFn: (body: object) => api.post(`/apartments/${id}/swaps`, body),
    onSuccess: () => {
      toast('Pedido enviado')
      qc.invalidateQueries({ queryKey: ['apt', id] })
      navigate(`${base}/trocas`)
    },
    onError: (e) => setError(e.message),
  })

  if (!apt.data || schedule.isPending) return <Loading />
  if (schedule.error) return <ErrorBox error={schedule.error} />

  const myDuties = schedule.data.filter((d) => d.is_mine && !d.is_partner) // em dupla, a troca é da primeira pessoa
  const theirDuties = schedule.data.filter(
    (d) => target && d.assignee?.membership_id === Number(target) && !d.cancelled && key(d) !== mine,
  )
  const others = apt.data.members.filter((m) => m.id !== apt.data.me.id)

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError('')
    const [rule_id, date] = mine.split('|')
    const [counter_rule_id, counter_date] = counter ? counter.split('|') : [null, null]
    create.mutate({
      kind,
      rule_id: Number(rule_id),
      date,
      target_id: target ? Number(target) : null,
      counter_rule_id: kind === 'swap' ? Number(counter_rule_id) : null,
      counter_date: kind === 'swap' ? counter_date : null,
      reason: String(new FormData(e.currentTarget).get('reason') || '') || null,
    })
  }

  if (!myDuties.length) {
    return (
      <div className="stack">
        <h1>Pedir troca</h1>
        <p className="muted">Você não tem nenhuma limpeza nas próximas semanas.</p>
      </div>
    )
  }

  return (
    <form className="stack-lg" onSubmit={submit}>
      <h1>Pedir troca</h1>

      <label className="field">
        Qual dia seu?
        <select className="input" required value={mine} onChange={(e) => setMine(e.target.value)}>
          <option value="" disabled>Escolha</option>
          {myDuties.map((d) => (
            <option key={key(d)} value={key(d)}>{d.rule_name}, {dutyWhen(d.date, d.end_date)}</option>
          ))}
        </select>
      </label>

      <div className="stack" style={{ gap: 8 }}>
        <span style={{ fontWeight: 600, fontSize: '0.92rem' }}>O que você quer</span>
        <div className="segmented" role="group">
          <button type="button" aria-pressed={kind === 'cover'} onClick={() => setKind('cover')}>Alguém me cobre</button>
          <button type="button" aria-pressed={kind === 'swap'} onClick={() => { setKind('swap'); if (!target && others[0]) setTarget(String(others[0].id)) }}>
            Trocar de dia
          </button>
        </div>
        <p className="hint">
          {kind === 'cover'
            ? 'Outra pessoa faz a limpeza no seu lugar. O app registra quem cobriu quem.'
            : 'Você assume um dia da outra pessoa e ela fica com o seu.'}
        </p>
      </div>

      <label className="field">
        Com quem?
        <select className="input" value={target} required={kind === 'swap'} onChange={(e) => { setTarget(e.target.value); setCounter('') }}>
          {kind === 'cover' && <option value="">Qualquer pessoa da casa</option>}
          {kind === 'swap' && <option value="" disabled>Escolha</option>}
          {others.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select>
      </label>

      {kind === 'swap' && target && (
        <label className="field">
          Qual dia dela você assume?
          <select className="input" required value={counter} onChange={(e) => setCounter(e.target.value)}>
            <option value="" disabled>{theirDuties.length ? 'Escolha' : 'Essa pessoa não tem dias nas próximas semanas'}</option>
            {theirDuties.map((d) => (
              <option key={key(d)} value={key(d)}>{d.rule_name}, {dutyWhen(d.date, d.end_date)}</option>
            ))}
          </select>
        </label>
      )}

      <label className="field">
        Motivo <span className="hint">opcional; só quem recebe o pedido vê</span>
        <textarea className="input" name="reason" maxLength={280} placeholder="Tenho prova na quinta de manhã" />
      </label>

      {error && <p className="error-text" role="alert">{error}</p>}
      <button className="btn primary" disabled={create.isPending}>Enviar pedido</button>
    </form>
  )
}
