import { Alert, Button, Group, Paper, PasswordInput, Stack, Text, Title } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'

import { api, ApiError } from '../api/client'
import { useConfirm } from './confirmContext'
import { errorMessage } from './errorMessage'
import { formatTimestampDate } from './format'
import { leaveFor } from './leaveFor'
import { useAction } from './useAction'

interface CidiLink {
  linked: boolean
  linked_at: string | null
  /** Whether one of their municipalities lets them sign in with it. */
  available: boolean
}

const RESULTS = ['linked', 'taken', 'cancelled', 'failed']

/**
 * The CiDi account that also opens this one. Linking takes the password, and the person proves at
 * CiDi that the account is theirs: nobody types a CUIL.
 */
export function CidiLinkPanel({ hasPassword }: { hasPassword: boolean }) {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const confirm = useConfirm()
  const link = useQuery({
    queryKey: ['cidi-link'],
    queryFn: () => api<CidiLink>('/auth/cidi/link'),
  })
  // Unlinking closes what it opened, which may be this session.
  const action = useAction(['cidi-link', 'me'])
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [leaving, setLeaving] = useState(false)
  const label = (key: string, options = {}) => t(`account.cidi.${key}`, options)
  const data = link.data
  if (!data || (!data.available && !data.linked)) return null

  // What they came back from CiDi with.
  const code = params.get('cidi')
  const result = code && (RESULTS.includes(code) ? code : 'failed')
  const linkedNow = result === 'linked' && data.linked

  async function start(event: FormEvent) {
    event.preventDefault()
    setLeaving(true)
    setError(null)
    try {
      const { url } = await api<{ url: string }>('/auth/cidi/link', {
        method: 'POST',
        body: { current_password: password },
      })
      leaveFor(url)
    } catch (caught) {
      const wrong = caught instanceof ApiError && caught.code === 'invalid_credentials'
      setError(wrong ? t('account.wrongCurrent') : errorMessage(caught))
      setLeaving(false)
    }
  }

  async function unlink() {
    const sure = await confirm({
      message: label('unlinkConfirm'),
      confirmLabel: label('unlink'),
      danger: true,
    })
    if (sure) await action.run(() => api('/auth/cidi/link', { method: 'DELETE' }))
  }

  return (
    <Paper withBorder p="md" component="section" aria-label={label('title')}>
      <Stack>
        <Title order={3}>{label('title')}</Title>
        {linkedNow && <Alert color="green">{label('results.linked')}</Alert>}
        {result && result !== 'linked' && !error && (
          <Alert color="red">{label(`results.${result}`)}</Alert>
        )}
        {action.error && <Alert color="red">{action.error}</Alert>}
        {data.linked ? (
          <>
            <Text>{label('linkedSince', { date: formatTimestampDate(data.linked_at) })}</Text>
            <Group>
              <Button
                variant="default"
                loading={action.pending}
                onClick={() => void unlink()}
              >
                {label('unlink')}
              </Button>
            </Group>
          </>
        ) : (
          <>
            <Text size="sm" c="dimmed">
              {label('hint')}
            </Text>
            {hasPassword ? (
              <form onSubmit={(event) => void start(event)}>
                <Stack>
                  {error && <Alert color="red">{error}</Alert>}
                  <PasswordInput
                    label={t('account.current')}
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(event) => setPassword(event.currentTarget.value)}
                  />
                  <Button type="submit" variant="default" loading={leaving}>
                    {label('link')}
                  </Button>
                </Stack>
              </form>
            ) : (
              <Text size="sm">{label('needsPassword')}</Text>
            )}
          </>
        )}
      </Stack>
    </Paper>
  )
}
