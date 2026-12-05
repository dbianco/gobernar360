import { Group, NativeSelect, Paper, Progress, Stack, Table, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { formatMoney, formatRatio } from '../platform/format'
import type { PublicBudget } from './types'

const HUNDRED = 100

/** "De cada $ 100, $ 34 van a Obras": where the money goes, without a table to read. */
function Citizen({ budget }: { budget: PublicBudget }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`public.contents.budget.${key}`, options)
  const money = (value: number) => formatMoney(value, budget.currency)

  return (
    <Stack gap="sm" component="section" aria-label={label('citizen')}>
      <Title order={3}>{label('citizen')}</Title>
      <Text>
        {label(budget.complete ? 'citizenIntro' : 'citizenIntroPartial', {
          hundred: money(HUNDRED),
          year: budget.year,
        })}
      </Text>
      <Stack gap="md">
        {budget.citizen!.map((area) => (
          <div key={area.name}>
            <Text fw={600}>
              {area.share === 0
                ? label('goesLess', { amount: money(1), area: area.name })
                : label('goes', {
                    count: area.share,
                    amount: money(area.share),
                    area: area.name,
                  })}
            </Text>
            {area.description && (
              <Text size="sm" c="dimmed">
                {area.description}
              </Text>
            )}
            {/* The words already say the amount: the bar is only to compare. */}
            <Progress value={area.share} size="lg" mt={4} aria-hidden />
          </div>
        ))}
      </Stack>
    </Stack>
  )
}

function Approved({ budget }: { budget: PublicBudget }) {
  const { t } = useTranslation()
  const label = (key: string) => t(`public.contents.budget.${key}`)
  const { total, areas } = budget.approved!
  const share = (amount: string) => (Number(total) > 0 ? Number(amount) / Number(total) : null)

  return (
    <Stack gap="sm" component="section" aria-label={label('approved')}>
      <Title order={3}>{label('approved')}</Title>
      <Table.ScrollContainer minWidth={320}>
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{label('area')}</Table.Th>
              <Table.Th ta="right">{label('amount')}</Table.Th>
              <Table.Th ta="right">{label('share')}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {areas.map((area) => (
              <Table.Tr key={area.name}>
                <Table.Td>{area.name}</Table.Td>
                <Table.Td ta="right">{formatMoney(area.approved, budget.currency)}</Table.Td>
                <Table.Td ta="right">{formatRatio(share(area.approved))}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
          <Table.Tfoot>
            <Table.Tr>
              <Table.Th>{label(budget.complete ? 'total' : 'totalPartial')}</Table.Th>
              <Table.Th ta="right">{formatMoney(total, budget.currency)}</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Tfoot>
        </Table>
      </Table.ScrollContainer>
    </Stack>
  )
}

function Execution({ budget }: { budget: PublicBudget }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`public.contents.budget.${key}`, options)
  const { through, quarters, areas } = budget.execution!
  const money = (value: string) => formatMoney(value, budget.currency)
  const month = (number: number) => t(`status.months.${number}`).toLowerCase()

  return (
    <Stack gap="sm" component="section" aria-label={label('execution')}>
      <Title order={3}>{label('execution')}</Title>
      <Text>{label('executionIntro', { month: month(through) })}</Text>
      <Title order={4}>{label('quarters')}</Title>
      <Table.ScrollContainer minWidth={620}>
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{label('quarter')}</Table.Th>
              <Table.Th ta="right">{label('committed')}</Table.Th>
              <Table.Th ta="right">{label('paid')}</Table.Th>
              <Table.Th ta="right">{label('toDate')}</Table.Th>
              <Table.Th ta="right">{label('paidToDate')}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {quarters.map((row) => {
              const name = label(`quarterNames.${row.quarter}`)
              return (
                <Table.Tr key={row.quarter}>
                  <Table.Td>
                    {row.through === row.quarter * 3
                      ? name
                      : label('untilMonth', { quarter: name, month: month(row.through) })}
                  </Table.Td>
                  <Table.Td ta="right">{money(row.committed)}</Table.Td>
                  <Table.Td ta="right">{money(row.paid)}</Table.Td>
                  <Table.Td ta="right">{formatRatio(row.to_date.committed_ratio)}</Table.Td>
                  <Table.Td ta="right">{formatRatio(row.to_date.paid_ratio)}</Table.Td>
                </Table.Tr>
              )
            })}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
      <Title order={4}>{label('byArea')}</Title>
      <Table.ScrollContainer minWidth={700}>
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{label('area')}</Table.Th>
              <Table.Th ta="right">{label('current')}</Table.Th>
              <Table.Th ta="right">{label('committed')}</Table.Th>
              <Table.Th ta="right">{label('committedRatio')}</Table.Th>
              <Table.Th ta="right">{label('paid')}</Table.Th>
              <Table.Th ta="right">{label('paidRatio')}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {areas.map((area) => (
              <Table.Tr key={area.name}>
                <Table.Td>{area.name}</Table.Td>
                <Table.Td ta="right">{money(area.current)}</Table.Td>
                <Table.Td ta="right">{money(area.committed)}</Table.Td>
                <Table.Td ta="right">{formatRatio(area.committed_ratio)}</Table.Td>
                <Table.Td ta="right">{money(area.paid)}</Table.Td>
                <Table.Td ta="right">{formatRatio(area.paid_ratio)}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
      <Text size="xs" c="dimmed">
        {label('currentNote')}
      </Text>
    </Stack>
  )
}

/** What the municipality published of its budget, year by year, for anyone to read. */
export function PublicBudgetSection({ budgets }: { budgets: PublicBudget[] }) {
  const { t } = useTranslation()
  const [year, setYear] = useState(budgets[0].year)
  const budget = budgets.find((entry) => entry.year === year) ?? budgets[0]
  const label = (key: string, options = {}) => t(`public.contents.budget.${key}`, options)

  return (
    <Stack gap="lg" component="section" aria-label={label('title')}>
      <Group justify="space-between" align="flex-end">
        <Stack gap={2}>
          <Title order={2}>{`${label('title')} ${budget.year}`}</Title>
          {budget.ordinance && (
            <Text size="sm" c="dimmed">
              {label('ordinance', { ordinance: budget.ordinance })}
            </Text>
          )}
        </Stack>
        {budgets.length > 1 && (
          <NativeSelect
            label={label('year')}
            value={String(budget.year)}
            data={budgets.map((entry) => String(entry.year))}
            onChange={(event) => setYear(Number(event.currentTarget.value))}
          />
        )}
      </Group>
      {!budget.complete && <Text>{label('partial')}</Text>}
      <Paper withBorder p="lg">
        <Stack gap="xl">
          {budget.citizen && <Citizen budget={budget} />}
          {budget.approved && <Approved budget={budget} />}
          {budget.execution && <Execution budget={budget} />}
        </Stack>
      </Paper>
    </Stack>
  )
}
