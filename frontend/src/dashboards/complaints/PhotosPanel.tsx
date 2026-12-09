import { Alert, Button, Group, Image, Modal, Paper, Stack, Title, UnstyledButton } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useConfirm } from '../../platform/confirmContext'
import { photoUrl, send, useAction } from './api'
import type { ComplaintDetail } from './types'

/** The photos the resident sent, which only members see. */
export function PhotosPanel(props: { complaint: ComplaintDetail; canAct: boolean }) {
  const { t } = useTranslation()
  const { complaint } = props
  const action = useAction()
  const confirm = useConfirm()
  const [opened, setOpened] = useState<string | null>(null)
  const label = (key: string, options = {}) => t(`complaints.photos.${key}`, options)
  const name = (id: string) => label('photo', { number: complaint.photos.indexOf(id) + 1 })

  async function remove(id: string) {
    const sure = await confirm({
      message: label('removeConfirm'),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (!sure) return
    const removed = await action.run(async () => {
      await send('DELETE', `/complaints/${complaint.id}/photos/${id}`)
      return true
    })
    if (removed) setOpened(null)
  }

  return (
    <Paper withBorder p="md" component="section" aria-label={label('title')}>
      <Title order={4} mb="sm">
        {label('title')}
      </Title>
      <Group gap="sm">
        {complaint.photos.map((id) => (
          <UnstyledButton key={id} aria-label={label('open', { name: name(id) })} onClick={() => setOpened(id)}>
            <Image src={photoUrl(complaint.id, id)} alt="" w={140} h={140} fit="cover" radius="sm" />
          </UnstyledButton>
        ))}
      </Group>
      <Modal
        opened={opened !== null}
        onClose={() => setOpened(null)}
        title={opened ? name(opened) : ''}
        size="xl"
      >
        {opened && (
          <Stack>
            {action.error && <Alert color="red">{action.error}</Alert>}
            <Image src={photoUrl(complaint.id, opened)} alt={name(opened)} mah="70vh" fit="contain" />
            {props.canAct && (
              <Group justify="flex-end">
                <Button
                  variant="subtle"
                  color="red"
                  loading={action.pending}
                  onClick={() => void remove(opened)}
                >
                  {label('remove')}
                </Button>
              </Group>
            )}
          </Stack>
        )}
      </Modal>
    </Paper>
  )
}
