import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import type {
  CreateWorkOrderRequest,
  WorkOrder,
} from '../types/api'
import { queryKeys } from './useAssets'

export function useWorkOrders() {
  return useQuery({
    queryKey: queryKeys.workOrders,
    queryFn: () => api.get<WorkOrder[]>('/work-orders'),
  })
}

export function useWorkOrder(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.workOrder(id ?? ''),
    queryFn: () => api.get<WorkOrder>(`/work-orders/${encodeURIComponent(id ?? '')}`),
    enabled: Boolean(id),
  })
}

function useInvalidateWorkOrders() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: queryKeys.workOrders })
    void queryClient.invalidateQueries({ queryKey: queryKeys.workOrder('') })
    void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard })
  }
}

export function useCreateWorkOrder() {
  const invalidate = useInvalidateWorkOrders()
  return useMutation({
    mutationFn: (payload: CreateWorkOrderRequest) => api.post<WorkOrder>('/work-orders', payload),
    onSuccess: invalidate,
  })
}

export function useUpdateWorkOrder(id: string) {
  const invalidate = useInvalidateWorkOrders()
  return useMutation({
    mutationFn: (payload: Partial<CreateWorkOrderRequest>) =>
      api.patch<WorkOrder>(`/work-orders/${encodeURIComponent(id)}`, payload),
    onSuccess: invalidate,
  })
}

export function useSubmitWorkOrder() {
  const invalidate = useInvalidateWorkOrders()
  return useMutation({
    mutationFn: (id: string) =>
      api.post<WorkOrder>(`/work-orders/${encodeURIComponent(id)}/submit`),
    onSuccess: invalidate,
  })
}

export function useDecisionWorkOrder(id: string, decision: 'approve' | 'reject') {
  const invalidate = useInvalidateWorkOrders()
  return useMutation({
    mutationFn: (comment: string) =>
      api.post<WorkOrder>(`/work-orders/${encodeURIComponent(id)}/${decision}`, { comment }),
    onSuccess: invalidate,
  })
}
