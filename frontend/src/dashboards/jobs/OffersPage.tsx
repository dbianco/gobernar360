import { Alert, Anchor, Button, Group, Loader, Modal, NativeSelect, Stack, Table, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { errorMessage } from '../../platform/errorMessage'
import { formatDate } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { Pager } from '../../platform/Pager'
import { fitPage, usePaging } from '../../platform/paging'
import { PartyName } from '../../platform/parties/PartyName'
import { SearchInput } from '../../platform/SearchInput'
import { BASE_PATH, KEY, useOffers } from './api'
import { OfferBadge } from './OfferBadge'
import { OfferForm } from './OfferForm'
import { OFFER_STATES } from './types'

/** The jobs offered. At first, those somebody can still apply to. */
export function OffersPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const navigate = useNavigate()
  const [filters, setFilters] = useState({ q: '', state: 'open' })
  const [creating, setCreating] = useState(false)
  const paging = usePaging('jobs.offers')
  const offers = useOffers({ ...filters, limit: paging.limit, offset: paging.offset })
  fitPage(paging, offers)
  const label = (key: string) => t(`jobs.offers.${key}`)
  const help = (key: string) => t(`jobs.help.offers.${key}`)
  const change = (changes: Partial<typeof filters>) => {
    setFilters((current) => ({ ...current, ...changes }))
    paging.restart()
  }

  return (
    <Stack>
      <Group justify="space-between" align="flex-end">
        <Group align="flex-end">
          <SearchInput
            value={filters.q}
            onChange={(q) => change({ q })}
            placeholder={label('searchHint')}
          />
          <NativeSelect
            label={label('state')}
            value={filters.state}
            onChange={(event) => change({ state: event.currentTarget.value })}
            data={[
              { value: '', label: label('allStates') },
              ...OFFER_STATES.map((state) => ({ value: state, label: t(`jobs.offerStates.${state}`) })),
            ]}
          />
        </Group>
        {hasLevel(me, KEY, 'editor') && (
          <Button onClick={() => setCreating(true)}>{label('create')}</Button>
        )}
      </Group>
      {offers.isLoading && <Loader aria-label={t('app.loading')} />}
      {offers.isError && <Alert color="red">{errorMessage(offers.error)}</Alert>}
      {offers.data?.total === 0 && (
        <Text c="dimmed">{label(filters.q || filters.state !== 'open' ? 'noMatches' : 'empty')}</Text>
      )}
      {offers.data && offers.data.items.length > 0 && (
        <Table.ScrollContainer minWidth={860}>
          <Table highlightOnHover aria-label={label('tableLabel')}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={help('title')}>{label('title')}</HelpTh>
                <HelpTh help={help('employer')}>{label('employer')}</HelpTh>
                <HelpTh help={help('state')}>{label('state')}</HelpTh>
                <HelpTh help={help('closesOn')}>{label('closesOn')}</HelpTh>
                <HelpTh help={help('openings')} ta="right">
                  {label('openings')}
                </HelpTh>
                <HelpTh help={help('applications')} ta="right">
                  {label('applications')}
                </HelpTh>
                <HelpTh help={help('hired')} ta="right">
                  {label('hired')}
                </HelpTh>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {offers.data.items.map((offer) => (
                <Table.Tr key={offer.id}>
                  <Table.Td>
                    <Anchor component={Link} to={`${BASE_PATH}/offers/${offer.id}`}>
                      {offer.title}
                    </Anchor>
                  </Table.Td>
                  <Table.Td>
                    <PartyName party={offer.employer} />
                  </Table.Td>
                  <Table.Td>
                    <OfferBadge state={offer.state} />
                  </Table.Td>
                  <Table.Td>{formatDate(offer.closes_on)}</Table.Td>
                  <Table.Td ta="right">{offer.openings}</Table.Td>
                  <Table.Td ta="right">{offer.applications.total}</Table.Td>
                  <Table.Td ta="right">{offer.applications.hired}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {offers.data && <Pager {...paging.pager(offers.data.total)} />}
      <Modal opened={creating} onClose={() => setCreating(false)} title={label('create')} size="lg">
        {creating && (
          <OfferForm
            onDone={(saved) => {
              setCreating(false)
              if (saved) navigate(`${BASE_PATH}/offers/${saved.id}`)
            }}
          />
        )}
      </Modal>
    </Stack>
  )
}
