import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import type { Asset, AssetJob, Component } from '../types/api'

export const queryKeys = {
  assets: ['assets'] as const,
  asset: (id: string) => ['asset', id] as const,
  components: (id: string) => ['asset-components', id] as const,
  assetJobs: ['asset-jobs'] as const,
  assetJob: (id: string) => ['asset-job', id] as const,
  dashboard: ['dashboard'] as const,
  documents: ['documents'] as const,
  workOrders: ['work-orders'] as const,
  workOrder: (id: string) => ['work-order', id] as const,
  integrations: ['integrations'] as const,
  health: ['health'] as const,
}

export function useAssets() {
  return useQuery({
    queryKey: queryKeys.assets,
    queryFn: () => api.get<Asset[]>('/assets'),
  })
}

export function useAsset(assetId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.asset(assetId ?? ''),
    queryFn: () => api.get<Asset>(`/assets/${encodeURIComponent(assetId ?? '')}`),
    enabled: Boolean(assetId),
    retry: false,
  })
}

export function useAssetComponents(assetId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.components(assetId ?? ''),
    queryFn: () => api.get<Component[]>(`/assets/${encodeURIComponent(assetId ?? '')}/components`),
    enabled: Boolean(assetId),
  })
}

export function useAssetJobs() {
  return useQuery({
    queryKey: queryKeys.assetJobs,
    queryFn: () => api.get<AssetJob[]>('/asset-jobs'),
  })
}

export function useAssetJob(jobId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.assetJob(jobId ?? ''),
    queryFn: () => api.get<AssetJob>(`/asset-jobs/${encodeURIComponent(jobId ?? '')}`),
    enabled: Boolean(jobId),
  })
}

export function useCreateAssetJob() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (form: FormData) => api.postForm<AssetJob>('/asset-jobs', form),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.assetJobs })
    },
  })
}
