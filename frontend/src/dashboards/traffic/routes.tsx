import { Stack, Tabs } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { ImportsPage } from '../../platform/imports/ImportsPage'
import { PageHead } from '../../platform/PageHead'
import { RequireDashboard } from '../../platform/RequireDashboard'
import { BASE_PATH, KEY } from './api'
import { FinesPage } from './FinesPage'
import { IncidentPage } from './IncidentPage'
import { IncidentsPage } from './IncidentsPage'
import { MapPage } from './MapPage'
import { ParametersPage } from './ParametersPage'
import { SummaryPage } from './SummaryPage'

export default function TrafficRoutes() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const section = location.pathname.slice(BASE_PATH.length).split('/')[1] || 'summary'

  return (
    <Stack>
      <PageHead title={t('traffic.title')}>
        <Tabs
          value={section}
          onChange={(value) => navigate(value === 'summary' ? BASE_PATH : `${BASE_PATH}/${value}`)}
        >
          <Tabs.List>
            <Tabs.Tab value="summary">{t('traffic.tabs.summary')}</Tabs.Tab>
            <Tabs.Tab value="incidents">{t('traffic.tabs.incidents')}</Tabs.Tab>
            <Tabs.Tab value="map">{t('geo.tab')}</Tabs.Tab>
            <Tabs.Tab value="fines">{t('traffic.tabs.fines')}</Tabs.Tab>
            {hasLevel(me, KEY, 'editor') && <Tabs.Tab value="load">{t('imports.tab')}</Tabs.Tab>}
            {hasLevel(me, KEY, 'admin') && (
              <Tabs.Tab value="parameters">{t('traffic.tabs.parameters')}</Tabs.Tab>
            )}
          </Tabs.List>
        </Tabs>
      </PageHead>
      <Routes>
        <Route index element={<SummaryPage />} />
        <Route path="incidents" element={<IncidentsPage />} />
        <Route
          path="incidents/:id"
          element={
            <RequireDashboard dashboardKey={KEY} min="editor">
              <IncidentPage />
            </RequireDashboard>
          }
        />
        <Route path="map" element={<MapPage />} />
        <Route path="fines" element={<FinesPage />} />
        <Route
          path="load"
          element={
            <RequireDashboard dashboardKey={KEY} min="editor">
              <ImportsPage dashboardKey={KEY} refresh={[KEY, 'overview', 'imports']} />
            </RequireDashboard>
          }
        />
        <Route
          path="parameters"
          element={
            <RequireDashboard dashboardKey={KEY} min="admin">
              <ParametersPage />
            </RequireDashboard>
          }
        />
        <Route path="*" element={<Navigate to={BASE_PATH} replace />} />
      </Routes>
    </Stack>
  )
}
