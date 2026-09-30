import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import { api, type Apartment, type Rule, type TodayView } from './api'

export function useAptId(): number {
  const { aptId } = useParams()
  return Number(aptId)
}

export function useApartment() {
  const id = useAptId()
  return useQuery({ queryKey: ['apt', id], queryFn: () => api.get<Apartment>(`/apartments/${id}`) })
}

export function useToday() {
  const id = useAptId()
  return useQuery({ queryKey: ['apt', id, 'today'], queryFn: () => api.get<TodayView>(`/apartments/${id}/today`) })
}

export function useRules() {
  const id = useAptId()
  return useQuery({ queryKey: ['apt', id, 'rules'], queryFn: () => api.get<Rule[]>(`/apartments/${id}/rules`) })
}

export function useBase(): string {
  return `/a/${useAptId()}`
}
