import {
  Alert,
  Button,
  Checkbox,
  Group,
  List,
  Modal,
  Paper,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client'
import { formatDateTime } from '../format'
import type { Staff } from './types'
import { useSave } from './useSave'

/** Whether the names of the officials go out, who decided it and when. */
export function NamesPanel({ staff }: { staff: Staff }) {
  const { t } = useTranslation()
  const action = useSave()
  const label = (key: string, options = {}) => t(`transparency.names.${key}`, options)
  const next = staff.publishes_names ? 'stop' : 'publish'
  const [deciding, setDeciding] = useState(false)
  // Of when the form was opened: once decided, the list says the opposite before it closes.
  const [choice, setChoice] = useState(next)
  const [reason, setReason] = useState('')
  const [sure, setSure] = useState(false)
  const publish = choice === 'publish'

  function close() {
    setDeciding(false)
    setReason('')
    setSure(false)
    action.clearError()
  }

  function open() {
    setChoice(next)
    setDeciding(true)
  }

  async function decide(event: FormEvent) {
    event.preventDefault()
    const done = await action.save(() =>
      api('/transparency/staff/names', {
        method: 'PUT',
        body: { publish, reason: reason.trim() },
      }),
    )
    if (done) close()
  }

  return (
    <Paper withBorder p="md" component="section" aria-label={label('section')}>
      <Stack gap="xs">
        <Title order={3} fz="h4">
          {label('section')}
        </Title>
        <Text size="sm" maw={820}>
          {label(staff.publishes_names ? 'published' : 'hidden')}
        </Text>
        {staff.can_decide ? (
          <Group>
            <Button variant="default" onClick={open}>
              {label(next)}
            </Button>
          </Group>
        ) : (
          <Text size="sm" c="dimmed">
            {label('onlyAdmins')}
          </Text>
        )}
        {staff.decisions.length > 0 && (
          <>
            <Text size="sm" fw={500}>
              {label('decisions')}
            </Text>
            <List size="sm">
              {staff.decisions.map((decision) => (
                <List.Item key={decision.decided_at}>
                  {label(decision.publish ? 'decidedPublish' : 'decidedStop', {
                    name: decision.decided_by,
                    date: formatDateTime(decision.decided_at),
                  })}
                  {decision.reason && ` ${decision.reason}`}
                </List.Item>
              ))}
            </List>
          </>
        )}
      </Stack>
      <Modal opened={deciding} onClose={close} title={label(choice)} size="lg">
        <form onSubmit={(event) => void decide(event)}>
          <Stack>
            <Text size="sm">{label(`${choice}Warning`)}</Text>
            <TextInput
              label={label('reason')}
              description={label('reasonHint')}
              maxLength={500}
              value={reason}
              onChange={(event) => setReason(event.currentTarget.value)}
            />
            {publish && (
              <Checkbox
                required
                label={label('sure')}
                checked={sure}
                onChange={(event) => setSure(event.currentTarget.checked)}
              />
            )}
            {action.error && <Alert color="red">{action.error}</Alert>}
            <Group justify="flex-end">
              <Button variant="default" onClick={close}>
                {t('app.cancel')}
              </Button>
              <Button type="submit" color={publish ? undefined : 'red'} loading={action.pending}>
                {label(choice)}
              </Button>
            </Group>
          </Stack>
        </form>
      </Modal>
    </Paper>
  )
}
