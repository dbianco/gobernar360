import { Alert, Button, Group, Stack, Textarea, Title } from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client'
import { errorMessage } from '../errorMessage'
import { malformed, parseEmails } from './emails'
import { useSettingsScope } from './scope'
import type { MunicipalitySettings } from './types'
import { useSaveSettings } from './useSaveSettings'

interface AddressesProps {
  /** Where its texts are. */
  texts: 'settings.recipients' | 'settings.digest'
  addresses: string[]
  /** Saves them and answers the ones that were kept. */
  save: (emails: string[]) => Promise<string[]>
}

/** A list of email addresses that is saved by itself. */
function AddressesForm({ texts, addresses, save }: AddressesProps) {
  const { t } = useTranslation()
  const [text, setText] = useState(addresses.join(', '))
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [pending, setPending] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaved(false)
    const emails = parseEmails(text)
    const invalid = malformed(emails)
    if (invalid.length > 0) {
      setError(t('settings.recipients.invalid', { emails: invalid.join(', ') }))
      return
    }
    setPending(true)
    setError(null)
    try {
      setText((await save(emails)).join(', '))
      setSaved(true)
    } catch (caught) {
      setError(errorMessage(caught))
    } finally {
      setPending(false)
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        <Title order={3}>{t(`${texts}.title`)}</Title>
        {saved && <Alert color="green">{t('settings.saved')}</Alert>}
        {error && <Alert color="red">{error}</Alert>}
        <Textarea
          label={t(`${texts}.label`)}
          description={t(`${texts}.hint`)}
          placeholder={t('settings.recipients.placeholder')}
          autosize
          minRows={2}
          value={text}
          onChange={(event) => {
            setText(event.currentTarget.value)
            setSaved(false)
          }}
        />
        <Group justify="flex-end">
          <Button type="submit" loading={pending}>
            {t(`${texts}.save`)}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

/** Who receives the notification emails. */
export function RecipientsForm({ settings }: { settings: MunicipalitySettings }) {
  const save = useSaveSettings()
  return (
    <AddressesForm
      texts="settings.recipients"
      addresses={settings.notification_emails}
      save={async (emails) => {
        const saved = await save({ notification_emails: emails, sso_enabled: settings.sso_enabled })
        return saved.notification_emails
      }}
    />
  )
}

/** Who receives the weekly digest. */
export function DigestForm({ settings }: { settings: MunicipalitySettings }) {
  const queryClient = useQueryClient()
  const { base, settingsKey } = useSettingsScope()
  return (
    <AddressesForm
      texts="settings.digest"
      addresses={settings.digest_emails}
      save={async (emails) => {
        const saved = await api<MunicipalitySettings>(`${base}/settings/digest`, {
          method: 'PUT',
          body: { digest_emails: emails },
        })
        queryClient.setQueryData(settingsKey, saved)
        return saved.digest_emails
      }}
    />
  )
}
