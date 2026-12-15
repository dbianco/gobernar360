import { Alert, Button, Group, Stack, Switch, Text, Textarea, Title } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client'
import { type AiSettings, PROMPT_MAX } from '../assistant/types'
import { errorMessage } from '../errorMessage'
import { useAction } from '../useAction'
import { useSettingsScope } from './scope'

const KEY = 'ai-settings'

/** Whether the municipality uses the assistant, and what it asks of it. */
export function AiForm() {
  const { t } = useTranslation()
  const { base } = useSettingsScope()
  const path = `${base}/settings/ai`
  const settings = useQuery({ queryKey: [KEY], queryFn: () => api<AiSettings>(path) })
  const saving = useAction([KEY, 'assistant'])
  const [enabled, setEnabled] = useState<boolean | null>(null)
  const [prompt, setPrompt] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const label = (name: string, options = {}) => t(`settings.ai.${name}`, options)

  const data = settings.data
  // Until something is changed, the form shows what is saved.
  const isOn = enabled ?? data?.enabled ?? false
  const text = prompt ?? data?.prompt ?? ''
  const tooLong = text.length > PROMPT_MAX
  const locked = data !== undefined && (!data.token_loaded || !data.allowed)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaved(false)
    const done = await saving.run(() =>
      api<AiSettings>(path, { method: 'PUT', body: { enabled: isOn, prompt: text } }),
    )
    if (done !== undefined) {
      setEnabled(null)
      setPrompt(null)
      setSaved(true)
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        <Title order={3}>{label('title')}</Title>
        <Text size="sm">{label('intro')}</Text>
        {settings.isError && <Alert color="red">{errorMessage(settings.error)}</Alert>}
        {saving.error && <Alert color="red">{saving.error}</Alert>}
        {data && (
          <>
            {locked && (
              <Alert color="yellow">
                {label(data.token_loaded ? 'closed' : 'noToken')}
              </Alert>
            )}
            <Switch
              label={label('enable')}
              checked={isOn}
              disabled={locked}
              onChange={(event) => {
                setSaved(false)
                setEnabled(event.currentTarget.checked)
              }}
            />
            <Textarea
              label={label('prompt')}
              description={label('promptHint')}
              rows={8}
              resize="vertical"
              value={text}
              error={tooLong ? label('tooLong', { max: PROMPT_MAX }) : undefined}
              onChange={(event) => {
                setSaved(false)
                setPrompt(event.currentTarget.value)
              }}
            />
            <Text size="xs" c={tooLong ? 'red' : 'dimmed'}>
              {label('counter', { count: text.length, max: PROMPT_MAX })}
            </Text>
            <Text size="xs" c="dimmed">
              {label('notice')}
            </Text>
            <Group>
              <Button type="submit" loading={saving.pending} disabled={tooLong}>
                {t('app.save')}
              </Button>
              {saved && <Text size="sm">{t('settings.saved')}</Text>}
            </Group>
          </>
        )}
      </Stack>
    </form>
  )
}
