import { Alert, Button, Group, NativeSelect, SimpleGrid, Stack, Table, Text, Textarea, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useConfirm } from '../../platform/confirmContext'
import { DateField } from '../../platform/DateField'
import { formatDate, formatMoney, todayIso } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { amountText } from '../../platform/money/amounts'
import { MoneyInput } from '../../platform/money/MoneyInput'
import type { SubjectRef } from '../../platform/subjects/types'
import { send, useAction } from './api'
import { StateBadge } from './Badges'
import { EntryForm } from './EntryForm'
import { typedAmount } from './format'
import { PartyName } from '../../platform/parties/PartyName'
import { PartySelect } from './PartySelect'
import { type Offer, OFFER_STATUSES, type OfferStatus, type Tender } from './types'

function OfferForm(props: { tender: Tender; offer?: Offer; onDone: () => void }) {
  const { t } = useTranslation()
  const { tender, offer } = props
  const [tenderer, setTenderer] = useState<SubjectRef | null>(null)
  const [receivedOn, setReceivedOn] = useState(offer?.received_on ?? todayIso())
  const [amount, setAmount] = useState(amountText(offer?.amount ?? null))
  const [status, setStatus] = useState<OfferStatus>(offer?.status ?? 'valid')
  const [notes, setNotes] = useState(offer?.notes ?? '')
  const label = (key: string) => t(`procurement.offers.${key}`)

  return (
    <EntryForm
      title={label(offer ? 'edit' : 'add')}
      method={offer ? 'PATCH' : 'POST'}
      path={offer ? `/offers/${offer.id}` : `/tenders/${tender.id}/offers`}
      body={() => ({
        ...(!offer && { tenderer }),
        received_on: receivedOn,
        amount: typedAmount(amount),
        status,
        notes,
      })}
      onDone={() => props.onDone()}
    >
      {offer ? (
        <PartyName party={offer.tenderer} withTaxId />
      ) : (
        <PartySelect label={label('tenderer')} onChange={setTenderer} />
      )}
      <SimpleGrid cols={{ base: 1, xs: 2 }}>
        <DateField
          label={label('receivedOn')}
          required
          min={tender.opens_on}
          max={todayIso()}
          value={receivedOn}
          onChange={setReceivedOn}
        />
        <NativeSelect
          label={label('status')}
          value={status}
          data={OFFER_STATUSES.map((value) => ({
            value,
            label: t(`procurement.statuses.offer.${value}`),
          }))}
          onChange={(event) => setStatus(event.currentTarget.value as OfferStatus)}
        />
      </SimpleGrid>
      <MoneyInput
        label={label('amount')}
        description={label('amountHint')}
        currency={tender.currency}
        value={amount}
        onChange={setAmount}
      />
      <Textarea
        label={label('notes')}
        description={label('notesHint')}
        rows={2}
        maxLength={500}
        value={notes}
        onChange={(event) => setNotes(event.currentTarget.value)}
      />
    </EntryForm>
  )
}

/** Who offered and how much: only for whoever loads data, until there is an award. */
export function OffersPanel({ tender, canEdit }: { tender: Tender; canEdit: boolean }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState<Offer | 'new' | null>(null)
  const action = useAction()
  const confirm = useConfirm()
  const label = (key: string, options = {}) => t(`procurement.offers.${key}`, options)
  const help = (key: string) => t(`procurement.help.offers.${key}`)
  const canChange = canEdit && tender.status === 'active'
  const { offers } = tender
  const reserved = !tender.awards.some((award) => award.status === 'active')
  // Only what was valid competes.
  const best = offers?.find((offer) => offer.status === 'valid' && offer.amount !== null)

  async function remove(offer: Offer) {
    const sure = await confirm({
      message: label('deleteConfirm', { name: offer.tenderer.name ?? '' }),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (sure) await action.run(() => send('DELETE', `/offers/${offer.id}`))
  }

  return (
    <Stack gap="xs" component="section" aria-label={label('title')}>
      <Group justify="space-between">
        <Title order={4}>{label('title')}</Title>
        {canChange && (
          <Button size="xs" variant="default" onClick={() => setOpen('new')}>
            {label('add')}
          </Button>
        )}
      </Group>
      {offers !== null && reserved && (
        <Text size="sm" c="dimmed">
          {label('reservedHint')}
        </Text>
      )}
      {action.error && <Alert color="red">{action.error}</Alert>}
      {offers === null && <Text>{label('reserved')}</Text>}
      {offers?.length === 0 && <Text>{label('empty')}</Text>}
      {offers && offers.length > 0 && (
        <Table.ScrollContainer minWidth={640}>
          <Table verticalSpacing={6}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={help('tenderer')}>{label('tenderer')}</HelpTh>
                <HelpTh help={help('receivedOn')}>{label('receivedOn')}</HelpTh>
                <HelpTh help={help('status')}>{label('status')}</HelpTh>
                <HelpTh help={help('amount')} ta="right">
                  {label('amount')}
                </HelpTh>
                {canChange && <Table.Th />}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {offers.map((offer) => (
                <Table.Tr key={offer.id}>
                  <Table.Td>
                    <PartyName party={offer.tenderer} withTaxId />
                    {offer.notes && (
                      <Text size="xs" fs="italic" style={{ overflowWrap: 'anywhere' }}>
                        {offer.notes}
                      </Text>
                    )}
                  </Table.Td>
                  <Table.Td>{formatDate(offer.received_on)}</Table.Td>
                  <Table.Td>
                    <StateBadge of="offer" status={offer.status} />
                  </Table.Td>
                  <Table.Td ta="right" fw={offer === best ? 700 : undefined}>
                    {formatMoney(offer.amount, tender.currency, 2)}
                  </Table.Td>
                  {canChange && (
                    <Table.Td>
                      <Group gap="xs" justify="flex-end" wrap="nowrap">
                        <Button
                          size="compact-xs"
                          variant="default"
                          aria-label={label('editNamed', { name: offer.tenderer.name })}
                          onClick={() => setOpen(offer)}
                        >
                          {t('app.edit')}
                        </Button>
                        <Button
                          size="compact-xs"
                          variant="subtle"
                          color="red"
                          aria-label={label('deleteNamed', { name: offer.tenderer.name })}
                          onClick={() => void remove(offer)}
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
      {open && (
        <OfferForm
          tender={tender}
          offer={open === 'new' ? undefined : open}
          onDone={() => setOpen(null)}
        />
      )}
    </Stack>
  )
}
