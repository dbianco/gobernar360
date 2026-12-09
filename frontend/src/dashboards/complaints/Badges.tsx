import { Badge, Group } from '@mantine/core'
import { IconPlayerPause, IconWorld } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'

import { LabelledBadge } from '../../platform/LabelledBadge'
import type { Clock, ClockStatus, State } from './types'

const STATE_COLORS: Record<State, string> = {
  received: 'blue',
  assigned: 'indigo',
  in_progress: 'cyan',
  waiting: 'grape',
  resolved: 'teal',
  closed: 'gray',
  rejected: 'dark',
  reopened: 'orange',
}

const STATUS_COLORS: Record<ClockStatus, string> = {
  on_time: 'green',
  at_risk: 'yellow',
  overdue: 'red',
}

export function StateBadge({ state }: { state: State }) {
  return <LabelledBadge value={state} colors={STATE_COLORS} labels="complaints.states" />
}

/** That a resident sent it from the public page. */
export function WebBadge() {
  const { t } = useTranslation()
  return (
    <Badge
      variant="outline"
      color="blue"
      leftSection={<IconWorld size={12} aria-hidden />}
      title={t('complaints.webHelp')}
      style={{ textTransform: 'none' }}
    >
      {t('complaints.web')}
    </Badge>
  )
}

const SOLVED: State[] = ['resolved', 'closed']

/**
 * On time, at risk or overdue, always with its name, plus a mark while the clock is paused.
 * A solved complaint shows its outcome instead: solved in time or late.
 */
export function ClockBadge({ clock, state }: { clock: Clock; state: State }) {
  const { t } = useTranslation()
  if (!clock.status) return null
  const group = SOLVED.includes(state) ? 'outcomes' : 'statuses'
  return (
    <Group gap={4} wrap="nowrap">
      <LabelledBadge
        value={clock.status}
        colors={STATUS_COLORS}
        labels={`complaints.${group}`}
        variant={clock.status === 'overdue' ? 'filled' : 'light'}
      />
      {clock.paused && (
        <Badge
          variant="outline"
          color="grape"
          leftSection={<IconPlayerPause size={12} aria-hidden />}
          style={{ textTransform: 'none' }}
        >
          {t('complaints.paused')}
        </Badge>
      )}
    </Group>
  )
}
