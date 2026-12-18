import { Stack, Tabs } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { PageHead } from '../../platform/PageHead'
import { RequireDashboard } from '../../platform/RequireDashboard'
import { BASE_PATH, KEY } from './api'
import { ParametersPage } from './ParametersPage'
import { SummaryPage } from './SummaryPage'

export default function CommunicationRoutes() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const section = location.pathname.slice(BASE_PATH.length).split('/')[1] || 'summary'

  return (
    <Stack>
      <PageHead title={t('communication.title')}>
        <Tabs
          value={section}
          onChange={(value) => navigate(value === 'summary' ? BASE_PATH : `${BASE_PATH}/${value}`)}
        >
          <Tabs.List>
            <Tabs.Tab value="summary">{t('communication.tabs.summary')}</Tabs.Tab>
            {hasLevel(me, KEY, 'admin') && (
              <Tabs.Tab value="parameters">{t('communication.tabs.parameters')}</Tabs.Tab>
            )}
          </Tabs.List>
        </Tabs>
      </PageHead>
      <Routes>
        <Route index element={<SummaryPage />} />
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
