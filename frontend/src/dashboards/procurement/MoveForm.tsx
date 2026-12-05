import { Alert, NativeSelect, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { DateField } from '../../platform/DateField'
import { todayIso } from '../../platform/format'
import { EntryForm, ReasonField } from './EntryForm'
import { blockedMove, moveLabelKey } from './format'
import type { Status, Tender } from './types'

/** Changes the state of a purchase, as of a day that may be past. */
export function MoveForm({ tender, onDone }: { tender: Tender; onDone: () => void }) {
  const { t } = useTranslation()
  const [to, setTo] = useState<Status>(tender.moves[0])
  const [date, setDate] = useState(todayIso)
  const [reason, setReason] = useState('')
  const label = (key: string, options = {}) => t(`procurement.moves.${key}`, options)
  const blocked = blockedMove(tender, to)
  const name = (status: Status) => label(`to.${moveLabelKey(tender.status, status)}`)

  return (
    <EntryForm
      title={label('title')}
      path={`/tenders/${tender.id}/moves`}
      body={() => ({ status: to, date, reason })}
      submitLabel={name(to)}
      disabled={blocked !== null}
      onDone={() => onDone()}
    >
      <NativeSelect
        label={label('what')}
        value={to}
        data={tender.moves.map((status) => ({ value: status, label: name(status) }))}
        onChange={(event) => setTo(event.currentTarget.value as Status)}
      />
      <Text size="sm" c="dimmed">
        {label(`hints.${moveLabelKey(tender.status, to)}`)}
      </Text>
      {blocked && <Alert color="yellow">{label(`blocked.${blocked}`)}</Alert>}
      <DateField
        label={label('date')}
        required
        // When it was loaded says nothing about when it began.
        min={tender.status === 'planning' ? null : tender.status_since}
        max={todayIso()}
        value={date}
        onChange={setDate}
      />
      <ReasonField value={reason} onChange={setReason} />
    </EntryForm>
  )
}
