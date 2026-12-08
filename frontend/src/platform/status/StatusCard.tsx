import { Group, Paper, Stack, Text } from '@mantine/core'
import type { Icon } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'

import { StatusLight } from './StatusLight'
import type { DatedStatus } from './types'

/**
 * A dashboard's light on the public page: the latest month that has one, and
 * those set shortly before it.
 * `status` comes newest first.
 */
export function StatusCard(props: { name: string; icon: Icon; status: DatedStatus[] }) {
  const { t } = useTranslation()
  const [latest, ...earlier] = props.status
  const monthName = (month: number) => t(`status.months.${month}`)

  return (
    <Paper withBorder p="md" role="group" aria-label={props.name}>
      <Group wrap="nowrap" align="center">
        <StatusLight color={latest?.color ?? null} size={56} />
        <Stack gap={4} miw={0}>
          <Group gap={6} wrap="nowrap">
            <props.icon size={20} stroke={1.5} aria-hidden />
            <Text fw={600} fz="lg" lh={1.25}>
              {props.name}
            </Text>
          </Group>
          <Text size="sm">{t(`status.states.${latest?.color ?? 'none'}`)}</Text>
          {latest && (
            <Text size="xs" c="dimmed">
              {t('status.monthYear', {
                month: monthName(latest.month),
                year: latest.year,
              })}
            </Text>
          )}
          {earlier.length > 0 && (
            <Group gap={6} mt={4}>
              {[...earlier].reverse().map((light) => {
                const label = t('status.monthLabel', {
                  month: monthName(light.month),
                  state: t(`status.states.${light.color}`),
                })
                return (
                  <Stack
                    key={`${light.year}-${light.month}`}
                    gap={0}
                    align="center"
                    role="img"
                    aria-label={label}
                    title={label}
                  >
                    <StatusLight color={light.color} size={20} />
                    <Text fz="xs" c="dimmed" aria-hidden>
                      {t(`status.monthsShort.${light.month}`)}
                    </Text>
                  </Stack>
                )
              })}
            </Group>
          )}
        </Stack>
      </Group>
    </Paper>
  )
}
