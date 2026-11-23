import { useMutation, useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import type { CopilotChatRequest, CopilotResponse } from '../types/api'

export function useCopilotChat() {
  return useMutation({
    mutationFn: (payload: CopilotChatRequest) =>
      api.post<CopilotResponse>('/copilot/chat', payload),
    retry: false,
  })
}

export function useCopilotRun(runId: string | undefined) {
  return useQuery({
    queryKey: ['copilot-run', runId],
    queryFn: () => api.get<CopilotResponse>(`/copilot/runs/${encodeURIComponent(runId ?? '')}`),
    enabled: Boolean(runId),
    retry: false,
  })
}
