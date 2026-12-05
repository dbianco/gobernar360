import { Button, Group, Paper, Table, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { formatMoney } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'

const MUTED = 'var(--mantine-color-dimmed)'
const INK = 'var(--mantine-color-text)'
const GRID = 'var(--mantine-color-default-border)'

export interface MonthsSeries {
  key: string
  label: string
  color: string
}

/** "$ 45 M": the axis of a chart of millions has no room for the zeros. */
function shortMoney(value: number, currency: string): string {
  return new Intl.NumberFormat('es-AR', {
    style: 'currency',
    currency,
    notation: 'compact',
    minimumFractionDigits: 0,
    maximumFractionDigits: 1,
  }).format(value)
}

/**
 * What moved in each month, in two phases side by side; the same data is available as a table.
 * Amounts are turned into numbers only to draw them.
 */
export function MonthsChart(props: {
  title: string
  currency: string
  series: MonthsSeries[]
  months: ({ month: number } & Record<string, string | number | null>)[]
}) {
  const { t } = useTranslation()
  const [asTable, setAsTable] = useState(false)
  const { currency, series, months } = props
  const hasData = months.some((row) => series.some(({ key }) => Number(row[key]) !== 0))
  const points = months.map((row) => ({
    name: t(`status.monthsShort.${row.month}`),
    month: t(`status.months.${row.month}`),
    ...Object.fromEntries(series.map(({ key }) => [key, Number(row[key])])),
  }))

  return (
    <Paper withBorder p="md" component="section" aria-label={props.title}>
      <Group justify="space-between" mb="xs">
        <Title order={4}>{props.title}</Title>
        {hasData && (
          <Button variant="subtle" size="compact-xs" onClick={() => setAsTable(!asTable)}>
            {t(asTable ? 'app.chart.showChart' : 'app.chart.showTable')}
          </Button>
        )}
      </Group>
      {!hasData && <Text c="dimmed">{t('app.chart.noData')}</Text>}
      {hasData && asTable && (
        <Table verticalSpacing={4}>
          <Table.Thead>
            <Table.Tr>
              <HelpTh help={t('budget.help.chart.month')}>{t('budget.chart.month')}</HelpTh>
              {series.map(({ key, label }) => (
                <HelpTh key={key} help={t('budget.help.chart.amount')} ta="right">
                  {label}
                </HelpTh>
              ))}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {months.map((row) => (
              <Table.Tr key={row.month}>
                <Table.Td>{t(`status.months.${row.month}`)}</Table.Td>
                {series.map(({ key }) => (
                  <Table.Td key={key} ta="right">
                    {formatMoney(row[key], currency)}
                  </Table.Td>
                ))}
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
      {hasData && !asTable && (
        <ResponsiveContainer width="100%" height={260}>
          <BarChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
            <CartesianGrid stroke={GRID} strokeDasharray="2 4" vertical={false} />
            <XAxis
              dataKey="name"
              tickLine={false}
              axisLine={{ stroke: GRID }}
              tick={{ fill: MUTED, fontSize: 12 }}
            />
            <YAxis
              tickLine={false}
              axisLine={false}
              width={78}
              tick={{ fill: MUTED, fontSize: 12 }}
              tickFormatter={(value: number) => shortMoney(value, currency)}
            />
            <Tooltip
              cursor={{ fill: GRID, opacity: 0.3 }}
              formatter={(value) => formatMoney(Number(value), currency)}
              labelFormatter={(_, items) => items[0]?.payload?.month ?? ''}
              contentStyle={{
                background: 'var(--mantine-color-body)',
                border: '1px solid var(--mantine-color-default-border)',
                borderRadius: 4,
                color: INK,
              }}
              labelStyle={{ color: INK }}
              itemStyle={{ color: INK }}
            />
            <Legend itemSorter={null} wrapperStyle={{ fontSize: 13 }} formatter={(value) => <span style={{ color: INK }}>{value}</span>} />
            {series.map(({ key, label, color }) => (
              <Bar key={key} dataKey={key} name={label} fill={color} isAnimationActive={false} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      )}
    </Paper>
  )
}
