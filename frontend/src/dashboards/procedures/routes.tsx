import { Stack, Tabs } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { useAuth } from '../../platform/authContext'
import { ImportsPage } from '../../platform/imports/ImportsPage'
import { PageHead } from '../../platform/PageHead'
import { RequireDashboard } from '../../platform/RequireDashboard'
import { hasLevel } from '../../platform/access'
import { BASE_PATH, KEY } from './api'
import { OpportunitiesPage } from './OpportunitiesPage'
import { ParametersPage } from './ParametersPage'
import { ProcedureDetailPage } from './ProcedureDetailPage'
import { ProceduresPage } from './ProceduresPage'
import { RequirementsPage } from './RequirementsPage'
import { SummaryPage } from './SummaryPage'

const SECTIONS = ['summary', 'procedures', 'requirements', 'opportunities'] as const

export default function ProceduresRoutes() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const section = location.pathname.slice(BASE_PATH.length).split('/')[1] || 'summary'

  return (
    <Stack>
      <PageHead title={t('procedures.title')}>
        <Tabs
          value={section}
          onChange={(value) => navigate(value === 'summary' ? BASE_PATH : `${BASE_PATH}/${value}`)}
        >
          <Tabs.List>
            {SECTIONS.map((key) => (
              <Tabs.Tab key={key} value={key}>
                {t(`procedures.tabs.${key}`)}
              </Tabs.Tab>
            ))}
            {hasLevel(me, 'procedures', 'editor') && (
              <Tabs.Tab value="load">{t('imports.tab')}</Tabs.Tab>
            )}
            {hasLevel(me, KEY, 'admin') && (
              <Tabs.Tab value="parameters">{t('procedures.tabs.parameters')}</Tabs.Tab>
            )}
          </Tabs.List>
        </Tabs>
      </PageHead>
      <Routes>
        <Route index element={<SummaryPage />} />
        <Route path="procedures" element={<ProceduresPage />} />
        <Route path="procedures/:id" element={<ProcedureDetailPage />} />
        <Route path="requirements" element={<RequirementsPage />} />
        <Route path="opportunities" element={<OpportunitiesPage />} />
        <Route
          path="load"
          element={
            <RequireDashboard dashboardKey="procedures" min="editor">
              <ImportsPage dashboardKey="procedures" refresh={['procedures', 'overview', 'imports']} />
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
