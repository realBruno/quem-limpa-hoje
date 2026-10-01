import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeftRight, CalendarClock, Check, EyeOff } from 'lucide-react'
import { Fragment, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, type DutyDetail, type Feedback } from '../api'
import { dutyWhen, shortDay } from '../dates'
import { useApartment, useAptId, useBase } from '../hooks'
import { Avatar, DutyStatus, ErrorBox, Loading, ProgressBar, useToast } from '../ui'

export function FeedbackNote({ f, canReply, onChange }: { f: Feedback; canReply: boolean; onChange: () => void }) {
  const id = useAptId()
  const toast = useToast()
  const apt = useApartment()
  const [replying, setReplying] = useState(false)
  const reply = useMutation({
    mutationFn: (text: string) => api.post(`/apartments/${id}/feedback/${f.id}/reply`, { text }),
    onSuccess: () => { setReplying(false); onChange(); toast('Resposta publicada') },
    onError: (e) => toast(e.message, 'error'),
  })
  const hide = useMutation({
    mutationFn: () => api.post(`/apartments/${id}/feedback/${f.id}/hide`, { hidden: !f.hidden }),
    onSuccess: () => { onChange(); toast(f.hidden ? 'Apontamento visível de novo' : 'Apontamento escondido') },
  })
  const isAdmin = apt.data?.me.role === 'admin'

  return (
    <article className="note" style={f.hidden ? { opacity: 0.6 } : undefined}>
      <div className="row wrap" style={{ gap: 6 }}>
        {f.author ? <span className="badge soft">Por {f.author.name}</span> : <span className="badge anon">Anônimo</span>}
        {f.item_text && <span className="badge soft">{f.item_text}</span>}
        {f.hidden && <span className="badge late">Escondido</span>}
      </div>
      <p>{f.text}</p>
      {f.reply && (
        <div className="reply">
          <strong>{f.about?.name ?? 'Resposta'}:</strong> {f.reply}
        </div>
      )}
      {(canReply || isAdmin) && (
        <div className="row wrap" style={{ gap: 4 }}>
          {canReply && !replying && (
            <button className="btn ghost sm" onClick={() => setReplying(true)}>{f.reply ? 'Editar resposta' : 'Responder'}</button>
          )}
          {isAdmin && (
            <button className="btn ghost sm" onClick={() => hide.mutate()}>
              <EyeOff size={15} aria-hidden /> {f.hidden ? 'Mostrar' : 'Esconder'}
            </button>
          )}
        </div>
      )}
      {replying && (
        <form
          className="stack"
          onSubmit={(e) => { e.preventDefault(); reply.mutate(String(new FormData(e.currentTarget).get('text'))) }}
        >
          <textarea className="input" name="text" required maxLength={500} defaultValue={f.reply ?? ''} placeholder="Explique o que houve ou conte o que já resolveu" />
          <div className="row">
            <button className="btn primary sm" disabled={reply.isPending}>Publicar resposta</button>
            <button type="button" className="btn ghost sm" onClick={() => setReplying(false)}>Cancelar</button>
          </div>
        </form>
      )}
    </article>
  )
}

function FeedbackForm({ detail, onDone }: { detail: DutyDetail; onDone: () => void }) {
  const id = useAptId()
  const anonymous = useApartment().data?.feedback_anonymous ?? true
  const toast = useToast()
  const [error, setError] = useState('')
  const send = useMutation({
    mutationFn: (body: object) => api.post<{ message: string }>(`/apartments/${id}/feedback`, body),
    onSuccess: (r) => { toast(r.message); onDone() },
    onError: (e) => setError(e.message),
  })

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    const item = String(form.get('item'))
    send.mutate({
      rule_id: detail.duty.rule_id,
      date: detail.duty.date,
      item_id: item ? Number(item) : null,
      text: String(form.get('text')),
    })
    e.currentTarget.reset()
  }

  return (
    <form id="apontar" className="panel stack" onSubmit={submit}>
      <h2>Apontar algo</h2>
      <p className="muted small">
        {anonymous
          ? 'Anônimo: ninguém fica sabendo quem escreveu, nem o admin. O apontamento aparece junto com os outros do dia, no horário combinado do apartamento.'
          : 'Com o seu nome: neste apartamento, os apontamentos mostram quem escreveu e aparecem na hora.'}{' '}
        Fale da tarefa, não da pessoa.
      </p>
      <label className="field">
        Sobre qual item?
        <select className="input" name="item" defaultValue="">
          <option value="">A limpeza em geral</option>
          {detail.items.map((i) => <option key={i.id} value={i.id}>{i.text}</option>)}
        </select>
      </label>
      <label className="field">
        O que ficou faltando?
        <textarea className="input" name="text" required minLength={3} maxLength={500} placeholder="O box ficou com sabão nas paredes" />
      </label>
      {error && <p className="error-text">{error}</p>}
      <button className="btn primary" disabled={send.isPending}>{anonymous ? 'Enviar anonimamente' : 'Enviar com meu nome'}</button>
    </form>
  )
}

export default function DutyPage() {
  const { ruleId, date } = useParams()
  const id = useAptId()
  const base = useBase()
  const qc = useQueryClient()
  const toast = useToast()
  const apt = useApartment()
  const key = ['apt', id, 'duty', ruleId, date]
  const q = useQuery({ queryKey: key, queryFn: () => api.get<DutyDetail>(`/apartments/${id}/duties/${ruleId}/${date}`) })
  const refresh = () => qc.invalidateQueries({ queryKey: ['apt', id] })

  const toggle = useMutation({
    mutationFn: ({ item, checked }: { item: number; checked: boolean }) =>
      api.put<DutyDetail>(`/apartments/${id}/duties/${ruleId}/${date}/items/${item}`, { checked }),
    onMutate: async ({ item, checked }) => {
      await qc.cancelQueries({ queryKey: key })
      const prev = qc.getQueryData<DutyDetail>(key)
      if (prev) {
        const items = prev.items.map((i) => (i.id === item ? { ...i, checked } : i))
        qc.setQueryData<DutyDetail>(key, { ...prev, items, duty: { ...prev.duty, checked: items.filter((i) => i.checked).length } })
      }
      return { prev }
    },
    onError: (e, _v, ctx) => { if (ctx?.prev) qc.setQueryData(key, ctx.prev); toast(e.message, 'error') },
    onSuccess: (data) => {
      qc.setQueryData(key, data)
      if (data.duty.total && data.duty.checked === data.duty.total) toast('Limpeza concluída. Valeu!')
      qc.invalidateQueries({ queryKey: ['apt', id], refetchType: 'none' })
    },
  })

  if (q.isPending || !apt.data) return <Loading />
  if (q.error) return <ErrorBox error={q.error} />
  const { duty, items, can_check, can_give_feedback, feedback } = q.data
  const today = apt.data.today
  const isAdmin = apt.data.me.role === 'admin'

  return (
    <div className="stack-lg">
      <header className="stack">
        <div className="row-between">
          <h1>{duty.rule_name}</h1>
          <DutyStatus duty={duty} today={today} />
        </div>
        <p className="muted">{dutyWhen(duty.date, duty.end_date)}</p>
        <div className="row">
          <Avatar name={duty.assignee?.name} id={duty.assignee?.membership_id} />
          <div className="grow">
            <p style={{ fontWeight: 650 }}>{duty.is_mine ? 'Você' : duty.assignee?.name ?? 'Ninguém escalado'}</p>
            {duty.reassigned && duty.original_assignee && (
              <p className="muted small">no lugar de {duty.original_assignee.name}</p>
            )}
            {duty.note && <p className="muted small">{duty.note}</p>}
            {duty.moved_from && <p className="muted small">Mudado de {shortDay(duty.moved_from)}, só nesta semana</p>}
            {duty.moved_to && (
              <p className="small">
                Nesta semana a limpeza é <Link to={`${base}/dia/${duty.rule_id}/${duty.moved_to}`}>{shortDay(duty.moved_to)}</Link>
              </p>
            )}
          </div>
          {duty.is_mine && duty.date >= today && !duty.cancelled && (
            <Link to={`${base}/trocas/nova?rule=${duty.rule_id}&date=${duty.date}`} className="btn sm">
              <ArrowLeftRight size={16} aria-hidden /> Pedir troca
            </Link>
          )}
        </div>
      </header>

      {q.data.move_options.length > 0 && (
        <MoveDay ruleId={duty.rule_id} date={duty.date} options={q.data.move_options} movedFrom={duty.moved_from} />
      )}

      <section className="stack">
        <div className="section-title">
          <h2>{duty.template_names.length === 1 ? duty.template_names[0] : 'Checklist'}</h2>
          <span className="muted small">{duty.checked} de {duty.total}</span>
        </div>
        <ProgressBar done={duty.checked} total={duty.total} />
        {!can_check && duty.is_mine && duty.date > today && (
          <p className="muted small">Dá para marcar os itens a partir do dia da limpeza.</p>
        )}
        <div className="list">
          {items.map((i, idx) => (
            <Fragment key={i.id}>
            {/* Várias checklists: um título antes dos itens de cada uma */}
            {duty.template_names.length > 1 && (idx === 0 || items[idx - 1].template_id !== i.template_id) && (
              <p className="list-heading">{i.template_name}</p>
            )}
            <label className={`check ${can_check ? '' : 'readonly'}`}>
              <input
                type="checkbox"
                checked={i.checked}
                disabled={!can_check}
                onChange={(e) => toggle.mutate({ item: i.id, checked: e.target.checked })}
              />
              <span className="box"><Check size={16} strokeWidth={3} aria-hidden /></span>
              <span className="check-text grow">{i.text}</span>
            </label>
            </Fragment>
          ))}
          {items.length === 0 && <p className="empty">Essa tarefa ainda não tem itens de checklist.</p>}
        </div>
      </section>

      {feedback.length > 0 && (
        <section className="stack">
          <h2>Apontamentos</h2>
          {feedback.map((f) => <FeedbackNote key={f.id} f={f} canReply={duty.is_mine} onChange={refresh} />)}
        </section>
      )}

      {can_give_feedback && <FeedbackForm detail={q.data} onDone={refresh} />}
      {!duty.is_mine && duty.date <= today && apt.data.feedback_anonymous && apt.data.members.length < 3 && (
        <p className="hint">Apontamentos anônimos só existem com 3 moradores ou mais: com menos, daria para saber quem escreveu.</p>
      )}

      {isAdmin && duty.end_date >= today && <AdminOverride ruleId={duty.rule_id} date={duty.date} reassigned={duty.reassigned || duty.cancelled} onDone={refresh} />}
    </div>
  )
}

function MoveDay({ ruleId, date, options, movedFrom }: { ruleId: number; date: string; options: string[]; movedFrom: string | null }) {
  const id = useAptId()
  const base = useBase()
  const toast = useToast()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const move = useMutation({
    mutationFn: (to: string) => api.put(`/apartments/${id}/duties/${ruleId}/${date}/move`, { to }),
    onSuccess: (_, to) => {
      toast(to === movedFrom ? 'Voltou para o dia de sempre' : `Limpeza mudada para ${shortDay(to)}`)
      qc.invalidateQueries({ queryKey: ['apt', id] })
      navigate(`${base}/dia/${ruleId}/${to}`, { replace: true })
    },
    onError: (e) => toast(e.message, 'error'),
  })
  return (
    <details className="panel">
      <summary><CalendarClock size={16} aria-hidden style={{ verticalAlign: -3 }} /> {movedFrom ? 'Mudar de novo' : 'Não vai dar neste dia?'}</summary>
      <div className="stack" style={{ marginTop: 12, gap: 8 }}>
        <p className="hint">Muda só nesta semana, para um dia em que ninguém tem essa limpeza. Na semana que vem, volta ao normal.</p>
        <div className="chips">
          {options.map((o) => (
            <button key={o} type="button" className="chip" disabled={move.isPending} onClick={() => move.mutate(o)}>
              {o === movedFrom ? `Voltar para ${shortDay(o)}` : shortDay(o)}
            </button>
          ))}
        </div>
      </div>
    </details>
  )
}

function AdminOverride({ ruleId, date, reassigned, onDone }: { ruleId: number; date: string; reassigned: boolean; onDone: () => void }) {
  const id = useAptId()
  const apt = useApartment()
  const toast = useToast()
  const set = useMutation({
    mutationFn: (body: object) => api.put(`/apartments/${id}/duties/${ruleId}/${date}/override`, body),
    onSuccess: () => { toast('Dia ajustado'); onDone() },
    onError: (e) => toast(e.message, 'error'),
  })
  const clear = useMutation({
    mutationFn: () => api.del(`/apartments/${id}/duties/${ruleId}/${date}/override`),
    onSuccess: () => { toast('Dia voltou para a escala normal'); onDone() },
    onError: (e) => toast(e.message, 'error'),
  })

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    const who = String(form.get('who'))
    set.mutate({
      membership_id: who && who !== 'cancel' ? Number(who) : null,
      cancelled: who === 'cancel',
      note: String(form.get('note') || '') || null,
    })
  }

  return (
    <details className="panel">
      <summary>Ajustar este dia (admin)</summary>
      <form className="stack" style={{ marginTop: 14 }} onSubmit={submit}>
        <label className="field">
          Quem fica com o dia
          <select className="input" name="who" required defaultValue="">
            <option value="" disabled>Escolha</option>
            {apt.data?.members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            <option value="cancel">Ninguém: cancelar este dia</option>
          </select>
        </label>
        <label className="field">
          Observação <span className="hint">opcional, aparece para todos</span>
          <input className="input" name="note" maxLength={280} placeholder="Feriado, a casa vai estar vazia" />
        </label>
        <div className="row wrap">
          <button className="btn primary sm" disabled={set.isPending}>Salvar ajuste</button>
          {reassigned && <button type="button" className="btn ghost sm" onClick={() => clear.mutate()}>Voltar à escala normal</button>}
        </div>
      </form>
    </details>
  )
}
