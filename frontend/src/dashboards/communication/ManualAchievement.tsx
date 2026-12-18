import { Alert, Button, Group, Stack, TextInput } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { DateField } from '../../platform/DateField'
import { todayIso } from '../../platform/format'
import { send, useAction } from './api'

/** An achievement nobody's dashboard knows about, written down by a person. */
export function ManualAchievement({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const action = useAction()
  const [title, setTitle] = useState('')
  const [occurredOn, setOccurredOn] = useState(todayIso)
  const label = (key: string) => t(`communication.achievements.${key}`)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const done = await action.run(() =>
      send('POST', '/achievements', { title: title.trim(), occurred_on: occurredOn }),
    )
    if (done) onClose()
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        <TextInput
          label={label('titleField')}
          description={label('titleHint')}
          required
          maxLength={300}
          value={title}
          onChange={(event) => setTitle(event.currentTarget.value)}
        />
        <DateField
          label={label('dateField')}
          required
          max={todayIso()}
          value={occurredOn}
          onChange={setOccurredOn}
          maw={220}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            {t('app.cancel')}
          </Button>
          <Button type="submit" loading={action.pending} disabled={!title.trim() || !occurredOn}>
            {t('app.save')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}
