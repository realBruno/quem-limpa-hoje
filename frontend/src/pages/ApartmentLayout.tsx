import { ArrowLeftRight, CalendarDays, ChevronLeft, MessageSquareText, Settings, Sparkles } from 'lucide-react'
import { NavLink, Outlet, Link, useLocation, useNavigate } from 'react-router-dom'
import { useApartment, useBase, useToday } from '../hooks'
import { ErrorBox, MemberColorsProvider } from '../ui'

export default function ApartmentLayout() {
  const apt = useApartment()
  const today = useToday()
  const base = useBase()
  const location = useLocation()
  const navigate = useNavigate()

  if (apt.error) {
    return (
      <div className="shell stack">
        <ErrorBox error={apt.error} />
        <Link to="/" className="btn">Voltar para seus apartamentos</Link>
      </div>
    )
  }

  const tabs = [
    { to: base, label: 'Hoje', icon: Sparkles, end: true },
    { to: `${base}/escala`, label: 'Escala', icon: CalendarDays },
    { to: `${base}/trocas`, label: 'Trocas', icon: ArrowLeftRight, dot: !!today.data?.pending_swaps_for_me },
    { to: `${base}/apontamentos`, label: 'Apontamentos', icon: MessageSquareText, dot: !!today.data?.new_feedback },
    { to: `${base}/ajustes`, label: 'Ajustes', icon: Settings },
  ]

  // Tela interna (um dia, nova troca): "Voltar" volta para a tela anterior.
  // Nas telas das abas, o topo mostra o apartamento e a opção de trocar.
  const path = location.pathname.replace(/\/$/, '')
  const inner = !tabs.some((t) => t.to === path)
  const parent = path.startsWith(`${base}/trocas/`) ? `${base}/trocas` : base

  function back() {
    // location.key "default" = abriu direto por um link, sem tela anterior no app
    if (location.key !== 'default') navigate(-1)
    else navigate(parent, { replace: true })
  }

  return (
    <>
      <div className="tabbar">
        <nav aria-label="Seções">
          {tabs.map(({ to, label, icon: Icon, end, dot }) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) => `tab ${isActive ? 'active' : ''}`}>
              <Icon size={22} aria-hidden />
              {label}
              {dot && <span className="dot" aria-label="novidade" />}
            </NavLink>
          ))}
        </nav>
      </div>
      <div className="shell">
        <header className="topbar">
          {inner ? (
            <button type="button" className="topbar-apt" onClick={back}>
              <ChevronLeft size={18} aria-hidden />
              <span>Voltar</span>
            </button>
          ) : (
            <>
              <span className="topbar-apt"><span>{apt.data?.name ?? ' '}</span></span>
              <Link to="/" className="btn ghost sm">Trocar</Link>
            </>
          )}
        </header>
        <MemberColorsProvider memberIds={apt.data?.members.map((m) => m.id) ?? []}>
          <Outlet />
        </MemberColorsProvider>
      </div>
    </>
  )
}
