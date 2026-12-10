import { Alert, Button, Group, Stack, Text, Textarea } from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../errorMessage'
import { shrinkPhoto } from '../shrinkPhoto'
import type { SubjectRef } from '../subjects/types'
import { FIELD, sendInspection, sendPhoto } from './api'
import { PhotosField } from './PhotosField'
import type { Inspection, InspectionInput } from './types'
import { usePosition } from './usePosition'

/** What a try to send has made up, kept so that trying again sends the same ids. */
interface Attempt {
  input: InspectionInput
  photos: { id: string; file: File; sent: boolean }[]
}

/**
 * What somebody saw at a record. The ids are made here, once, and kept until it is sent: whatever
 * goes wrong on the way, sending again finds what already arrived and adds only what is missing.
 */
export function InspectionForm(props: {
  subject: SubjectRef
  /** The visit this answers, if it was given. */
  visitId?: string | null
  /** The inspection this one corrects. */
  corrects?: Inspection
  onDone: () => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const position = usePosition()
  const [note, setNote] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  // Once something was tried, what was typed is already on its way.
  const [retrying, setRetrying] = useState(false)
  const attempt = useRef<Attempt | null>(null)

  const taken = position.state.status === 'taken' ? position.state : null

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!note.trim() && files.length === 0) {
      setError(t('field.form.needsSomething'))
      return
    }
    setError(null)
    setPending(true)
    try {
      attempt.current ??= {
        input: {
          id: crypto.randomUUID(),
          subject: props.subject,
          visit_id: props.visitId ?? null,
          note: note.trim(),
          recorded_at: new Date().toISOString(),
          location: taken ? { type: 'Point', coordinates: [taken.longitude, taken.latitude] } : null,
          accuracy_m: taken ? Math.round(taken.accuracy) : null,
          corrects_id: props.corrects?.id ?? null,
        },
        photos: files.map((file) => ({ id: crypto.randomUUID(), file, sent: false })),
      }
      const made = attempt.current
      setRetrying(true)
      await sendInspection(made.input)
      for (const photo of made.photos.filter((one) => !one.sent)) {
        try {
          await sendPhoto(made.input.id, photo.id, await shrinkPhoto(photo.file))
        } catch {
          setError(t('field.form.photoFailed'))
          return
        }
        photo.sent = true
      }
      await queryClient.invalidateQueries({ queryKey: [FIELD] })
      props.onDone()
    } catch (caught) {
      setError(errorMessage(caught))
    } finally {
      setPending(false)
    }
  }

  return (
    <form onSubmit={save} aria-label={t('field.form.title')}>
      <Stack gap="md">
        {error && <Alert color="red">{error}</Alert>}
        <Textarea
          label={t('field.form.note')}
          value={note}
          onChange={(event) => setNote(event.currentTarget.value)}
          minRows={3}
          autosize
          maxLength={1000}
          disabled={retrying}
        />
        {retrying ? null : <PhotosField files={files} onChange={setFiles} />}
        <Stack gap={4}>
          {taken ? (
            <Group gap="xs">
              <Text size="sm">
                {t('field.form.positionTaken', { meters: Math.round(taken.accuracy) })}
              </Text>
              {!retrying && (
                <Button variant="subtle" size="compact-sm" onClick={position.clear}>
                  {t('field.form.removePosition')}
                </Button>
              )}
            </Group>
          ) : (
            !retrying && (
              <Button
                variant="default"
                onClick={position.take}
                loading={position.state.status === 'taking'}
                style={{ alignSelf: 'flex-start' }}
              >
                {t('field.form.usePosition')}
              </Button>
            )
          )}
          {position.state.status === 'denied' && (
            <Text size="sm" c="dimmed">
              {t('field.form.positionDenied')}
            </Text>
          )}
        </Stack>
        <Group justify="flex-end">
          <Button type="submit" loading={pending}>
            {retrying ? t('field.form.retry') : t('field.form.save')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}
