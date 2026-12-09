import { Alert, Anchor, Button, NativeSelect, Stack, Table, Text } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { useConfirm } from '../../platform/confirmContext'
import { formatDate } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { BASE_PATH, done, send, useAction } from './api'
import { APPLICATION_STATES, type Application } from './types'

/** Who applied to an offer, or what somebody applied to, and how each one went. */
export function ApplicationsTable(props: { rows: Application[]; of: 'offer' | 'applicant' }) {
  const { t } = useTranslation()
  const action = useAction()
  const confirm = useConfirm()
  const ofOffer = props.of === 'offer'
  const label = (key: string, options = {}) => t(`jobs.applications.${key}`, options)
  const help = (key: string) => t(`jobs.help.applications.${key}`)
  const nameOf = (row: Application) => (ofOffer ? row.applicant.person.full_name : row.offer.title)

  async function remove(row: Application) {
    const sure = await confirm({
      message: label('deleteConfirm', { name: nameOf(row) }),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (sure) await action.run(() => done('DELETE', `/applications/${row.id}`))
  }

  return (
    <Stack gap="xs">
      {action.error && <Alert color="red">{action.error}</Alert>}
      <Table.ScrollContainer minWidth={ofOffer ? 780 : 620}>
        <Table aria-label={label(ofOffer ? 'ofOffer' : 'ofApplicant')}>
          <Table.Thead>
            <Table.Tr>
              <HelpTh help={help(ofOffer ? 'person' : 'offer')}>
                {label(ofOffer ? 'person' : 'offer')}
              </HelpTh>
              {ofOffer && <HelpTh help={help('profile')}>{label('profile')}</HelpTh>}
              <HelpTh help={help('appliedOn')}>{label('appliedOn')}</HelpTh>
              <HelpTh help={help('state')}>{label('state')}</HelpTh>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {props.rows.map((row) => (
              <Table.Tr key={row.id}>
                <Table.Td>
                  <Anchor
                    component={Link}
                    to={
                      ofOffer
                        ? `${BASE_PATH}/applicants/${row.applicant.id}`
                        : `${BASE_PATH}/offers/${row.offer.id}`
                    }
                  >
                    {nameOf(row)}
                  </Anchor>
                  {ofOffer && row.applicant.person.phone && (
                    <Text size="sm" c="dimmed">
                      {row.applicant.person.phone}
                    </Text>
                  )}
                </Table.Td>
                {ofOffer && <Table.Td>{row.applicant.profile || t('app.none')}</Table.Td>}
                <Table.Td>{formatDate(row.applied_on)}</Table.Td>
                <Table.Td>
                  <NativeSelect
                    aria-label={label('stateOf', { name: nameOf(row) })}
                    size="sm"
                    value={row.state}
                    onChange={(event) => {
                      const state = event.currentTarget.value
                      void action.run(() => send('PATCH', `/applications/${row.id}`, { state }))
                    }}
                    data={APPLICATION_STATES.map((state) => ({
                      value: state,
                      label: t(`jobs.applicationStates.${state}`),
                    }))}
                  />
                  {row.state !== 'applied' && (
                    <Text size="xs" c="dimmed" mt={2}>
                      {label('since', { date: formatDate(row.state_on) })}
                    </Text>
                  )}
                </Table.Td>
                <Table.Td ta="right">
                  <Button
                    size="compact-sm"
                    variant="subtle"
                    color="red"
                    aria-label={label('deleteNamed', { name: nameOf(row) })}
                    onClick={() => void remove(row)}
                  >
                    {t('app.delete')}
                  </Button>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Stack>
  )
}
