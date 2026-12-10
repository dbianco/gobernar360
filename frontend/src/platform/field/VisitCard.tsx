import { ActionIcon, Anchor, Button, Group, Paper, Stack, Text } from '@mantine/core'
import { IconArrowDown, IconArrowUp, IconRoute } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'

import { formatDate } from '../format'
import { SubjectLabel } from '../subjects/SubjectLabel'
import { directionsUrl } from './api'
import type { Visit } from './types'

/** One thing to visit: the record, what to look at and the way there. */
export function VisitCard({
  visit,
  onUp,
  onDown,
  onInspect,
  onDrop,
}: {
  visit: Visit
  /** Absent when the visit cannot move that way. */
  onUp?: () => void
  onDown?: () => void
  onInspect?: () => void
  onDrop?: () => void
}) {
  const { t } = useTranslation()
  const done = visit.state === 'done'
  return (
    <Paper withBorder p="md" component="article">
      <Stack gap="xs">
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <SubjectLabel subject={visit.subject} />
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
        {visit.note && <Text size="sm">{t('field.visitNote', { note: visit.note })}</Text>}
        <Text size="xs" c="dimmed">
          {visit.given_by && t('field.givenBy', { name: visit.given_by })}
          {done && visit.done_on && ` · ${t('field.doneOn', { date: formatDate(visit.done_on) })}`}
        </Text>
        {!done && (
          <Group gap="xs">
            {onInspect && <Button onClick={onInspect}>{t('field.inspect')}</Button>}
            {visit.place && (
              <Anchor
                href={directionsUrl(visit.place)}
                target="_blank"
                rel="noreferrer"
                size="sm"
                style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}
              >
                <IconRoute size={16} aria-hidden />
                {t('field.directions')}
              </Anchor>
            )}
            {onDrop && (
              <Button variant="subtle" color="red" onClick={onDrop}>
                {t('field.drop')}
              </Button>
            )}
          </Group>
        )}
      </Stack>
    </Paper>
  )
}
