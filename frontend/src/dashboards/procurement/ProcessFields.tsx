import { NativeSelect, SimpleGrid, Textarea, TextInput } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { SubjectSelect } from '../../platform/subjects/SubjectSelect'
import { currentYear } from '../../platform/years'
import { CATEGORIES, type Category } from './types'
import type { ProcessValues, SetValue, useLinks } from './processValues'

const YEARS_BACK = 10

/** First, what it is. */
export function WhatFields(props: { values: ProcessValues; set: SetValue; lockCurrency?: boolean }) {
  const { t } = useTranslation()
  const { values, set } = props
  const label = (key: string) => t(`procurement.form.${key}`)
  const newest = currentYear() + 1
  const years = Array.from({ length: YEARS_BACK + 2 }, (_, index) => newest - index)
  if (!years.includes(values.year)) years.push(values.year)

  return (
    <>
      <TextInput
        label={label('title')}
        description={label('titleHint')}
        required
        maxLength={200}
        value={values.title}
        onChange={(event) => set('title', event.currentTarget.value)}
      />
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <TextInput
          label={label('reference')}
          placeholder={label('referenceExample')}
          maxLength={100}
          value={values.reference}
          onChange={(event) => set('reference', event.currentTarget.value)}
        />
        <NativeSelect
          label={t('app.year')}
          value={String(values.year)}
          data={years.map(String)}
          onChange={(event) => set('year', Number(event.currentTarget.value))}
        />
        <NativeSelect
          label={label('category')}
          value={values.category}
          data={CATEGORIES.map((value) => ({
            value,
            label: t(`procurement.categories.${value}`),
          }))}
          onChange={(event) => set('category', event.currentTarget.value as Category)}
        />
        <TextInput
          label={label('currency')}
          description={label(props.lockCurrency ? 'currencyLocked' : 'currencyHint')}
          required
          withAsterisk={false}
          disabled={props.lockCurrency}
          maxLength={3}
          pattern="[A-Za-z]{3}"
          value={values.currency}
          onChange={(event) => set('currency', event.currentTarget.value.toUpperCase())}
        />
      </SimpleGrid>
      <Textarea
        label={label('description')}
        description={label('openDataHint')}
        rows={2}
        maxLength={5000}
        value={values.description}
        onChange={(event) => set('description', event.currentTarget.value)}
      />
    </>
  )
}

/** Then why, who pays for it and what is only for the municipality. */
export function WhyFields(props: {
  values: ProcessValues
  set: SetValue
  links: ReturnType<typeof useLinks>
}) {
  const { t } = useTranslation()
  const { values, set, links } = props
  const label = (key: string) => t(`procurement.form.${key}`)

  return (
    <>
      <Textarea
        label={label('rationale')}
        description={label('rationaleHint')}
        rows={2}
        maxLength={5000}
        value={values.rationale}
        onChange={(event) => set('rationale', event.currentTarget.value)}
      />
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        {(['budget_line', 'project'] as const).map((role) => {
          const kind = links.kinds[role]
          return (
            kind && (
              <SubjectSelect
                key={role}
                kind={kind}
                initial={links.linked[role]}
                label={label(role)}
                onChange={links.set(role)}
              />
            )
          )
        })}
      </SimpleGrid>
      <Textarea
        label={label('internalNotes')}
        description={label('internalNotesHint')}
        rows={2}
        maxLength={5000}
        value={values.internal_notes}
        onChange={(event) => set('internal_notes', event.currentTarget.value)}
      />
    </>
  )
}

/** How it is bought, in the words of the municipality's own rules. */
export function MethodFields(props: { values: ProcessValues; set: SetValue }) {
  const { t } = useTranslation()
  const { values, set } = props
  const label = (key: string) => t(`procurement.form.${key}`)
  return (
    <>
      <TextInput
        label={label('methodDetails')}
        description={label('methodDetailsHint')}
        maxLength={100}
        value={values.method_details}
        onChange={(event) => set('method_details', event.currentTarget.value)}
      />
      <Textarea
        label={label('methodRationale')}
        description={label('methodRationaleHint')}
        rows={2}
        maxLength={1000}
        value={values.method_rationale}
        onChange={(event) => set('method_rationale', event.currentTarget.value)}
      />
    </>
  )
}
