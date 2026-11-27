import { Stack, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes } from 'react-router-dom'

import { BASE_PATH } from './api'
import { MapsPage } from './MapsPage'
import ViewPage from './ViewPage'

export default function MapsRoutes() {
  const { t } = useTranslation()

  return (
    <Stack>
      <Title order={2}>{t('maps.title')}</Title>
      <Routes>
        <Route index element={<MapsPage />} />
        <Route path="v/:id" element={<ViewPage />} />
        <Route path="*" element={<Navigate to={BASE_PATH} replace />} />
      </Routes>
    </Stack>
  )
}
