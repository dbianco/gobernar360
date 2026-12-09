import { Paper, Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { formatDate, todayIso } from '../platform/format'
import type { PublicJobs } from './types'

/** The jobs somebody can apply to today, and how. */
export function PublicJobsSection({ jobs }: { jobs: PublicJobs }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`public.contents.jobs.${key}`, options)
  // The copy is written once a day: one whose last day passed since is not shown.
  const open = jobs.offers.filter((offer) => !offer.closes_on || offer.closes_on >= todayIso())
  if (open.length === 0) return null
  return (
    <Stack gap="sm" component="section" aria-label={label('title')}>
      <Title order={2}>{label('title')}</Title>
      {jobs.how_to_apply && (
        <div>
          <Text fw={600}>{label('howToApply')}</Text>
          <Text style={{ whiteSpace: 'pre-wrap' }}>{jobs.how_to_apply}</Text>
        </div>
      )}
      {open.map((offer, index) => (
        <Paper key={index} withBorder p="md" component="article" aria-label={offer.title}>
          <Stack gap={4}>
            <Title order={3} size="h4">
              {offer.title}
            </Title>
            <Text>{offer.employer ?? label('person')}</Text>
            <Text size="sm" c="dimmed">
              {[
                label('openings', { count: offer.openings }),
                offer.closes_on
                  ? label('until', { date: formatDate(offer.closes_on) })
                  : label('noDate'),
              ].join(' · ')}
            </Text>
            {offer.requirements && (
              <Text style={{ whiteSpace: 'pre-wrap' }}>
                <Text span fw={600}>
                  {label('requirements')}
                </Text>{' '}
                {offer.requirements}
              </Text>
            )}
            {offer.description && (
              <Text style={{ whiteSpace: 'pre-wrap' }}>{offer.description}</Text>
            )}
          </Stack>
        </Paper>
      ))}
    </Stack>
  )
}
