import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../api'
import { Captcha, useCaptchaKey } from '../captcha'

const GOOGLE_ERRORS: Record<string, string> = {
  'google-cancelado': 'Login com Google cancelado.',
  'google-sessao': 'O login com Google expirou ou foi aberto em outra aba. Tente de novo.',
  google: 'Não deu para entrar com o Google. Tente de novo ou use e-mail e senha.',
}

function GoogleButton() {
  const next = encodeURIComponent(window.location.pathname)
  return (
    <a className="btn block google" href={`/api/auth/google/start?next=${next}`}>
      <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
        <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.6 5.4 2.6 13.3l7.9 6.1C12.4 13.7 17.7 9.5 24 9.5z" />
        <path fill="#4285F4" d="M46.1 24.5c0-1.6-.1-3.1-.4-4.5H24v8.5h12.4c-.5 2.9-2.2 5.3-4.6 6.9l7.4 5.7c4.3-4 6.9-9.9 6.9-16.6z" />
        <path fill="#FBBC05" d="M10.5 28.6A14.5 14.5 0 0 1 9.5 24c0-1.6.3-3.2.8-4.6l-7.9-6.1A24 24 0 0 0 0 24c0 3.9.9 7.5 2.6 10.7l7.9-6.1z" />
        <path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.4-5.7c-2.1 1.4-4.8 2.2-8.5 2.2-6.3 0-11.6-4.2-13.5-9.9l-7.9 6.1C6.6 42.6 14.6 48 24 48z" />
      </svg>
      Continuar com Google
    </a>
  )
}

export default function Auth() {
  const qc = useQueryClient()
  const [mode, setMode] = useState<'login' | 'register' | 'forgot'>('login')
  // Volta do login com Google com erro: /?erro=google...
  const [error, setError] = useState(() => GOOGLE_ERRORS[new URLSearchParams(window.location.search).get('erro') ?? ''] ?? '')
  useEffect(() => {
    if (new URLSearchParams(window.location.search).has('erro')) window.history.replaceState(null, '', window.location.pathname)
  }, [])
  const providers = useQuery({
    queryKey: ['providers'],
    queryFn: () => api.get<{ google: boolean }>('/auth/providers'),
    staleTime: Infinity,
  })
  const [sentTo, setSentTo] = useState('')
  const [busy, setBusy] = useState(false)
  // Captcha: sempre no cadastro e no "esqueci a senha"; no login, só depois que o servidor pedir
  const siteKey = useCaptchaKey()
  const [loginNeedsCaptcha, setLoginNeedsCaptcha] = useState(false)
  const [token, setToken] = useState<string | null>(null)
  const [captchaRun, setCaptchaRun] = useState(0)
  const showCaptcha = !!siteKey && (mode !== 'login' || loginNeedsCaptcha)

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    setBusy(true)
    setError('')
    try {
      if (mode === 'forgot') {
        await api.post('/auth/forgot', { email: form.email, captcha: token })
        setSentTo(String(form.email))
      } else {
        await api.post(mode === 'login' ? '/auth/login' : '/auth/register', { ...form, captcha: token })
        await qc.invalidateQueries()
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 428) setLoginNeedsCaptcha(true)
      setError(err instanceof Error ? err.message : 'Algo deu errado.')
    } finally {
      setBusy(false)
      // O token só vale uma vez: um desafio novo para a próxima tentativa
      setToken(null)
      setCaptchaRun((n) => n + 1)
    }
  }

  function go(next: typeof mode) {
    setMode(next)
    setError('')
    setSentTo('')
  }

  return (
    <main className="center-page">
      <div className="stack-lg" style={{ width: '100%', maxWidth: 400 }}>
        <div className="stack">
          <h1 className="today-name" style={{ color: 'var(--roxo-escuro)' }}>Quem limpa hoje?</h1>
          <p className="muted">A escala de limpeza do apartamento, com trocas de dia e checklist.</p>
        </div>

        {mode === 'forgot' ? (
          <h2>Esqueci minha senha</h2>
        ) : (
          <div className="segmented" role="group" aria-label="Entrar ou criar conta">
            <button type="button" aria-pressed={mode === 'login'} onClick={() => go('login')}>Entrar</button>
            <button type="button" aria-pressed={mode === 'register'} onClick={() => go('register')}>Criar conta</button>
          </div>
        )}

        {sentTo ? (
          <div className="stack">
            <p role="status">
              Se existir uma conta com <strong>{sentTo}</strong>, enviamos um link para criar uma senha nova. Ele vale por 1 hora.
              Confira também a caixa de spam.
            </p>
            <button type="button" className="btn ghost block" onClick={() => go('login')}>Voltar para o login</button>
          </div>
        ) : (
          <>
          {mode !== 'forgot' && providers.data?.google && (
            <div className="stack" style={{ gap: 12 }}>
              <GoogleButton />
              <p className="divider"><span>ou com e-mail</span></p>
            </div>
          )}
          <form className="stack" onSubmit={submit}>
            {mode === 'register' && (
              <label className="field">
                Seu nome
                <input className="input" name="name" required maxLength={80} autoComplete="given-name" placeholder="Carla" />
              </label>
            )}
            <label className="field">
              E-mail
              <input className="input" name="email" type="email" required autoComplete="email" placeholder="voce@email.com" />
            </label>
            {mode !== 'forgot' && (
              <label className="field">
                Senha
                <input
                  className="input"
                  name="password"
                  type="password"
                  required
                  minLength={mode === 'register' ? 8 : undefined}
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                />
                {mode === 'register' && <span className="hint">Pelo menos 8 caracteres. Evite sequências (1234), datas e palavras óbvias; uma frase curta funciona bem.</span>}
              </label>
            )}
            {showCaptcha && <Captcha key={`${mode}-${captchaRun}`} siteKey={siteKey!} onToken={setToken} />}
            {error && <p className="error-text" role="alert">{error}</p>}
            <button className="btn primary block" disabled={busy || (showCaptcha && !token)}>
              {mode === 'login' ? 'Entrar' : mode === 'register' ? 'Criar conta' : 'Enviar link'}
            </button>
            {mode === 'login' && (
              <button type="button" className="btn ghost sm" onClick={() => go('forgot')}>Esqueci minha senha</button>
            )}
            {mode === 'forgot' && (
              <button type="button" className="btn ghost sm" onClick={() => go('login')}>Voltar para o login</button>
            )}
          </form>
          </>
        )}
        <Link to="/ajuda" className="muted small" style={{ textAlign: 'center' }}>Perguntas frequentes</Link>
      </div>
    </main>
  )
}
