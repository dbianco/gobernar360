import { Stack, Tabs } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { useAuth } from '../../platform/authContext'
import { ImportsPage } from '../../platform/imports/ImportsPage'
import { PageHead } from '../../platform/PageHead'
import { RequireDashboard } from '../../platform/RequireDashboard'
import { hasLevel } from '../../platform/access'
import { ActorDetailPage } from './ActorDetailPage'
import { ActorsPage } from './ActorsPage'
import { BASE_PATH } from './api'
import { AssignmentsPage } from './AssignmentsPage'
import { MapPage } from './MapPage'
import { ParametersPage } from './ParametersPage'
import { PeoplePage } from './PeoplePage'
import { PersonDetailPage } from './PersonDetailPage'
import { ReportsPage } from './ReportsPage'
import { SummaryPage } from './SummaryPage'

const SECTIONS = ['summary', 'actors', 'map', 'people', 'assignments', 'reports'] as const

export default function EconomicRoutes() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const section = location.pathname.slice(BASE_PATH.length).split('/')[1] || 'summary'

  return (
    <Stack>
      <PageHead title={t('economic.title')}>
        <Tabs
          value={section}
          onChange={(value) => navigate(value === 'summary' ? BASE_PATH : `${BASE_PATH}/${value}`)}
        >
          <Tabs.List>
            {SECTIONS.map((key) => (
              <Tabs.Tab key={key} value={key}>
                {key === 'map' ? t('geo.tab') : t(`economic.tabs.${key}`)}
              </Tabs.Tab>
            ))}
            {hasLevel(me, 'economic', 'editor') && (
              <Tabs.Tab value="load">{t('imports.tab')}</Tabs.Tab>
            )}
            {hasLevel(me, 'economic', 'admin') && (
              <Tabs.Tab value="parameters">{t('economic.tabs.parameters')}</Tabs.Tab>
            )}
          </Tabs.List>
        </Tabs>
      </PageHead>
      <Routes>
        <Route index element={<SummaryPage />} />
        <Route path="actors" element={<ActorsPage />} />
        <Route path="actors/:id" element={<ActorDetailPage />} />
        <Route path="map" element={<MapPage />} />
        <Route path="people" element={<PeoplePage />} />
        <Route path="people/:id" element={<PersonDetailPage />} />
        <Route path="assignments" element={<AssignmentsPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route
          path="load"
          element={
            <RequireDashboard dashboardKey="economic" min="editor">
              <ImportsPage dashboardKey="economic" refresh={['economic', 'overview', 'imports']} />
            </RequireDashboard>
          }
        />
        <Route
          path="parameters"
          element={
            <RequireDashboard dashboardKey="economic" min="admin">
              <ParametersPage />
            </RequireDashboard>
          }
        />
        <Route path="*" element={<Navigate to={BASE_PATH} replace />} />
      </Routes>
    </Stack>
  )
}
