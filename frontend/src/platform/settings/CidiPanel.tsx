import { Alert, Paper, Stack, Switch, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { useConfirm } from '../confirmContext'
import { CidiSignInForm } from './CidiSignInForm'
import { NoticesForm } from './NoticesForm'
import type { MunicipalitySettings } from './types'
import { useSaveCidi } from './useSaveCidi'

/** Everything about CiDi: whether the municipality uses it and, while it does, what for. */
export function CidiPanel({ settings }: { settings: MunicipalitySettings }) {
  const { t } = useTranslation()
  const confirm = useConfirm()
  const { action, change } = useSaveCidi(settings)
  const label = (key: string) => t(`settings.cidi.${key}`)

  async function toggle(enabled: boolean) {
    const sure =
      enabled ||
      (await confirm({ message: label('offConfirm'), confirmLabel: label('off'), danger: true }))
    if (sure) await change('cidi_enabled', enabled)
  }

  return (
    <>
      <Paper withBorder p="md">
        <Stack>
          <Title order={3}>{label('title')}</Title>
          {action.error && <Alert color="red">{action.error}</Alert>}
          <Switch
            label={label('enabled')}
            description={label('enabledHint')}
            checked={settings.cidi_enabled}
            disabled={action.pending}
            onChange={(event) => void toggle(event.currentTarget.checked)}
          />
        </Stack>
      </Paper>
      {settings.cidi_enabled && (
        <>
          <Paper withBorder p="md">
            <NoticesForm />
          </Paper>
          <Paper withBorder p="md">
            <CidiSignInForm settings={settings} />
          </Paper>
        </>
      )}
    </>
  )
}
