import {
  Alert,
  Button,
  Checkbox,
  Group,
  NativeSelect,
  NumberInput,
  SimpleGrid,
  Stack,
  Textarea,
  TextInput,
} from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { DateField } from '../../platform/DateField'
import { todayIso } from '../../platform/format'
import { TimeField } from '../../platform/TimeField'
import { send, useAction } from './api'
import { type Incident, type Kind, KINDS, type Vehicle, VEHICLES } from './types'

/** Record an incident, or correct one. There is nowhere to say who was in it. */
export function IncidentForm(props: {
  incident?: Incident
  onDone: (saved?: Incident) => void
}) {
  const { t } = useTranslation()
  const action = useAction()
  const editing = props.incident
  const [date, setDate] = useState(() => editing?.date ?? todayIso())
  const [time, setTime] = useState(editing?.time ?? '')
  const [kind, setKind] = useState<Kind>(editing?.kind ?? 'collision')
  const [injured, setInjured] = useState<number | string>(editing?.injured ?? 0)
  const [killed, setKilled] = useState<number | string>(editing?.killed ?? 0)
  const [vehicles, setVehicles] = useState<string[]>(editing?.vehicles ?? [])
  const [address, setAddress] = useState(editing?.address ?? '')
  const [circumstances, setCircumstances] = useState(editing?.circumstances ?? '')
  const label = (key: string) => t(`traffic.form.${key}`)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const body = {
      date,
      time: time || null,
      kind,
      // An empty box is nobody.
      injured: Number(injured),
      killed: Number(killed),
      vehicles: vehicles as Vehicle[],
      address,
      circumstances,
    }
    const saved = await action.run(() =>
      editing
        ? send<Incident>('PATCH', `/incidents/${editing.id}`, body)
        : send<Incident>('POST', '/incidents', body),
    )
    if (saved) props.onDone(saved)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        <SimpleGrid cols={{ base: 1, xs: 2 }}>
          <DateField label={label('date')} required value={date} onChange={setDate} max={todayIso()} />
          <TimeField label={label('time')} value={time} onChange={setTime} />
        </SimpleGrid>
        <NativeSelect
          label={label('kind')}
          value={kind}
          onChange={(event) => setKind(event.currentTarget.value as Kind)}
          data={KINDS.map((value) => ({ value, label: t(`traffic.kinds.${value}`) }))}
        />
        <SimpleGrid cols={2}>
          <NumberInput
            label={label('injured')}
            min={0}
            max={999}
            allowDecimal={false}
            allowNegative={false}
            value={injured}
            onChange={setInjured}
          />
          <NumberInput
            label={label('killed')}
            min={0}
            max={999}
            allowDecimal={false}
            allowNegative={false}
            value={killed}
            onChange={setKilled}
          />
        </SimpleGrid>
        <Checkbox.Group label={label('vehicles')} value={vehicles} onChange={setVehicles}>
          <SimpleGrid cols={{ base: 2, xs: 4 }} mt="xs">
            {VEHICLES.map((value) => (
              <Checkbox key={value} value={value} label={t(`traffic.vehicles.${value}`)} />
            ))}
          </SimpleGrid>
        </Checkbox.Group>
        <TextInput
          label={label('address')}
          description={label('addressHint')}
          maxLength={200}
          value={address}
          onChange={(event) => setAddress(event.currentTarget.value)}
        />
        <Textarea
          label={label('circumstances')}
          description={label('circumstancesHint')}
          rows={4}
          maxLength={5000}
          value={circumstances}
          onChange={(event) => setCircumstances(event.currentTarget.value)}
        />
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
