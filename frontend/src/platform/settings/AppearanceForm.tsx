import { Alert, Button, Group, Radio, Stack, Text, Title } from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client'
import { THEME_NAMES, type ThemeName } from '../../theme'
import { useAuth } from '../authContext'
import { errorMessage } from '../errorMessage'
import { useSettingsScope } from './scope'
import type { MunicipalitySettings } from './types'

/** What each look is made of, to see it before choosing it. */
const SWATCHES: Record<ThemeName, string[]> = {
  classic: ['#12304d', '#e0701a', '#e9eef4', '#ffffff'],
  forest: ['#375e2d', '#efcb16', '#faf7f0', '#6b9a5e'],
}

/** The look of the web app, which the municipality chooses for all of its members. */
export function AppearanceForm({ settings }: { settings: MunicipalitySettings }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { me, updateMe } = useAuth()
  const { base, settingsKey, own } = useSettingsScope()
  const [chosen, setChosen] = useState<ThemeName | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [pending, setPending] = useState(false)
  // Until something is chosen, the form shows what is saved.
  const current = chosen ?? (settings.ui_theme as ThemeName)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setPending(true)
    setError(null)
    setSaved(false)
    try {
      const done = await api<MunicipalitySettings>(`${base}/settings/theme`, {
        method: 'PUT',
        body: { ui_theme: current },
      })
      queryClient.setQueryData(settingsKey, done)
      // The administrators see their own municipality change at once.
      if (own && me) updateMe({ ...me, theme: done.ui_theme })
      setChosen(null)
      setSaved(true)
    } catch (caught) {
      setError(errorMessage(caught))
    } finally {
      setPending(false)
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        <Title order={3}>{t('settings.appearance.title')}</Title>
        <Text c="dimmed">{t('settings.appearance.hint')}</Text>
        {error && <Alert color="red">{error}</Alert>}
        {saved && <Alert color="green">{t('settings.saved')}</Alert>}
        <Radio.Group
          value={current}
          onChange={(value) => {
            setChosen(value)
            setSaved(false)
          }}
          label={t('settings.appearance.title')}
        >
          <Stack gap="sm">
            {THEME_NAMES.map((name) => (
              <Radio.Card key={name} value={name} p="md" withBorder>
                <Group wrap="nowrap" align="flex-start">
                  <Radio.Indicator />
                  <div>
                    <Text fw={600}>{t(`settings.appearance.themes.${name}.name`)}</Text>
                    <Text size="sm" c="dimmed">
                      {t(`settings.appearance.themes.${name}.description`)}
                    </Text>
                    <Group gap={6} mt="xs" aria-hidden="true">
                      {SWATCHES[name].map((color) => (
                        <span
                          key={color}
                          style={{
                            width: '1.5rem',
                            height: '1.5rem',
                            borderRadius: '50%',
                            backgroundColor: color,
                            border: '1px solid var(--mantine-color-default-border)',
                          }}
                        />
                      ))}
                    </Group>
                  </div>
                </Group>
              </Radio.Card>
            ))}
          </Stack>
        </Radio.Group>
        <Group>
          <Button type="submit" loading={pending} disabled={chosen === null}>
            {t('app.save')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}
