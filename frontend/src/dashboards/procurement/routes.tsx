import { Stack, Tabs } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { PageHead } from '../../platform/PageHead'
import { RequireDashboard } from '../../platform/RequireDashboard'
import type { AccessLevel } from '../../platform/types'
import { BASE_PATH, KEY } from './api'
import { ParametersPage } from './ParametersPage'
import { SummaryPage } from './SummaryPage'
import { TenderPage } from './TenderPage'
import { TendersPage } from './TendersPage'

const SECTIONS: { key: string; min: AccessLevel }[] = [
  { key: 'summary', min: 'viewer' },
  { key: 'tenders', min: 'viewer' },
  { key: 'parameters', min: 'admin' },
]

export default function ProcurementRoutes() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const section = location.pathname.slice(BASE_PATH.length).split('/')[1] || 'summary'

  return (
    <Stack>
      <PageHead title={t('procurement.title')}>
        <Tabs
          value={section}
          onChange={(value) => navigate(value === 'summary' ? BASE_PATH : `${BASE_PATH}/${value}`)}
        >
          <Tabs.List>
            {SECTIONS.filter(({ min }) => hasLevel(me, KEY, min)).map(({ key }) => (
              <Tabs.Tab key={key} value={key}>
                {t(`procurement.tabs.${key}`)}
              </Tabs.Tab>
            ))}
          </Tabs.List>
        </Tabs>
      </PageHead>
      <Routes>
        <Route index element={<SummaryPage />} />
        <Route path="tenders" element={<TendersPage />} />
        <Route path="tenders/:id" element={<TenderPage />} />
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
