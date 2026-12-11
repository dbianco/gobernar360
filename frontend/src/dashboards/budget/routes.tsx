import { Stack, Tabs } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { ImportsPage } from '../../platform/imports/ImportsPage'
import { PageHead } from '../../platform/PageHead'
import { RequireDashboard } from '../../platform/RequireDashboard'
import type { AccessLevel } from '../../platform/types'
import { BASE_PATH, KEY, REFRESH } from './api'
import { LinePage } from './LinePage'
import { LinesPage } from './LinesPage'
import { ParametersPage } from './ParametersPage'
import { SummaryPage } from './SummaryPage'

const SECTIONS: { key: string; min: AccessLevel }[] = [
  { key: 'summary', min: 'viewer' },
  { key: 'lines', min: 'viewer' },
  { key: 'load', min: 'editor' },
  { key: 'parameters', min: 'admin' },
]

export default function BudgetRoutes() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const section = location.pathname.slice(BASE_PATH.length).split('/')[1] || 'summary'

  return (
    <Stack>
      <PageHead title={t('budget.title')}>
        <Tabs
          value={section}
          onChange={(value) => navigate(value === 'summary' ? BASE_PATH : `${BASE_PATH}/${value}`)}
        >
          <Tabs.List>
            {SECTIONS.filter(({ min }) => hasLevel(me, KEY, min)).map(({ key }) => (
              <Tabs.Tab key={key} value={key}>
                {t(key === 'load' ? 'imports.tab' : `budget.tabs.${key}`)}
              </Tabs.Tab>
            ))}
          </Tabs.List>
        </Tabs>
      </PageHead>
      <Routes>
        <Route index element={<SummaryPage />} />
        <Route path="lines" element={<LinesPage />} />
        <Route path="lines/:id" element={<LinePage />} />
        <Route
          path="load"
          element={
            <RequireDashboard dashboardKey={KEY} min="editor">
              <ImportsPage dashboardKey={KEY} refresh={REFRESH} />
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
