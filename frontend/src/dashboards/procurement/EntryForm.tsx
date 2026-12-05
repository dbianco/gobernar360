import { Alert, Button, Group, Modal, Stack, Textarea } from '@mantine/core'
import type { FormEvent, ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { send, useAction } from './api'

/** A form that writes one thing of a purchase, in its window. */
export function EntryForm<T>(props: {
  title: string
  method?: 'POST' | 'PUT' | 'PATCH'
  path: string
  body: () => unknown
  submitLabel?: string
  /** Nothing can be sent yet: the form says why. */
  disabled?: boolean
  size?: string
  onDone: (saved?: T) => void
  children: ReactNode
}) {
  const { t } = useTranslation()
  const action = useAction()

  async function submit(event: FormEvent) {
    event.preventDefault()
    const saved = await action.run(() => send<T>(props.method ?? 'POST', props.path, props.body()))
    if (saved) props.onDone(saved)
  }

  return (
    <Modal opened onClose={() => props.onDone()} title={props.title} size={props.size ?? 'md'}>
      <form onSubmit={(event) => void submit(event)}>
        <Stack>
          {action.error && <Alert color="red">{action.error}</Alert>}
          {props.children}
          <Group justify="flex-end">
            <Button variant="default" onClick={() => props.onDone()}>
              {t('app.cancel')}
            </Button>
            <Button type="submit" loading={action.pending} disabled={props.disabled}>
              {props.submitLabel ?? t('app.save')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

/** Why something changes: it stays in the history of the purchase, for whoever loads data. */
export function ReasonField(props: { value: string; onChange: (value: string) => void }) {
  const { t } = useTranslation()
  return (
    <Textarea
      label={t('procurement.reason.label')}
      description={t('procurement.reason.hint')}
      rows={2}
      maxLength={500}
      value={props.value}
      onChange={(event) => props.onChange(event.currentTarget.value)}
    />
  )
}
