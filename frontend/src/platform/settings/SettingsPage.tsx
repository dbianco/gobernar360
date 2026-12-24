import { Alert, Loader, Paper, Stack, Tabs, Text, Title } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { lazy, type ReactNode, Suspense, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, useNavigate, useParams } from 'react-router-dom'

import { api } from '../../api/client'
import { hasLevel } from '../access'
import { useAuth } from '../authContext'
import { errorMessage } from '../errorMessage'
import { MapLoader } from '../geo/MapLoader'
import { UsersAdminPage } from '../UsersAdminPage'
import { AiForm } from './AiForm'
import { AppearanceForm } from './AppearanceForm'
import { CidiPanel } from './CidiPanel'
import { EmailTemplatesPanel } from './EmailTemplatesPanel'
import { GeographyForm } from './GeographyForm'
import { LayersCacheForm } from './LayersCacheForm'
import { MapSettingsForm } from './MapSettingsForm'
import { DigestForm, RecipientsForm } from './RecipientsForm'
import { useSettingsScope } from './scope'
import { SsoForm } from './SsoForm'
import type { MunicipalitySettings } from './types'

/**
 * What can be configured, by kind. Each tab is the last part of the address, except the
 * first, which is the address of the screen. Something that fits none goes in a "general"
 * tab, to be added before the rest when there is such a thing.
 */
const ALL_TABS = ['emails', 'access', 'cidi', 'users', 'maps', 'layers', 'ai', 'appearance'] as const
type Tab = (typeof ALL_TABS)[number]

/**
 * The users, the zones and the assistant's prompt belong to the municipality's own
 * administrators (the operator has a panel for the assistant), and so do the stored map
 * layers, which exist only where the Maps dashboard is enabled.
 */
const tabsFor = (own: boolean, maps: boolean): Tab[] =>
  ALL_TABS.filter(
    (tab) =>
      (own || (tab !== 'users' && tab !== 'ai')) && (tab !== 'layers' || (own && maps)),
  )

// Loaded on demand: it brings the map.
const ZonesPage = lazy(() =>
  import('../geo/ZonesPage').then((module) => ({ default: module.ZonesPage })),
)

function Section({ children }: { children: ReactNode }) {
  return (
    <Paper withBorder p="md">
      {children}
    </Paper>
  )
}

function TabContent({
  tab,
  settings,
  own,
}: {
  tab: Tab
  settings: MunicipalitySettings | undefined
  own: boolean
}) {
  if (tab === 'users') return <UsersAdminPage />
  if (tab === 'layers') return <LayersCacheForm />
  if (tab === 'ai') return <AiForm />
  if (tab === 'appearance') {
    return settings ? (
      <Section>
        <AppearanceForm settings={settings} />
      </Section>
    ) : null
  }
  if (tab === 'emails') {
    return (
      <>
        {settings && (
          <Section>
            <RecipientsForm settings={settings} />
          </Section>
        )}
        {settings && (
          <Section>
            <DigestForm settings={settings} />
          </Section>
        )}
        <Section>
          <EmailTemplatesPanel />
        </Section>
      </>
    )
  }
  if (!settings) return null
  if (tab === 'access') {
    return (
      <Section>
        <SsoForm settings={settings} />
      </Section>
    )
  }
  if (tab === 'cidi') return <CidiPanel settings={settings} />
  return (
    <>
      <Section>
        <MapSettingsForm settings={settings} />
      </Section>
      <Section>
        <GeographyForm settings={settings} />
      </Section>
      {own && (
        <Section>
          <Suspense fallback={<MapLoader />}>
            <ZonesPage />
          </Suspense>
        </Section>
      )}
    </>
  )
}

/**
 * Configuración: what a municipality's administrators set for it. The platform operator
 * sees the same screen for any municipality (see SettingsScopeContext).
 */
export function SettingsPage() {
  const { t } = useTranslation()
  const { '*': rest = '' } = useParams()
  const navigate = useNavigate()
  const { base, path, settingsKey, own } = useSettingsScope()
  const { me } = useAuth()
  // A municipality's administrator has admin level on every dashboard it has enabled.
  const tabs = tabsFor(own, hasLevel(me, 'maps', 'admin'))
  const settings = useQuery({
    queryKey: settingsKey,
    queryFn: () => api<MunicipalitySettings>(`${base}/settings`),
  })
  const address = (tab: Tab) => (tab === tabs[0] ? path : `${path}/${tab}`)
  const known = (tabs as readonly string[]).includes(rest)
  const tab = (known ? rest : tabs[0]) as Tab
  // A tab stays once opened, so that going to another one loses nothing half typed. Not
  // before: a map cannot be drawn while it is hidden.
  const [opened, setOpened] = useState<Tab[]>([tab])
  if (!opened.includes(tab)) setOpened([...opened, tab])

  if (rest !== '' && (!known || rest === tabs[0])) return <Navigate to={path} replace />

  return (
    <Stack maw={1100}>
      <Title order={2}>{t('settings.title')}</Title>
      <Text c="dimmed">{t('settings.intro')}</Text>
      {settings.isLoading && <Loader aria-label={t('app.loading')} />}
      {settings.isError && <Alert color="red">{errorMessage(settings.error)}</Alert>}
      <Tabs
        value={tab}
        onChange={(value) => navigate(address((value ?? tabs[0]) as Tab))}
        // Only hidden: the default also stops the effects of what is inside, and the email
        // editor would start over with the saved text.
        keepMountedMode="display-none"
      >
        <Tabs.List aria-label={t('settings.title')}>
          {tabs.map((key) => (
            <Tabs.Tab key={key} value={key}>
              {t(`settings.tabs.${key}`)}
            </Tabs.Tab>
          ))}
        </Tabs.List>
        {tabs.map((key) => (
          <Tabs.Panel key={key} value={key} pt="md">
            <Stack>
              {opened.includes(key) && <TabContent tab={key} settings={settings.data} own={own} />}
            </Stack>
          </Tabs.Panel>
        ))}
      </Tabs>
    </Stack>
  )
}
