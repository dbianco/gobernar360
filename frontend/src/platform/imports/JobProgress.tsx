import { Alert, Progress, Stack, Text } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { useEffect, useEffectEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client'
import { errorMessage } from '../errorMessage'
import { formatNumber } from '../format'
import { KEY, progressPath } from './api'
import type { ImportJob } from './types'

const EVERY = 1000

/**
 * How far a large file got, until it ends: `onEnd` is told how. People may leave the page
 * meanwhile; the file goes on, and its history tells.
 */
export function JobProgress(props: {
  id: string
  fileName: string
  onEnd: (job: ImportJob) => void
}) {
  const { t } = useTranslation()
  const job = useQuery({
    queryKey: [KEY, 'progress', props.id],
    queryFn: () => api<ImportJob>(progressPath(props.id)),
    refetchInterval: (query) => (query.state.data?.state === 'running' ? EVERY : false),
    // What an earlier job of the same file said is of no use.
    gcTime: 0,
    staleTime: 0,
  })
  const data = job.data
  const hasEnded = data !== undefined && data.state !== 'running'
  // Once, however many times the same ending is read again.
  const end = useEffectEvent(() => data && props.onEnd(data))
  useEffect(() => {
    if (hasEnded) end()
  }, [hasEnded])

  if (job.isError) return <Alert color="red">{errorMessage(job.error)}</Alert>
  const step = data?.step ?? 'apply'
  const percent = data && data.total > 0 ? Math.floor((100 * data.done) / data.total) : 0
  const label = t(`imports.job.${step}`, { file: props.fileName })
  return (
    <Stack gap="xs" role="status">
      <Text fw={500}>{label}</Text>
      {/* The check before writing has no steps to count. */}
      <Progress.Root size="lg">
        <Progress.Section
          value={percent || 100}
          animated={percent === 0}
          striped={percent === 0}
          aria-label={label}
        />
      </Progress.Root>
      <Text size="sm" c="dimmed">
        {data && data.done > 0
          ? t('imports.job.done', {
              done: formatNumber(data.done),
              total: formatNumber(data.total),
            })
          : t('imports.job.checking')}{' '}
        {t('imports.job.leave')}
      </Text>
    </Stack>
  )
}
