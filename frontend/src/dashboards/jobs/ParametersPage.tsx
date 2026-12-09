import { Alert, Button, Group, Loader, Stack, Textarea, Title } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { IndicatorTargets } from '../../platform/indicators/IndicatorTargets'
import { KEY, send, useAction, useSettings } from './api'
import type { Settings } from './types'

function SettingsForm({ settings }: { settings: Settings }) {
  const { t } = useTranslation()
  const action = useAction()
  const [text, setText] = useState(settings.how_to_apply)
  const [saved, setSaved] = useState(false)
  const label = (key: string) => t(`jobs.parameters.${key}`)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const result = await action.run(() =>
      send<Settings>('PUT', '/settings', { how_to_apply: text }),
    )
    if (result) setSaved(true)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        <Title order={3}>{label('title')}</Title>
        {action.error && <Alert color="red">{action.error}</Alert>}
        {saved && <Alert color="green">{t('settings.saved')}</Alert>}
        <Textarea
          label={label('howToApply')}
          description={label('howToApplyHint')}
          rows={4}
          maxLength={5000}
          value={text}
          onChange={(event) => {
            setText(event.currentTarget.value)
            setSaved(false)
          }}
        />
        <Group justify="flex-end">
          <Button type="submit" loading={action.pending}>
            {t('app.save')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

/** What the public page tells whoever wants to apply, and the targets. */
export function ParametersPage() {
  const { t } = useTranslation()
  const settings = useSettings()
  return (
    <Stack>
      {settings.isLoading && <Loader aria-label={t('app.loading')} />}
      {settings.isError && <Alert color="red">{errorMessage(settings.error)}</Alert>}
      {settings.data && <SettingsForm settings={settings.data} />}
      <IndicatorTargets dashboardKey={KEY} />
    </Stack>
  )
}
