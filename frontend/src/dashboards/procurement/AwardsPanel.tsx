import { Button, Checkbox, Group, NativeSelect, Paper, SimpleGrid, Stack, Text, TextInput, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { DateField } from '../../platform/DateField'
import { formatDate, formatMoney, todayIso } from '../../platform/format'
import { amountText } from '../../platform/money/amounts'
import { MoneyInput } from '../../platform/money/MoneyInput'
import type { SubjectRef } from '../../platform/subjects/types'
import { StateBadge } from './Badges'
import { ContractForm, ContractPanel } from './ContractPanel'
import { EntryForm, ReasonField } from './EntryForm'
import { latest, typedAmount } from './format'
import { PartyName } from '../../platform/parties/PartyName'
import { refOfParty } from '../../platform/parties/types'
import { PartySelect } from './PartySelect'
import type { Award, Tender } from './types'

function AwardForm(props: { tender: Tender; award?: Award; onDone: () => void }) {
  const { t } = useTranslation()
  const { tender, award } = props
  // With offers, one of the valid ones wins.
  const competing = (tender.offers ?? []).filter(
    (offer) => offer.status === 'valid' && offer.tenderer.access === 'visible',
  )
  const chooses = (tender.offers ?? []).length > 0
  const [offerId, setOfferId] = useState(competing[0]?.id ?? '')
  const [supplier, setSupplier] = useState<SubjectRef | null>(null)
  const [date, setDate] = useState(award?.date ?? todayIso())
  const [value, setValue] = useState(amountText(award?.value ?? competing[0]?.amount ?? null))
  const [description, setDescription] = useState(award?.description ?? '')
  const [proposal, setProposal] = useState(false)
  const [completes, setCompletes] = useState(true)
  const [reason, setReason] = useState('')
  const label = (key: string) => t(`procurement.awards.${key}`)
  const winner = competing.find((offer) => offer.id === offerId)

  return (
    <EntryForm
      title={label(award ? 'edit' : 'add')}
      method={award ? 'PATCH' : 'POST'}
      path={award ? `/awards/${award.id}` : `/tenders/${tender.id}/awards`}
      body={() => ({
        date,
        value: typedAmount(value),
        description,
        ...(award
          ? { reason }
          : {
              supplier: chooses ? refOfParty(winner?.tenderer ?? null) : supplier,
              status: proposal ? 'pending' : 'active',
              completes: completes && !proposal,
            }),
      })}
      disabled={!award && chooses && !winner}
      onDone={() => props.onDone()}
    >
      {award && <PartyName party={award.supplier} withTaxId />}
      {!award && chooses && (
        <NativeSelect
          label={label('winner')}
          description={label(winner ? 'winnerHint' : 'noValidOffers')}
          value={offerId}
          data={competing.map((offer) => ({ value: offer.id, label: offer.tenderer.name! }))}
          onChange={(event) => {
            const chosen = competing.find((offer) => offer.id === event.currentTarget.value)!
            setOfferId(chosen.id)
            setValue(amountText(chosen.amount))
          }}
        />
      )}
      {!award && !chooses && <PartySelect label={label('supplier')} onChange={setSupplier} />}
      <SimpleGrid cols={{ base: 1, xs: 2 }}>
        <DateField
          label={label('date')}
          required
          min={latest(tender.opens_on, tender.closes_on)}
          max={todayIso()}
          value={date}
          onChange={setDate}
        />
        <MoneyInput
          label={label('value')}
          currency={tender.currency}
          required
          value={value}
          onChange={setValue}
        />
      </SimpleGrid>
      <TextInput
        label={label('description')}
        description={label('descriptionHint')}
        maxLength={500}
        value={description}
        onChange={(event) => setDescription(event.currentTarget.value)}
      />
      {award ? (
        <ReasonField value={reason} onChange={setReason} />
      ) : (
        <>
          <Checkbox
            label={label('proposal')}
            description={label('proposalHint')}
            checked={proposal}
            onChange={(event) => setProposal(event.currentTarget.checked)}
          />
          <Checkbox
            label={label('completes')}
            description={label('completesHint')}
            disabled={proposal}
            checked={completes && !proposal}
            onChange={(event) => setCompletes(event.currentTarget.checked)}
          />
        </>
      )}
    </EntryForm>
  )
}

type AwardMove = 'active' | 'cancelled' | 'unsuccessful'

function AwardMoveForm(props: {
  tender: Tender
  award: Award
  to: AwardMove
  onDone: () => void
}) {
  const { t } = useTranslation()
  const { tender, award, to } = props
  const [date, setDate] = useState(todayIso)
  const [reason, setReason] = useState('')
  const label = (key: string) => t(`procurement.awards.${key}`)

  return (
    <EntryForm
      title={label(`moves.${to}`)}
      path={`/awards/${award.id}/moves`}
      body={() => ({ status: to, date, reason })}
      submitLabel={label(`moves.${to}`)}
      onDone={() => props.onDone()}
    >
      <PartyName party={award.supplier} withTaxId />
      <Text size="sm" c="dimmed">
        {label(`moveHints.${to}`)}
      </Text>
      <DateField
        label={label('date')}
        required
        min={to === 'active' ? latest(tender.opens_on, tender.closes_on) : award.date}
        max={todayIso()}
        value={date}
        onChange={setDate}
      />
      <ReasonField value={reason} onChange={setReason} />
    </EntryForm>
  )
}

type Opened =
  | { form: 'award'; award?: Award }
  | { form: 'move'; award: Award; to: AwardMove }
  | { form: 'contract'; award: Award }

/** Who won, what was signed with each and how it is being delivered. */
export function AwardsPanel({ tender, canEdit }: { tender: Tender; canEdit: boolean }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState<Opened | null>(null)
  const label = (key: string, options = {}) => t(`procurement.awards.${key}`, options)
  const underWay = canEdit && tender.status === 'active'
  const close = () => setOpen(null)

  /** What can be done with an award, in the state it and the purchase are. */
  function movesOf(award: Award): AwardMove[] {
    if (!underWay) return []
    if (award.status === 'pending') return ['active', 'unsuccessful']
    const free = award.contracts.every((contract) => contract.status === 'cancelled')
    return award.status === 'active' && free ? ['cancelled'] : []
  }

  return (
    <Stack gap="xs" component="section" aria-label={label('title')}>
      <Group justify="space-between">
        <Title order={4}>{label('title')}</Title>
        {underWay && (
          <Button size="xs" variant="default" onClick={() => setOpen({ form: 'award' })}>
            {label('add')}
          </Button>
        )}
      </Group>
      {tender.awards.length === 0 && <Text>{label('empty')}</Text>}
      {tender.awards.map((award) => {
        const standing = award.status === 'pending' || award.status === 'active'
        return (
          <Paper key={award.id} withBorder p="md">
            <Stack gap="sm">
              <Group justify="space-between" align="flex-start">
                <div>
                  <PartyName party={award.supplier} withTaxId />
                  {award.description && <Text size="sm">{award.description}</Text>}
                </div>
                <Stack gap={2} align="flex-end">
                  <Text fw={700}>{formatMoney(award.value, tender.currency, 2)}</Text>
                  <Group gap="xs">
                    <Text size="sm" c="dimmed">
                      {label(award.status === 'pending' ? 'proposedOn' : 'awardedOn', {
                        date: formatDate(award.date),
                      })}
                    </Text>
                    <StateBadge of="award" status={award.status} />
                  </Group>
                  {award.ended_on && (
                    <Text size="xs" c="dimmed">
                      {label('endedOn', { date: formatDate(award.ended_on) })}
                    </Text>
                  )}
                </Stack>
              </Group>
              {canEdit && standing && (
                <Group gap="xs">
                  {award.status === 'active' && (
                    <Button
                      size="compact-sm"
                      variant="light"
                      onClick={() => setOpen({ form: 'contract', award })}
                    >
                      {t('procurement.contracts.add')}
                    </Button>
                  )}
                  <Button
                    size="compact-sm"
                    variant="default"
                    onClick={() => setOpen({ form: 'award', award })}
                  >
                    {label('edit')}
                  </Button>
                  {movesOf(award).map((to) => (
                    <Button
                      key={to}
                      size="compact-sm"
                      variant={to === 'active' ? 'filled' : 'subtle'}
                      color={to === 'active' ? undefined : 'red'}
                      onClick={() => setOpen({ form: 'move', award, to })}
                    >
                      {label(`moves.${to}`)}
                    </Button>
                  ))}
                </Group>
              )}
              {award.contracts.map((contract) => (
                <ContractPanel
                  key={contract.id}
                  tender={tender}
                  award={award}
                  contract={contract}
                  canEdit={canEdit}
                />
              ))}
            </Stack>
          </Paper>
        )
      })}
      {open?.form === 'award' && (
        <AwardForm tender={tender} award={open.award} onDone={close} />
      )}
      {open?.form === 'move' && (
        <AwardMoveForm tender={tender} award={open.award} to={open.to} onDone={close} />
      )}
      {open?.form === 'contract' && (
        <ContractForm tender={tender} award={open.award} onDone={close} />
      )}
    </Stack>
  )
}
