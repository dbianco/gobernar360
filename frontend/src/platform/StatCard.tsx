import { Paper, Text } from '@mantine/core'
import type { ReactNode } from 'react'

/** One headline number with its label. */
/** `title` is what the pointer shows over the value, e.g. the full amount of one written in millions. */
export function StatCard(props: {
  label: string
  value: ReactNode
  hint?: ReactNode
  title?: string
}) {
  return (
    <Paper withBorder p="md" data-indicator>
      <Text size="sm" c="dimmed">
        {props.label}
      </Text>
      <Text fz="2.25rem" fw={600} lh={1.15} title={props.title}>
        {props.value}
      </Text>
      {props.hint && (
        <Text size="xs" c="dimmed">
          {props.hint}
        </Text>
      )}
    </Paper>
  )
}
