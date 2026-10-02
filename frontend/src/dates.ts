// Datas vêm da API como "AAAA-MM-DD" (data local do apartamento)

export const WEEKDAYS = ['segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo']
export const WEEKDAYS_SHORT = ['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom']

export function parseDate(iso: string): Date {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function toIso(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

export function addDays(iso: string, n: number): string {
  const d = parseDate(iso)
  d.setDate(d.getDate() + n)
  return toIso(d)
}

/** 0 = segunda ... 6 = domingo (igual à API) */
export function weekday(iso: string): number {
  return (parseDate(iso).getDay() + 6) % 7
}

export function ddmm(iso: string): string {
  const d = parseDate(iso)
  return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`
}

/** "qua, 30/09" */
export function shortDay(iso: string): string {
  return `${WEEKDAYS_SHORT[weekday(iso)]}, ${ddmm(iso)}`
}

/** "quarta, 30/09" ou "sáb 03 a dom 04/10" para ocorrências de vários dias */
export function dutyWhen(start: string, end: string): string {
  if (start === end) return `${WEEKDAYS[weekday(start)]}, ${ddmm(start)}`
  const s = parseDate(start)
  return `${WEEKDAYS_SHORT[weekday(start)]} ${String(s.getDate()).padStart(2, '0')} a ${shortDay(end).replace(',', '')}`
}

/** "hoje", "amanhã", "em 3 dias", "ontem"... */
export function relative(iso: string, today: string): string {
  const diff = Math.round((parseDate(iso).getTime() - parseDate(today).getTime()) / 86_400_000)
  if (diff === 0) return 'hoje'
  if (diff === 1) return 'amanhã'
  if (diff === -1) return 'ontem'
  if (diff > 1 && diff < 7) return WEEKDAYS[weekday(iso)]
  if (diff >= 7) return `em ${diff} dias`
  return `há ${-diff} dias`
}

export function mondayOf(iso: string): string {
  return addDays(iso, -weekday(iso))
}

/** "Fora até 18/10", "Fora de 05/10 a 18/10", "Fora até voltar" */
export function awayLabel(a: { start: string; end: string | null }, today: string): string {
  if (a.start > today) return a.end ? `Fora de ${ddmm(a.start)} a ${ddmm(a.end)}` : `Fora a partir de ${ddmm(a.start)}`
  return a.end ? `Fora até ${ddmm(a.end)}` : 'Fora até voltar'
}

/** "a, b e c" */
export function joinPt(items: string[]): string {
  return items.length <= 1 ? items.join('') : `${items.slice(0, -1).join(', ')} e ${items.at(-1)}`
}

/** "toda segunda", "todo sábado", "toda segunda e quinta", "toda segunda, quarta e todo sábado".
 *  Sábado e domingo são masculinos; os outros dias, femininos. */
export function everyWeekday(days: number[]): string {
  const sorted = [...new Set(days)].sort((a, b) => a - b)
  const fem = sorted.filter((d) => d < 5).map((d) => WEEKDAYS[d])
  const masc = sorted.filter((d) => d >= 5).map((d) => WEEKDAYS[d])
  const items = [
    ...fem.map((w, i) => (i === 0 ? `toda ${w}` : w)),
    ...masc.map((w, i) => (i === 0 ? `todo ${w}` : w)),
  ]
  return joinPt(items)
}

/** Período coberto por uma vez da tarefa: "sábado", "sábado e domingo", "segunda a quarta". */
export function spanLabel(startWeekday: number, days: number): string {
  const end = WEEKDAYS[(startWeekday + days - 1) % 7]
  if (days <= 1) return WEEKDAYS[startWeekday]
  if (days === 2) return `${WEEKDAYS[startWeekday]} e ${end}`
  if (days >= 7) return `a semana toda (${WEEKDAYS[startWeekday]} a ${end})`
  return `${WEEKDAYS[startWeekday]} a ${end}`
}

/** As vezes de uma tarefa se sobrepõem? (ex.: segunda e terça, durando 3 dias) */
export function spansOverlap(startWeekdays: number[], days: number): boolean {
  const sorted = [...new Set(startWeekdays)].sort((a, b) => a - b)
  if (sorted.length === 0) return false
  if (sorted.length === 1) return days > 7
  return sorted.some((wd, i) => {
    const next = i + 1 < sorted.length ? sorted[i + 1] : sorted[0] + 7
    return next - wd < days
  })
}

/** "na segunda", "no sábado", "na segunda e no sábado" */
export function onWeekdays(days: number[]): string {
  return joinPt([...new Set(days)].sort((a, b) => a - b).map((wd) => `${wd >= 5 ? 'no' : 'na'} ${WEEKDAYS[wd]}`))
}

/** "no primeiro sábado", "na última sexta" (semana do mês: 1 a 4, ou -1 = última) */
export function nthWeekday(week: number, weekday: number): string {
  const masc = weekday >= 5
  const ord: Record<number, [string, string]> = {
    1: ['primeiro', 'primeira'], 2: ['segundo', 'segunda'], 3: ['terceiro', 'terceira'],
    4: ['quarto', 'quarta'], [-1]: ['último', 'última'],
  }
  const [m, f] = ord[week] ?? ord[1]
  return `${masc ? 'no' : 'na'} ${masc ? m : f} ${WEEKDAYS[weekday]}`
}

/** Data e hora do servidor (UTC, sem fuso) relativa a hoje: "hoje", "ontem", "há 3 dias". */
export function since(utc: string, today: string): string {
  return relative(toIso(new Date(utc.endsWith('Z') ? utc : `${utc}Z`)), today)
}
