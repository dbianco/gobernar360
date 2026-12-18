import { Stack, Tabs } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { ImportsPage } from '../../platform/imports/ImportsPage'
import { PageHead } from '../../platform/PageHead'
import { RequireDashboard } from '../../platform/RequireDashboard'
import { AchievementsPage } from './AchievementsPage'
import { BASE_PATH, KEY } from './api'
import { ParametersPage } from './ParametersPage'
import { PostPage } from './PostPage'
import { PostsPage } from './PostsPage'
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
            <Tabs.Tab value="posts">{t('communication.tabs.posts')}</Tabs.Tab>
            <Tabs.Tab value="achievements">{t('communication.tabs.achievements')}</Tabs.Tab>
            {hasLevel(me, KEY, 'editor') && <Tabs.Tab value="load">{t('imports.tab')}</Tabs.Tab>}
            {hasLevel(me, KEY, 'admin') && (
              <Tabs.Tab value="parameters">{t('communication.tabs.parameters')}</Tabs.Tab>
            )}
          </Tabs.List>
        </Tabs>
      </PageHead>
      <Routes>
        <Route index element={<SummaryPage />} />
        <Route path="posts" element={<PostsPage />} />
        <Route path="posts/:id" element={<PostPage />} />
        <Route path="achievements" element={<AchievementsPage />} />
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
