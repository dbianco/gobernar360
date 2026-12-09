import { Alert, Anchor, Button, Group, Loader, Modal, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { useConfirm } from '../../platform/confirmContext'
import { errorMessage } from '../../platform/errorMessage'
import { Field } from '../../platform/Field'
import { formatDate } from '../../platform/format'
import { PartyName } from '../../platform/parties/PartyName'
import { AddApplicant } from './AddApplicant'
import { BASE_PATH, done, KEY, send, useAction, useApplicationsOf, useOffer } from './api'
import { ApplicationsTable } from './ApplicationsTable'
import { OfferBadge } from './OfferBadge'
import { OfferForm } from './OfferForm'
import type { Offer } from './types'

const LIST = `${BASE_PATH}/offers`

/** Who applied. Only those who load them see this. */
function Applications({ offer }: { offer: Offer }) {
  const { t } = useTranslation()
  const applications = useApplicationsOf('offers', offer.id)
  const [adding, setAdding] = useState(false)
  const label = (key: string) => t(`jobs.offer.${key}`)
  const takes = offer.state === 'open' || offer.state === 'expired'
  const rows = applications.data ?? []
  return (
    <Stack gap="sm" component="section" aria-label={label('applications')}>
      <Group justify="space-between">
        <Title order={4}>{label('applications')}</Title>
        {takes && !adding && <Button onClick={() => setAdding(true)}>{label('addApplicant')}</Button>}
      </Group>
      {adding && takes && (
        <AddApplicant
          offerId={offer.id}
          applied={new Set(rows.map((row) => row.applicant.id))}
          onClose={() => setAdding(false)}
        />
      )}
      {applications.isLoading && <Loader aria-label={t('app.loading')} />}
      {applications.isError && <Alert color="red">{errorMessage(applications.error)}</Alert>}
      {applications.data?.length === 0 && <Text c="dimmed">{label('nobody')}</Text>}
      {rows.length > 0 && <ApplicationsTable rows={rows} of="offer" />}
    </Stack>
  )
}

/** One job: what it is, who offers it, how it is going and, for those who load them, who applied. */
export function OfferPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const offer = useOffer(id)
  const action = useAction()
  const confirm = useConfirm()
  const [editing, setEditing] = useState(false)
  const canEdit = hasLevel(me, KEY, 'editor')
  const label = (key: string, options = {}) => t(`jobs.offer.${key}`, options)
  const data = offer.data
  const move = (state: string) => void action.run(() => send('PATCH', `/offers/${id}`, { state }))

  async function remove() {
    const sure = await confirm({
      message: label('deleteConfirm'),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (sure && (await action.run(() => done('DELETE', `/offers/${id}`)))) navigate(LIST)
  }

  return (
    <Stack>
      <Anchor component={Link} to={LIST}>
        {label('back')}
      </Anchor>
      {offer.isLoading && <Loader aria-label={t('app.loading')} />}
      {offer.isError && <Alert color="red">{errorMessage(offer.error)}</Alert>}
      {action.error && <Alert color="red">{action.error}</Alert>}
      {data && (
        <>
          <Group justify="space-between" align="flex-start">
            <Group>
              <Title order={3}>{data.title}</Title>
              <OfferBadge state={data.state} />
            </Group>
            {canEdit && (
              <Group gap="xs">
                {data.ended_on === null ? (
                  <>
                    <Button onClick={() => move('filled')}>{label('fill')}</Button>
                    <Button variant="default" onClick={() => move('closed')}>
                      {label('close')}
                    </Button>
                  </>
                ) : (
                  <Button variant="default" onClick={() => move('open')}>
                    {label('reopen')}
                  </Button>
                )}
                <Button variant="default" onClick={() => setEditing(true)}>
                  {t('app.edit')}
                </Button>
                {/* One with applicants is closed, and still counts. */}
                {data.applications.total === 0 && (
                  <Button variant="subtle" color="red" onClick={() => void remove()}>
                    {t('app.delete')}
                  </Button>
                )}
              </Group>
            )}
          </Group>
          {data.state === 'expired' && canEdit && <Alert color="yellow">{label('expired')}</Alert>}
          <Paper withBorder p="md">
            <Stack>
              <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }}>
                <div>
                  <Text size="xs" c="dimmed">
                    {label('employer')}
                  </Text>
                  <PartyName party={data.employer} />
                </div>
                <Field label={label('openings')}>
                  {label('hiredOf', { hired: data.applications.hired, count: data.openings })}
                </Field>
                <Field label={label('openedOn')}>{formatDate(data.opened_on)}</Field>
                <Field label={label(data.ended_on ? 'endedOn' : 'closesOn')}>
                  {formatDate(data.ended_on ?? data.closes_on)}
                </Field>
              </SimpleGrid>
              <Field label={label('requirements')}>{data.requirements}</Field>
              <Field label={label('description')}>{data.description}</Field>
            </Stack>
          </Paper>
          {canEdit ? (
            <Applications offer={data} />
          ) : (
            <Text>
              {label('counts', {
                count: data.applications.total,
                called: data.applications.called,
                hired: data.applications.hired,
              })}
            </Text>
          )}
          <Modal opened={editing} onClose={() => setEditing(false)} title={label('editTitle')} size="lg">
            {editing && <OfferForm offer={data} onDone={() => setEditing(false)} />}
          </Modal>
        </>
      )}
    </Stack>
  )
}
