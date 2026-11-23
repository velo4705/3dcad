import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import type { DashboardResponse, HealthResponse } from '../types/api'
import { queryKeys } from './useAssets'

export function useDashboard() {
  return useQuery({
    queryKey: queryKeys.dashboard,
    queryFn: () => api.get<DashboardResponse>('/dashboard'),
    refetchInterval: 60_000,
  })
}

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: () => api.get<HealthResponse>('/health'),
    retry: 1,
  })
}
