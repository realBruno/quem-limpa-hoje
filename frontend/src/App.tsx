import { useQuery } from '@tanstack/react-query'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { api, ApiError, type User } from './api'
import ApartmentLayout from './pages/ApartmentLayout'
import Auth from './pages/Auth'
import { ResetPassword, VerifyEmail } from './pages/EmailLinks'
import DutyPage from './pages/Duty'
import FeedbackPage from './pages/Feedback'
import Contact from './pages/Contact'
import Help from './pages/Help'
import Home from './pages/Home'
import NewSwap from './pages/NewSwap'
import Schedule from './pages/Schedule'
import Settings from './pages/Settings'
import Swaps from './pages/Swaps'
import Today from './pages/Today'

export default function App() {
  const { pathname } = useLocation()
  // Links dos e-mails: abrem com ou sem login
  if (pathname === '/redefinir-senha') return <ResetPassword />
  if (pathname === '/verificar-email') return <VerifyEmail />
  // Ajuda: também abre sem login
  if (pathname === '/ajuda') return <Help />
  if (pathname === '/sugestoes') return <Contact />
  return <LoggedIn />
}

function LoggedIn() {
  const me = useQuery({ queryKey: ['me'], queryFn: () => api.get<User>('/auth/me') })

  if (me.isPending) return <div className="center-page"><span className="brand">Quem limpa hoje?</span></div>
  if (me.error instanceof ApiError && me.error.status === 401) return <Auth />
  if (me.error) return <div className="center-page"><p className="error-text">{me.error.message}</p></div>

  return (
    <Routes>
      <Route path="/" element={<Home user={me.data} />} />
      <Route path="/a/:aptId" element={<ApartmentLayout />}>
        <Route index element={<Today />} />
        <Route path="escala" element={<Schedule />} />
        <Route path="dia/:ruleId/:date" element={<DutyPage />} />
        <Route path="trocas" element={<Swaps />} />
        <Route path="trocas/nova" element={<NewSwap />} />
        <Route path="apontamentos" element={<FeedbackPage />} />
        <Route path="ajustes" element={<Settings />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
