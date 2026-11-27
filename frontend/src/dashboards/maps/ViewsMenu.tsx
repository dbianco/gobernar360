import {
  ActionIcon,
  Alert,
  Anchor,
  Button,
  Group,
  Loader,
  Modal,
  Popover,
  Stack,
  Switch,
  Text,
} from '@mantine/core'
import { IconCopy, IconPencil, IconTrash } from '@tabler/icons-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'

import { errorMessage } from '../../platform/errorMessage'
import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { useConfirm } from '../../platform/confirmContext'
import { BASE_PATH, KEY, useDeleteView, useSaveView, useUpdateView, useViews } from './api'
import { SaveViewForm } from './SaveViewForm'
import type { ViewState, ViewSummary } from './types'

const linkOf = (id: string) => `${location.origin}${BASE_PATH}/v/${id}`

/** Saved views: the member's own and those shared, to open, keep, share and delete. */
export function ViewsMenu(props: { capture: () => ViewState }) {
  const { t } = useTranslation()
  const { me } = useAuth()
  const navigate = useNavigate()
  const confirm = useConfirm()
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState<'save' | ViewSummary | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const views = useViews(open)
  const save = useSaveView()
  const update = useUpdateView()
  const remove = useDeleteView()
  const admin = hasLevel(me, KEY, 'admin')
  const failure = [views, update, remove].find((query) => query.isError)

  const copy = async (view: ViewSummary) => {
    const link = linkOf(view.id)
    try {
      await navigator.clipboard.writeText(link)
      setMessage(t('maps.views.copied'))
    } catch {
      // No clipboard (or no permission): the link is shown to be copied by hand.
      setMessage(t('maps.views.copyFailed', { link }))
    }
  }

  const ask = async (view: ViewSummary) => {
    const accepted = await confirm({
      message: t('maps.views.confirmDelete', { name: view.name }),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (accepted) remove.mutate(view.id)
  }

  const close = () => {
    setForm(null)
    save.reset()
    update.reset()
  }

  return (
    <>
      <Popover opened={open} onChange={setOpen} width={440} position="bottom-end"
        trapFocus={false}
        // A form on top of the list is not a click away from it.
        closeOnClickOutside={form === null}
        closeOnEscape={form === null}
      >
        <Popover.Target>
          <Button variant="default" onClick={() => setOpen((value) => !value)}>
            {t('maps.views.menu')}
          </Button>
        </Popover.Target>
        <Popover.Dropdown>
          <Stack gap="xs">
            <Button
              onClick={() => setForm('save')}
            >
              {t('maps.views.save')}
            </Button>
            {message && (
              <Text size="sm" role="status">
                {message}
              </Text>
            )}
            {failure && <Alert color="red">{errorMessage(failure.error)}</Alert>}
            {views.isLoading && <Loader size="sm" />}
            {views.data?.length === 0 && (
              <Text size="sm" c="dimmed">
                {t('maps.views.empty')}
              </Text>
            )}
            {views.data?.map((view) => (
              <Group key={view.id} justify="space-between" wrap="nowrap" align="flex-start">
                <Stack gap={0}>
                  <Anchor
                    component="button"
                    type="button"
                    ta="left"
                    aria-label={t('maps.views.open', { name: view.name })}
                    onClick={() => {
                      setOpen(false)
                      navigate(`${BASE_PATH}/v/${view.id}`)
                    }}
                  >
                    {view.name}
                  </Anchor>
                  {!view.mine && (
                    <Text size="xs" c="dimmed">
                      {t('maps.views.by', { owner: view.owner_name })}
                    </Text>
                  )}
                </Stack>
                <Group gap={4} wrap="nowrap">
                  {view.mine && (
                    <Switch
                      size="xs"
                      label={t('maps.views.sharedShort')}
                      aria-label={t('maps.views.shareNamed', { name: view.name })}
                      checked={view.shared}
                      onChange={(event) =>
                        update.mutate({ id: view.id, shared: event.currentTarget.checked })
                      }
                    />
                  )}
                  <ActionIcon
                    variant="subtle"
                    aria-label={t('maps.views.copy', { name: view.name })}
                    onClick={() => copy(view)}
                  >
                    <IconCopy size={16} />
                  </ActionIcon>
                  {view.mine && (
                    <ActionIcon
                      variant="subtle"
                      aria-label={t('maps.views.rename', { name: view.name })}
                      onClick={() => setForm(view)}
                    >
                      <IconPencil size={16} />
                    </ActionIcon>
                  )}
                  {(view.mine || (view.shared && admin)) && (
                    <ActionIcon
                      variant="subtle"
                      color="red"
                      aria-label={t('maps.views.remove', { name: view.name })}
                      onClick={() => ask(view)}
                    >
                      <IconTrash size={16} />
                    </ActionIcon>
                  )}
                </Group>
              </Group>
            ))}
          </Stack>
        </Popover.Dropdown>
      </Popover>
      <Modal
        opened={form !== null}
        onClose={close}
        title={form === 'save' ? t('maps.views.save') : t('maps.views.renameTitle')}
      >
        {form !== null && (
          <SaveViewForm
            initialName={form === 'save' ? '' : form.name}
            withSharing={form === 'save'}
            pending={save.isPending || update.isPending}
            error={
              save.isError ? errorMessage(save.error) : update.isError ? errorMessage(update.error) : null
            }
            onCancel={close}
            onSubmit={({ name, shared }) => {
              if (form === 'save')
                save.mutate({ name, shared, state: props.capture() }, { onSuccess: close })
              else update.mutate({ id: form.id, name }, { onSuccess: close })
            }}
          />
        )}
      </Modal>
    </>
  )
}
