import { Alert, Button, Group, Loader, NumberInput, Stack, Text, TextInput, Title } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { IndicatorTargets } from '../../platform/indicators/IndicatorTargets'
import { KEY, send, useAction, useSettings } from './api'
import { formatTaxId } from '../../platform/parties/types'
import type { Settings } from './types'

const MAX_DAYS = 60

function SettingsForm({ settings }: { settings: Settings }) {
  const { t } = useTranslation()
  const [name, setName] = useState(settings.buyer_name)
  const [taxId, setTaxId] = useState(formatTaxId(settings.buyer_tax_id))
  const [days, setDays] = useState<number | string>(settings.closing_alert_days)
  const [saved, setSaved] = useState(false)
  const action = useAction()
  const label = (key: string) => t(`procurement.parameters.${key}`)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaved(false)
    const body = { buyer_name: name, buyer_tax_id: taxId, closing_alert_days: Number(days) }
    setSaved((await action.run(() => send('PUT', '/settings', body))) !== undefined)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack maw={520}>
        {action.error && <Alert color="red">{action.error}</Alert>}
        <TextInput
          label={label('buyerName')}
          description={label('buyerNameHint')}
          maxLength={200}
          value={name}
          onChange={(event) => setName(event.currentTarget.value)}
        />
        <TextInput
          label={label('buyerTaxId')}
          description={label('buyerTaxIdHint')}
          maxLength={13}
          pattern="\d{2}-?\d{8}-?\d"
          title={label('taxIdPattern')}
          value={taxId}
          onChange={(event) => setTaxId(event.currentTarget.value)}
        />
        <NumberInput
          label={label('alertDays')}
          description={label('alertDaysHint')}
          min={0}
          max={MAX_DAYS}
          allowDecimal={false}
          required
          value={days}
          onChange={setDays}
        />
        <Group>
          <Button type="submit" loading={action.pending}>
            {t('app.save')}
          </Button>
          {saved && <Text size="sm">{label('saved')}</Text>}
        </Group>
      </Stack>
    </form>
  )
}

/** Who the municipality is when it buys, when it is told that a call closes, and its targets. */
export function ParametersPage() {
  const { t } = useTranslation()
  const settings = useSettings()
  const title = t('procurement.parameters.title')
  return (
    <Stack gap="xl">
      <Stack gap="sm" component="section" aria-label={title}>
        <Title order={4}>{title}</Title>
        {settings.isLoading && <Loader aria-label={t('app.loading')} />}
        {settings.isError && <Alert color="red">{errorMessage(settings.error)}</Alert>}
        {settings.data && <SettingsForm settings={settings.data} />}
      </Stack>
      <IndicatorTargets dashboardKey={KEY} />
    </Stack>
  )
}
