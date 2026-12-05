import { SimpleGrid, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { DateField } from '../../platform/DateField'
import { todayIso } from '../../platform/format'
import { MoneyInput } from '../../platform/money/MoneyInput'
import type { SubjectRef } from '../../platform/subjects/types'
import { EntryForm } from './EntryForm'
import { typedAmount } from './format'
import { PartySelect } from './PartySelect'
import { MethodFields, WhatFields, WhyFields } from './ProcessFields'
import { processValues, useLinks } from './processValues'
import type { Tender } from './types'

/** A direct purchase already made: what, to whom, when and for how much, in one go. */
export function DirectPurchaseForm(props: { onDone: (saved?: Tender) => void }) {
  const { t } = useTranslation()
  const [values, setValues] = useState(() => processValues())
  const [supplier, setSupplier] = useState<SubjectRef | null>(null)
  const [date, setDate] = useState(todayIso)
  const [value, setValue] = useState('')
  const links = useLinks()
  const label = (key: string) => t(`procurement.form.${key}`)
  const set = <K extends keyof typeof values>(field: K, next: (typeof values)[K]) =>
    setValues((current) => ({ ...current, [field]: next }))

  return (
    <EntryForm<Tender>
      title={label('directTitle')}
      size="lg"
      path="/direct-purchases"
      body={() => ({ ...values, ...links.body, supplier, date, value: typedAmount(value) })}
      onDone={props.onDone}
    >
      <Text size="sm" c="dimmed">
        {label('directHint')}
      </Text>
      <WhatFields values={values} set={set} />
      <PartySelect label={label('supplier')} onChange={setSupplier} />
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <DateField
          label={label('date')}
          required
          max={todayIso()}
          value={date}
          onChange={setDate}
        />
        <MoneyInput
          label={label('paidValue')}
          currency={values.currency}
          required
          value={value}
          onChange={setValue}
        />
      </SimpleGrid>
      <MethodFields values={values} set={set} />
      <WhyFields values={values} set={set} links={links} />
    </EntryForm>
  )
}
