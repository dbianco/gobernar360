import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { describe, expect, it } from 'vitest'

import { mockApi } from '../test/server'
import { dashboardApi } from './dashboardApi'

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>
}

describe('dashboardApi', () => {
  it('builds the addresses from the key', () => {
    const api = dashboardApi('traffic')
    expect([api.KEY, api.BASE, api.BASE_PATH]).toEqual(['traffic', '/dashboards/traffic', '/d/traffic'])
  })

  it('reads under the dashboard base and passes the query', async () => {
    mockApi('get', '/dashboards/traffic/incidents', ({ url }) => ({
      year: url.searchParams.get('year'),
    }))
    const { useGet } = dashboardApi('traffic')
    const { result } = renderHook(() => useGet<{ year: string }>('incidents', '/incidents', { year: 2026 }), {
      wrapper,
    })
    await waitFor(() => expect(result.current.data).toEqual({ year: '2026' }))
  })

  it('does not read while disabled, whether told with a boolean or with options', () => {
    const { useGet } = dashboardApi('traffic')
    const asBoolean = renderHook(() => useGet('x', '/x', undefined, false), { wrapper })
    const asOptions = renderHook(() => useGet('x', '/x', undefined, { enabled: false }), { wrapper })
    expect(asBoolean.result.current.fetchStatus).toBe('idle')
    expect(asOptions.result.current.fetchStatus).toBe('idle')
  })

  it('gives true to a change that answers nothing, only when told so', async () => {
    mockApi('delete', '/dashboards/traffic/incidents/1', null, 204)
    expect(await dashboardApi('traffic', { answerless: true }).send('DELETE', '/incidents/1')).toBe(true)
    expect(await dashboardApi('traffic').send('DELETE', '/incidents/1')).toBeUndefined()
  })
})
