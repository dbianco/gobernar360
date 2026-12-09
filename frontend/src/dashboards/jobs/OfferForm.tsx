import { Alert, Button, Group, NumberInput, SimpleGrid, Stack, Text, Textarea, TextInput } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { DateField } from '../../platform/DateField'
import { todayIso } from '../../platform/format'
import { PartyName } from '../../platform/parties/PartyName'
import { PartySelect } from '../../platform/parties/PartySelect'
import { refOfParty } from '../../platform/parties/types'
import { send, useAction, useEmployers } from './api'
import type { Offer } from './types'

/** Load a job somebody offers, or correct it. */
export function OfferForm(props: { offer?: Offer; onDone: (saved?: Offer) => void }) {
  const { t } = useTranslation()
  const action = useAction()
  const editing = props.offer
  // Somebody this member may not know stays who it is unless another is chosen.
  const hidden = editing !== undefined && editing.employer.access !== 'visible'
  const [employer, setEmployer] = useState(() => refOfParty(editing?.employer ?? null))
  const [title, setTitle] = useState(editing?.title ?? '')
  const [requirements, setRequirements] = useState(editing?.requirements ?? '')
  const [description, setDescription] = useState(editing?.description ?? '')
  const [openings, setOpenings] = useState<number | string>(editing?.openings ?? 1)
  const [openedOn, setOpenedOn] = useState(() => editing?.opened_on ?? todayIso())
  const [closesOn, setClosesOn] = useState(editing?.closes_on ?? '')
  const label = (key: string) => t(`jobs.offerForm.${key}`)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const body = {
      ...(employer && { employer }),
      title,
      requirements,
      description,
      openings: Number(openings),
      opened_on: openedOn,
      closes_on: closesOn || null,
    }
    const saved = await action.run(() =>
      editing
        ? send<Offer>('PATCH', `/offers/${editing.id}`, body)
        : send<Offer>('POST', '/offers', body),
    )
    if (saved) props.onDone(saved)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        {hidden && (
          <Text size="sm">
            {label('employerNow')} <PartyName party={editing.employer} />
          </Text>
        )}
        <PartySelect
          label={label(hidden ? 'anotherEmployer' : 'employer')}
          hint={label('employerHint')}
          useParties={useEmployers}
          initial={hidden ? undefined : editing?.employer}
          required={!hidden}
          onChange={setEmployer}
        />
        <TextInput
          label={label('title')}
          placeholder={label('titleHint')}
          required
          maxLength={200}
          value={title}
          onChange={(event) => setTitle(event.currentTarget.value)}
        />
        <Textarea
          label={label('requirements')}
          description={label('publicHint')}
          rows={3}
          maxLength={5000}
          value={requirements}
          onChange={(event) => setRequirements(event.currentTarget.value)}
        />
        <Textarea
          label={label('description')}
          description={label('publicHint')}
          rows={3}
          maxLength={5000}
          value={description}
          onChange={(event) => setDescription(event.currentTarget.value)}
        />
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          <NumberInput
            label={label('openings')}
            required
            min={1}
            max={999}
            allowDecimal={false}
            value={openings}
            onChange={setOpenings}
          />
          <DateField
            label={label('openedOn')}
            required
            max={todayIso()}
            value={openedOn}
            onChange={setOpenedOn}
          />
          <DateField
            label={label('closesOn')}
            min={openedOn}
            value={closesOn}
            onChange={setClosesOn}
          />
        </SimpleGrid>
        <Group justify="flex-end">
          <Button variant="default" onClick={() => props.onDone()}>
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
