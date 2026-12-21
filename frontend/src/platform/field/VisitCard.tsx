import { ActionIcon, Badge, Button, Group, Paper, Stack, Text } from '@mantine/core'
import {
  IconArrowDown,
  IconArrowUp,
  IconCamera,
  IconCircleCheck,
  IconRoute,
  IconUser,
  IconX,
} from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'

import { formatDate } from '../format'
import { SubjectLabel } from '../subjects/SubjectLabel'
import { directionsUrl } from './api'
import type { Visit } from './types'

/** One thing to visit: the record, what to look at and the way there. */
export function VisitCard({
  visit,
  number,
  onUp,
  onDown,
  onInspect,
  onDrop,
}: {
  visit: Visit
  /** Its place in the day's order; absent for the ones already made. */
  number?: number
  /** Absent when the visit cannot move that way. */
  onUp?: () => void
  onDown?: () => void
  onInspect?: () => void
  onDrop?: () => void
}) {
  const { t } = useTranslation()
  const done = visit.state === 'done'
  return (
    <Paper
      withBorder
      p="md"
      radius="md"
      component="article"
      style={{
        borderLeft: `4px solid ${done ? 'var(--mantine-color-gray-5)' : 'var(--mantine-primary-color-filled)'}`,
      }}
    >
      <Stack gap="sm">
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Group gap="sm" wrap="nowrap" align="center">
            {number !== undefined && (
              <Badge circle size="lg" variant="filled" aria-hidden>
                {number}
              </Badge>
            )}
            {done && <IconCircleCheck size={20} color="var(--mantine-color-teal-6)" aria-hidden />}
            <Text fw={600} component="div">
              <SubjectLabel subject={visit.subject} />
            </Text>
          </Group>
          {!done && (
            <Group gap={4} wrap="nowrap">
              <ActionIcon
                variant="subtle"
                size="lg"
                aria-label={t('field.up')}
                disabled={!onUp}
                onClick={onUp}
              >
                <IconArrowUp size={18} aria-hidden />
              </ActionIcon>
              <ActionIcon
                variant="subtle"
                size="lg"
                aria-label={t('field.down')}
                disabled={!onDown}
                onClick={onDown}
              >
                <IconArrowDown size={18} aria-hidden />
              </ActionIcon>
            </Group>
          )}
        </Group>
        {visit.note && (
          <Paper p="xs" radius="sm" bg="var(--mantine-color-default-hover)">
            <Text size="sm">{t('field.visitNote', { note: visit.note })}</Text>
          </Paper>
        )}
        <Group gap={6} c="dimmed" wrap="nowrap">
          <IconUser size={14} aria-hidden style={{ flexShrink: 0 }} />
          <Text size="xs">
            {visit.given_by && t('field.givenBy', { name: visit.given_by })}
            {done &&
              visit.done_on &&
              ` · ${t('field.doneOn', { date: formatDate(visit.done_on) })}`}
          </Text>
        </Group>
        {!done && (
          <Group gap="xs">
            {onInspect && (
              <Button leftSection={<IconCamera size={16} aria-hidden />} onClick={onInspect}>
                {t('field.inspect')}
              </Button>
            )}
            {visit.place && (
              <Button
                component="a"
                href={directionsUrl(visit.place)}
                target="_blank"
                rel="noreferrer"
                variant="default"
                leftSection={<IconRoute size={16} aria-hidden />}
              >
                {t('field.directions')}
              </Button>
            )}
            {onDrop && (
              <Button
                variant="subtle"
                color="red"
                leftSection={<IconX size={16} aria-hidden />}
                onClick={onDrop}
              >
                {t('field.drop')}
              </Button>
            )}
          </Group>
        )}
      </Stack>
    </Paper>
  )
}
