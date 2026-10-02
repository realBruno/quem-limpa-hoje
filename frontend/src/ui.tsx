import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { Duty } from './api'
import { WEEKDAYS_SHORT, ddmm, joinPt, relative, shortDay, weekday } from './dates'
import { useApartment } from './hooks'

// ---------- Avatar ----------

// Todas com contraste suficiente para as iniciais em branco, nos dois temas
const AVATAR_COLORS = [
  '#7B5CD6', '#C2548A', '#2E8C83', '#C9702A', '#4C6FD6',
  '#8C5BB0', '#3F8F4E', '#B5483F', '#5E6B7D', '#8F7314',
]

const ColorCtx = createContext<Map<number, string> | null>(null)

/** Cor de cada morador do apartamento: a "preferida" (id % 10) ou, se outro
 *  já usa, a próxima livre. Estável e sem repetir até 10 moradores. */
export function MemberColorsProvider({ memberIds, children }: { memberIds: number[]; children: ReactNode }) {
  const key = [...memberIds].sort((a, b) => a - b).join(',')
  const colors = useMemo(() => {
    const map = new Map<number, string>()
    const used = new Set<number>()
    for (const id of key ? key.split(',').map(Number) : []) {
      let c = id % AVATAR_COLORS.length
      for (let tries = 0; used.has(c) && tries < AVATAR_COLORS.length; tries++) c = (c + 1) % AVATAR_COLORS.length
      used.add(c)
      map.set(id, AVATAR_COLORS[c])
    }
    return map
  }, [key])
  return <ColorCtx.Provider value={colors}>{children}</ColorCtx.Provider>
}

export function useMemberColor(): (id: number | undefined, name?: string | null) => string {
  const colors = useContext(ColorCtx)
  return (id, name) => (id !== undefined && colors?.get(id)) || AVATAR_COLORS[(id ?? hash(name ?? '')) % AVATAR_COLORS.length]
}

function hash(s: string): number {
  let h = 0
  for (const ch of s) h = (h * 31 + ch.charCodeAt(0)) | 0
  return Math.abs(h)
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/)
  return ((parts[0]?.[0] ?? '') + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase()
}

export function Avatar({ name, id, size }: { name?: string | null; id?: number; size?: 'sm' }) {
  const color = useMemberColor()
  if (!name) return <span className={`avatar empty ${size ?? ''}`} aria-hidden="true">?</span>
  return (
    <span
      className={`avatar ${size ?? ''}`}
      style={{ background: color(id, name) }}
      aria-hidden="true"
    >
      {initials(name)}
    </span>
  )
}

/** Todas as pessoas da vez: a da vez e quem faz junto. */
function team(d: Duty) {
  return d.assignee ? [d.assignee, ...d.partners] : []
}

/** Quem está na vez, com "você" primeiro: "Você", "Ana", "Você e Bia", "Ana e Bia". */
export function useWho(): (d: Duty, capital?: boolean) => string {
  const me = useApartment().data?.me.id
  return (d, capital = true) => {
    const names = team(d).map((p) => (p.membership_id === me ? 'você' : p.name))
    names.sort((a, b) => Number(b === 'você') - Number(a === 'você'))
    const s = names.length ? joinPt(names) : 'ninguém'
    return capital ? s.charAt(0).toUpperCase() + s.slice(1) : s
  }
}

/** Avatar de quem está na vez; em dupla, os avatares sobrepostos. */
export function TeamAvatars({ duty, size }: { duty: Duty; size?: 'sm' }) {
  const people = team(duty)
  if (people.length <= 1) return <Avatar name={duty.assignee?.name} id={duty.assignee?.membership_id} size={size} />
  return (
    <span className="avatar-stack">
      {people.map((p) => <Avatar key={p.membership_id} name={p.name} id={p.membership_id} size={size} />)}
    </span>
  )
}

// ---------- Progresso ----------

export function ProgressRing({ done, total, size = 64 }: { done: number; total: number; size?: number }) {
  const stroke = 7
  const r = (size - stroke) / 2
  const c = 2 * Math.PI * r
  const frac = total ? done / total : 0
  const complete = total > 0 && done >= total
  return (
    <svg className={`ring ${complete ? 'done' : ''}`} width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img">
      <title>{`${done} de ${total} itens feitos`}</title>
      <circle className="ring-track" cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} />
      <circle
        className="ring-fill"
        cx={size / 2}
        cy={size / 2}
        r={r}
        fill="none"
        strokeWidth={stroke}
        strokeLinecap="round"
        strokeDasharray={c}
        strokeDashoffset={c * (1 - frac)}
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
      />
      <text x="50%" y="50%" dominantBaseline="central" textAnchor="middle" fontSize={size * 0.26}>
        {done}/{total}
      </text>
    </svg>
  )
}

export function ProgressBar({ done, total }: { done: number; total: number }) {
  const pct = total ? Math.round((done / total) * 100) : 0
  return (
    <div className={`progress ${total && done >= total ? 'done' : ''}`} role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
      <div style={{ width: `${pct}%` }} />
    </div>
  )
}

export function DutyStatus({ duty, today }: { duty: Duty; today: string }) {
  if (duty.moved_to) return <span className="badge anon">Mudou para {shortDay(duty.moved_to)}</span>
  if (duty.cancelled) return <span className="badge anon">Cancelado</span>
  if (duty.total && duty.checked >= duty.total) return <span className="badge done">Feito</span>
  if (duty.end_date < today) return <span className="badge late">{duty.checked ? `${duty.checked}/${duty.total}` : 'Não marcado'}</span>
  if (duty.date <= today) return <span className="badge pending">{duty.checked}/{duty.total}</span>
  return null
}

// ---------- Linha de escala ----------

export function DutyRow({ duty, today, base, showDate = true }: { duty: Duty; today: string; base: string; showDate?: boolean }) {
  const who = useWho()
  const rel = relative(duty.date, today)
  const top = ['hoje', 'amanhã', 'ontem'].includes(rel) ? rel : WEEKDAYS_SHORT[weekday(duty.date)]
  const bottom = duty.end_date !== duty.date ? `${duty.date.slice(8)} a ${ddmm(duty.end_date)}` : ddmm(duty.date)
  return (
    <Link
      to={`${base}/dia/${duty.rule_id}/${duty.date}`}
      className={`list-row ${duty.is_mine ? 'mine' : ''} ${duty.cancelled ? 'off' : ''}`}
    >
      {showDate && (
        <span className="when">
          <strong>{top}</strong>
          {bottom}
        </span>
      )}
      <TeamAvatars duty={duty} size="sm" />
      <span className="grow">
        <span style={{ fontWeight: 600 }}>{who(duty)}</span>
        <span className="muted small" style={{ display: 'block' }}>
          {duty.rule_name}
          {duty.reassigned && duty.original_assignee ? `, no lugar de ${duty.original_assignee.name}` : ''}
          {duty.moved_from ? `, mudou de ${shortDay(duty.moved_from)}` : ''}
        </span>
      </span>
      <DutyStatus duty={duty} today={today} />
    </Link>
  )
}

// ---------- Estados ----------

export function Loading() {
  return <div className="skeleton" aria-label="Carregando" />
}

export function ErrorBox({ error }: { error: unknown }) {
  return <p className="error-text">{error instanceof Error ? error.message : 'Algo deu errado.'}</p>
}

// ---------- Toast ----------

type ToastState = { text: string; kind: 'ok' | 'error' } | null
const ToastCtx = createContext<(text: string, kind?: 'ok' | 'error') => void>(() => {})

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<ToastState>(null)
  const show = useCallback((text: string, kind: 'ok' | 'error' = 'ok') => setToast({ text, kind }), [])
  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(null), toast.kind === 'error' ? 5000 : 3500)
    return () => clearTimeout(t)
  }, [toast])
  return (
    <ToastCtx.Provider value={show}>
      {children}
      <div aria-live="polite">{toast && <div className={`toast ${toast.kind === 'error' ? 'error' : ''}`}>{toast.text}</div>}</div>
    </ToastCtx.Provider>
  )
}

export const useToast = () => useContext(ToastCtx)

// ---------- Confirmação ----------
// Substitui o window.confirm: mesmo visual do app, tema escuro, teclado e leitor de tela.

type ConfirmOptions = {
  title: string
  message?: string
  confirmText?: string
  danger?: boolean
}
type Pending = ConfirmOptions & { resolve: (ok: boolean) => void }

const ConfirmCtx = createContext<(opts: ConfirmOptions) => Promise<boolean>>(async () => false)

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState<Pending | null>(null)
  const dialog = useRef<HTMLDialogElement>(null)

  const ask = useCallback(
    (opts: ConfirmOptions) => new Promise<boolean>((resolve) => setPending({ ...opts, resolve })),
    [],
  )

  useEffect(() => {
    if (pending && !dialog.current?.open) dialog.current?.showModal()
  }, [pending])

  function close(ok: boolean) {
    pending?.resolve(ok)
    setPending(null)
    dialog.current?.close()
  }

  return (
    <ConfirmCtx.Provider value={ask}>
      {children}
      <dialog
        ref={dialog}
        className="dialog"
        role="alertdialog"
        aria-labelledby="confirm-title"
        aria-describedby={pending?.message ? 'confirm-message' : undefined}
        onCancel={(e) => { e.preventDefault(); close(false) }}
        onClick={(e) => { if (e.target === dialog.current) close(false) }}
      >
        {pending && (
          <div className="stack">
            <h2 id="confirm-title">{pending.title}</h2>
            {pending.message && <p id="confirm-message" className="muted">{pending.message}</p>}
            <div className="row" style={{ justifyContent: 'flex-end' }}>
              <button type="button" className="btn ghost" onClick={() => close(false)} autoFocus>Cancelar</button>
              <button type="button" className={`btn ${pending.danger ? 'danger-solid' : 'primary'}`} onClick={() => close(true)}>
                {pending.confirmText ?? 'Confirmar'}
              </button>
            </div>
          </div>
        )}
      </dialog>
    </ConfirmCtx.Provider>
  )
}

/** const ask = useConfirm(); if (await ask({ title: 'Remover?', danger: true })) ... */
export const useConfirm = () => useContext(ConfirmCtx)
