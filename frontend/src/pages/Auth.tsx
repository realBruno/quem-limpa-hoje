import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'

export default function Auth() {
  const qc = useQueryClient()
  const [mode, setMode] = useState<'login' | 'register' | 'forgot'>('login')
  const [error, setError] = useState('')
  const [sentTo, setSentTo] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = Object.fromEntries(new FormData(e.currentTarget))
    setBusy(true)
    setError('')
    try {
      if (mode === 'forgot') {
        await api.post('/auth/forgot', { email: form.email })
        setSentTo(String(form.email))
      } else {
        await api.post(mode === 'login' ? '/auth/login' : '/auth/register', form)
        await qc.invalidateQueries()
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Algo deu errado.')
    } finally {
      setBusy(false)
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
            {error && <p className="error-text" role="alert">{error}</p>}
            <button className="btn primary block" disabled={busy}>
              {mode === 'login' ? 'Entrar' : mode === 'register' ? 'Criar conta' : 'Enviar link'}
            </button>
            {mode === 'login' && (
              <button type="button" className="btn ghost sm" onClick={() => go('forgot')}>Esqueci minha senha</button>
            )}
            {mode === 'forgot' && (
              <button type="button" className="btn ghost sm" onClick={() => go('login')}>Voltar para o login</button>
            )}
          </form>
        )}
        <Link to="/ajuda" className="muted small" style={{ textAlign: 'center' }}>Perguntas frequentes</Link>
      </div>
    </main>
  )
}
