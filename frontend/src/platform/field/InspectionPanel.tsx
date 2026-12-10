import { Alert, Anchor, Badge, Button, Group, Image, Modal, Paper, Stack, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../../api/client'
import { hasLevel } from '../access'
import { useAuth } from '../authContext'
import { errorMessage } from '../errorMessage'
import { formatDateTime } from '../format'
import type { SubjectRef } from '../subjects/types'
import { photoUrl, useInspections } from './api'
import { GiveVisitForm } from './GiveVisitForm'
import { InspectionForm } from './InspectionForm'
import type { Inspection } from './types'

function Seen({ inspection, onCorrect }: { inspection: Inspection; onCorrect: () => void }) {
  const { t } = useTranslation()
  return (
    <Paper withBorder p="md" component="article">
      <Stack gap="xs">
        <Text size="sm" fw={500}>
          {t('field.panel.by', {
            name: inspection.inspector,
            date: formatDateTime(inspection.recorded_at),
          })}
        </Text>
        {inspection.clock_off && (
          <Badge color="orange" variant="light" style={{ alignSelf: 'flex-start' }}>
            {t('field.panel.clockOff', {
              recorded: formatDateTime(inspection.recorded_at),
              received: formatDateTime(inspection.received_at),
            })}
          </Badge>
        )}
        {inspection.corrects_id && (
          <Text size="xs" c="dimmed">
            {t('field.panel.corrects')}
          </Text>
        )}
        {inspection.note && <Text style={{ whiteSpace: 'pre-wrap' }}>{inspection.note}</Text>}
        {inspection.photo_ids.length > 0 && (
          <Group gap="xs">
            {inspection.photo_ids.map((id, index) => (
              <Anchor key={id} href={photoUrl(inspection.id, id)} target="_blank" rel="noreferrer">
                <Image
                  src={photoUrl(inspection.id, id)}
                  alt={t('field.panel.photo', { number: index + 1, name: inspection.inspector })}
                  w={96}
                  h={96}
                  fit="cover"
                />
              </Anchor>
            ))}
          </Group>
        )}
        {inspection.location && (
          <Text size="xs" c="dimmed">
            {inspection.accuracy_m === null
              ? t('field.panel.position')
              : t('field.panel.accuracy', { meters: inspection.accuracy_m })}
          </Text>
        )}
        <Button variant="subtle" size="compact-sm" onClick={onCorrect} style={{ alignSelf: 'flex-start' }}>
          {t('field.panel.correct')}
        </Button>
      </Stack>
    </Paper>
  )
}

/**
 * What was seen at a record, for its own page: the history, and the ways to add to it. Nothing
 * is shown to whoever may not know what the record is.
 */
export function InspectionPanel({ subject }: { subject: SubjectRef }) {
  const { t } = useTranslation()
  const { me } = useAuth()
  const inspections = useInspections(subject)
  const [form, setForm] = useState<
    { kind: 'inspect' } | { kind: 'correct'; of: Inspection } | { kind: 'give' } | null
  >(null)

  if (inspections.isError) {
    const unknown = inspections.error instanceof ApiError && inspections.error.status === 404
    return unknown ? null : <Alert color="red">{errorMessage(inspections.error)}</Alert>
  }
  if (!inspections.data) return null
  const close = () => setForm(null)

  return (
    <Paper withBorder p="md" component="section" aria-label={t('field.panel.title')}>
      <Stack gap="sm">
        <Group justify="space-between">
          <Title order={4}>{t('field.panel.title')}</Title>
          <Group gap="xs">
            {hasLevel(me, subject.dashboard_key, 'editor') && (
              <Button variant="default" onClick={() => setForm({ kind: 'give' })}>
                {t('field.panel.giveVisit')}
              </Button>
            )}
            <Button onClick={() => setForm({ kind: 'inspect' })}>{t('field.panel.inspect')}</Button>
          </Group>
        </Group>
        {inspections.data.length === 0 && (
          <Text c="dimmed">{t('field.panel.empty')}</Text>
        )}
        {inspections.data.map((inspection) => (
          <Seen
            key={inspection.id}
            inspection={inspection}
            onCorrect={() => setForm({ kind: 'correct', of: inspection })}
          />
        ))}
      </Stack>
      <Modal
        opened={form !== null}
        onClose={close}
        title={form?.kind === 'give' ? t('field.give.title') : t('field.form.title')}
      >
        {form?.kind === 'give' && <GiveVisitForm subject={subject} onDone={close} />}
        {form?.kind === 'inspect' && <InspectionForm subject={subject} onDone={close} />}
        {form?.kind === 'correct' && (
          <InspectionForm subject={subject} corrects={form.of} onDone={close} />
        )}
      </Modal>
    </Paper>
  )
}
