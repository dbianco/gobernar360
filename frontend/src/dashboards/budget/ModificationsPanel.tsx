import { Alert, Button, Group, Modal, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useConfirm } from '../../platform/confirmContext'
import { DateField } from '../../platform/DateField'
import { formatDate, formatMoney } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { amountText, readAmount } from '../../platform/money/amounts'
import { MoneyInput } from '../../platform/money/MoneyInput'
import { send, useAction } from './api'
import type { LineDetail, Modification } from './types'

function ModificationForm(props: {
  line: LineDetail
  modification?: Modification
  onDone: () => void
}) {
  const { t } = useTranslation()
  const { line, modification } = props
  const action = useAction()
  const [date, setDate] = useState(modification?.date ?? '')
  const [amount, setAmount] = useState(amountText(modification?.amount ?? null))
  const [reference, setReference] = useState(modification?.reference ?? '')
  const label = (key: string) => t(`budget.line.${key}`)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const reading = readAmount(amount)
    const body = { date, amount: 'amount' in reading ? reading.amount : amount, reference }
    const saved = await action.run(() =>
      modification
        ? send('PUT', `/modifications/${modification.id}`, body)
        : send('POST', `/lines/${line.id}/modifications`, body),
    )
    if (saved) props.onDone()
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        <DateField
          label={label('date')}
          required
          min={`${line.year}-01-01`}
          max={`${line.year}-12-31`}
          value={date}
          onChange={setDate}
        />
        <MoneyInput
          label={label('amount')}
          description={label('amountHint')}
          currency={line.currency}
          allowNegative
          required
          value={amount}
          onChange={setAmount}
        />
        <TextInput
          label={label('reference')}
          maxLength={200}
          value={reference}
          onChange={(event) => setReference(event.currentTarget.value)}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={props.onDone}>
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

/** How a line's amount changed since the budget was approved. */
export function ModificationsPanel({ line, canEdit }: { line: LineDetail; canEdit: boolean }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState<Modification | 'new' | null>(null)
  const action = useAction()
  const confirm = useConfirm()
  const label = (key: string, options = {}) => t(`budget.line.${key}`, options)
  const named = (key: string, modification: Modification) =>
    label(key, { date: formatDate(modification.date) })

  async function remove(modification: Modification) {
    const sure = await confirm({
      message: `${named('deleteModificationNamed', modification)}.`,
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (sure) await action.run(() => send('DELETE', `/modifications/${modification.id}`))
  }

  return (
    <Stack gap="xs" component="section" aria-label={label('modifications')}>
      <Group justify="space-between">
        <Title order={4}>{label('modifications')}</Title>
        {canEdit && (
          <Button size="xs" variant="default" onClick={() => setOpen('new')}>
            {label('addModification')}
          </Button>
        )}
      </Group>
      <Text size="sm" c="dimmed">
        {label('modificationsHint')}
      </Text>
      {action.error && <Alert color="red">{action.error}</Alert>}
      {line.modifications.length === 0 && <Text>{label('noModifications')}</Text>}
      {line.modifications.length > 0 && (
        <Table.ScrollContainer minWidth={520}>
          <Table verticalSpacing={4}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={t('budget.help.line.date')}>{label('date')}</HelpTh>
                <HelpTh help={t('budget.help.line.amount')} ta="right">
                  {label('amount')}
                </HelpTh>
                <HelpTh help={t('budget.help.line.reference')}>{label('reference')}</HelpTh>
                {canEdit && <Table.Th />}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {line.modifications.map((modification) => (
                <Table.Tr key={modification.id}>
                  <Table.Td>{formatDate(modification.date)}</Table.Td>
                  <Table.Td ta="right">{formatMoney(modification.amount, line.currency, 2)}</Table.Td>
                  <Table.Td>{modification.reference || t('app.none')}</Table.Td>
                  {canEdit && (
                    <Table.Td>
                      <Group gap="xs" justify="flex-end" wrap="nowrap">
                        <Button
                          size="compact-xs"
                          variant="default"
                          aria-label={named('editModificationNamed', modification)}
                          onClick={() => setOpen(modification)}
                        >
                          {t('app.edit')}
                        </Button>
                        <Button
                          size="compact-xs"
                          variant="subtle"
                          color="red"
                          aria-label={named('deleteModificationNamed', modification)}
                          onClick={() => void remove(modification)}
                        >
                          {t('app.delete')}
                        </Button>
                      </Group>
                    </Table.Td>
                  )}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      <Modal
        opened={open !== null}
        onClose={() => setOpen(null)}
        title={label(open === 'new' ? 'addModification' : 'editModification')}
      >
        {open !== null && (
          <ModificationForm
            line={line}
            modification={open === 'new' ? undefined : open}
            onDone={() => setOpen(null)}
          />
        )}
      </Modal>
    </Stack>
  )
}
