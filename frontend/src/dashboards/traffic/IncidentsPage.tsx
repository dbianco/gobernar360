import { Alert, Anchor, Button, Group, Loader, Modal, Stack, Table, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { errorMessage } from '../../platform/errorMessage'
import { formatDate } from '../../platform/format'
import { zoneNames } from '../../platform/geo/zoneNames'
import { HelpTh } from '../../platform/HelpTh'
import { Pager } from '../../platform/Pager'
import { fitPage, usePaging } from '../../platform/paging'
import { currentYear } from '../../platform/years'
import { BASE_PATH, csv, KEY, useIncidents } from './api'
import { type Filters, IncidentFilters } from './IncidentFilters'
import { IncidentForm } from './IncidentForm'
import { INCIDENTS } from './located'
import { SeverityBadge } from './SeverityBadge'
import type { Incident } from './types'

/** The incidents of a year, the last ones first. Viewers do not learn where each one was. */
export function IncidentsPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const navigate = useNavigate()
  const [filters, setFilters] = useState<Filters>(() => ({
    q: '',
    year: currentYear(),
    kind: '',
    severity: '',
  }))
  const [creating, setCreating] = useState(false)
  const paging = usePaging('traffic.incidents')
  const incidents = useIncidents({ ...filters, limit: paging.limit, offset: paging.offset })
  fitPage(paging, incidents)
  const label = (key: string) => t(`traffic.list.${key}`)
  const help = (key: string) => t(`traffic.help.incidents.${key}`)
  // Those who may know the place are those who load them.
  const withPlace = hasLevel(me, KEY, INCIDENTS.individualLevel)
  const narrowed = filters.q || filters.kind || filters.severity

  const row = (incident: Incident) => (
    <Table.Tr key={incident.id}>
      <Table.Td>
        {withPlace ? (
          <Anchor component={Link} to={`${BASE_PATH}/incidents/${incident.id}`}>
            {formatDate(incident.date)}
          </Anchor>
        ) : (
          formatDate(incident.date)
        )}
      </Table.Td>
      <Table.Td>{incident.time ?? t('app.none')}</Table.Td>
      <Table.Td>{t(`traffic.kinds.${incident.kind}`)}</Table.Td>
      <Table.Td>
        <SeverityBadge severity={incident.severity} />
      </Table.Td>
      <Table.Td ta="right">{incident.injured}</Table.Td>
      <Table.Td ta="right">{incident.killed}</Table.Td>
      <Table.Td>
        {incident.vehicles.map((kind) => t(`traffic.vehicles.${kind}`)).join(', ') || t('app.none')}
      </Table.Td>
      {withPlace && (
        <>
          <Table.Td>{incident.address || t('app.none')}</Table.Td>
          <Table.Td>{zoneNames(incident.zones ?? [], t('app.none'))}</Table.Td>
        </>
      )}
    </Table.Tr>
  )

  return (
    <Stack>
      <Group justify="space-between" align="flex-end">
        <IncidentFilters
          value={filters}
          withPlace={withPlace}
          onChange={(changes) => {
            setFilters((current) => ({ ...current, ...changes }))
            paging.restart()
          }}
        >
          <Anchor href={csv('incidents', filters.year)}>{label('download')}</Anchor>
        </IncidentFilters>
        {withPlace && <Button onClick={() => setCreating(true)}>{label('create')}</Button>}
      </Group>
      {!withPlace && (
        <Text size="sm" c="dimmed">
          {t('traffic.reservedHint')}
        </Text>
      )}
      {incidents.isLoading && <Loader aria-label={t('app.loading')} />}
      {incidents.isError && <Alert color="red">{errorMessage(incidents.error)}</Alert>}
      {incidents.data?.total === 0 && (
        <Text c="dimmed">{narrowed ? t('app.noMatches') : label('empty')}</Text>
      )}
      {incidents.data && incidents.data.items.length > 0 && (
        <Table.ScrollContainer minWidth={withPlace ? 980 : 720}>
          <Table highlightOnHover aria-label={label('tableLabel')}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={help('date')}>{label('date')}</HelpTh>
                <HelpTh help={help('time')}>{label('time')}</HelpTh>
                <HelpTh help={help('kind')}>{label('kind')}</HelpTh>
                <HelpTh help={help('severity')}>{label('severity')}</HelpTh>
                <HelpTh help={help('injured')} ta="right">
                  {label('injured')}
                </HelpTh>
                <HelpTh help={help('killed')} ta="right">
                  {label('killed')}
                </HelpTh>
                <HelpTh help={help('vehicles')}>{label('vehicles')}</HelpTh>
                {withPlace && (
                  <>
                    <HelpTh help={help('address')}>{label('address')}</HelpTh>
                    <HelpTh help={help('zones')}>{t('geo.zone')}</HelpTh>
                  </>
                )}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>{incidents.data.items.map(row)}</Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {incidents.data && <Pager {...paging.pager(incidents.data.total)} />}
      <Modal
        opened={creating}
        onClose={() => setCreating(false)}
        title={label('create')}
        size="lg"
      >
        {creating && (
          <IncidentForm
            onDone={(saved) => {
              setCreating(false)
              // To its own page, where its place is marked on the map.
              if (saved) navigate(`${BASE_PATH}/incidents/${saved.id}`)
            }}
          />
        )}
      </Modal>
    </Stack>
  )
}
