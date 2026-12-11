import { Alert, Anchor, Group, Loader, NativeSelect, Paper, Progress, SimpleGrid, Stack, Table, Text, Title } from '@mantine/core'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router-dom'

import { downloadUrl } from '../../api/client'
import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { errorMessage } from '../../platform/errorMessage'
import { formatMillions, formatMoney, formatRatio } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { HeadlineIndicators } from '../../platform/indicators/HeadlineIndicators'
import { StatCard } from '../../platform/StatCard'
import { StatusStrip } from '../../platform/status/StatusStrip'
import { currentYear } from '../../platform/years'
import { BASE, BASE_PATH, KEY, useSummary } from './api'
import { closingText } from './format'
import { PartyName } from '../../platform/parties/PartyName'
import { STATUSES, type Summary } from './types'

/** Awards together: how many, how much and what part of the whole. */
function GroupsTable(props: {
  title: string
  column: string
  currency: string
  rows: { key: string; name: ReactNode; awards: number; awarded: string; share: number | null }[]
}) {
  const { t } = useTranslation()
  const label = (key: string) => t(`procurement.summary.${key}`)
  const help = (key: string) => t(`procurement.help.summary.${key}`)
  return (
    <Paper withBorder p="md" component="section" aria-label={props.title}>
      <Title order={4}>{props.title}</Title>
      {props.rows.length === 0 ? (
        <Text c="dimmed">{t('app.chart.noData')}</Text>
      ) : (
        <Table.ScrollContainer minWidth={420}>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={help('group')}>{props.column}</HelpTh>
                <HelpTh help={help('awards')} ta="right">
                  {label('awards')}
                </HelpTh>
                <HelpTh help={help('awarded')} ta="right">
                  {label('awarded')}
                </HelpTh>
                <HelpTh help={help('share')} ta="right">
                  {label('share')}
                </HelpTh>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {props.rows.map((row) => (
                <Table.Tr key={row.key}>
                  <Table.Td>{row.name}</Table.Td>
                  <Table.Td ta="right">{row.awards}</Table.Td>
                  <Table.Td ta="right">{formatMoney(row.awarded, props.currency)}</Table.Td>
                  <Table.Td>
                    <Group gap="xs" wrap="nowrap" justify="flex-end">
                      <Progress value={(row.share ?? 0) * 100} w={56} aria-hidden />
                      <Text size="sm" miw={52} ta="right">
                        {formatRatio(row.share)}
                      </Text>
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
    </Paper>
  )
}

/** The calls that receive offers today, the first to close first. */
function Closing({ summary }: { summary: Summary }) {
  const { t } = useTranslation()
  const label = (key: string) => t(`procurement.summary.${key}`)
  return (
    <Paper withBorder p="md" component="section" aria-label={label('closing')}>
      <Title order={4}>{label('closing')}</Title>
      {summary.closing.length === 0 ? (
        <Text c="dimmed">{label('noneClosing')}</Text>
      ) : (
        <Stack gap="xs" mt="xs">
          {summary.closing.map((call) => (
            <Group key={call.id} justify="space-between" wrap="nowrap" align="flex-start">
              <div>
                <Anchor component={Link} to={`${BASE_PATH}/tenders/${call.id}`}>
                  {call.title}
                </Anchor>
                <Text size="xs" c="dimmed">
                  {t(`procurement.methods.${call.method}`)}
                </Text>
              </div>
              <Text size="sm" miw="max-content">
                {closingText(call)}
              </Text>
            </Group>
          ))}
        </Stack>
      )}
    </Paper>
  )
}

function Statuses({ summary }: { summary: Summary }) {
  const { t } = useTranslation()
  const label = t('procurement.summary.statuses')
  const present = STATUSES.filter((status) => summary.statuses[status])
  return (
    <Paper withBorder p="md" component="section" aria-label={label}>
      <Title order={4}>{label}</Title>
      {present.length === 0 ? (
        <Text c="dimmed">{t('app.chart.noData')}</Text>
      ) : (
        <Stack gap={6} mt="xs">
          {present.map((status) => (
            <Group key={status} justify="space-between">
              <Anchor
                component={Link}
                size="sm"
                to={`${BASE_PATH}/tenders?year=${summary.year}&status=${status}`}
              >
                {t(`procurement.statuses.tender.${status}`)}
              </Anchor>
              <Text size="sm">{summary.statuses[status]}</Text>
            </Group>
          ))}
        </Stack>
      )}
    </Paper>
  )
}

/** How the municipality is buying: what is called, how much was awarded, how and to whom. */
export function SummaryPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const [params, setParams] = useSearchParams()
  const summary = useSummary({ year: params.get('year'), currency: params.get('currency') })
  const data = summary.data
  const label = (key: string, options = {}) => t(`procurement.summary.${key}`, options)
  const money = (value: string) => formatMillions(value, data?.currency)
  const full = (value: string) => formatMoney(value, data?.currency)
  const nothing = data && Object.keys(data.statuses).length === 0 && data.awards === 0
  const empty = nothing && data.years.length === 1

  return (
    <Stack>
      <StatusStrip dashboardKey={KEY} year={data?.year ?? currentYear()} />
      <HeadlineIndicators dashboardKey={KEY} />
      {summary.isLoading && <Loader aria-label={t('app.loading')} />}
      {summary.isError && <Alert color="red">{errorMessage(summary.error)}</Alert>}
      {empty && (
        <Stack gap="xs" mt="lg">
          <Title order={4}>{label('emptyTitle')}</Title>
          {hasLevel(me, KEY, 'editor') ? (
            <Anchor component={Link} to={`${BASE_PATH}/tenders`}>
              {label('goToTenders')}
            </Anchor>
          ) : (
            <Text c="dimmed">{label('emptyViewerBody')}</Text>
          )}
        </Stack>
      )}
      {data && !empty && (
        <>
          <Group align="flex-end" gap="lg">
            <NativeSelect
              label={t('app.year')}
              value={String(data.year)}
              data={data.years.map(String)}
              onChange={(event) =>
                setParams({ year: event.currentTarget.value }, { replace: true })
              }
            />
            {data.currencies.length > 1 && (
              <NativeSelect
                label={label('currency')}
                value={data.currency}
                data={data.currencies}
                onChange={(event) =>
                  setParams(
                    { year: String(data.year), currency: event.currentTarget.value },
                    { replace: true },
                  )
                }
              />
            )}
            {!nothing && (
              <Anchor href={downloadUrl(`${BASE}/export/releases.json`, { year: data.year })}>
                {label('downloadReleases', { year: data.year })}
              </Anchor>
            )}
          </Group>
          <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }}>
            <StatCard
              label={label('awardedTotal')}
              value={money(data.awarded)}
              title={full(data.awarded)}
              hint={label('awardsCount', { count: data.awards })}
            />
            <StatCard
              label={label('contracted')}
              value={money(data.contracted)}
              title={full(data.contracted)}
              hint={label('contractedHint')}
            />
            <StatCard
              label={label('paid')}
              value={money(data.paid)}
              title={full(data.paid)}
              hint={label('paidHint')}
            />
            <StatCard
              label={label('overdue')}
              value={data.overdue_milestones}
              hint={label('overdueHint')}
            />
          </SimpleGrid>
          <SimpleGrid cols={{ base: 1, md: 2 }}>
            <Closing summary={data} />
            <Statuses summary={data} />
          </SimpleGrid>
          <SimpleGrid cols={{ base: 1, lg: 2 }}>
            <GroupsTable
              title={label('byMethod')}
              column={t('procurement.list.method')}
              currency={data.currency}
              rows={data.by_method.map((row) => ({
                ...row,
                name: t(`procurement.methods.${row.key}`),
              }))}
            />
            <GroupsTable
              title={label('byCategory')}
              column={t('procurement.list.category')}
              currency={data.currency}
              rows={data.by_category.map((row) => ({
                ...row,
                name: t(`procurement.categories.${row.key}`),
              }))}
            />
          </SimpleGrid>
          <GroupsTable
            title={label('bySupplier')}
            column={t('procurement.list.supplier')}
            currency={data.currency}
            rows={data.by_supplier.map((row, index) => ({
              ...row,
              key: row.supplier.ref ?? String(index),
              name: <PartyName party={row.supplier} withTaxId />,
            }))}
          />
        </>
      )}
    </Stack>
  )
}
