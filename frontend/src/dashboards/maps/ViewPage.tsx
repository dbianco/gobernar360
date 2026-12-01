import { Alert, Anchor, Stack } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router-dom'

import { ApiError } from '../../api/client'
import { errorMessage } from '../../platform/errorMessage'
import { MapLoader } from '../../platform/geo/MapLoader'
import { BASE_PATH, useView } from './api'
import { MapsPage } from './MapsPage'

/** The map as a saved view left it, reached by its link. */
export default function ViewPage() {
  const { t } = useTranslation()
  const { id = '' } = useParams()
  const view = useView(id)

  if (view.isError) {
    // Missing and private look the same, and so does this: it names nothing.
    const missing = view.error instanceof ApiError && view.error.status === 404
    return (
      <Stack>
        <Alert color={missing ? 'yellow' : 'red'}>
          {missing ? t('maps.views.notFound') : errorMessage(view.error)}
        </Alert>
        <Anchor component={Link} to={BASE_PATH}>
          {t('maps.views.back')}
        </Anchor>
      </Stack>
    )
  }
  if (!view.data) return <MapLoader />
  // Another view is another map: nothing of the last one is kept.
  return <MapsPage key={view.data.id} view={view.data} />
}
