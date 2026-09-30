import { useInfiniteQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type Duty } from '../api'
import { addDays, ddmm, mondayOf } from '../dates'
import { useApartment, useAptId, useBase } from '../hooks'
import { DutyRow, ErrorBox, Loading } from '../ui'

const PAGE_DAYS = 28

export default function Schedule() {
  const id = useAptId()
  const base = useBase()
  const apt = useApartment()
  const [onlyMine, setOnlyMine] = useState(false)
  const today = apt.data?.today
  const start = today ? mondayOf(today) : undefined

  const q = useInfiniteQuery({
    queryKey: ['apt', id, 'schedule', start],
    enabled: !!start,
    initialPageParam: 0,
    queryFn: ({ pageParam }) => {
      const s = addDays(start!, pageParam * PAGE_DAYS)
      return api.get<Duty[]>(`/apartments/${id}/schedule?start=${s}&end=${addDays(s, PAGE_DAYS - 1)}`)
    },
    getNextPageParam: (_last, pages) => (pages.length < 12 ? pages.length : undefined),
  })

  if (!today || q.isPending) return <Loading />
  if (q.error) return <ErrorBox error={q.error} />

  const duties = q.data.pages.flat().filter((d) => !onlyMine || d.is_mine)
  const weeks = new Map<string, Duty[]>()
  for (const d of duties) {
    const w = mondayOf(d.date)
    weeks.set(w, [...(weeks.get(w) ?? []), d])
  }
  const thisWeek = mondayOf(today)

  return (
    <div className="stack-lg">
      <div className="row-between wrap">
        <h1>Escala</h1>
        <div className="segmented" role="group" aria-label="Filtro">
          <button type="button" aria-pressed={!onlyMine} onClick={() => setOnlyMine(false)}>Todos</button>
          <button type="button" aria-pressed={onlyMine} onClick={() => setOnlyMine(true)}>Só eu</button>
        </div>
      </div>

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
    </div>
  )
}
