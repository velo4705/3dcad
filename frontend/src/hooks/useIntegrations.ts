import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import type { Integration } from '../types/api'
import { queryKeys } from './useAssets'

export function useIntegrations() {
  return useQuery({
    queryKey: queryKeys.integrations,
    queryFn: () => api.get<Integration[]>('/integrations'),
  })
}
