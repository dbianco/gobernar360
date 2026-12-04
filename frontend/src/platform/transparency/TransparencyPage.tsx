import { Alert, Anchor, Loader, Stack, Tabs, Text, Title } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom'

import { api } from '../../api/client'
import { errorMessage } from '../errorMessage'
import { useAction } from '../useAction'
import { OrdinancesPanel } from './OrdinancesPanel'
import { OverviewPanel } from './OverviewPanel'
import { SalaryPanel } from './SalaryPanel'
import { StaffPanel } from './StaffPanel'
import type { Overview } from './types'

const BASE = '/open-data/transparency'
/** Each tab is the last part of the address, except the first, which is that of the screen. */
const TABS = ['overview', 'salary', 'staff', 'ordinances'] as const

/**
 * Transparencia activa: the four datasets the Province invites municipalities to publish,
 * made from what is kept here.
 */
export function TransparencyPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { tab = 'overview' } = useParams()
  const overview = useQuery({
    queryKey: ['transparency', 'overview'],
    queryFn: () => api<Overview>('/transparency'),
  })
  const action = useAction(['transparency', 'publication'])
  if (!TABS.some((known) => known === tab)) return <Navigate to={BASE} replace />

  return (
    <Stack>
      <Anchor component={Link} to="/open-data" size="sm">
        {t('openData.back')}
      </Anchor>
      <Title order={2}>{t('transparency.title')}</Title>
      <Text size="sm" c="dimmed" maw={820}>
        {t('transparency.intro')}
      </Text>
      <Tabs
        value={tab}
        onChange={(value) => void navigate(value === 'overview' ? BASE : `${BASE}/${value}`)}
        // What is half typed in a tab is not worth keeping: each one is saved whole.
        keepMounted={false}
      >
        <Tabs.List mb="md">
          {TABS.map((item) => (
            <Tabs.Tab key={item} value={item}>
              {t(`transparency.tabs.${item}`)}
            </Tabs.Tab>
          ))}
        </Tabs.List>
        <Tabs.Panel value="overview">
          {overview.isLoading && <Loader aria-label={t('app.loading')} />}
          {overview.error && <Alert color="red">{errorMessage(overview.error)}</Alert>}
          {overview.data && <OverviewPanel overview={overview.data} action={action} />}
        </Tabs.Panel>
        <Tabs.Panel value="salary">
          <SalaryPanel />
        </Tabs.Panel>
        <Tabs.Panel value="staff">
          <StaffPanel />
        </Tabs.Panel>
        <Tabs.Panel value="ordinances">
          <OrdinancesPanel />
        </Tabs.Panel>
      </Tabs>
    </Stack>
  )
}
