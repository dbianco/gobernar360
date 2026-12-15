import {
  Alert,
  Button,
  Group,
  Loader,
  NumberInput,
  PasswordInput,
  SimpleGrid,
  Stack,
  Switch,
  Text,
  TextInput,
} from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../api/client'
import { type AiInstallation, type AiMunicipality, CAP_MAX } from './assistant/types'
import { errorMessage } from './errorMessage'
import { formatNumber } from './format'
import { useAction } from './useAction'

const CAPS = [
  'regenerations_per_day',
  'messages_per_user_day',
  'messages_per_municipality_day',
] as const

type Cap = (typeof CAPS)[number]
type Typed = number | string

const valid = (value: Typed) =>
  value === '' || (typeof value === 'number' && value >= 0 && value <= CAP_MAX)

/** The provider the whole installation talks to: its token, its model and the default caps. */
export function InstallationAiPanel() {
  const { t } = useTranslation()
  const installation = useQuery({
    queryKey: ['platform', 'ai'],
    queryFn: () => api<AiInstallation>('/platform/ai'),
  })

  return (
    <Stack>
      <Text size="sm">{t('platform.ai.intro')}</Text>
      {installation.isLoading && <Loader aria-label={t('app.loading')} />}
      {installation.isError && <Alert color="red">{errorMessage(installation.error)}</Alert>}
      {installation.data && <InstallationForm data={installation.data} />}
    </Stack>
  )
}

function InstallationForm({ data }: { data: AiInstallation }) {
  const { t } = useTranslation()
  const label = (name: string, options = {}) => t(`platform.ai.${name}`, options)
  const saving = useAction(['platform'])
  const [token, setToken] = useState('')
  const [model, setModel] = useState(data.model)
  const [caps, setCaps] = useState<Record<Cap, Typed>>({
    regenerations_per_day: data.regenerations_per_day,
    messages_per_user_day: data.messages_per_user_day,
    messages_per_municipality_day: data.messages_per_municipality_day,
  })
  const [saved, setSaved] = useState(false)
  const ready = CAPS.every((cap) => caps[cap] !== '' && valid(caps[cap])) && model.trim() !== ''

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaved(false)
    const body = {
      // Left empty, the token that is loaded stays.
      ...(token.trim() ? { token: token.trim() } : {}),
      model: model.trim(),
      ...Object.fromEntries(CAPS.map((cap) => [cap, Number(caps[cap])])),
    }
    const done = await saving.run(() => api<AiInstallation>('/platform/ai', { method: 'PUT', body }))
    if (done !== undefined) {
      setToken('')
      setSaved(true)
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {saving.error && <Alert color="red">{saving.error}</Alert>}
        <PasswordInput
          label={label('token')}
          description={label('tokenHint')}
          placeholder={data.token_loaded ? label('loaded') : ''}
          autoComplete="off"
          value={token}
          onChange={(event) => setToken(event.currentTarget.value)}
        />
        <TextInput
          label={label('model')}
          value={model}
          onChange={(event) => setModel(event.currentTarget.value)}
          maxLength={100}
        />
        <CapFields caps={caps} onChange={setCaps} />
        <Group>
          <Button type="submit" loading={saving.pending} disabled={!ready}>
            {t('app.save')}
          </Button>
          {saved && <Text size="sm">{t('settings.saved')}</Text>}
        </Group>
      </Stack>
    </form>
  )
}

/** The three limits, each a number from 0 to 1000 (an empty one only where it may be). */
function CapFields<T extends Typed | null>({
  caps,
  onChange,
  hint,
}: {
  caps: Record<Cap, T>
  onChange: (caps: Record<Cap, T>) => void
  hint?: boolean
}) {
  const { t } = useTranslation()
  return (
    <SimpleGrid cols={{ base: 1, sm: 3 }}>
      {CAPS.map((cap) => (
        <NumberInput
          key={cap}
          label={t(`platform.ai.caps.${cap}`)}
          description={hint ? t('platform.ai.capHint') : undefined}
          min={0}
          max={CAP_MAX}
          allowDecimal={false}
          value={caps[cap] ?? ''}
          error={valid(caps[cap] ?? '') ? undefined : t('platform.ai.capInvalid', { max: CAP_MAX })}
          onChange={(value) => onChange({ ...caps, [cap]: value as T })}
        />
      ))}
    </SimpleGrid>
  )
}

/** What the operator decides about the assistant for one municipality, and what it used. */
export function MunicipalityAiPanel({ municipalityId }: { municipalityId: string }) {
  const path = `/platform/municipalities/${municipalityId}/ai`
  const { t } = useTranslation()
  const query = useQuery({
    queryKey: ['platform', 'ai', municipalityId],
    queryFn: () => api<AiMunicipality>(path),
  })

  return (
    <Stack>
      {query.isLoading && <Loader aria-label={t('app.loading')} />}
      {query.isError && <Alert color="red">{errorMessage(query.error)}</Alert>}
      {query.data && <MunicipalityForm data={query.data} path={path} />}
    </Stack>
  )
}

function MunicipalityForm({ data, path }: { data: AiMunicipality; path: string }) {
  const { t } = useTranslation()
  const label = (name: string, options = {}) => t(`platform.ai.${name}`, options)
  const saving = useAction(['platform'])
  const [allowed, setAllowed] = useState(data.allowed)
  // An empty field is the installation's value.
  const [caps, setCaps] = useState<Record<Cap, Typed>>({
    regenerations_per_day: data.regenerations_per_day ?? '',
    messages_per_user_day: data.messages_per_user_day ?? '',
    messages_per_municipality_day: data.messages_per_municipality_day ?? '',
  })
  const [saved, setSaved] = useState(false)
  const ready = CAPS.every((cap) => valid(caps[cap]))

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaved(false)
    const body = {
      allowed,
      ...Object.fromEntries(CAPS.map((cap) => [cap, caps[cap] === '' ? null : Number(caps[cap])])),
    }
    const done = await saving.run(() => api<AiMunicipality>(path, { method: 'PUT', body }))
    if (done !== undefined) setSaved(true)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {saving.error && <Alert color="red">{saving.error}</Alert>}
        <Switch
          label={label('allowed')}
          checked={allowed}
          onChange={(event) => setAllowed(event.currentTarget.checked)}
        />
        <CapFields caps={caps} onChange={setCaps} hint />
        <Text size="sm" fw={500}>
          {label('usage.title')}
        </Text>
        <Text size="sm">
          {label('usage.text', {
            reports: formatNumber(data.usage.reports, 0),
            messages: formatNumber(data.usage.messages, 0),
            input: formatNumber(data.usage.input_tokens, 0),
            output: formatNumber(data.usage.output_tokens, 0),
          })}
        </Text>
        <Group>
          <Button type="submit" loading={saving.pending} disabled={!ready}>
            {t('app.save')}
          </Button>
          {saved && <Text size="sm">{t('settings.saved')}</Text>}
        </Group>
      </Stack>
    </form>
  )
}
