import { Alert, Button, Group, Stack, TextInput } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { currentYear } from '../../platform/years'
import { send, useAction } from './api'
import type { Budget } from './types'

/** A budget's year, which is only chosen when it is created, its currency and its ordinance. */
export function BudgetForm(props: {
  budget?: Budget
  onSaved: (budget: Budget) => void
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const { budget } = props
  const action = useAction()
  const [year, setYear] = useState(String(budget?.year ?? currentYear()))
  const [currency, setCurrency] = useState(budget?.currency ?? 'ARS')
  const [ordinance, setOrdinance] = useState(budget?.ordinance ?? '')
  const label = (key: string) => t(`budget.budgetForm.${key}`)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const fields = { currency, ordinance }
    const saved = await action.run(() =>
      budget
        ? send<Budget>('PATCH', `/budgets/${budget.id}`, fields)
        : send<Budget>('POST', '/budgets', { year: Number(year), ...fields }),
    )
    if (saved) props.onSaved(saved)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        {!budget && (
          <TextInput
            label={label('year')}
            type="number"
            min={1900}
            max={2200}
            required
            value={year}
            onChange={(event) => setYear(event.currentTarget.value)}
          />
        )}
        <TextInput
          label={label('currency')}
          description={label('currencyHint')}
          required
          pattern="[A-Z]{3}"
          maxLength={3}
          value={currency}
          onChange={(event) => setCurrency(event.currentTarget.value.toUpperCase())}
        />
        <TextInput
          label={label('ordinance')}
          description={label('ordinanceHint')}
          maxLength={200}
          value={ordinance}
          onChange={(event) => setOrdinance(event.currentTarget.value)}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={props.onCancel}>
            {t('app.cancel')}
          </Button>
          <Button type="submit" loading={action.pending}>
            {t('app.save')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}
