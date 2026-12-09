import { Alert, Stack, Switch, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import type { MunicipalitySettings } from './types'
import { useSaveCidi } from './useSaveCidi'

/** Who may sign in with a CiDi account: members, and residents at the public page. */
export function CidiSignInForm({ settings }: { settings: MunicipalitySettings }) {
  const { t } = useTranslation()
  const { action, change } = useSaveCidi(settings)
  const label = (key: string) => t(`settings.cidi.signIn.${key}`)
  const available = settings.cidi_sign_in_available

  return (
    <Stack>
      <Title order={3}>{label('title')}</Title>
      <Text size="sm" c="dimmed">
        {label('hint')}
      </Text>
      {action.error && <Alert color="red">{action.error}</Alert>}
      {!available && <Alert color="yellow">{label('unavailable')}</Alert>}
      {(['cidi_staff_enabled', 'cidi_residents_enabled'] as const).map((who) => (
        <Switch
          key={who}
          label={label(`${who}.label`)}
          description={label(`${who}.hint`)}
          checked={settings[who]}
          // It can always be turned off, even where it no longer works.
          disabled={action.pending || (!available && !settings[who])}
          onChange={(event) => void change(who, event.currentTarget.checked)}
        />
      ))}
    </Stack>
  )
}
