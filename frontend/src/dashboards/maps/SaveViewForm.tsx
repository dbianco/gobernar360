import { Alert, Button, Group, Stack, Switch, Text, TextInput } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

/** The name of a view and, when it is being saved, whether the municipality sees it. */
export function SaveViewForm(props: {
  initialName?: string
  /** Rename keeps the sharing as it is: it has its own switch in the list. */
  withSharing: boolean
  pending: boolean
  error: string | null
  onSubmit: (value: { name: string; shared: boolean }) => void
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const [name, setName] = useState(props.initialName ?? '')
  const [shared, setShared] = useState(false)
  const trimmed = name.trim()

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        if (trimmed) props.onSubmit({ name: trimmed, shared })
      }}
    >
      <Stack>
        <TextInput
          label={t('maps.views.name')}
          value={name}
          maxLength={100}
          data-autofocus
          onChange={(event) => setName(event.currentTarget.value)}
        />
        {props.withSharing && (
          <Stack gap={4}>
            <Switch
              label={t('maps.views.share')}
              checked={shared}
              onChange={(event) => setShared(event.currentTarget.checked)}
            />
            <Text size="xs" c="dimmed">
              {t('maps.views.shareHint')}
            </Text>
          </Stack>
        )}
        {props.error && <Alert color="red">{props.error}</Alert>}
        <Group justify="flex-end">
          <Button variant="default" onClick={props.onCancel}>
            {t('app.cancel')}
          </Button>
          <Button type="submit" loading={props.pending} disabled={!trimmed}>
            {t('app.save')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}
