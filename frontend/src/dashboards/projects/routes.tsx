import { Group, Stack, Tabs } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { useAuth } from '../../platform/authContext'
import { ImportsPage } from '../../platform/imports/ImportsPage'
import { PageHead } from '../../platform/PageHead'
import { RequireDashboard } from '../../platform/RequireDashboard'
import { hasLevel } from '../../platform/access'
import { IndicatorsPage } from './IndicatorsPage'
import { MapPage } from './MapPage'
import { ObjectivePage } from './ObjectivePage'
import { ParametersPage } from './ParametersPage'
import { PlanPage } from './PlanPage'
import { ProjectDetailPage } from './ProjectDetailPage'
import { ProjectsPage } from './ProjectsPage'
import { SummaryPage } from './SummaryPage'
import { useTerm } from './termContext'
import { TermProvider, TermSelect } from './TermProvider'

const BASE_PATH = '/d/projects'

/** Screens that show one term's plan; they need a term to exist. */
function TermScreens() {
  return (
    <TermProvider>
      <Stack>
        <Group>
          <TermSelect />
        </Group>
        <ScreensOfTerm />
      </Stack>
    </TermProvider>
  )
}

function ScreensOfTerm() {
  const { term } = useTerm()
  // Keyed by term so filters chosen for one term are not carried into another.
  return (
    <Routes key={term.id}>
      <Route index element={<SummaryPage />} />
      <Route path="plan" element={<PlanPage />} />
      <Route path="plan/:id" element={<ObjectivePage />} />
      <Route path="projects" element={<ProjectsPage />} />
      <Route path="projects/:id" element={<ProjectDetailPage />} />
      <Route path="map" element={<MapPage />} />
      <Route path="indicators" element={<IndicatorsPage />} />
      <Route path="*" element={<Navigate to={BASE_PATH} replace />} />
    </Routes>
  )
}

export default function ProjectsRoutes() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const section = location.pathname.slice(BASE_PATH.length).split('/')[1] || 'summary'

  return (
    <Stack>
      <PageHead title={t('projects.title')}>
        <Tabs
          value={section}
          onChange={(value) => navigate(value === 'summary' ? BASE_PATH : `${BASE_PATH}/${value}`)}
        >
          <Tabs.List>
            <Tabs.Tab value="summary">{t('projects.tabs.summary')}</Tabs.Tab>
            <Tabs.Tab value="plan">{t('projects.tabs.plan')}</Tabs.Tab>
            <Tabs.Tab value="projects">{t('projects.tabs.projects')}</Tabs.Tab>
            <Tabs.Tab value="map">{t('geo.tab')}</Tabs.Tab>
            <Tabs.Tab value="indicators">{t('projects.tabs.indicators')}</Tabs.Tab>
            {hasLevel(me, 'projects', 'editor') && (
              <Tabs.Tab value="load">{t('imports.tab')}</Tabs.Tab>
            )}
            {hasLevel(me, 'projects', 'admin') && (
              <Tabs.Tab value="parameters">{t('projects.tabs.parameters')}</Tabs.Tab>
            )}
          </Tabs.List>
        </Tabs>
      </PageHead>
      <Routes>
        <Route
          path="load"
          element={
            <RequireDashboard dashboardKey="projects" min="editor">
              <ImportsPage dashboardKey="projects" refresh={['projects', 'overview', 'imports']} />
            </RequireDashboard>
          }
        />
        {/* Parameters stay reachable before any term exists: that is where the first one is created. */}
        <Route
          path="parameters"
          element={
            <RequireDashboard dashboardKey="projects" min="admin">
              <ParametersPage />
            </RequireDashboard>
          }
        />
        <Route path="*" element={<TermScreens />} />
      </Routes>
    </Stack>
  )
}
