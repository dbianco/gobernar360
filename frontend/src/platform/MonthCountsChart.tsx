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

import { formatNumber } from './format'
import { HelpTh } from './HelpTh'

const MUTED = 'var(--mantine-color-dimmed)'
const INK = 'var(--mantine-color-text)'
const GRID = 'var(--mantine-color-default-border)'
// What is being told, and what it is compared with.
const COLORS = ['var(--g360-series)', 'var(--mantine-color-gray-5)']

export interface MonthCounts {
  month: number
  /** One for each series; null when nobody knows it. */
  counts: (number | null)[]
}

/** Counts of each month of a year, alone or next to another's; also as a table. */
export function MonthCountsChart(props: {
  title: string
  hint?: string
  monthHelp: string
  series: { label: string; help: string }[]
  months: MonthCounts[]
}) {
  const { t } = useTranslation()
  const [asTable, setAsTable] = useState(false)
  const { series, months } = props
  const hasData = months.some(({ counts }) => counts.some(Boolean))
  // Those of what it is compared with go first, as time does.
  const order = series.map((_, index) => series.length - 1 - index)
  const points = months.map(({ month, counts }) => ({
    name: t(`status.monthsShort.${month}`),
    month: t(`status.months.${month}`),
    ...Object.fromEntries(counts.map((count, index) => [`s${index}`, count])),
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
      {props.hint && (
        <Text size="sm" c="dimmed" mb="xs">
          {props.hint}
        </Text>
      )}
      {!hasData && <Text c="dimmed">{t('app.chart.noData')}</Text>}
      {hasData && asTable && (
        <Table verticalSpacing={4} aria-label={props.title}>
          <Table.Thead>
            <Table.Tr>
              <HelpTh help={props.monthHelp}>{t('app.month')}</HelpTh>
              {series.map(({ label, help }) => (
                <HelpTh key={label} help={help} ta="right">
                  {label}
                </HelpTh>
              ))}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {months.map(({ month, counts }) => (
              <Table.Tr key={month}>
                <Table.Td>{t(`status.months.${month}`)}</Table.Td>
                {series.map(({ label }, index) => (
                  <Table.Td key={label} ta="right">
                    {formatNumber(counts[index])}
                  </Table.Td>
                ))}
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
      {hasData && !asTable && (
        <ResponsiveContainer width="100%" height={260}>
          <BarChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: -16 }} barGap={2}>
            <CartesianGrid stroke={GRID} strokeDasharray="2 4" vertical={false} />
            <XAxis
              dataKey="name"
              tickLine={false}
              axisLine={{ stroke: GRID }}
              tick={{ fill: MUTED, fontSize: 12 }}
            />
            <YAxis
              allowDecimals={false}
              tickLine={false}
              axisLine={false}
              tick={{ fill: MUTED, fontSize: 12 }}
              tickFormatter={(value: number) => formatNumber(value)}
            />
            <Tooltip
              cursor={{ fill: GRID, opacity: 0.3 }}
              formatter={(value) => formatNumber(Number(value))}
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
            {series.length > 1 && (
              <Legend
                itemSorter={null}
                wrapperStyle={{ fontSize: 13 }}
                formatter={(value) => <span style={{ color: INK }}>{value}</span>}
              />
            )}
            {order.map((index) => (
              <Bar
                key={index}
                dataKey={`s${index}`}
                name={series[index].label}
                fill={COLORS[index]}
                radius={[4, 4, 0, 0]}
                maxBarSize={28}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      )}
    </Paper>
  )
}
