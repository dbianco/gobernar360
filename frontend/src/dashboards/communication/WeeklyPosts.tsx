import { Button, Group, Paper, Table, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { INK, MUTED } from '../../platform/chartInk'
import { formatDate } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'

const GRID = 'var(--mantine-color-default-border)'
/** Posts of each week of one account, as bars and also as a table. */
export function WeeklyPosts(props: { title: string; weeks: string[]; counts: Map<string, number> }) {
  const { t } = useTranslation()
  const [asTable, setAsTable] = useState(false)
  const rows = props.weeks.map((week) => ({
    week,
    name: formatDate(week).slice(0, 5),
    posts: props.counts.get(week) ?? 0,
  }))
  const hasData = rows.some((row) => row.posts > 0)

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
        <Table verticalSpacing={4} aria-label={props.title}>
          <Table.Thead>
            <Table.Tr>
              <HelpTh help={t('communication.help.weekly.week')}>
                {t('communication.summary.week')}
              </HelpTh>
              <HelpTh help={t('communication.help.weekly.posts')} ta="right">
                {t('communication.summary.posts')}
              </HelpTh>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {rows.map((row) => (
              <Table.Tr key={row.week}>
                <Table.Td>{formatDate(row.week)}</Table.Td>
                <Table.Td ta="right">{row.posts}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
      {hasData && !asTable && (
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
            <CartesianGrid stroke={GRID} strokeDasharray="2 4" vertical={false} />
            <XAxis
              dataKey="name"
              tickLine={false}
              axisLine={{ stroke: GRID }}
              tick={{ fill: MUTED, fontSize: 12 }}
              minTickGap={16}
            />
            <YAxis
              allowDecimals={false}
              tickLine={false}
              axisLine={false}
              tick={{ fill: MUTED, fontSize: 12 }}
            />
            <Tooltip
              cursor={{ fill: GRID, opacity: 0.3 }}
              labelFormatter={(_, items) =>
                t('communication.summary.weekOf', { date: formatDate(items[0]?.payload?.week) })
              }
              formatter={(value) => [value, t('communication.summary.posts')]}
              contentStyle={{
                background: 'var(--mantine-color-body)',
                border: '1px solid var(--mantine-color-default-border)',
                borderRadius: 4,
                color: INK,
              }}
              labelStyle={{ color: INK }}
              itemStyle={{ color: INK }}
            />
            <Bar
              dataKey="posts"
              fill="var(--g360-series)"
              radius={[4, 4, 0, 0]}
              maxBarSize={24}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      )}
    </Paper>
  )
}
