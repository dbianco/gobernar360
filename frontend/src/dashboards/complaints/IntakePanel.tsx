import { Alert, Button, Group, Stack, Switch, Textarea, TextInput } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { SharePanel } from '../../platform/SharePanel'
import { send, useAction } from './api'
import type { Intake } from './types'

/** Whether residents can complain from the public page, and what they are told there. */
export function IntakePanel(props: {
  intake: Intake
  /** Whether there is any type they can choose. */
  offered: boolean
}) {
  const { t } = useTranslation()
  const { intake } = props
  const action = useAction()
  const [isOpen, setIsOpen] = useState(intake.is_open)
  const [notice, setNotice] = useState(intake.notice)
  const [days, setDays] = useState(String(intake.contact_days))
  const label = (key: string) => t(`complaints.parameters.${key}`)

  async function submit(event: FormEvent) {
    event.preventDefault()
    await action.run(() =>
      send('PUT', '/intake', { is_open: isOpen, notice, contact_days: Number(days) }),
    )
  }

  return (
    <form onSubmit={submit}>
      <Stack gap="sm" maw={560}>
        {action.error && <Alert color="red">{action.error}</Alert>}
        <Switch
          label={label('intakeOpen')}
          checked={isOpen}
          onChange={(event) => setIsOpen(event.currentTarget.checked)}
        />
        <Textarea
          label={label('intakeNotice')}
          description={label('intakeNoticeHint')}
          autosize
          minRows={2}
          maxLength={500}
          value={notice}
          onChange={(event) => setNotice(event.currentTarget.value)}
        />
        <TextInput
          label={label('contactDays')}
          description={label('contactDaysHint')}
          required
          withAsterisk={false}
          inputMode="numeric"
          pattern="[0-9]{2,4}"
          maxLength={4}
          maw={320}
          value={days}
          onChange={(event) => setDays(event.currentTarget.value)}
        />
        {intake.path === null && <Alert color="orange">{label('intakeNoPage')}</Alert>}
        {!props.offered && <Alert color="orange">{label('intakeNoTypes')}</Alert>}
        {intake.is_open && intake.path && props.offered && (
          <SharePanel path={intake.path} name={label('qrName')} />
        )}
        <Group>
          <Button type="submit" loading={action.pending}>
            {t('app.save')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}
