import { Alert, Loader, Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { EditableList } from '../../platform/EditableList'
import { errorMessage } from '../../platform/errorMessage'
import { IndicatorTargets } from '../../platform/indicators/IndicatorTargets'
import { KEY, send, useAction, useInfractions } from './api'

/** The kinds of infraction fines are counted by, and the targets. */
export function ParametersPage() {
  const { t } = useTranslation()
  const infractions = useInfractions()
  const action = useAction()
  const label = (key: string) => t(`traffic.parameters.${key}`)
  const path = (id: string) => `/infractions/${id}`

  return (
    <Stack>
      <Title order={3}>{label('infractions')}</Title>
      <Text size="sm" c="dimmed">
        {label('infractionsHint')}
      </Text>
      {action.error && <Alert color="red">{action.error}</Alert>}
      {infractions.isLoading && <Loader aria-label={t('app.loading')} />}
      {infractions.isError && <Alert color="red">{errorMessage(infractions.error)}</Alert>}
      {infractions.data && (
        <EditableList
          items={infractions.data}
          addLabel={label('addInfraction')}
          onAdd={(name) => action.run(() => send('POST', '/infractions', { name }))}
          onRename={(item, name) => action.run(() => send('PATCH', path(item.id), { name }))}
          onDelete={(item) => action.run(() => send('DELETE', path(item.id)))}
        />
      )}
      <IndicatorTargets dashboardKey={KEY} />
    </Stack>
  )
}
