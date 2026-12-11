import { Alert, Anchor, Group, Loader, NativeSelect, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { downloadUrl } from '../../api/client'
import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { errorMessage } from '../../platform/errorMessage'
import { formatMillions, formatMoney, formatRatio } from '../../platform/format'
import { HeadlineIndicators } from '../../platform/indicators/HeadlineIndicators'
import { StatCard } from '../../platform/StatCard'
import { StatusStrip } from '../../platform/status/StatusStrip'
import { currentYear } from '../../platform/years'
import { BASE, BASE_PATH, KEY, useBreakdown, useClassifications, useSummary } from './api'
import { FiguresTable, type FiguresRow } from './FiguresTable'
import { MonthsChart, type MonthsSeries } from './MonthsChart'
import {
  type Classification,
  type Group as GroupFigures,
  LINE_KINDS,
  type LineKind,
  type Summary,
} from './types'
import { useShownBudget } from './useShownBudget'

const MAIN = 'var(--g360-series)'
const SECOND = 'var(--mantine-color-orange-5)'

/** The whole year in four numbers for expenses and three for resources. */
function Headlines({ summary }: { summary: Summary }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`budget.summary.${key}`, options)
  const { currency } = summary.budget
  // Headlines are read for their size: millions, with the full amount under the pointer.
  const money = (value: string | null) => formatMillions(value, currency)
  const full = (value: string | null) => formatMoney(value, currency)
  const { expenses, resources } = summary
  const changed = Number(expenses.modifications) !== 0

  return (
    <>
      <Stack gap="xs" component="section" aria-label={label('expenses')}>
        <Title order={4}>{label('expenses')}</Title>
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }}>
          <StatCard
            label={label('current')}
            value={money(expenses.current)}
            title={full(expenses.current)}
            hint={
              changed
                ? label('currentHint', {
                    approved: money(expenses.approved),
                    modifications: money(expenses.modifications),
                  })
                : label('currentUnchanged')
            }
          />
          <StatCard
            label={label('committed')}
            value={money(expenses.executed)}
            title={full(expenses.executed)}
            hint={label('ofCurrent', { ratio: formatRatio(expenses.executed_ratio) })}
          />
          <StatCard
            label={label('paid')}
            value={money(expenses.paid)}
            title={full(expenses.paid)}
            hint={label('ofCurrent', { ratio: formatRatio(expenses.paid_ratio) })}
          />
          <StatCard
            label={label('available')}
            value={money(expenses.available)}
            title={full(expenses.available)}
            hint={
              summary.exceeded_lines === 0
                ? label('noneExceeded')
                : label('exceeded', { count: summary.exceeded_lines })
            }
          />
        </SimpleGrid>
      </Stack>
      <Stack gap="xs" component="section" aria-label={label('resources')}>
        <Title order={4}>{label('resources')}</Title>
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }}>
          <StatCard label={label('estimated')} value={money(resources.current)}
            title={full(resources.current)} />
          <StatCard
            label={label('collected')}
            value={money(resources.executed)}
            title={full(resources.executed)}
            hint={label('ofEstimated', { ratio: formatRatio(resources.executed_ratio) })}
          />
          <StatCard label={label('pending')} value={money(resources.available)}
            title={full(resources.available)} />
        </SimpleGrid>
      </Stack>
    </>
  )
}

/** The budget by whichever classification is chosen, for expenses or for resources. */
function Breakdown(props: { summary: Summary; classifications: Classification[] }) {
  const { t } = useTranslation()
  const { budget, month } = props.summary
  const label = (key: string) => t(`budget.summary.${key}`)
  const [chosen, setChosen] = useState(props.classifications[0].id)
  const [wanted, setKind] = useState<LineKind>('expense')
  const classification =
    props.classifications.find(({ id }) => id === chosen) ?? props.classifications[0]
  const kind = classification.applies_to === 'both' ? wanted : classification.applies_to
  const groups = useBreakdown(classification.id, { year: budget.year, through: month, kind })

  return (
    <Stack gap="xs" component="section" aria-label={label('breakdown')}>
      <Title order={4}>{label('breakdown')}</Title>
      <Group align="flex-end">
        <NativeSelect
          label={label('classification')}
          value={classification.id}
          data={props.classifications.map(({ id, name }) => ({ value: id, label: name }))}
          onChange={(event) => setChosen(event.currentTarget.value)}
        />
        {classification.applies_to === 'both' && (
          <NativeSelect
            label={label('show')}
            value={kind}
            data={LINE_KINDS.map((value) => ({ value, label: t(`budget.kinds.${value}`) }))}
            onChange={(event) => setKind(event.currentTarget.value as LineKind)}
          />
        )}
      </Group>
      {groups.isError && <Alert color="red">{errorMessage(groups.error)}</Alert>}
      {groups.data?.length === 0 && <Text c="dimmed">{t('app.chart.noData')}</Text>}
      {groups.data && groups.data.length > 0 && (
        <FiguresTable
          kind={kind}
          currency={budget.currency}
          label={classification.name}
          rows={groups.data.map((group) => ({
            key: group.id ?? 'none',
            name: group.id ? `${group.code} ${group.name}`.trim() : t('budget.figures.without'),
            hint: t('budget.figures.lines', { count: group.lines }),
            figures: group.figures,
          }))}
        />
      )}
    </Stack>
  )
}

/** How the budget of a year is going: against the plan, by area and by month. */
export function SummaryPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const { budgets, budget, params, setParams } = useShownBudget()
  const through = params.get('through') ?? ''
  const summary = useSummary({ year: budget?.year, through }, budget !== undefined)
  const classifications = useClassifications()
  const data = summary.data
  const label = (key: string, options = {}) => t(`budget.summary.${key}`, options)
  const failed = budgets.error ?? summary.error ?? classifications.error
  const others = (classifications.data ?? []).filter(({ concept }) => concept !== 'administrative')
  const areaRow = (area: GroupFigures): FiguresRow => ({
    key: area.id ?? 'none',
    name: area.id ? area.name : t('budget.figures.withoutArea'),
    to: area.id
      ? `${BASE_PATH}/lines?year=${budget!.year}&kind=expense&category_id=${area.id}`
      : undefined,
    hint: t('budget.figures.lines', { count: area.lines }),
    figures: area.figures,
  })
  const expenseSeries: MonthsSeries[] = [
    { key: 'committed', label: t('budget.phases.committed'), color: MAIN },
    { key: 'paid', label: t('budget.phases.paid'), color: SECOND },
  ]
  const collected = { key: 'collected', label: t('budget.phases.collected'), color: MAIN }
  const estimated = { key: 'estimated', label: t('budget.phases.estimated'), color: SECOND }

  return (
    <Stack>
      <StatusStrip dashboardKey={KEY} year={budget?.year ?? currentYear()} />
      <HeadlineIndicators dashboardKey={KEY} />
      {budgets.isLoading && <Loader aria-label={t('app.loading')} />}
      {failed && <Alert color="red">{errorMessage(failed)}</Alert>}
      {budgets.data?.length === 0 && (
        <Stack gap="xs" mt="lg">
          <Title order={4}>{label('emptyTitle')}</Title>
          {hasLevel(me, KEY, 'editor') ? (
            <Anchor component={Link} to={`${BASE_PATH}/load`}>
              {label('goToLoad')}
            </Anchor>
          ) : (
            <Text c="dimmed">{label('emptyViewerBody')}</Text>
          )}
        </Stack>
      )}
      {budget && (
        <Group align="flex-end" gap="lg">
          <NativeSelect
            label={label('budget')}
            value={String(budget.year)}
            data={budgets.data!.map(({ year }) => String(year))}
            onChange={(event) => setParams({ year: event.currentTarget.value, through: '' })}
          />
          <NativeSelect
            label={label('through')}
            value={String(data?.month ?? '')}
            data={Array.from({ length: 12 }, (_, index) => ({
              value: String(index + 1),
              label: t(`status.months.${index + 1}`),
            }))}
            onChange={(event) => setParams({ through: event.currentTarget.value })}
          />
          <Anchor href={downloadUrl(`${BASE}/export/lines.csv`, { budget_id: budget.id })}>
            {label('downloadLines')}
          </Anchor>
          <Anchor href={downloadUrl(`${BASE}/export/package.zip`, { budget_id: budget.id })}>
            {label('downloadPackage')}
          </Anchor>
        </Group>
      )}
      {budget && summary.isLoading && <Loader aria-label={t('app.loading')} />}
      {budget && data && (
        <>
          {data.last_loaded_month === null && <Text c="dimmed">{label('notLoaded')}</Text>}
          <Headlines summary={data} />
          <Paper withBorder p="md" component="section" aria-label={label('byArea')}>
            <Title order={4}>{label('byArea')}</Title>
            {data.by_area.length === 0 ? (
              <Text c="dimmed">{label('noAreas')}</Text>
            ) : (
              <FiguresTable
                kind="expense"
                currency={data.budget.currency}
                label={t('budget.list.area')}
                rows={data.by_area.map(areaRow)}
                total={data.expenses}
              />
            )}
          </Paper>
          <SimpleGrid cols={{ base: 1, lg: 2 }}>
            <MonthsChart
              title={label('months')}
              currency={data.budget.currency}
              series={expenseSeries}
              months={data.months.map((month) => ({ ...month }))}
            />
            <MonthsChart
              title={label('resourceMonths')}
              currency={data.budget.currency}
              series={
                data.months.some((month) => month.estimated !== null)
                  ? [collected, estimated]
                  : [collected]
              }
              months={data.months.map((month) => ({ ...month }))}
            />
          </SimpleGrid>
          {others.length > 0 && <Breakdown summary={data} classifications={others} />}
        </>
      )}
    </Stack>
  )
}
