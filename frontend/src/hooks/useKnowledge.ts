import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import type { KnowledgeDocument, KnowledgeSearchRequest, SearchResult } from '../types/api'
import { queryKeys } from './useAssets'

export function useDocuments() {
  return useQuery({
    queryKey: queryKeys.documents,
    queryFn: () => api.get<KnowledgeDocument[]>('/knowledge/documents'),
  })
}

export function useUploadDocument() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (form: FormData) =>
      api.postForm<KnowledgeDocument>('/knowledge/documents', form),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.documents })
      void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard })
    },
  })
}

export function useDeleteDocument() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api.delete<{ status?: string }>(`/knowledge/documents/${encodeURIComponent(id)}`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.documents })
      void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard })
    },
  })
}

export function useKnowledgeSearch(request: KnowledgeSearchRequest, enabled: boolean) {
  return useQuery({
    queryKey: ['knowledge-search', request],
    queryFn: () => api.post<SearchResult[]>('/knowledge/search', request),
    enabled,
    retry: false,
  })
}
