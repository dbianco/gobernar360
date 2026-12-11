import { Stack, Tabs } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { IndicatorTargets } from '../../platform/indicators/IndicatorTargets'
import { PageHead } from '../../platform/PageHead'
import { RequireDashboard } from '../../platform/RequireDashboard'
import { BASE_PATH, KEY } from './api'
import { NewSurveyPage } from './NewSurveyPage'
import { SummaryPage } from './SummaryPage'
import { SurveyPage } from './SurveyPage'
import { SurveysPage } from './SurveysPage'

export default function SurveysRoutes() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const section = location.pathname.slice(BASE_PATH.length).split('/')[1] || 'summary'

  return (
    <Stack>
      <PageHead title={t('surveys.title')}>
        <Tabs
          value={section}
          onChange={(value) => navigate(value === 'summary' ? BASE_PATH : `${BASE_PATH}/${value}`)}
        >
          <Tabs.List>
            <Tabs.Tab value="summary">{t('surveys.tabs.summary')}</Tabs.Tab>
            <Tabs.Tab value="surveys">{t('surveys.tabs.surveys')}</Tabs.Tab>
            {hasLevel(me, KEY, 'admin') && (
              <Tabs.Tab value="parameters">{t('surveys.tabs.parameters')}</Tabs.Tab>
            )}
          </Tabs.List>
        </Tabs>
      </PageHead>
      <Routes>
        <Route index element={<SummaryPage />} />
        <Route path="surveys" element={<SurveysPage />} />
        <Route
          path="surveys/new"
          element={
            <RequireDashboard dashboardKey={KEY} min="editor">
              <NewSurveyPage />
            </RequireDashboard>
          }
        />
        <Route path="surveys/:id" element={<SurveyPage />} />
        <Route
          path="parameters"
          element={
            <RequireDashboard dashboardKey={KEY} min="admin">
              <IndicatorTargets dashboardKey={KEY} />
            </RequireDashboard>
          }
        />
        <Route path="*" element={<Navigate to={BASE_PATH} replace />} />
      </Routes>
    </Stack>
  )
}
