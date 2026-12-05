import { Alert, Button, Group, Loader, Modal, Paper, SimpleGrid, Stack, Table, Text } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { formatMoney, formatRatio, todayIso } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { amountText, cents, pesos, readAmount } from '../../platform/money/amounts'
import { MoneyInput } from '../../platform/money/MoneyInput'
import { send, useAction, useLine } from './api'
import { ReasonInput } from './ReasonInput'
import { type LineDetail, PHASES, type Phase } from './types'

const cell = (month: number, phase: Phase) => `${month}/${phase}`

/** What is typed as it is sent: null when empty. The form is not sent with anything else. */
function sent(typed: string): string | null {
  const reading = readAmount(typed)
  return 'amount' in reading ? reading.amount : null
}

/** A percentage as it is and, when a correction changes it, as it was. */
function Result(props: { label: string; now: string; before: string }) {
  const { t } = useTranslation()
  return (
    <div>
      <Text size="xs" c="dimmed">
        {props.label}
      </Text>
      <Text fw={700}>{props.now}</Text>
      {props.now !== props.before && (
        <Text size="xs" c="dimmed">
          {t('budget.amounts.was', { value: props.before })}
        </Text>
      )}
    </div>
  )
}

function AmountsForm({ line, onDone }: { line: LineDetail; onDone: () => void }) {
  const { t } = useTranslation()
  const action = useAction()
  const phases: readonly Phase[] = PHASES[line.kind]
  const [approved, setApproved] = useState(amountText(line.figures.approved))
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      line.months.flatMap((month) =>
        phases.map((phase) => [cell(month.month, phase), amountText(month[phase])]),
      ),
    ),
  )
  const [reason, setReason] = useState('')
  const label = (key: string, options = {}) => t(`budget.amounts.${key}`, options)
  const isExpense = line.kind === 'expense'
  // Nothing is executed before its month starts; what is expected of it can be said.
  const [year, thisMonth] = todayIso().split('-').map(Number)
  const isFuture = (month: number, phase: Phase) =>
    phase !== 'estimated' && (line.year > year || (line.year === year && month > thisMonth))

  const total = (phase: Phase) =>
    line.months.reduce(
      (sum, { month }) => sum + cents(sent(values[cell(month, phase)]) ?? '0.00'),
      0n,
    )
  const current = cents(sent(approved) ?? '0.00') + cents(line.figures.modifications)
  const executed = total(isExpense ? 'committed' : 'collected')
  // With something that is not an amount, any result would be another mistake.
  const readable = [approved, ...Object.values(values)].every(
    (typed) => !typed.trim() || 'amount' in readAmount(typed),
  )
  // To four decimals, as the API gives them: otherwise the same amounts could read 23,2 here and
  // 23,3 in the list.
  const ratio = (part: bigint) =>
    formatRatio(
      readable && current > 0n ? Number((pesos(part) / pesos(current)).toFixed(4)) : null,
    )
  const money = (value: bigint) => formatMoney(pesos(value), line.currency, 2)
  const result = (value: bigint) => (readable ? money(value) : t('app.none'))
  const phaseName = (phase: Phase) => t(`budget.phases.${phase}`)

  /** Only what was changed: what somebody else corrected meanwhile stays. */
  function corrections() {
    const months: Record<string, Partial<Record<Phase, string | null>>> = {}
    for (const month of line.months) {
      for (const phase of phases) {
        const amount = sent(values[cell(month.month, phase)])
        if (amount !== month[phase]) (months[month.month] ??= {})[phase] = amount
      }
    }
    const body: { approved?: string; months?: typeof months } = {}
    const amount = sent(approved)
    if (amount !== null && amount !== line.figures.approved) body.approved = amount
    if (Object.keys(months).length > 0) body.months = months
    return body
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const body = corrections()
    if (Object.keys(body).length === 0) return onDone()
    if (await action.run(() => send('PUT', `/lines/${line.id}/amounts`, { ...body, reason }))) onDone()
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        <Text fw={600}>{label('of', line)}</Text>
        <Text size="sm" c="dimmed">
          {label('intro')}
        </Text>
        {action.error && <Alert color="red">{action.error}</Alert>}
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <MoneyInput
            label={t(`budget.lineForm.${isExpense ? 'approved' : 'estimated'}`)}
            description={
              cents(line.figures.modifications) === 0n
                ? undefined
                : label('modifications', { amount: money(cents(line.figures.modifications)) })
            }
            currency={line.currency}
            required
            value={approved}
            onChange={setApproved}
          />
        </SimpleGrid>
        <Table.ScrollContainer minWidth={480}>
          <Table verticalSpacing={4} layout="fixed">
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={t('budget.help.line.month')}>{t('budget.line.month')}</HelpTh>
                {phases.map((phase) => (
                  <HelpTh key={phase} help={t('budget.help.line.phase')} ta="right">
                    {phaseName(phase)}
                  </HelpTh>
                ))}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {line.months.map(({ month }) => {
                const name = t(`status.months.${month}`)
                return (
                  <Table.Tr key={month}>
                    <Table.Td>{name}</Table.Td>
                    {phases.map((phase) => (
                      <Table.Td key={phase}>
                        <MoneyInput
                          size="xs"
                          aria-label={t('budget.line.phaseOf', {
                            phase: phaseName(phase),
                            month: name.toLowerCase(),
                          })}
                          currency={line.currency}
                          allowNegative
                          disabled={isFuture(month, phase)}
                          placeholder={isFuture(month, phase) ? label('future') : undefined}
                          value={values[cell(month, phase)]}
                          onChange={(value) =>
                            setValues((all) => ({ ...all, [cell(month, phase)]: value }))
                          }
                        />
                      </Table.Td>
                    ))}
                  </Table.Tr>
                )
              })}
            </Table.Tbody>
            <Table.Tfoot>
              <Table.Tr fw={700}>
                <Table.Td>{label('total')}</Table.Td>
                {phases.map((phase) => (
                  <Table.Td key={phase} ta="right">
                    {result(total(phase))}
                  </Table.Td>
                ))}
              </Table.Tr>
            </Table.Tfoot>
          </Table>
        </Table.ScrollContainer>
        <Paper withBorder p="sm" component="section" aria-label={label('result')}>
          <Stack gap="xs">
            <SimpleGrid cols={isExpense ? 3 : 2}>
              <Result
                label={t(`budget.figures.${isExpense ? 'committedRatio' : 'collectedRatio'}`)}
                now={ratio(executed)}
                before={formatRatio(line.figures.executed_ratio)}
              />
              {isExpense && (
                <Result
                  label={t('budget.figures.paidRatio')}
                  now={ratio(total('paid'))}
                  before={formatRatio(line.figures.paid_ratio)}
                />
              )}
              <Result
                label={t(`budget.summary.${isExpense ? 'available' : 'pending'}`)}
                now={result(current - executed)}
                before={money(cents(line.figures.available))}
              />
            </SimpleGrid>
            <Text size="xs" c="dimmed">
              {label('ratioHint')}
            </Text>
          </Stack>
        </Paper>
        <ReasonInput value={reason} onChange={setReason} />
        <Group justify="flex-end">
          <Button variant="default" onClick={onDone}>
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

/**
 * Corrects the amounts of a line, all together: what was approved and what each month moved.
 * Percentages are worked out from them, and shown as they will be.
 */
export function AmountsModal({ lineId, onClose }: { lineId: string | null; onClose: () => void }) {
  const { t } = useTranslation()
  return (
    <Modal
      opened={lineId !== null}
      onClose={onClose}
      title={t('budget.amounts.title')}
      size="xl"
    >
      {lineId !== null && <LoadedForm key={lineId} lineId={lineId} onDone={onClose} />}
    </Modal>
  )
}

function LoadedForm({ lineId, onDone }: { lineId: string; onDone: () => void }) {
  const { t } = useTranslation()
  const line = useLine(lineId)
  if (line.isError) return <Alert color="red">{errorMessage(line.error)}</Alert>
  // What is kept on screen while it loads may be another line.
  if (line.data?.id !== lineId) return <Loader aria-label={t('app.loading')} />
  return <AmountsForm line={line.data} onDone={onDone} />
}
