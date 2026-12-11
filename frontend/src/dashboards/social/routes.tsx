import { Stack, Tabs } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { useAuth } from '../../platform/authContext'
import { ImportsPage } from '../../platform/imports/ImportsPage'
import { PageHead } from '../../platform/PageHead'
import { RequireDashboard } from '../../platform/RequireDashboard'
import { hasLevel } from '../../platform/access'
import { BASE_PATH } from './api'
import { DeliveriesPage } from './DeliveriesPage'
import { HouseholdDetailPage } from './HouseholdDetailPage'
import { HouseholdsPage } from './HouseholdsPage'
import { InterventionsPage } from './InterventionsPage'
import { MapPage } from './MapPage'
import { ParametersPage } from './ParametersPage'
import { PeoplePage } from './PeoplePage'
import { PersonDetailPage } from './PersonDetailPage'
import { ReportsPage } from './ReportsPage'
import { SummaryPage } from './SummaryPage'

const SECTIONS = [
  'summary',
  'people',
  'households',
  'map',
  'deliveries',
  'interventions',
  'reports',
] as const

export default function SocialRoutes() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const section = location.pathname.slice(BASE_PATH.length).split('/')[1] || 'summary'

  return (
    <Stack>
      <PageHead title={t('social.title')}>
        <Tabs
          value={section}
          onChange={(value) => navigate(value === 'summary' ? BASE_PATH : `${BASE_PATH}/${value}`)}
        >
          <Tabs.List>
            {SECTIONS.map((key) => (
              <Tabs.Tab key={key} value={key}>
                {key === 'map' ? t('geo.tab') : t(`social.tabs.${key}`)}
              </Tabs.Tab>
            ))}
            {hasLevel(me, 'social', 'editor') && (
              <Tabs.Tab value="load">{t('imports.tab')}</Tabs.Tab>
            )}
            {hasLevel(me, 'social', 'admin') && (
              <Tabs.Tab value="parameters">{t('social.tabs.parameters')}</Tabs.Tab>
            )}
          </Tabs.List>
        </Tabs>
      </PageHead>
      <Routes>
        <Route index element={<SummaryPage />} />
        <Route path="people" element={<PeoplePage />} />
        <Route path="people/:id" element={<PersonDetailPage />} />
        <Route path="households" element={<HouseholdsPage />} />
        <Route path="households/:id" element={<HouseholdDetailPage />} />
        <Route path="map" element={<MapPage />} />
        <Route path="deliveries" element={<DeliveriesPage />} />
        <Route path="interventions" element={<InterventionsPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route
          path="load"
          element={
            <RequireDashboard dashboardKey="social" min="editor">
              <ImportsPage dashboardKey="social" refresh={['social', 'overview', 'imports']} />
            </RequireDashboard>
          }
        />
        <Route
          path="parameters"
          element={
            <RequireDashboard dashboardKey="social" min="admin">
              <ParametersPage />
            </RequireDashboard>
          }
        />
        <Route path="*" element={<Navigate to={BASE_PATH} replace />} />
      </Routes>
    </Stack>
  )
}
