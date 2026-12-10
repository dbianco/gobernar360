import { Alert, Button, Group, Stack, Textarea } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useMembers } from '../directory'
import { PersonSelect } from '../PersonSelect'
import type { SubjectRef } from '../subjects/types'
import { giveVisit, useFieldAction } from './api'

/** Gives a record to a member to visit. */
export function GiveVisitForm(props: { subject: SubjectRef; onDone: () => void }) {
  const { t } = useTranslation()
  const members = useMembers()
  const action = useFieldAction()
  const [assignee, setAssignee] = useState('')
  const [note, setNote] = useState('')

  async function save(event: FormEvent) {
    event.preventDefault()
    const made = await action.run(() =>
      giveVisit({ subject: props.subject, assignee_id: assignee, note: note.trim() }),
    )
    if (made) props.onDone()
  }

  return (
    <form onSubmit={save} aria-label={t('field.give.title')}>
      <Stack gap="md">
        {action.error && <Alert color="red">{action.error}</Alert>}
        <PersonSelect
          label={t('field.give.assignee')}
          value={assignee}
          onChange={setAssignee}
          people={members.data ?? []}
          required
        />
        <Textarea
          label={t('field.give.note')}
          value={note}
          onChange={(event) => setNote(event.currentTarget.value)}
          maxLength={500}
          autosize
          minRows={2}
        />
        <Group justify="flex-end">
          <Button type="submit" loading={action.pending} disabled={!assignee}>
            {t('field.give.save')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}
