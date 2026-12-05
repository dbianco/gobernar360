import { Alert, Button, Stack, Table, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { formatDate, formatDateTime, formatMoney } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { Pager } from '../../platform/Pager'
import { usePaging } from '../../platform/paging'
import { useLineHistory } from './api'
import type { Line, LineChange, LineEvent } from './types'

/** A year's execution is two dozen values: they are there, and not all at once. */
const SHOWN = 4

function Changes({ event, line }: { event: LineEvent; line: Line }) {
  const { t } = useTranslation()
  const [all, setAll] = useState(false)
  const label = (key: string, options = {}) => t(`budget.history.${key}`, options)
  const money = (value: string) => formatMoney(value, line.currency, 2)

  function what({ field, detail }: LineChange): string {
    if (field === 'category') return detail
    if (detail) {
      return t('budget.line.phaseOf', {
        phase: t(`budget.phases.${field}`),
        month: t(`status.months.${detail}`).toLowerCase(),
      })
    }
    return label(`fields.${field === 'approved' && line.kind === 'resource' ? 'estimatedYear' : field}`)
  }

  function value({ field }: LineChange, text: string | null): string {
    if (text === null) return label('nothing')
    if (field === 'modification') {
      const [date, amount, reference] = text.split(' | ')
      return [formatDate(date), money(amount), reference].filter(Boolean).join(', ')
    }
    return ['code', 'name', 'category'].includes(field) ? text : money(text)
  }

  const hidden = event.changes.length - SHOWN
  const shown = all || hidden <= 1 ? event.changes : event.changes.slice(0, SHOWN)
  return (
    <>
      {event.created && (
        <Text size="sm" fw={600}>
          {label('created')}
        </Text>
      )}
      {shown.map((change) => (
        <Text key={`${change.field} ${change.detail}`} size="sm">
          {label(event.created ? 'began' : 'change', {
            what: what(change),
            before: value(change, change.before),
            after: value(change, change.after),
          })}
        </Text>
      ))}
      {hidden > 1 && (
        <Button variant="subtle" size="compact-xs" onClick={() => setAll(!all)}>
          {all ? label('less') : label('more', { count: hidden })}
        </Button>
      )}
      {event.reason && (
        <Text size="sm" fs="italic" style={{ overflowWrap: 'anywhere' }}>
          {label('reason', { reason: event.reason })}
        </Text>
      )}
    </>
  )
}

/** Who changed the line, when, how, and each value before and after. */
export function HistoryPanel({ line }: { line: Line }) {
  const { t } = useTranslation()
  const paging = usePaging('budget.history')
  const events = useLineHistory(line.id, { limit: paging.limit, offset: paging.offset })
  const label = (key: string, options = {}) => t(`budget.history.${key}`, options)

  return (
    <Stack gap="xs" component="section" aria-label={label('title')}>
      <Title order={4}>{label('title')}</Title>
      <Text size="sm" c="dimmed">
        {label('hint')}
      </Text>
      {events.isError && <Alert color="red">{errorMessage(events.error)}</Alert>}
      {events.data?.total === 0 && <Text>{label('empty')}</Text>}
      {events.data && events.data.items.length > 0 && (
        <Table.ScrollContainer minWidth={640}>
          <Table verticalSpacing="xs">
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={t('budget.help.history.when')}>{label('when')}</HelpTh>
                <HelpTh help={t('budget.help.history.who')}>{label('who')}</HelpTh>
                <HelpTh help={t('budget.help.history.how')}>{label('how')}</HelpTh>
                <HelpTh help={t('budget.help.history.what')}>{label('what')}</HelpTh>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {events.data.items.map((event) => (
                <Table.Tr key={event.id} style={{ verticalAlign: 'top' }}>
                  <Table.Td>{formatDateTime(event.happened_at)}</Table.Td>
                  <Table.Td>{event.author || t('app.none')}</Table.Td>
                  <Table.Td>{label(`sources.${event.source}`, { file: event.file_name })}</Table.Td>
                  <Table.Td>
                    <Changes event={event} line={line} />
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
