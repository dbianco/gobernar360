import { Alert, Anchor, Group, Loader, SimpleGrid, Stack, Table, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { errorMessage } from '../../platform/errorMessage'
import { formatNumber } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { HeadlineIndicators } from '../../platform/indicators/HeadlineIndicators'
import { MonthCountsChart } from '../../platform/MonthCountsChart'
import { PartyName } from '../../platform/parties/PartyName'
import { StatCard } from '../../platform/StatCard'
import { StatusStrip } from '../../platform/status/StatusStrip'
import { currentYear } from '../../platform/years'
import { YearSelect } from '../../platform/YearSelect'
import { BASE_PATH, csv, KEY, useSummary } from './api'
import type { Summary } from './types'

function Employers({ data }: { data: Summary }) {
  const { t } = useTranslation()
  const label = (key: string) => t(`jobs.summary.${key}`)
  const help = (key: string) => t(`jobs.help.employers.${key}`)
  if (data.employers.length === 0) return null
  return (
    <Stack gap="xs" component="section" aria-label={label('employers')}>
      <Title order={3}>{label('employers')}</Title>
      <Table.ScrollContainer minWidth={520}>
        <Table aria-label={label('employers')}>
          <Table.Thead>
            <Table.Tr>
              <HelpTh help={help('employer')}>{label('employer')}</HelpTh>
              <HelpTh help={help('offers')} ta="right">
                {label('employerOffers')}
              </HelpTh>
              <HelpTh help={help('openings')} ta="right">
                {label('employerOpenings')}
              </HelpTh>
              <HelpTh help={help('hired')} ta="right">
                {label('employerHired')}
              </HelpTh>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {data.employers.map((row, index) => (
              <Table.Tr key={row.employer.ref ?? index}>
                <Table.Td>
                  <PartyName party={row.employer} />
                </Table.Td>
                <Table.Td ta="right">{row.offers}</Table.Td>
                <Table.Td ta="right">{row.openings}</Table.Td>
                <Table.Td ta="right">{row.hired}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Stack>
  )
}

/** What is offered today, and how many applied and were hired in a year. */
export function SummaryPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const [year, setYear] = useState(currentYear)
  const summary = useSummary(year)
  const data = summary.data
  const label = (key: string, options = {}) => t(`jobs.summary.${key}`, options)
  const isEmpty = data && data.offers + data.applications + data.open_offers + data.expired === 0
  const openHint = (found: Summary) =>
    [
      label('openings', { count: found.openings }),
      found.expired > 0 && label('expired', { count: found.expired }),
    ]
      .filter(Boolean)
      .join('. ')

  return (
    <Stack gap="xl">
      <StatusStrip dashboardKey={KEY} year={year} />
      <HeadlineIndicators dashboardKey={KEY} />
      <Group align="flex-end">
        <YearSelect value={year} onChange={setYear} />
        <Anchor href={csv('offers', year)}>{label('download')}</Anchor>
      </Group>
      {summary.isLoading && <Loader aria-label={t('app.loading')} />}
      {summary.isError && <Alert color="red">{errorMessage(summary.error)}</Alert>}
      {isEmpty && (
        <Stack gap="xs">
          <Text c="dimmed">{label('empty')}</Text>
          {hasLevel(me, KEY, 'editor') && (
            <Anchor component={Link} to={`${BASE_PATH}/offers`}>
              {label('goToOffers')}
            </Anchor>
          )}
        </Stack>
      )}
      {data && !isEmpty && (
        <>
          <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }}>
            <StatCard
              label={label('openNow')}
              value={formatNumber(data.open_offers)}
              hint={openHint(data)}
            />
            <StatCard label={label('offers')} value={formatNumber(data.offers)} />
            <StatCard
              label={label('applicants')}
              value={formatNumber(data.applicants)}
              hint={label('applications', { count: data.applications })}
            />
            <StatCard label={label('hired')} value={formatNumber(data.hired)} />
          </SimpleGrid>
          <SimpleGrid cols={{ base: 1, lg: 3 }}>
            {(['offers', 'applications', 'hired'] as const).map((key) => (
              <MonthCountsChart
                key={key}
                title={label(`monthly.${key}`)}
                monthHelp={t('jobs.help.monthly.month')}
                series={[{ label: label(`series.${key}`), help: t(`jobs.help.monthly.${key}`) }]}
                months={data.monthly.map((row) => ({ month: row.month, counts: [row[key]] }))}
              />
            ))}
          </SimpleGrid>
          <Employers data={data} />
        </>
      )}
    </Stack>
  )
}
