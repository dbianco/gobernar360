import { Alert, Badge, Button, Group, Paper, Progress, SimpleGrid, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useConfirm } from '../../platform/confirmContext'
import { DateField } from '../../platform/DateField'
import { formatDate, formatMoney, formatRatio, todayIso } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { amountText } from '../../platform/money/amounts'
import { MoneyInput } from '../../platform/money/MoneyInput'
import { send, useAction } from './api'
import { StateBadge } from './Badges'
import { EntryForm, ReasonField } from './EntryForm'
import { typedAmount } from './format'
import type { Award, Contract, Milestone, Payment, Tender } from './types'

/** Writes what was signed for an award: a contract or a purchase order. */
export function ContractForm(props: {
  tender: Tender
  award: Award
  contract?: Contract
  onDone: () => void
}) {
  const { t } = useTranslation()
  const { tender, award, contract } = props
  const [reference, setReference] = useState(contract?.reference ?? '')
  const [description, setDescription] = useState(contract?.description ?? '')
  const [value, setValue] = useState(amountText(contract?.value ?? award.value))
  const [signedOn, setSignedOn] = useState(contract ? (contract.signed_on ?? '') : todayIso())
  const [startsOn, setStartsOn] = useState(contract?.starts_on ?? '')
  const [endsOn, setEndsOn] = useState(contract?.ends_on ?? '')
  const [reason, setReason] = useState('')
  const label = (key: string) => t(`procurement.contracts.${key}`)

  return (
    <EntryForm
      title={label(contract ? 'edit' : 'add')}
      method={contract ? 'PATCH' : 'POST'}
      path={contract ? `/contracts/${contract.id}` : `/awards/${award.id}/contracts`}
      body={() => ({
        reference,
        description,
        value: typedAmount(value),
        signed_on: signedOn || null,
        starts_on: startsOn || null,
        ends_on: endsOn || null,
        ...(contract && { reason }),
      })}
      onDone={() => props.onDone()}
    >
      <TextInput
        label={label('reference')}
        placeholder={label('referenceExample')}
        maxLength={100}
        value={reference}
        onChange={(event) => setReference(event.currentTarget.value)}
      />
      <TextInput
        label={label('description')}
        maxLength={500}
        value={description}
        onChange={(event) => setDescription(event.currentTarget.value)}
      />
      <SimpleGrid cols={{ base: 1, xs: 2 }}>
        <MoneyInput
          label={label('value')}
          currency={tender.currency}
          required
          value={value}
          onChange={setValue}
        />
        <div>
          <DateField
            label={label('signedOn')}
            // Once signed it stays so: what is wrong is corrected with another date.
            required={contract !== undefined && contract.status !== 'pending'}
            min={award.date}
            max={todayIso()}
            value={signedOn}
            onChange={setSignedOn}
          />
          <Text size="xs" c="dimmed">
            {label('signedOnHint')}
          </Text>
        </div>
        <DateField label={label('startsOn')} value={startsOn} onChange={setStartsOn} />
        <DateField
          label={label('endsOn')}
          min={startsOn || null}
          value={endsOn}
          onChange={setEndsOn}
        />
      </SimpleGrid>
      {contract && <ReasonField value={reason} onChange={setReason} />}
    </EntryForm>
  )
}

type ContractMove = 'active' | 'cancelled' | 'terminated'

function ContractMoveForm(props: { contract: Contract; to: ContractMove; onDone: () => void }) {
  const { t } = useTranslation()
  const { contract, to } = props
  const [date, setDate] = useState(todayIso)
  const [reason, setReason] = useState('')
  const label = (key: string) => t(`procurement.contracts.${key}`)
  return (
    <EntryForm
      title={label(`moves.${to}`)}
      path={`/contracts/${contract.id}/moves`}
      body={() => ({ status: to, date, reason })}
      submitLabel={label(`moves.${to}`)}
      onDone={() => props.onDone()}
    >
      <Text size="sm" c="dimmed">
        {label(`moveHints.${to}`)}
      </Text>
      <DateField
        label={label('moveDate')}
        required
        min={contract.signed_on}
        max={todayIso()}
        value={date}
        onChange={setDate}
      />
      <ReasonField value={reason} onChange={setReason} />
    </EntryForm>
  )
}

function PaymentForm(props: {
  contract: Contract
  payment?: Payment
  currency: string
  onDone: () => void
}) {
  const { t } = useTranslation()
  const { contract, payment } = props
  const [date, setDate] = useState(payment?.date ?? todayIso())
  const [amount, setAmount] = useState(amountText(payment?.amount ?? null))
  const [reference, setReference] = useState(payment?.reference ?? '')
  const label = (key: string) => t(`procurement.payments.${key}`)
  return (
    <EntryForm
      title={label(payment ? 'edit' : 'add')}
      method={payment ? 'PATCH' : 'POST'}
      path={payment ? `/payments/${payment.id}` : `/contracts/${contract.id}/payments`}
      body={() => ({ date, amount: typedAmount(amount), reference })}
      onDone={() => props.onDone()}
    >
      <DateField
        label={label('date')}
        required
        min={contract.signed_on}
        max={todayIso()}
        value={date}
        onChange={setDate}
      />
      <MoneyInput
        label={label('amount')}
        currency={props.currency}
        required
        value={amount}
        onChange={setAmount}
      />
      <TextInput
        label={label('reference')}
        description={label('referenceHint')}
        maxLength={100}
        value={reference}
        onChange={(event) => setReference(event.currentTarget.value)}
      />
    </EntryForm>
  )
}

function MilestoneForm(props: { contract: Contract; milestone?: Milestone; onDone: () => void }) {
  const { t } = useTranslation()
  const { contract, milestone } = props
  const [title, setTitle] = useState(milestone?.title ?? '')
  const [dueOn, setDueOn] = useState(milestone?.due_on ?? '')
  const [metOn, setMetOn] = useState(milestone?.met_on ?? '')
  const label = (key: string) => t(`procurement.milestones.${key}`)
  return (
    <EntryForm
      title={label(milestone ? 'edit' : 'add')}
      method={milestone ? 'PATCH' : 'POST'}
      path={milestone ? `/milestones/${milestone.id}` : `/contracts/${contract.id}/milestones`}
      body={() => ({ title, due_on: dueOn, met_on: metOn || null })}
      onDone={() => props.onDone()}
    >
      <TextInput
        label={label('name')}
        placeholder={label('nameExample')}
        required
        maxLength={200}
        value={title}
        onChange={(event) => setTitle(event.currentTarget.value)}
      />
      <SimpleGrid cols={{ base: 1, xs: 2 }}>
        <DateField label={label('dueOn')} required value={dueOn} onChange={setDueOn} />
        <DateField label={label('metOn')} max={todayIso()} value={metOn} onChange={setMetOn} />
      </SimpleGrid>
    </EntryForm>
  )
}

type Opened =
  | { form: 'contract' }
  | { form: 'move'; to: ContractMove }
  | { form: 'payment'; payment?: Payment }
  | { form: 'milestone'; milestone?: Milestone }

const MOVES: Record<Contract['status'], ContractMove[]> = {
  pending: ['cancelled'],
  active: ['terminated'],
  terminated: ['active'],
  cancelled: [],
}

/** One contract: what was agreed, what was delivered and what was paid. */
export function ContractPanel(props: {
  tender: Tender
  award: Award
  contract: Contract
  canEdit: boolean
}) {
  const { t } = useTranslation()
  const { tender, award, contract, canEdit } = props
  const [open, setOpen] = useState<Opened | null>(null)
  const action = useAction()
  const confirm = useConfirm()
  const label = (key: string, options = {}) => t(`procurement.contracts.${key}`, options)
  const payments = (key: string, options = {}) => t(`procurement.payments.${key}`, options)
  const milestones = (key: string, options = {}) => t(`procurement.milestones.${key}`, options)
  const help = (key: string) => t(`procurement.help.${key}`)
  const money = (value: string) => formatMoney(value, tender.currency, 2)
  const name = contract.reference || label('unnamed')
  const close = () => setOpen(null)
  const paidRatio = Number(contract.value) > 0 ? Number(contract.paid) / Number(contract.value) : null
  const alive = contract.status !== 'cancelled'
  const isSigned = contract.status === 'active' || contract.status === 'terminated'
  const removable = contract.payments.length === 0 && contract.milestones.length === 0

  async function remove(message: string, path: string) {
    const sure = await confirm({ message, confirmLabel: t('app.delete'), danger: true })
    if (sure) await action.run(() => send('DELETE', path))
  }

  const period = [contract.starts_on, contract.ends_on].some(Boolean)
    ? label('period', {
        from: formatDate(contract.starts_on),
        to: formatDate(contract.ends_on),
      })
    : null

  return (
    <Paper withBorder p="sm" component="section" aria-label={name} bg="var(--mantine-color-body)">
      <Stack gap="sm">
        <Group justify="space-between" align="flex-start">
          <div>
            <Title order={5}>{name}</Title>
            {contract.description && <Text size="sm">{contract.description}</Text>}
            <Text size="sm" c="dimmed">
              {[
                contract.signed_on
                  ? label('signed', { date: formatDate(contract.signed_on) })
                  : label('unsigned'),
                period,
                contract.ended_on && label('ended', { date: formatDate(contract.ended_on) }),
              ]
                .filter(Boolean)
                .join(' · ')}
            </Text>
          </div>
          <Group gap="xs">
            <Text fw={600}>{money(contract.value)}</Text>
            <StateBadge of="contract" status={contract.status} />
          </Group>
        </Group>
        {canEdit && (
          <Group gap="xs">
            {isSigned && (
              <Button
                size="compact-xs"
                variant="light"
                onClick={() => setOpen({ form: 'payment' })}
              >
                {payments('add')}
              </Button>
            )}
            {alive && (
              <Button
                size="compact-xs"
                variant="light"
                onClick={() => setOpen({ form: 'milestone' })}
              >
                {milestones('add')}
              </Button>
            )}
            {alive && (
              <Button
                size="compact-xs"
                variant="default"
                onClick={() => setOpen({ form: 'contract' })}
              >
                {label('edit')}
              </Button>
            )}
            {MOVES[contract.status].map((to) => (
              <Button
                key={to}
                size="compact-xs"
                variant="default"
                onClick={() => setOpen({ form: 'move', to })}
              >
                {label(`moves.${to}`)}
              </Button>
            ))}
            {removable && (
              <Button
                size="compact-xs"
                variant="subtle"
                color="red"
                onClick={() =>
                  void remove(label('deleteConfirm', { name }), `/contracts/${contract.id}`)
                }
              >
                {label('delete')}
              </Button>
            )}
          </Group>
        )}
        {action.error && <Alert color="red">{action.error}</Alert>}
        {isSigned && (
          <Group gap="sm" wrap="nowrap">
            <Progress
              value={Math.min(100, (paidRatio ?? 0) * 100)}
              color={paidRatio !== null && paidRatio > 1 ? 'red' : undefined}
              style={{ flex: 1 }}
              maw={240}
              aria-hidden
            />
            <Text size="sm">
              {label('paid', { amount: money(contract.paid), ratio: formatRatio(paidRatio) })}
            </Text>
          </Group>
        )}
        {paidRatio !== null && paidRatio > 1 && (
          <Text size="sm" c="red">
            {label('overpaid')}
          </Text>
        )}
        {contract.milestones.length > 0 && (
          <Table.ScrollContainer minWidth={460}>
            <Table verticalSpacing={4}>
              <Table.Thead>
                <Table.Tr>
                  <HelpTh help={help('milestones.name')}>{milestones('name')}</HelpTh>
                  <HelpTh help={help('milestones.dueOn')}>{milestones('dueOn')}</HelpTh>
                  <HelpTh help={help('milestones.metOn')}>{milestones('metOn')}</HelpTh>
                  {canEdit && <Table.Th />}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {contract.milestones.map((milestone) => (
                  <Table.Tr key={milestone.id}>
                    <Table.Td>{milestone.title}</Table.Td>
                    <Table.Td>{formatDate(milestone.due_on)}</Table.Td>
                    <Table.Td>
                      {milestone.overdue ? (
                        <Badge color="red" variant="light" miw="max-content">
                          {milestones('overdue')}
                        </Badge>
                      ) : (
                        formatDate(milestone.met_on)
                      )}
                    </Table.Td>
                    {canEdit && (
                      <Table.Td>
                        <Group gap="xs" justify="flex-end" wrap="nowrap">
                          <Button
                            size="compact-xs"
                            variant="default"
                            aria-label={milestones('editNamed', { name: milestone.title })}
                            onClick={() => setOpen({ form: 'milestone', milestone })}
                          >
                            {t('app.edit')}
                          </Button>
                          <Button
                            size="compact-xs"
                            variant="subtle"
                            color="red"
                            aria-label={milestones('deleteNamed', { name: milestone.title })}
                            onClick={() =>
                              void remove(
                                `${milestones('deleteNamed', { name: milestone.title })}.`,
                                `/milestones/${milestone.id}`,
                              )
                            }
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
        {contract.payments.length > 0 && (
          <Table.ScrollContainer minWidth={460}>
            <Table verticalSpacing={4}>
              <Table.Thead>
                <Table.Tr>
                  <HelpTh help={help('payments.date')}>{payments('date')}</HelpTh>
                  <HelpTh help={help('payments.reference')}>{payments('reference')}</HelpTh>
                  <HelpTh help={help('payments.amount')} ta="right">
                    {payments('amount')}
                  </HelpTh>
                  {canEdit && <Table.Th />}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {contract.payments.map((payment) => {
                  const date = formatDate(payment.date)
                  return (
                    <Table.Tr key={payment.id}>
                      <Table.Td>{date}</Table.Td>
                      <Table.Td>{payment.reference || t('app.none')}</Table.Td>
                      <Table.Td ta="right">{money(payment.amount)}</Table.Td>
                      {canEdit && (
                        <Table.Td>
                          <Group gap="xs" justify="flex-end" wrap="nowrap">
                            <Button
                              size="compact-xs"
                              variant="default"
                              aria-label={payments('editNamed', { date })}
                              onClick={() => setOpen({ form: 'payment', payment })}
                            >
                              {t('app.edit')}
                            </Button>
                            <Button
                              size="compact-xs"
                              variant="subtle"
                              color="red"
                              aria-label={payments('deleteNamed', { date })}
                              onClick={() =>
                                void remove(
                                  `${payments('deleteNamed', { date })}.`,
                                  `/payments/${payment.id}`,
                                )
                              }
                            >
                              {t('app.delete')}
                            </Button>
                          </Group>
                        </Table.Td>
                      )}
                    </Table.Tr>
                  )
                })}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Stack>
      {open?.form === 'contract' && (
        <ContractForm tender={tender} award={award} contract={contract} onDone={close} />
      )}
      {open?.form === 'move' && (
        <ContractMoveForm contract={contract} to={open.to} onDone={close} />
      )}
      {open?.form === 'payment' && (
        <PaymentForm
          contract={contract}
          payment={open.payment}
          currency={tender.currency}
          onDone={close}
        />
      )}
      {open?.form === 'milestone' && (
        <MilestoneForm contract={contract} milestone={open.milestone} onDone={close} />
      )}
    </Paper>
  )
}
