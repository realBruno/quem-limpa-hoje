import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { LogOut, Users } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, type Apartment, type ApartmentSummary, type User } from '../api'
import { ErrorBox, Loading } from '../ui'

export default function Home({ user }: { user: User }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const apts = useQuery({ queryKey: ['apartments'], queryFn: () => api.get<ApartmentSummary[]>('/apartments') })
  const [preset, setPreset] = useState<'republica' | 'vazio'>('republica')

  const join = useMutation({
    mutationFn: (code: string) => api.post<ApartmentSummary>('/apartments/join', { code }),
    onSuccess: (a) => {
      qc.invalidateQueries({ queryKey: ['apartments'] })
      navigate(`/a/${a.id}`)
    },
  })
  const create = useMutation({
    mutationFn: (name: string) => api.post<Apartment>('/apartments', { name, preset }),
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
        <button className="btn ghost sm" onClick={logout}><LogOut size={16} aria-hidden /> Sair</button>
      </header>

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
        <button className="btn primary" disabled={join.isPending}>Entrar</button>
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
            <button type="button" aria-pressed={preset === 'republica'} onClick={() => setPreset('republica')}>Modelo pronto</button>
            <button type="button" aria-pressed={preset === 'vazio'} onClick={() => setPreset('vazio')}>Do zero</button>
          </div>
          <p className="hint">
            {preset === 'republica'
              ? 'Cada um escolhe um dia útil, o fim de semana gira entre todos e o banheiro de quarta fica com quem pega o fim de semana seguinte. Dá para mudar tudo depois.'
              : 'Você cria os checklists e as regras da escala do seu jeito.'}
          </p>
        </div>
        {create.error && <ErrorBox error={create.error} />}
        <button className="btn" disabled={create.isPending}>Criar apartamento</button>
      </form>
    </div>
  )
}
