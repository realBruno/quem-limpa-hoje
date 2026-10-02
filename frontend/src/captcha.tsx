// Captcha (Cloudflare Turnstile). Só carrega o script da Cloudflare quando precisa mostrar.
import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { api } from './api'

type Turnstile = {
  render: (el: HTMLElement, opts: Record<string, unknown>) => string
  remove: (id: string) => void
}
declare global {
  interface Window { turnstile?: Turnstile }
}

const SCRIPT = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
let loading: Promise<Turnstile> | null = null

function loadTurnstile(): Promise<Turnstile> {
  if (window.turnstile) return Promise.resolve(window.turnstile)
  loading ??= new Promise((resolve, reject) => {
    const s = document.createElement('script')
    s.src = SCRIPT
    s.async = true
    s.onload = () => (window.turnstile ? resolve(window.turnstile) : reject(new Error('Captcha indisponível')))
    s.onerror = () => { loading = null; reject(new Error('Captcha indisponível')) }
    document.head.appendChild(s)
  })
  return loading
}

/** Chave pública do captcha, ou null se o servidor não usa captcha. */
export function useCaptchaKey(): string | null {
  const q = useQuery({
    queryKey: ['captcha'],
    queryFn: () => api.get<{ site_key: string | null }>('/auth/captcha'),
    staleTime: Infinity,
  })
  return q.data?.site_key ?? null
}

/** O token vale uma vez só: depois de cada envio, remonte o componente (mude a key). */
export function Captcha({ siteKey, onToken }: { siteKey: string; onToken: (token: string | null) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const callback = useRef(onToken)
  useEffect(() => {
    callback.current = onToken
  }, [onToken])

  useEffect(() => {
    let widget: string | null = null
    let cancelled = false
    loadTurnstile()
      .then((t) => {
        if (cancelled || !box.current) return
        widget = t.render(box.current, {
          sitekey: siteKey,
          language: 'pt-br',
          theme: 'auto',
          callback: (token: string) => callback.current(token),
          'expired-callback': () => callback.current(null),
          'error-callback': () => callback.current(null),
        })
      })
      .catch(() => callback.current(null))
    return () => {
      cancelled = true
      if (widget && window.turnstile) window.turnstile.remove(widget)
    }
  }, [siteKey])

  return <div ref={box} className="captcha" />
}
