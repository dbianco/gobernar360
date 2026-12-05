import { NativeSelect, SimpleGrid } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { DateField } from '../../platform/DateField'
import { amountText } from '../../platform/money/amounts'
import { MoneyInput } from '../../platform/money/MoneyInput'
import { TimeField } from '../../platform/TimeField'
import { EntryForm, ReasonField } from './EntryForm'
import { typedAmount } from './format'
import { MethodFields, WhatFields, WhyFields } from './ProcessFields'
import { processValues, useLinks } from './processValues'
import { type Method, METHODS, type Tender } from './types'

/** Begins a purchase, in planning, or corrects one. */
export function TenderForm(props: { tender?: Tender; onDone: (saved?: Tender) => void }) {
  const { t } = useTranslation()
  const { tender } = props
  const [values, setValues] = useState(() => processValues(tender))
  const [method, setMethod] = useState<Method>(tender?.method ?? 'open')
  const [value, setValue] = useState(amountText(tender?.value ?? null))
  const [opensOn, setOpensOn] = useState(tender?.opens_on ?? '')
  const [closesOn, setClosesOn] = useState(tender?.closes_on ?? '')
  const [closesAt, setClosesAt] = useState(tender?.closes_at ?? '')
  const [reason, setReason] = useState('')
  const links = useLinks(tender)
  const label = (key: string) => t(`procurement.form.${key}`)
  const set = <K extends keyof typeof values>(field: K, next: (typeof values)[K]) =>
    setValues((current) => ({ ...current, [field]: next }))
  // With offers or awards there are already amounts in it.
  const lockCurrency = tender && (tender.awards.length > 0 || (tender.offers ?? []).length > 0)

  return (
    <EntryForm<Tender>
      title={label(tender ? 'editTitle' : 'createTitle')}
      size="lg"
      method={tender ? 'PATCH' : 'POST'}
      path={tender ? `/tenders/${tender.id}` : '/tenders'}
      body={() => ({
        ...values,
        ...links.body,
        method,
        value: typedAmount(value),
        opens_on: opensOn || null,
        closes_on: closesOn || null,
        closes_at: (closesOn && closesAt) || null,
        ...(tender && { reason }),
      })}
      submitLabel={tender ? undefined : label('create')}
      onDone={props.onDone}
    >
      <WhatFields values={values} set={set} lockCurrency={lockCurrency} />
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <NativeSelect
          label={label('method')}
          description={t(`procurement.methodHints.${method}`)}
          value={method}
          data={METHODS.map((code) => ({ value: code, label: t(`procurement.methods.${code}`) }))}
          onChange={(event) => setMethod(event.currentTarget.value as Method)}
        />
        <MoneyInput
          label={label('value')}
          description={label('valueHint')}
          currency={values.currency}
          value={value}
          onChange={setValue}
        />
      </SimpleGrid>
      <MethodFields values={values} set={set} />
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <DateField label={label('opensOn')} value={opensOn} onChange={setOpensOn} />
        <DateField
          label={label('closesOn')}
          min={opensOn || null}
          required={tender?.status === 'active' && method !== 'direct'}
          value={closesOn}
          onChange={setClosesOn}
        />
        <TimeField
          label={label('closesAt')}
          disabled={!closesOn}
          value={closesAt}
          onChange={setClosesAt}
        />
      </SimpleGrid>
      <WhyFields values={values} set={set} links={links} />
      {tender && <ReasonField value={reason} onChange={setReason} />}
    </EntryForm>
  )
}
