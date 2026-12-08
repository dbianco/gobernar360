import { Alert, Loader, Stack, Table, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { formatDate, formatNumber, formatRatio } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { HeadlineIndicators } from '../../platform/indicators/HeadlineIndicators'
import { StatusStrip } from '../../platform/status/StatusStrip'
import { currentYear } from '../../platform/years'
import { KEY, useSummary } from './api'
import { SurveysTable } from './SurveysTable'
import type { Summary } from './types'

function TopicsTable({ data }: { data: Summary }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`surveys.summary.${key}`, options)
  return (
    <Stack gap="xs" component="section" aria-label={label('topics')}>
      <Title order={3}>{label('topics')}</Title>
      <Text size="sm" c="dimmed">
        {label('topicsHint', { from: formatDate(data.from), to: formatDate(data.to) })}
      </Text>
      <Table.ScrollContainer minWidth={420}>
        <Table aria-label={label('topics')}>
          <Table.Thead>
            <Table.Tr>
              <HelpTh help={t('surveys.help.topics.topic')}>{label('topic')}</HelpTh>
              <HelpTh help={t('surveys.help.topics.satisfied')} ta="right">
                {label('satisfied')}
              </HelpTh>
              <HelpTh help={t('surveys.help.topics.average')} ta="right">
                {label('average')}
              </HelpTh>
              <HelpTh help={t('surveys.help.topics.answers')} ta="right">
                {label('answers')}
              </HelpTh>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {data.topics.map((row) => (
              <Table.Tr key={row.topic}>
                <Table.Td>{t(`surveys.topics.${row.topic}`)}</Table.Td>
                <Table.Td ta="right">
                  {row.satisfied === null ? label('few') : formatRatio(row.satisfied)}
                </Table.Td>
                <Table.Td ta="right">{formatNumber(row.average, 2)}</Table.Td>
                <Table.Td ta="right">{formatNumber(row.answers)}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Stack>
  )
}

/** How satisfied residents are, in the last year, and the surveys they can answer now. */
export function SummaryPage() {
  const { t } = useTranslation()
  const summary = useSummary()
  const label = (key: string, options = {}) => t(`surveys.summary.${key}`, options)
  const data = summary.data
  return (
    <Stack gap="xl">
      <StatusStrip dashboardKey={KEY} year={currentYear()} />
      <HeadlineIndicators dashboardKey={KEY} />
      {summary.isLoading && <Loader aria-label={t('app.loading')} />}
      {summary.isError && <Alert color="red">{errorMessage(summary.error)}</Alert>}
      {data && data.responses === 0 && data.open.length === 0 && (
        <Text c="dimmed">{label('empty')}</Text>
      )}
      {data && data.topics.length > 0 && <TopicsTable data={data} />}
      {data && data.open.length > 0 && (
        <Stack gap="xs" component="section" aria-label={label('open')}>
          <Title order={3}>{label('open')}</Title>
          <SurveysTable surveys={data.open} label={label('open')} />
        </Stack>
      )}
    </Stack>
  )
}
