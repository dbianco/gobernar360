import { Alert, Button, Group, NativeSelect, SimpleGrid, Stack, TextInput } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { amountText, readAmount } from '../../platform/money/amounts'
import { MoneyInput } from '../../platform/money/MoneyInput'
import { send, useAction, useCategories, useClassifications } from './api'
import { ReasonInput } from './ReasonInput'
import { type Budget, LINE_KINDS, type Line, type LineKind } from './types'

/** Creates a line of a budget, or edits one, which stays in its budget and of its kind. */
export function LineForm(props: {
  budget: Pick<Budget, 'id' | 'currency'>
  line?: Line
  onSaved: (line: Line) => void
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const { line } = props
  const classifications = useClassifications()
  const categories = useCategories()
  const action = useAction()
  const [kind, setKind] = useState<LineKind>(line?.kind ?? 'expense')
  const [code, setCode] = useState(line?.code ?? '')
  const [name, setName] = useState(line?.name ?? '')
  const [approved, setApproved] = useState(amountText(line?.figures.approved ?? null))
  const [reason, setReason] = useState('')
  // The entry of each classification, by the classification's id.
  const [entries, setEntries] = useState<Record<string, string>>(() =>
    Object.fromEntries((line?.categories ?? []).map((entry) => [entry.classification_id, entry.id])),
  )
  const label = (key: string) => t(`budget.lineForm.${key}`)
  const failed = classifications.error ?? categories.error
  const offered = (classifications.data ?? []).filter(
    ({ applies_to }) => applies_to === 'both' || applies_to === kind,
  )

  async function submit(event: FormEvent) {
    event.preventDefault()
    const reading = readAmount(approved)
    const fields = {
      code,
      name,
      approved: 'amount' in reading ? reading.amount : approved,
      category_ids: offered.map(({ id }) => entries[id]).filter(Boolean),
    }
    const saved = await action.run(() =>
      line
        ? send<Line>('PATCH', `/lines/${line.id}`, { ...fields, reason })
        : send<Line>('POST', '/lines', { budget_id: props.budget.id, kind, ...fields }),
    )
    if (saved) props.onSaved(saved)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        {failed && <Alert color="red">{errorMessage(failed)}</Alert>}
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          {!line && (
            <NativeSelect
              label={label('kind')}
              value={kind}
              data={LINE_KINDS.map((value) => ({ value, label: t(`budget.kind.${value}`) }))}
              onChange={(event) => setKind(event.currentTarget.value as LineKind)}
            />
          )}
          <TextInput
            label={label('code')}
            required
            maxLength={50}
            value={code}
            onChange={(event) => setCode(event.currentTarget.value)}
          />
        </SimpleGrid>
        <TextInput
          label={label('name')}
          required
          maxLength={200}
          value={name}
          onChange={(event) => setName(event.currentTarget.value)}
        />
        <MoneyInput
          label={label(kind === 'expense' ? 'approved' : 'estimated')}
          currency={props.budget.currency}
          required
          value={approved}
          onChange={setApproved}
        />
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          {offered.map((classification) => (
            <NativeSelect
              key={classification.id}
              label={classification.name}
              value={entries[classification.id] ?? ''}
              data={[
                { value: '', label: label('none') },
                ...(categories.data ?? [])
                  .filter((entry) => entry.classification_id === classification.id)
                  .map((entry) => ({
                    value: entry.id,
                    label: `${entry.code} ${entry.name}`.trim(),
                  })),
              ]}
              onChange={(event) => {
                const value = event.currentTarget.value
                setEntries((current) => ({ ...current, [classification.id]: value }))
              }}
            />
          ))}
        </SimpleGrid>
        {line && <ReasonInput value={reason} onChange={setReason} />}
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
