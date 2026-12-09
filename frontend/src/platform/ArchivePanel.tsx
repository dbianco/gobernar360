import { Alert, Button, Group, List, Modal, Stack, Text, TextInput } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'

import { api, saveFile } from '../api/client'
import { formatDateTime } from './format'
import type { MunicipalityDetail } from './operatorApi'
import { useAction } from './useAction'

/** Deleting a municipality for good, once it is suspended and its archive is in hand. */
function DeleteModal(props: {
  municipality: MunicipalityDetail
  opened: boolean
  onClose: () => void
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const action = useAction(['platform', 'me'])
  const [typed, setTyped] = useState('')
  const { name, id } = props.municipality
  const label = (key: string, options = {}) => t(`platform.archive.${key}`, { name, ...options })

  async function submit(event: FormEvent) {
    event.preventDefault()
    const done = await action.run(async () => {
      await api(`/platform/municipalities/${id}`, {
        method: 'DELETE',
        body: { name: typed.trim() },
      })
      return true
    })
    if (done) navigate('/platform')
  }

  return (
    <Modal opened={props.opened} onClose={props.onClose} title={label('deleteTitle')}>
      <form onSubmit={(event) => void submit(event)}>
        <Stack>
          {action.error && <Alert color="red">{action.error}</Alert>}
          <Text>{label('deleteBody')}</Text>
          <TextInput
            label={label('typeName')}
            autoComplete="off"
            value={typed}
            onChange={(event) => setTyped(event.currentTarget.value)}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={props.onClose}>
              {t('app.cancel')}
            </Button>
            <Button
              type="submit"
              color="red"
              loading={action.pending}
              disabled={typed.trim() !== name}
            >
              {label('delete')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

/** The municipality as a file to keep or take elsewhere, and its deletion. */
export function ArchivePanel({ municipality }: { municipality: MunicipalityDetail }) {
  const { t } = useTranslation()
  const action = useAction(['platform'])
  const [deleting, setDeleting] = useState(false)
  const label = (key: string, options = {}) => t(`platform.archive.${key}`, options)
  const { suspension, exported_at: exportedAt } = municipality
  // One made before suspending it may lack the last changes.
  const isSafe = Boolean(
    suspension && exportedAt && Date.parse(exportedAt) >= Date.parse(suspension.at),
  )

  return (
    <Stack gap="sm">
      {action.error && <Alert color="red">{action.error}</Alert>}
      <Text>{label('body')}</Text>
      <Text c="dimmed">
        {exportedAt ? label('last', { at: formatDateTime(exportedAt) }) : label('never')}
      </Text>
      <Group>
        <Button
          variant="default"
          loading={action.pending}
          onClick={() =>
            void action.run(() =>
              saveFile(`/platform/municipalities/${municipality.id}/export`, { method: 'POST' }),
            )
          }
        >
          {label('export')}
        </Button>
        <Button color="red" variant="light" disabled={!isSafe} onClick={() => setDeleting(true)}>
          {label('delete')}
        </Button>
      </Group>
      {!isSafe && (
        <>
          <Text size="sm">{label('beforeDeleting')}</Text>
          <List size="sm">
            <List.Item>{label(suspension ? 'suspendDone' : 'suspendFirst')}</List.Item>
            <List.Item>{label('exportAfter')}</List.Item>
          </List>
        </>
      )}
      <DeleteModal
        municipality={municipality}
        opened={deleting}
        onClose={() => setDeleting(false)}
      />
    </Stack>
  )
}
