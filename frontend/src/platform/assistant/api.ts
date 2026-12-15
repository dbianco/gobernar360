import { useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '../../api/client'
import { useAction } from '../useAction'
import type { AssistantStatus, Conversation, ConversationItem, Report } from './types'

/** First part of these queries' keys, for changes that must refresh them. */
export const ASSISTANT = 'assistant'

// While a report is being made, how often it is asked for.
export const POLL_EVERY = 2000

/** Whether the member's municipality offers the assistant: it decides the menu. */
export function useAssistantStatus(enabled = true) {
  return useQuery({
    queryKey: [ASSISTANT, 'status'],
    queryFn: () => api<AssistantStatus>('/assistant/status'),
    enabled,
  })
}

/** The day's report, looked up again every two seconds only while it is being made. */
export function useAssistantReport() {
  return useQuery({
    queryKey: [ASSISTANT, 'report'],
    queryFn: () => api<Report>('/assistant/report'),
    refetchInterval: (query) => (query.state.data?.state === 'generating' ? POLL_EVERY : false),
  })
}

function useReportAction(path: string) {
  const { run, error, pending, clearError } = useAction([ASSISTANT])
  return {
    run: () => run(() => api<Report>(path, { method: 'POST' })),
    error,
    pending,
    clearError,
  }
}

export const useGenerateReport = () => useReportAction('/assistant/report')
export const useRegenerateReport = () => useReportAction('/assistant/report/regenerate')

/** Somebody's own conversations, newest first. */
export function useConversations(enabled = true) {
  return useQuery({
    queryKey: [ASSISTANT, 'conversations'],
    queryFn: () => api<ConversationItem[]>('/assistant/conversations'),
    enabled,
  })
}

/** A conversation, looked up again every two seconds while the last answer is being written. */
export function useConversation(id: string | null) {
  return useQuery({
    queryKey: [ASSISTANT, 'conversation', id],
    queryFn: () => api<Conversation>(`/assistant/conversations/${id}`),
    enabled: id !== null,
    refetchInterval: (query) => {
      const last = query.state.data?.messages.at(-1)
      return last?.role === 'assistant' && last.state === 'pending' ? POLL_EVERY : false
    },
  })
}

export function useCreateConversation() {
  const { run, error, pending, clearError } = useAction([ASSISTANT])
  return {
    create: () => run(() => api<{ id: string }>('/assistant/conversations', { method: 'POST' })),
    error,
    pending,
    clearError,
  }
}

export function useSendMessage() {
  const queryClient = useQueryClient()
  const { run, error, pending, clearError } = useAction([ASSISTANT])
  return {
    // The question shows at once: the answer says it is still being written.
    send: (id: string, text: string) =>
      run(async () => {
        const conversation = await api<Conversation>(`/assistant/conversations/${id}/messages`, {
          method: 'POST',
          body: { text },
        })
        queryClient.setQueryData([ASSISTANT, 'conversation', id], conversation)
        return conversation
      }),
    error,
    pending,
    clearError,
  }
}
