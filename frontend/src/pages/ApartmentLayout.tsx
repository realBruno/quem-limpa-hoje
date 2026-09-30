import { ArrowLeftRight, CalendarDays, ChevronLeft, MessageSquareText, Settings, Sparkles } from 'lucide-react'
import { NavLink, Outlet, Link } from 'react-router-dom'
import { useApartment, useBase, useToday } from '../hooks'
import { ErrorBox } from '../ui'

export default function ApartmentLayout() {
  const apt = useApartment()
  const today = useToday()
  const base = useBase()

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
          <Link to="/" className="topbar-apt" aria-label="Trocar de apartamento">
            <ChevronLeft size={18} aria-hidden />
            <span>{apt.data?.name ?? ' '}</span>
          </Link>
        </header>
        <Outlet />
      </div>
    </>
  )
}
