import { Alert, Anchor, Button, Group, Loader, Modal, Paper, SimpleGrid, Stack, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { useConfirm } from '../../platform/confirmContext'
import { errorMessage } from '../../platform/errorMessage'
import { Field } from '../../platform/Field'
import { formatDate } from '../../platform/format'
import { LocationPanel } from '../../platform/geo/LocationPanel'
import { BASE_PATH, send, useAction, useIncident } from './api'
import { IncidentForm } from './IncidentForm'
import { INCIDENTS } from './located'
import { SeverityBadge } from './SeverityBadge'

const LIST = `${BASE_PATH}/incidents`

/** One incident: what happened, where, and what was written about it. For those who load them. */
export function IncidentPage() {
  const { t } = useTranslation()
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const incident = useIncident(id)
  const action = useAction()
  const confirm = useConfirm()
  const [editing, setEditing] = useState(false)
  const label = (key: string) => t(`traffic.detail.${key}`)
  const data = incident.data

  async function remove() {
    const sure = await confirm({
      message: label('deleteConfirm'),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (!sure) return
    const deleted = await action.run(async () => {
      await send('DELETE', `/incidents/${id}`)
      return true
    })
    if (deleted) navigate(LIST)
  }

  return (
    <Stack>
      <Anchor component={Link} to={LIST}>
        {label('back')}
      </Anchor>
      {incident.isLoading && <Loader aria-label={t('app.loading')} />}
      {incident.isError && <Alert color="red">{errorMessage(incident.error)}</Alert>}
      {action.error && <Alert color="red">{action.error}</Alert>}
      {data && (
        <>
          <Group justify="space-between" align="flex-start">
            <Group>
              <Title order={3}>
                {t(`traffic.kinds.${data.kind}`)} · {formatDate(data.date)}
              </Title>
              <SeverityBadge severity={data.severity} />
            </Group>
            <Group gap="xs">
              <Button variant="default" onClick={() => setEditing(true)}>
                {t('app.edit')}
              </Button>
              <Button variant="subtle" color="red" onClick={() => void remove()}>
                {t('app.delete')}
              </Button>
            </Group>
          </Group>
          <Paper withBorder p="md">
            <Stack>
              <SimpleGrid cols={{ base: 2, sm: 4 }}>
                <Field label={label('time')}>{data.time}</Field>
                <Field label={label('injured')}>{String(data.injured)}</Field>
                <Field label={label('killed')}>{String(data.killed)}</Field>
                <Field label={label('vehicles')}>
                  {data.vehicles.map((kind) => t(`traffic.vehicles.${kind}`)).join(', ')}
                </Field>
              </SimpleGrid>
              <Field label={label('address')}>{data.address}</Field>
              <Field label={label('circumstances')}>{data.circumstances}</Field>
            </Stack>
          </Paper>
          <LocationPanel key={data.id} kind={INCIDENTS} recordId={data.id} canEdit />
          <Modal
            opened={editing}
            onClose={() => setEditing(false)}
            title={label('editTitle')}
            size="lg"
          >
            {editing && <IncidentForm incident={data} onDone={() => setEditing(false)} />}
          </Modal>
        </>
      )}
    </Stack>
  )
}
