// Sugestões, problemas e comentários sobre o app. Abre com ou sem login (em /sugestoes).
import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, type User } from '../api'
import { Captcha, useCaptchaKey } from '../captcha'
import { ErrorBox, Loading } from '../ui'

type Kind = 'sugestao' | 'problema' | 'outro'

export function useContactEnabled() {
  return useQuery({ queryKey: ['contact'], queryFn: () => api.get<{ enabled: boolean }>('/contact'), staleTime: Infinity })
}

export default function Contact() {
  const navigate = useNavigate()
  const status = useContactEnabled()
  const me = useQuery({ queryKey: ['me'], queryFn: () => api.get<User>('/auth/me'), retry: false })
  const [kind, setKind] = useState<Kind>('sugestao')
  const siteKey = useCaptchaKey()
  const [token, setToken] = useState<string | null>(null)
  const [captchaRun, setCaptchaRun] = useState(0)
  const send = useMutation({
    mutationFn: (body: object) => api.post<{ message: string }>('/contact', body),
    onSettled: () => { setToken(null); setCaptchaRun((n) => n + 1) },
  })

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    const replyTo = String(form.get('reply_to') || '').trim()
    send.mutate({ kind, message: String(form.get('message')), reply_to: replyTo || null, captcha: token })
  }

  const user = me.data
  const showCaptcha = !!siteKey && !user  // logado não precisa provar que não é robô
  return (
    <main className="shell stack-lg">
      <header className="topbar">
        <span className="brand">Quem limpa hoje?</span>
        <button type="button" className="btn ghost sm" onClick={() => (window.history.length > 1 ? navigate(-1) : navigate('/'))}>
          Voltar
        </button>
      </header>
      <h1>Sugestões e comentários</h1>
      {status.isPending ? <Loading /> : !status.data?.enabled ? (
        <p className="muted">O formulário de sugestões não está disponível. Veja as <Link to="/ajuda">perguntas frequentes</Link>.</p>
      ) : send.isSuccess ? (
        <div className="panel stack">
          <p role="status">{send.data.message}</p>
          <button type="button" className="btn ghost" onClick={() => send.reset()}>Mandar outra mensagem</button>
        </div>
      ) : (
        <form className="panel stack" onSubmit={submit}>
          <p className="muted small">Tem uma ideia, achou um problema ou quer comentar algo? A mensagem vai para quem mantém o app.</p>
          <div className="segmented" role="group" aria-label="Tipo de mensagem">
            <button type="button" aria-pressed={kind === 'sugestao'} onClick={() => setKind('sugestao')}>Sugestão</button>
            <button type="button" aria-pressed={kind === 'problema'} onClick={() => setKind('problema')}>Problema</button>
            <button type="button" aria-pressed={kind === 'outro'} onClick={() => setKind('outro')}>Outro</button>
          </div>
          <label className="field">
            Mensagem
            <textarea
              className="input"
              name="message"
              required
              minLength={5}
              maxLength={2000}
              rows={6}
              placeholder={kind === 'problema' ? 'O que aconteceu e em qual tela?' : 'Conte para a gente'}
            />
          </label>
          <label className="field">
            E-mail para resposta <span className="hint">opcional</span>
            <input className="input" name="reply_to" type="email" autoComplete="email" placeholder={user?.email ?? 'voce@email.com'} />
            {user && <span className="hint">Vazio: respondemos em {user.email}.</span>}
          </label>
          {showCaptcha && <Captcha key={captchaRun} siteKey={siteKey!} onToken={setToken} />}
          {send.error && <ErrorBox error={send.error} />}
          <button className="btn primary" disabled={send.isPending || (showCaptcha && !token)}>Enviar</button>
        </form>
      )}
    </main>
  )
}
