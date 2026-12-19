import { Group, Paper, Table, Text, Title } from '@mantine/core'
import { IconCircleFilled, IconSquareFilled, IconTriangle } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'

import { MONTHS } from '../../platform/years'
import type { Achievement } from './types'

/** The year in three lanes by month, each with a shape of its own as well as a color. */
export function Timeline(props: { achievements: Achievement[]; posts: number[] }) {
  const { t } = useTranslation()
  const count = (list: Achievement[], month: number) =>
    list.filter((item) => Number(item.occurred_on.slice(5, 7)) === month).length
  const live = props.achievements.filter((item) => item.state !== 'dismissed')
  const untold = props.achievements.filter((item) => item.state === 'untold')
  const lanes = [
    {
      key: 'achievements',
      icon: <IconCircleFilled size={14} aria-hidden color="var(--g360-better)" />,
      counts: MONTHS.map((month) => count(live, month)),
    },
    {
      key: 'posts',
      icon: <IconSquareFilled size={14} aria-hidden color="var(--g360-series)" />,
      counts: MONTHS.map((month) => props.posts[month - 1] ?? 0),
    },
    {
      key: 'untold',
      icon: <IconTriangle size={14} aria-hidden color="var(--g360-worse)" />,
      counts: MONTHS.map((month) => count(untold, month)),
    },
  ]
  const summary = (month: number) =>
    t('communication.timeline.month', {
      month: t(`status.months.${month}`).toLowerCase(),
      achievements: lanes[0].counts[month - 1],
      posts: lanes[1].counts[month - 1],
      untold: lanes[2].counts[month - 1],
    })

  return (
    <Paper withBorder p="md" component="section" aria-label={t('communication.timeline.title')}>
      <Title order={4} mb="xs">
        {t('communication.timeline.title')}
      </Title>
      <Table.ScrollContainer minWidth={720}>
        <Table verticalSpacing={4} withRowBorders={false}>
          <Table.Thead>
            <Table.Tr>
              <Table.Th />
              {MONTHS.map((month) => (
                <Table.Th key={month} ta="center" aria-label={summary(month)}>
                  {t(`status.monthsShort.${month}`)}
                </Table.Th>
              ))}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {lanes.map((lane) => (
              <Table.Tr key={lane.key}>
                <Table.Th scope="row">
                  <Group gap={6} wrap="nowrap">
                    {lane.icon}
                    <Text size="sm" fw={600}>
                      {t(`communication.timeline.lanes.${lane.key}`)}
                    </Text>
                  </Group>
                </Table.Th>
                {lane.counts.map((value, index) => (
                  <Table.Td key={MONTHS[index]} ta="center">
                    {value === 0 ? (
                      <Text c="dimmed" aria-hidden>
                        ·
                      </Text>
                    ) : (
                      <Text fw={600}>{value}</Text>
                    )}
                  </Table.Td>
                ))}
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Paper>
  )
}
