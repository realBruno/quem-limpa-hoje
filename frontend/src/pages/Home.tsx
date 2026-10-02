import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { LogOut, Users } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, type Apartment, type ApartmentSummary, type JoinResult, type MyJoinRequest, type User } from '../api'
import { ErrorBox, Loading, useConfirm, useToast } from '../ui'

/** Fuso horário do navegador (ex.: "America/Manaus"), para a escala virar o dia na hora certa. */
function browserTimezone(): string | undefined {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || undefined
  } catch {
    return undefined
  }
}

export default function Home({ user }: { user: User }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const apts = useQuery({ queryKey: ['apartments'], queryFn: () => api.get<ApartmentSummary[]>('/apartments') })
  const requests = useQuery({ queryKey: ['join-requests'], queryFn: () => api.get<MyJoinRequest[]>('/apartments/requests/mine') })
  const cancelRequest = useMutation({
    mutationFn: (rid: number) => api.del(`/apartments/requests/mine/${rid}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['join-requests'] }),
  })
  const [approval, setApproval] = useState(false)
  const [preset, setPreset] = useState<'pronto' | 'vazio'>('pronto')
  const [anonymous, setAnonymous] = useState(true)

  const join = useMutation({
    mutationFn: (code: string) => api.post<JoinResult>('/apartments/join', { code }),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['apartments'] })
      qc.invalidateQueries({ queryKey: ['join-requests'] })
      if (r.status === 'joined' && r.apartment) navigate(`/a/${r.apartment.id}`)
    },
  })
  const create = useMutation({
    mutationFn: (name: string) => api.post<Apartment>('/apartments', { name, preset, timezone: browserTimezone(), feedback_anonymous: anonymous, join_approval: approval }),
    onSuccess: (a) => {
      qc.invalidateQueries({ queryKey: ['apartments'] })
      navigate(`/a/${a.id}/ajustes`)
    },
  })

  async function logout() {
    await api.post('/auth/logout')
    // resetQueries (e não clear) apaga os dados e avisa quem está observando:
    // ['me'] busca de novo, recebe 401 e o App mostra a tela de login.
    await qc.resetQueries()
  }

  const onJoin = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    join.mutate(String(new FormData(e.currentTarget).get('code')))
  }
  const onCreate = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    create.mutate(String(new FormData(e.currentTarget).get('name')))
  }

  return (
    <div className="shell stack-lg">
      <header className="topbar">
        <span className="brand">Quem limpa hoje?</span>
        <div className="row" style={{ gap: 4 }}>
          <Link to="/ajuda" className="btn ghost sm">Ajuda</Link>
          <button className="btn ghost sm" onClick={logout}><LogOut size={16} aria-hidden /> Sair</button>
        </div>
      </header>

      {!user.email_verified && <VerifyBanner email={user.email} />}

      <section className="stack">
        <h1>Oi, {user.name.split(' ')[0]}</h1>
        {apts.isPending ? <Loading /> : apts.error ? <ErrorBox error={apts.error} /> : apts.data.length ? (
          <div className="list">
            {apts.data.map((a) => (
              <Link key={a.id} to={`/a/${a.id}`} className="list-row">
                <span className="grow">
                  <span style={{ fontWeight: 650, display: 'block' }}>{a.name}</span>
                  <span className="muted small">{a.members} {a.members === 1 ? 'morador' : 'moradores'}{a.role === 'admin' ? ', você administra' : ''}</span>
                </span>
                <Users size={18} aria-hidden className="muted" />
              </Link>
            ))}
          </div>
        ) : (
          <p className="muted">Entre no apartamento com o código que alguém da casa te passou, ou crie um novo.</p>
        )}
      </section>

      <form className="panel stack" onSubmit={onJoin}>
        <h2>Entrar num apartamento</h2>
        <label className="field">
          Código de convite
          <input
            className="input"
            name="code"
            required
            placeholder="K7QM-3XRT"
            autoCapitalize="characters"
            autoComplete="off"
            style={{ fontFamily: 'var(--display)', fontWeight: 700, letterSpacing: '0.08em', fontSize: '1.1rem' }}
          />
        </label>
        {join.error && <ErrorBox error={join.error} />}
        {join.data?.status === 'pending' && (
          <p className="notice info" role="status">Pedido enviado para {join.data.apartment_name}. Quem administra precisa aprovar.</p>
        )}
        <button className="btn primary" disabled={join.isPending}>Entrar</button>
        {requests.data && requests.data.length > 0 && (
          <div className="stack" style={{ gap: 6 }}>
            <span className="muted small">Esperando aprovação</span>
            {requests.data.map((r) => (
              <div key={r.id} className="row-between">
                <span>{r.apartment_name}</span>
                <button type="button" className="btn ghost sm" disabled={cancelRequest.isPending} onClick={() => cancelRequest.mutate(r.id)}>Cancelar pedido</button>
              </div>
            ))}
          </div>
        )}
      </form>

      <form className="panel stack" onSubmit={onCreate}>
        <h2>Criar um apartamento</h2>
        <label className="field">
          Nome
          <input className="input" name="name" required maxLength={80} placeholder="Apto 302, bloco B" />
        </label>
        <div className="stack" style={{ gap: 8 }}>
          <span style={{ fontWeight: 600, fontSize: '0.92rem' }}>Como começar</span>
          <div className="segmented" role="group">
            <button type="button" aria-pressed={preset === 'pronto'} onClick={() => setPreset('pronto')}>Modelo pronto</button>
            <button type="button" aria-pressed={preset === 'vazio'} onClick={() => setPreset('vazio')}>Do zero</button>
          </div>
          <p className="hint">
            {preset === 'pronto'
              ? 'Três tarefas para começar: limpeza da semana (cada pessoa escolhe o seu dia), faxina de fim de semana e banheiro uma vez por semana, as duas em revezamento. Dá para mudar tudo depois.'
              : 'Você cria os checklists e as regras da escala do seu jeito.'}
          </p>
        </div>
        <label className="row small">
          <input type="checkbox" checked={approval} onChange={(e) => setApproval(e.target.checked)} /> Aprovar pedidos de entrada
        </label>
        <p className="hint" style={{ marginTop: -6 }}>
          {approval
            ? 'Quem usar o código vira um pedido, e você aprova ou recusa em Ajustes.'
            : 'Quem tiver o código entra direto.'}
        </p>
        <label className="row small">
          <input type="checkbox" checked={anonymous} onChange={(e) => setAnonymous(e.target.checked)} /> Apontamentos anônimos
        </label>
        <p className="hint" style={{ marginTop: -6 }}>
          {anonymous
            ? 'Quem aponta algo sobre uma limpeza não é identificado. Dá para mudar depois.'
            : 'Os apontamentos mostram quem escreveu. Dá para mudar depois.'}
        </p>
        {create.error && <ErrorBox error={create.error} />}
        <button className="btn" disabled={create.isPending}>Criar apartamento</button>
      </form>

      <Account user={user} />
    </div>
  )
}

function VerifyBanner({ email }: { email: string }) {
  const toast = useToast()
  const resend = useMutation({
    mutationFn: () => api.post('/auth/verify/resend'),
    onSuccess: () => toast('Link enviado. Confira também o spam.'),
    onError: (e) => toast(e.message, 'error'),
  })
  return (
    <div className="panel stack" style={{ gap: 8 }} role="status">
      <strong>Confirme seu e-mail</strong>
      <p className="hint">
        Enviamos um link para {email}. Com o e-mail confirmado, dá para recuperar a senha se você esquecer.
      </p>
      <button type="button" className="btn ghost sm" disabled={resend.isPending} onClick={() => resend.mutate()}>
        Reenviar link
      </button>
    </div>
  )
}

function GoogleNote({ user }: { user: User }) {
  if (!user.google_linked) return null
  return (
    <p className="hint">
      Sua conta está ligada ao Google. Se você nunca criou uma senha aqui, use "Esqueci minha senha" na tela de entrar para criar uma:
      ela é pedida para trocar a senha e para excluir a conta.
    </p>
  )
}

function Account({ user }: { user: User }) {
  const qc = useQueryClient()
  const toast = useToast()
  const ask = useConfirm()
  const password = useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) => api.post('/auth/password', body),
    onSuccess: () => toast('Senha trocada. Os outros aparelhos vão pedir login de novo.'),
  })
  const deleteAccount = useMutation({
    mutationFn: (password: string) => api.post('/auth/account/delete', { password }),
    onSuccess: () => qc.resetQueries(),
  })
  const logoutAll = useMutation({
    mutationFn: () => api.post('/auth/logout-all'),
    onSuccess: () => qc.resetQueries(),
    onError: (e) => toast(e.message, 'error'),
  })

  const onPassword = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const data = new FormData(form)
    password.mutate(
      { current_password: String(data.get('current')), new_password: String(data.get('new')) },
      { onSuccess: () => form.reset() },
    )
  }

  const onDelete = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const password = String(new FormData(e.currentTarget).get('password'))
    const ok = await ask({
      title: 'Excluir sua conta?',
      message: 'Você sai de todos os apartamentos e seu nome e e-mail são apagados. Isso não pode ser desfeito.',
      confirmText: 'Excluir conta',
      danger: true,
    })
    if (ok) deleteAccount.mutate(password)
  }

  return (
    <details className="panel">
      <summary>Minha conta</summary>
      <GoogleNote user={user} />
      <form className="stack" style={{ marginTop: 14 }} onSubmit={onPassword}>
        <label className="field">
          Senha atual
          <input className="input" name="current" type="password" required autoComplete="current-password" />
        </label>
        <label className="field">
          Nova senha
          <input className="input" name="new" type="password" required minLength={8} autoComplete="new-password" />
          <span className="hint">Pelo menos 8 caracteres. Evite sequências (1234), datas e palavras óbvias; uma frase curta funciona bem.</span>
        </label>
        {password.error && <ErrorBox error={password.error} />}
        <button className="btn sm" disabled={password.isPending}>Trocar senha</button>
      </form>
      <div className="stack" style={{ marginTop: 20, gap: 8 }}>
        <p className="hint">Perdeu o celular ou entrou num computador que não é seu? Isso encerra a sessão em todos os aparelhos, inclusive neste.</p>
        <button
          type="button"
          className="btn ghost sm"
          disabled={logoutAll.isPending}
          onClick={async () => {
            const ok = await ask({ title: 'Sair de todos os aparelhos?', message: 'Você vai precisar entrar de novo em todos eles, inclusive neste.', confirmText: 'Sair de todos' })
            if (ok) logoutAll.mutate()
          }}
        >
          Sair de todos os aparelhos
        </button>
      </div>
      <form className="stack" style={{ marginTop: 20, gap: 8 }} onSubmit={onDelete}>
        <h3 style={{ margin: 0, fontSize: '1rem' }}>Excluir minha conta</h3>
        <p className="hint">
          Você sai de todos os apartamentos e seu nome e e-mail são apagados. Nas escalas antigas, seus dias aparecem como "Conta excluída".
        </p>
        <label className="field">
          Confirme com sua senha
          <input className="input" name="password" type="password" required autoComplete="current-password" />
        </label>
        {deleteAccount.error && <ErrorBox error={deleteAccount.error} />}
        <button className="btn ghost sm" disabled={deleteAccount.isPending} style={{ color: 'var(--atrasado-texto)' }}>
          Excluir minha conta
        </button>
      </form>
    </details>
  )
}
