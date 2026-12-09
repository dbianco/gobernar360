import { Alert, Anchor, Group, Loader, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { CountBarChart } from '../../platform/CountBarChart'
import { errorMessage } from '../../platform/errorMessage'
import { formatDate, formatNumber } from '../../platform/format'
import { boundariesOf } from '../../platform/geo/asOf'
import { ZoneBreakdown } from '../../platform/geo/ZoneBreakdown'
import { HeadlineIndicators } from '../../platform/indicators/HeadlineIndicators'
import { MonthCountsChart } from '../../platform/MonthCountsChart'
import { StatCard } from '../../platform/StatCard'
import { StatusStrip } from '../../platform/status/StatusStrip'
import { currentYear } from '../../platform/years'
import { YearSelect } from '../../platform/YearSelect'
import { BASE_PATH, KEY, useSummary } from './api'
import { INCIDENTS } from './located'
import type { Summary } from './types'

function Incidents({ data }: { data: Summary }) {
  const { t } = useTranslation()
  const { me } = useAuth()
  const { year, totals, before } = data
  const label = (key: string, options = {}) => t(`traffic.summary.${key}`, options)
  const counted = label('incidents')
  const wholeYear = data.compared_to.endsWith('-12-31')
  const against = (count: number) =>
    wholeYear
      ? label('beforeYear', { count, year: year - 1 })
      : label('beforeToDate', { count, date: formatDate(data.compared_to).slice(0, 5), year: year - 1 })
  return (
    <Stack component="section" aria-label={label('incidentsTitle')}>
      <Title order={3}>{label('incidentsTitle')}</Title>
      <SimpleGrid cols={{ base: 1, xs: 3 }}>
        {(['incidents', 'injured', 'killed'] as const).map((key) => (
          <StatCard
            key={key}
            label={label(key)}
            value={formatNumber(totals[key])}
            hint={against(before[key])}
          />
        ))}
      </SimpleGrid>
      <MonthCountsChart
        title={label('monthly')}
        monthHelp={t('traffic.help.monthly.month')}
        series={[
          { label: String(year), help: t('traffic.help.monthly.incidents', { year }) },
          { label: String(year - 1), help: t('traffic.help.monthly.incidents', { year: year - 1 }) },
        ]}
        months={data.monthly.map((row) => ({
          month: row.month,
          counts: [row.incidents, row.incidents_before],
        }))}
      />
      <SimpleGrid cols={{ base: 1, md: 3 }}>
        <CountBarChart
          title={label('byKind')}
          valueLabel={counted}
          rows={data.by_kind
            .filter((row) => row.incidents > 0)
            .map((row) => ({ name: t(`traffic.kinds.${row.kind}`), count: row.incidents }))}
        />
        <CountBarChart
          title={label('byVehicle')}
          valueLabel={counted}
          rows={data.by_vehicle.map((row) => ({
            name: t(`traffic.vehicles.${row.vehicle}`),
            count: row.incidents,
          }))}
        />
        <CountBarChart
          title={label('byBand')}
          valueLabel={counted}
          rows={data.by_band.map((row) => ({
            name: t(`traffic.bands.${row.band}`),
            count: row.incidents,
          }))}
        />
      </SimpleGrid>
      {!hasLevel(me, KEY, INCIDENTS.individualLevel) && (
        <Text size="sm" c="dimmed">
          {t('traffic.mapRestricted')}
        </Text>
      )}
      <ZoneBreakdown kind={INCIDENTS} filters={{ year }} asOf={boundariesOf(year)} />
    </Stack>
  )
}

function Fines({ data }: { data: Summary }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`traffic.summary.${key}`, options)
  return (
    <Stack component="section" aria-label={label('finesTitle')}>
      <Title order={3}>{label('finesTitle')}</Title>
      <SimpleGrid cols={{ base: 1, md: 2 }}>
        <MonthCountsChart
          title={label('finesMonthly')}
          hint={label('finesTotal', { count: data.fines, total: formatNumber(data.fines) })}
          monthHelp={t('traffic.help.monthly.month')}
          series={[{ label: label('fines'), help: t('traffic.help.monthly.fines') }]}
          months={data.monthly.map((row) => ({ month: row.month, counts: [row.fines] }))}
        />
        <CountBarChart
          title={label('byInfraction')}
          valueLabel={label('fines')}
          rows={data.by_infraction.map((row) => ({ name: row.infraction, count: row.fines }))}
        />
      </SimpleGrid>
    </Stack>
  )
}

/** What happened on the road in a year, against the one before, and the fines. */
export function SummaryPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const [year, setYear] = useState(currentYear)
  const summary = useSummary(year)
  const data = summary.data
  const label = (key: string) => t(`traffic.summary.${key}`)
  const isEmpty =
    data && data.totals.incidents + data.before.incidents + data.by_infraction.length === 0

  return (
    <Stack gap="xl">
      <StatusStrip dashboardKey={KEY} year={year} />
      <HeadlineIndicators dashboardKey={KEY} />
      <Group>
        <YearSelect value={year} onChange={setYear} />
      </Group>
      {summary.isLoading && <Loader aria-label={t('app.loading')} />}
      {summary.isError && <Alert color="red">{errorMessage(summary.error)}</Alert>}
      {isEmpty && (
        <Stack gap="xs">
          <Text c="dimmed">{label('empty')}</Text>
          {hasLevel(me, KEY, 'editor') && (
            <Anchor component={Link} to={`${BASE_PATH}/incidents`}>
              {label('goToIncidents')}
            </Anchor>
          )}
        </Stack>
      )}
      {data && !isEmpty && (
        <>
          <Incidents data={data} />
          <Fines data={data} />
        </>
      )}
    </Stack>
  )
}
