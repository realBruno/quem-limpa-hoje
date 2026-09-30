import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api } from '../api'

export default function Auth() {
  const qc = useQueryClient()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    setBusy(true)
    setError('')
    try {
      await api.post(mode === 'login' ? '/auth/login' : '/auth/register', Object.fromEntries(form))
      await qc.invalidateQueries()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Algo deu errado.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="center-page">
      <div className="stack-lg" style={{ width: '100%', maxWidth: 400 }}>
        <div className="stack">
          <h1 className="today-name" style={{ color: 'var(--roxo-escuro)' }}>Quem limpa hoje?</h1>
          <p className="muted">A escala de limpeza do apartamento, com trocas de dia e checklist.</p>
        </div>

        <div className="segmented" role="group" aria-label="Entrar ou criar conta">
          <button type="button" aria-pressed={mode === 'login'} onClick={() => setMode('login')}>Entrar</button>
          <button type="button" aria-pressed={mode === 'register'} onClick={() => setMode('register')}>Criar conta</button>
        </div>

        <form className="stack" onSubmit={submit}>
          {mode === 'register' && (
            <label className="field">
              Seu nome
              <input className="input" name="name" required maxLength={80} autoComplete="given-name" placeholder="Carla" />
            </label>
          )}
          <label className="field">
            E-mail
            <input className="input" name="email" type="email" required autoComplete="email" placeholder="voce@ufba.br" />
          </label>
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
            {mode === 'register' && <span className="hint">Pelo menos 8 caracteres.</span>}
          </label>
          {error && <p className="error-text" role="alert">{error}</p>}
          <button className="btn primary block" disabled={busy}>
            {mode === 'login' ? 'Entrar' : 'Criar conta'}
          </button>
        </form>
      </div>
    </main>
  )
}
