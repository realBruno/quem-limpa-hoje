// Páginas abertas pelos links dos e-mails. Funcionam logado ou não.
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { ErrorBox } from '../ui'

/** Lê o token da URL uma vez e tira ele da barra de endereço (e do histórico).
 *  Os links novos trazem o token no fragmento (#token=…), que não chega ao servidor
 *  nem aos logs; os antigos (?token=…) continuam valendo. */
function useLinkToken(): string {
  const [token] = useState(
    () =>
      new URLSearchParams(window.location.hash.slice(1)).get('token') ??
      new URLSearchParams(window.location.search).get('token') ??
      '',
  )
  useEffect(() => {
    window.history.replaceState(null, '', window.location.pathname)
  }, [])
  return token
}

function Page({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="center-page">
      <div className="stack-lg" style={{ width: '100%', maxWidth: 400 }}>
        <span className="brand">Quem limpa hoje?</span>
        <h1>{title}</h1>
        {children}
      </div>
    </main>
  )
}

export function ResetPassword() {
  const token = useLinkToken()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const reset = useMutation({
    mutationFn: (new_password: string) => api.post('/auth/reset', { token, new_password }),
    onSuccess: async () => {
      await qc.resetQueries()
      navigate('/', { replace: true })
    },
  })

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    reset.mutate(String(new FormData(e.currentTarget).get('password')))
  }

  return (
    <Page title="Criar senha nova">
      <form className="stack" onSubmit={onSubmit}>
        <label className="field">
          Nova senha
          <input className="input" name="password" type="password" required minLength={8} autoComplete="new-password" />
          <span className="hint">Pelo menos 8 caracteres. Evite sequências (1234), datas e palavras óbvias; uma frase curta funciona bem. Os outros aparelhos vão pedir login de novo.</span>
        </label>
        {reset.error && <ErrorBox error={reset.error} />}
        <button className="btn primary block" disabled={reset.isPending || !token}>Salvar e entrar</button>
        <button type="button" className="btn ghost sm" onClick={() => navigate('/', { replace: true })}>Voltar</button>
      </form>
    </Page>
  )
}

export function VerifyEmail() {
  const token = useLinkToken()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const verify = useMutation({
    mutationFn: () => api.post('/auth/verify', { token }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['me'] }),
  })
  const started = useRef(false)
  useEffect(() => {
    if (started.current) return
    started.current = true
    verify.mutate()
  }, [verify])

  return (
    <Page title="Confirmar e-mail">
      {verify.isPending && <p className="muted">Confirmando…</p>}
      {verify.isSuccess && <p role="status">E-mail confirmado. Valeu!</p>}
      {verify.error && <ErrorBox error={verify.error} />}
      <button className="btn primary block" onClick={() => navigate('/', { replace: true })}>Ir para o app</button>
    </Page>
  )
}
