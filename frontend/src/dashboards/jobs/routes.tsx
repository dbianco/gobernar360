import { Stack, Tabs } from '@mantine/core'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { PageHead } from '../../platform/PageHead'
import { RequireDashboard } from '../../platform/RequireDashboard'
import { ApplicantPage } from './ApplicantPage'
import { ApplicantsPage } from './ApplicantsPage'
import { BASE_PATH, KEY } from './api'
import { OfferPage } from './OfferPage'
import { OffersPage } from './OffersPage'
import { ParametersPage } from './ParametersPage'
import { SummaryPage } from './SummaryPage'

const only = (min: 'editor' | 'admin', page: ReactNode) => (
  <RequireDashboard dashboardKey={KEY} min={min}>
    {page}
  </RequireDashboard>
)

export default function JobsRoutes() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const section = location.pathname.slice(BASE_PATH.length).split('/')[1] || 'summary'

  return (
    <Stack>
      <PageHead title={t('jobs.title')}>
        <Tabs
          value={section}
          onChange={(value) => navigate(value === 'summary' ? BASE_PATH : `${BASE_PATH}/${value}`)}
        >
          <Tabs.List>
            <Tabs.Tab value="summary">{t('jobs.tabs.summary')}</Tabs.Tab>
            <Tabs.Tab value="offers">{t('jobs.tabs.offers')}</Tabs.Tab>
            {hasLevel(me, KEY, 'editor') && (
              <Tabs.Tab value="applicants">{t('jobs.tabs.applicants')}</Tabs.Tab>
            )}
            {hasLevel(me, KEY, 'admin') && (
              <Tabs.Tab value="parameters">{t('jobs.tabs.parameters')}</Tabs.Tab>
            )}
          </Tabs.List>
        </Tabs>
      </PageHead>
      <Routes>
        <Route index element={<SummaryPage />} />
        <Route path="offers" element={<OffersPage />} />
        <Route path="offers/:id" element={<OfferPage />} />
        <Route path="applicants" element={only('editor', <ApplicantsPage />)} />
        <Route path="applicants/:id" element={only('editor', <ApplicantPage />)} />
        <Route path="parameters" element={only('admin', <ParametersPage />)} />
        <Route path="*" element={<Navigate to={BASE_PATH} replace />} />
      </Routes>
    </Stack>
  )
}
