import { Alert, Stack, Table, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { formatDate, formatDateTime, formatMoney } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { Pager } from '../../platform/Pager'
import { usePaging } from '../../platform/paging'
import { useHistory } from './api'
import { PartyName } from '../../platform/parties/PartyName'
import type { EventChange, Tender, TenderEvent } from './types'

const AMOUNTS = ['value', 'amount']
const DATES = ['opens_on', 'closes_on', 'received_on', 'signed_on', 'starts_on', 'ends_on', 'due_on', 'met_on', 'date']
const CODES: Record<string, string> = { method: 'methods', category: 'categories' }
const LINKS = ['budget_line', 'project']

function Event({ event, currency }: { event: TenderEvent; currency: string }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`procurement.history.${key}`, options)

  function value({ field }: EventChange, text: string | null): string {
    if (text === null) return label('nothing')
    if (AMOUNTS.includes(field)) return formatMoney(text, currency, 2)
    if (DATES.includes(field)) return formatDate(text)
    if (field === 'status') return t(`procurement.statuses.${event.target}.${text}`)
    return CODES[field] ? t(`procurement.${CODES[field]}.${text}`) : text
  }

  function what(change: EventChange): string {
    const field = label(`fields.${change.field}`)
    // What it is linked to is told by its own dashboard, to whoever may know it.
    if (LINKS.includes(change.field)) return label('linkChanged', { field })
    const parts = {
      field,
      before: value(change, change.before),
      after: value(change, change.after),
    }
    if (event.action === 'created') return label('began', parts)
    return label(event.action === 'deleted' ? 'was' : 'change', parts)
  }

  return (
    <>
      <Text size="sm" fw={600}>
        {label(`what.${event.target}.${event.action}`)}
        {event.label && `: ${event.label}`}
      </Text>
      {event.party && (
        <Text size="sm" component="div">
          <PartyName party={event.party} />
        </Text>
      )}
      {event.status && event.date && (
        <Text size="sm">
          {label('state', {
            state: t(`procurement.statuses.${event.target}.${event.status}`),
            date: formatDate(event.date),
          })}
        </Text>
      )}
      {event.changes.map((change) => (
        <Text key={change.field} size="sm" style={{ overflowWrap: 'anywhere' }} lineClamp={4}>
          {what(change)}
        </Text>
      ))}
      {event.reason && (
        <Text size="sm" fs="italic" style={{ overflowWrap: 'anywhere' }}>
          {label('reason', { reason: event.reason })}
        </Text>
      )}
    </>
  )
}

/** Who did what in the purchase, when and why. Whoever only reads gets its states. */
export function HistoryPanel({ tender, canEdit }: { tender: Tender; canEdit: boolean }) {
  const { t } = useTranslation()
  const paging = usePaging('procurement.history')
  const events = useHistory(tender.id, { limit: paging.limit, offset: paging.offset })
  const label = (key: string) => t(`procurement.history.${key}`)
  const help = (key: string) => t(`procurement.help.history.${key}`)

  return (
    <Stack gap="xs" component="section" aria-label={label('title')}>
      <Title order={4}>{label('title')}</Title>
      <Text size="sm" c="dimmed">
        {label(canEdit ? 'hint' : 'hintViewer')}
      </Text>
      {events.isError && <Alert color="red">{errorMessage(events.error)}</Alert>}
      {events.data && events.data.items.length > 0 && (
        <Table.ScrollContainer minWidth={560}>
          <Table verticalSpacing="xs">
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={help('when')}>{label('when')}</HelpTh>
                <HelpTh help={help('who')}>{label('who')}</HelpTh>
                <HelpTh help={help('what')}>{label('whatColumn')}</HelpTh>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {events.data.items.map((event) => (
                <Table.Tr key={event.id} style={{ verticalAlign: 'top' }}>
                  <Table.Td>{formatDateTime(event.happened_at)}</Table.Td>
                  <Table.Td>{event.author || t('app.none')}</Table.Td>
                  <Table.Td>
                    <Event event={event} currency={tender.currency} />
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {events.data && <Pager {...paging.pager(events.data.total)} />}
    </Stack>
  )
}
