import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type Apartment, type Duty } from '../api'
import { WEEKDAYS, WEEKDAYS_SHORT, addDays, ddmm, mondayOf, parseDate, toIso, weekday } from '../dates'
import { useApartment, useAptId, useBase } from '../hooks'
import { Avatar, DutyRow, ErrorBox, Loading } from '../ui'

const PAGE_DAYS = 28
type View = 'lista' | 'semana' | 'mes'
const VIEW_KEY = 'qlh:escala-visao'

function savedView(): View {
  try {
    const v = localStorage.getItem(VIEW_KEY)
    return v === 'semana' || v === 'mes' ? v : 'lista'
  } catch {
    return 'lista'
  }
}

export default function Schedule() {
  const apt = useApartment()
  const [onlyMine, setOnlyMine] = useState(false)
  const [view, setView] = useState<View>(savedView)

  function choose(v: View) {
    setView(v)
    try { localStorage.setItem(VIEW_KEY, v) } catch { /* sem armazenamento: só não lembra */ }
  }

  if (!apt.data) return <Loading />

  return (
    <div className="stack-lg">
      <div className="stack">
        <h1>Escala</h1>
        <div className="row-between wrap">
          <div className="segmented" role="group" aria-label="Visão">
            <button type="button" aria-pressed={view === 'lista'} onClick={() => choose('lista')}>Lista</button>
            <button type="button" aria-pressed={view === 'semana'} onClick={() => choose('semana')}>Semana</button>
            <button type="button" aria-pressed={view === 'mes'} onClick={() => choose('mes')}>Mês</button>
          </div>
          <div className="segmented" role="group" aria-label="Filtro">
            <button type="button" aria-pressed={!onlyMine} onClick={() => setOnlyMine(false)}>Todos</button>
            <button type="button" aria-pressed={onlyMine} onClick={() => setOnlyMine(true)}>Só eu</button>
          </div>
        </div>
      </div>
      {view === 'lista' && <ListView apt={apt.data} onlyMine={onlyMine} />}
      {view === 'semana' && <WeekView apt={apt.data} onlyMine={onlyMine} />}
      {view === 'mes' && <MonthView apt={apt.data} onlyMine={onlyMine} />}
    </div>
  )
}

// ---------- Lista (a de sempre) ----------

function ListView({ apt, onlyMine }: { apt: Apartment; onlyMine: boolean }) {
  const id = useAptId()
  const base = useBase()
  const today = apt.today
  const start = mondayOf(today)
  const q = useInfiniteQuery({
    queryKey: ['apt', id, 'schedule', start],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => {
      const s = addDays(start, pageParam * PAGE_DAYS)
      return api.get<Duty[]>(`/apartments/${id}/schedule?start=${s}&end=${addDays(s, PAGE_DAYS - 1)}`)
    },
    getNextPageParam: (_last, pages) => (pages.length < 12 ? pages.length : undefined),
  })
  if (q.isPending) return <Loading />
  if (q.error) return <ErrorBox error={q.error} />

  const duties = q.data.pages.flat().filter((d) => !onlyMine || d.is_mine)
  const weeks = new Map<string, Duty[]>()
  for (const d of duties) {
    const w = mondayOf(d.date)
    weeks.set(w, [...(weeks.get(w) ?? []), d])
  }
  const thisWeek = mondayOf(today)

  return (
    <>
      {weeks.size === 0 && <p className="empty">Nenhuma limpeza nesse período.</p>}
      {[...weeks.entries()].map(([monday, list]) => (
        <section key={monday} className="stack">
          <h2 className="h3" style={{ fontSize: '1.05rem' }}>
            {monday === thisWeek ? 'Esta semana' : monday === addDays(thisWeek, 7) ? 'Semana que vem' : `Semana de ${ddmm(monday)}`}
          </h2>
          <div className="list">
            {list.map((d) => <DutyRow key={`${d.rule_id}-${d.date}`} duty={d} today={today} base={base} />)}
          </div>
        </section>
      ))}
      {q.hasNextPage && (
        <button className="btn" onClick={() => q.fetchNextPage()} disabled={q.isFetchingNextPage}>
          Mostrar mais 4 semanas
        </button>
      )}
    </>
  )
}

// ---------- Calendário ----------

/** Limpezas de um período, já espalhadas por todos os dias que cada uma cobre
 *  (o fim de semana aparece no sábado e no domingo). Sem as canceladas. */
function useDays(start: string, end: string, onlyMine: boolean) {
  const id = useAptId()
  const q = useQuery({
    queryKey: ['apt', id, 'schedule', 'calendario', start, end],
    // Pega 6 dias antes: um fim de semana que começou antes ainda aparece
    queryFn: () => api.get<Duty[]>(`/apartments/${id}/schedule?start=${addDays(start, -6)}&end=${end}`),
  })
  const byDay = new Map<string, Duty[]>()
  for (const d of q.data ?? []) {
    if (d.cancelled || (onlyMine && !d.is_mine)) continue
    for (let day = d.date; day <= d.end_date; day = addDays(day, 1)) {
      if (day >= start && day <= end) byDay.set(day, [...(byDay.get(day) ?? []), d])
    }
  }
  return { q, byDay }
}

function Nav({ label, onPrev, onNext, onToday }: { label: string; onPrev: () => void; onNext: () => void; onToday?: () => void }) {
  return (
    <div className="row-between">
      <button type="button" className="icon-btn" aria-label="Anterior" onClick={onPrev}><ChevronLeft size={18} /></button>
      <div className="row" style={{ gap: 8 }}>
        <strong>{label}</strong>
        {onToday && <button type="button" className="btn ghost sm" onClick={onToday}>Hoje</button>}
      </div>
      <button type="button" className="icon-btn" aria-label="Próximo" onClick={onNext}><ChevronRight size={18} /></button>
    </div>
  )
}

function WeekView({ apt, onlyMine }: { apt: Apartment; onlyMine: boolean }) {
  const base = useBase()
  const [monday, setMonday] = useState(() => mondayOf(apt.today))
  const sunday = addDays(monday, 6)
  const { q, byDay } = useDays(monday, sunday, onlyMine)
  const thisWeek = mondayOf(apt.today)

  return (
    <section className="stack">
      <Nav
        label={`${ddmm(monday)} a ${ddmm(sunday)}`}
        onPrev={() => setMonday(addDays(monday, -7))}
        onNext={() => setMonday(addDays(monday, 7))}
        onToday={monday !== thisWeek ? () => setMonday(thisWeek) : undefined}
      />
      {q.isPending ? <Loading /> : q.error ? <ErrorBox error={q.error} /> : (
        <div className="list">
          {Array.from({ length: 7 }, (_, i) => {
            const day = addDays(monday, i)
            const list = byDay.get(day) ?? []
            return (
              <div key={day} className={`list-row week-day ${day === apt.today ? 'mine' : ''}`}>
                <span className="when">
                  <strong>{WEEKDAYS_SHORT[i]}</strong>
                  {ddmm(day)}
                </span>
                <div className="grow stack" style={{ gap: 6 }}>
                  {list.length === 0 && <span className="muted small">Ninguém</span>}
                  {list.map((d) => (
                    <Link key={`${d.rule_id}-${d.date}`} to={`${base}/dia/${d.rule_id}/${d.date}`} className="row cal-duty">
                      <Avatar name={d.assignee?.name} id={d.assignee?.membership_id} size="sm" />
                      <span>
                        <span style={{ fontWeight: 600 }}>{d.is_mine ? 'Você' : d.assignee?.name ?? 'Ninguém'}</span>
                        <span className="muted small"> · {d.rule_name}</span>
                      </span>
                    </Link>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}

const MONTH = new Intl.DateTimeFormat('pt-BR', { month: 'long', year: 'numeric' })

function MonthView({ apt, onlyMine }: { apt: Apartment; onlyMine: boolean }) {
  const base = useBase()
  const [first, setFirst] = useState(() => apt.today.slice(0, 8) + '01')
  const d0 = parseDate(first)
  const last = toIso(new Date(d0.getFullYear(), d0.getMonth() + 1, 0))
  const gridStart = mondayOf(first)
  const gridEnd = addDays(mondayOf(last), 6)
  const { q, byDay } = useDays(gridStart, gridEnd, onlyMine)
  const monthOf = (iso: string) => iso.slice(0, 7)
  const shift = (n: number) => setFirst(toIso(new Date(d0.getFullYear(), d0.getMonth() + n, 1)))
  const days: string[] = []
  for (let day = gridStart; day <= gridEnd; day = addDays(day, 1)) days.push(day)

  // Legenda: quem aparece no mês, com a cor de cada um
  const people = new Map<number, string>()
  for (const list of byDay.values()) for (const d of list) if (d.assignee) people.set(d.assignee.membership_id, d.assignee.name)

  return (
    <section className="stack">
      <Nav
        label={MONTH.format(d0).replace(/^./, (c) => c.toUpperCase())}
        onPrev={() => shift(-1)}
        onNext={() => shift(1)}
        onToday={monthOf(first) !== monthOf(apt.today) ? () => setFirst(apt.today.slice(0, 8) + '01') : undefined}
      />
      {q.isPending ? <Loading /> : q.error ? <ErrorBox error={q.error} /> : (
        <>
          <div className="month" role="grid" aria-label={MONTH.format(d0)}>
            {WEEKDAYS_SHORT.map((w) => <span key={w} className="month-head" role="columnheader">{w}</span>)}
            {days.map((day) => {
              const list = byDay.get(day) ?? []
              const out = monthOf(day) !== monthOf(first)
              return (
                <div
                  key={day}
                  role="gridcell"
                  className={`month-cell ${out ? 'out' : ''} ${day === apt.today ? 'today' : ''}`}
                  aria-label={`${WEEKDAYS[weekday(day)]}, ${ddmm(day)}: ${list.map((d) => `${d.assignee?.name ?? 'ninguém'} (${d.rule_name})`).join(', ') || 'ninguém'}`}
                >
                  <span className="month-num">{Number(day.slice(8))}</span>
                  <div className="month-avatars">
                    {list.slice(0, 3).map((d) => (
                      <Link key={`${d.rule_id}-${d.date}`} to={`${base}/dia/${d.rule_id}/${d.date}`} title={`${d.assignee?.name ?? 'Ninguém'}: ${d.rule_name}`}>
                        <Avatar name={d.assignee?.name} id={d.assignee?.membership_id} size="sm" />
                      </Link>
                    ))}
                    {list.length > 3 && <span className="muted small">+{list.length - 3}</span>}
                  </div>
                </div>
              )
            })}
          </div>
          {people.size > 0 && (
            <div className="chips" aria-label="Legenda">
              {[...people.entries()].map(([mid, name]) => (
                <span key={mid} className="row small" style={{ gap: 6 }}>
                  <Avatar name={name} id={mid} size="sm" /> {mid === apt.me.id ? 'Você' : name}
                </span>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  )
}
