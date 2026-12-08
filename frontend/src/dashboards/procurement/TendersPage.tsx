import { Alert, Anchor, Badge, Button, Group, Loader, NativeSelect, Stack, Table, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import { downloadUrl } from '../../api/client'
import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { errorMessage } from '../../platform/errorMessage'
import { formatMoney } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { Pager } from '../../platform/Pager'
import { fitPage, usePaging } from '../../platform/paging'
import { SearchInput } from '../../platform/SearchInput'
import { currentYear } from '../../platform/years'
import { BASE, BASE_PATH, KEY, useTenders } from './api'
import { StateBadge } from './Badges'
import { DirectPurchaseForm } from './DirectPurchaseForm'
import { closingText } from './format'
import { PartyNames } from '../../platform/parties/PartyName'
import { TenderForm } from './TenderForm'
import { CATEGORIES, METHODS, STATUSES, type Tender } from './types'

const YEARS_BACK = 10
const FILTERS = ['year', 'status', 'method', 'category'] as const

/** Every purchase, found by what it is. The filters are in the address, so they can be linked. */
export function TendersPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [q, setQuery] = useState('')
  const [open, setOpen] = useState<'tender' | 'direct' | null>(null)
  const paging = usePaging('procurement.tenders')
  const filters = Object.fromEntries(FILTERS.map((name) => [name, params.get(name) ?? '']))
  const tenders = useTenders({ ...filters, q, limit: paging.limit, offset: paging.offset })
  fitPage(paging, tenders)
  const canEdit = hasLevel(me, KEY, 'editor')
  const label = (key: string, options = {}) => t(`procurement.list.${key}`, options)
  const help = (key: string) => t(`procurement.help.list.${key}`)
  const filtered = q !== '' || Object.values(filters).some(Boolean)

  function filter(name: string, value: string) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (value) next.set(name, value)
        else next.delete(name)
        return next
      },
      { replace: true },
    )
    paging.restart()
  }

  function close(saved?: Tender) {
    setOpen(null)
    if (saved) void navigate(`${BASE_PATH}/tenders/${saved.id}`)
  }

  const options = {
    year: Array.from({ length: YEARS_BACK + 2 }, (_, index) => {
      const year = String(currentYear() + 1 - index)
      return { value: year, label: year }
    }),
    status: STATUSES.map((value) => ({ value, label: t(`procurement.statuses.tender.${value}`) })),
    method: METHODS.map((value) => ({ value, label: t(`procurement.methods.${value}`) })),
    category: CATEGORIES.map((value) => ({ value, label: t(`procurement.categories.${value}`) })),
  }

  return (
    <Stack>
      <Group justify="space-between" align="flex-end">
        <Group align="flex-end">
          <SearchInput
            value={q}
            onChange={(value) => {
              setQuery(value)
              paging.restart()
            }}
            placeholder={label('searchHint')}
          />
          {FILTERS.map((name) => (
            <NativeSelect
              key={name}
              label={label(name)}
              value={filters[name]}
              data={[{ value: '', label: label('every') }, ...options[name]]}
              onChange={(event) => filter(name, event.currentTarget.value)}
            />
          ))}
        </Group>
        {canEdit && (
          <Group gap="xs">
            <Button onClick={() => setOpen('tender')}>{label('create')}</Button>
            <Button variant="default" onClick={() => setOpen('direct')}>
              {label('createDirect')}
            </Button>
          </Group>
        )}
      </Group>
      {tenders.isLoading && <Loader aria-label={t('app.loading')} />}
      {tenders.isError && <Alert color="red">{errorMessage(tenders.error)}</Alert>}
      {tenders.data?.total === 0 && (
        <Text c="dimmed">{label(filtered ? 'nothingFound' : 'empty')}</Text>
      )}
      {tenders.data && tenders.data.items.length > 0 && (
        <>
          <Table.ScrollContainer minWidth={980}>
            <Table highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <HelpTh help={help('number')}>{label('number')}</HelpTh>
                  <HelpTh help={help('title')}>{label('title')}</HelpTh>
                  <HelpTh help={help('method')}>{label('method')}</HelpTh>
                  <HelpTh help={help('status')}>{label('status')}</HelpTh>
                  <HelpTh help={help('closes')}>{label('closes')}</HelpTh>
                  <HelpTh help={help('value')} ta="right">
                    {label('value')}
                  </HelpTh>
                  <HelpTh help={help('awarded')} ta="right">
                    {label('awarded')}
                  </HelpTh>
                  <HelpTh help={help('supplier')}>{label('supplier')}</HelpTh>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {tenders.data.items.map((row) => (
                  <Table.Tr key={row.id}>
                    <Table.Td>{row.number}</Table.Td>
                    <Table.Td>
                      <Anchor component={Link} to={`${BASE_PATH}/tenders/${row.id}`}>
                        {row.title}
                      </Anchor>
                      <Text size="xs" c="dimmed">
                        {[row.reference, row.year].filter(Boolean).join(' · ')}
                      </Text>
                    </Table.Td>
                    <Table.Td>
                      {row.method_details || t(`procurement.methods.${row.method}`)}
                    </Table.Td>
                    <Table.Td>
                      <StateBadge of="tender" status={row.status} />
                    </Table.Td>
                    <Table.Td>
                      <Group gap={4} wrap="nowrap">
                        {row.closes_on ? closingText(row) : t('app.none')}
                        {row.receiving && (
                          <Badge variant="outline" color="cyan" miw="max-content">
                            {label('receiving')}
                          </Badge>
                        )}
                      </Group>
                    </Table.Td>
                    <Table.Td ta="right">{formatMoney(row.value, row.currency)}</Table.Td>
                    <Table.Td ta="right">{formatMoney(row.awarded, row.currency)}</Table.Td>
                    <Table.Td>
                      <PartyNames parties={row.suppliers} />
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
          <Anchor href={downloadUrl(`${BASE}/export/tenders.csv`, { ...filters, q })}>
            {label('download')}
          </Anchor>
        </>
      )}
      {tenders.data && <Pager {...paging.pager(tenders.data.total)} />}
      {open === 'tender' && <TenderForm onDone={close} />}
      {open === 'direct' && <DirectPurchaseForm onDone={close} />}
    </Stack>
  )
}
