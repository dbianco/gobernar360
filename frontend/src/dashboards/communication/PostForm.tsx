import { Alert, Button, Group, NativeSelect, NumberInput, SimpleGrid, Stack, Text, Textarea, TextInput } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { DateField } from '../../platform/DateField'
import { todayIso } from '../../platform/format'
import { send, useAccounts, useAction } from './api'
import { FIGURES, FORMATS, type Figure, type Post, type PostFormat } from './types'

type Figures = Record<Figure, number | string>

const figuresOf = (post?: Post): Figures =>
  Object.fromEntries(FIGURES.map((name) => [name, post?.[name] ?? ''])) as Figures

/** Load a post and the figures of its network's statistics, or correct them. */
export function PostForm(props: { post?: Post; onDone: (saved?: Post) => void }) {
  const { t } = useTranslation()
  const action = useAction()
  const accounts = useAccounts()
  const editing = props.post
  const [accountId, setAccountId] = useState(editing?.account_id ?? '')
  const [publishedOn, setPublishedOn] = useState(editing?.published_on ?? todayIso())
  const [url, setUrl] = useState(editing?.url ?? '')
  const [format, setFormat] = useState<PostFormat>(editing?.format ?? 'photo')
  const [summary, setSummary] = useState(editing?.summary ?? '')
  const [figures, setFigures] = useState(() => figuresOf(editing))
  const [asOf, setAsOf] = useState(editing?.metrics_as_of ?? '')
  const label = (key: string) => t(`communication.postForm.${key}`)
  // An inactive account stays for the post that already has it.
  const choices = (accounts.data ?? []).filter(
    (account) => account.active || account.id === editing?.account_id,
  )
  const chosen = accountId || choices[0]?.id || ''

  async function submit(event: FormEvent) {
    event.preventDefault()
    const given = Object.fromEntries(
      FIGURES.map((name) => [name, figures[name] === '' ? null : Number(figures[name])]),
    )
    const hasFigures = Object.values(given).some((value) => value !== null)
    const body = {
      account_id: chosen,
      published_on: publishedOn,
      url,
      format,
      summary,
      ...given,
      metrics_as_of: hasFigures ? asOf || todayIso() : null,
    }
    const saved = await action.run(() =>
      editing ? send<Post>('PUT', `/posts/${editing.id}`, body) : send<Post>('POST', '/posts', body),
    )
    if (saved) props.onDone(saved)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        {accounts.data && choices.length === 0 && <Alert color="yellow">{label('noAccounts')}</Alert>}
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <NativeSelect
            label={label('account')}
            value={chosen}
            onChange={(event) => setAccountId(event.currentTarget.value)}
            data={choices.map((account) => ({ value: account.id, label: account.label }))}
          />
          <DateField
            label={label('publishedOn')}
            required
            max={todayIso()}
            value={publishedOn}
            onChange={setPublishedOn}
          />
        </SimpleGrid>
        <TextInput
          label={label('url')}
          description={label('urlHint')}
          required
          maxLength={2000}
          value={url}
          onChange={(event) => setUrl(event.currentTarget.value)}
        />
        <NativeSelect
          label={label('format')}
          value={format}
          onChange={(event) => setFormat(event.currentTarget.value as PostFormat)}
          data={FORMATS.map((value) => ({ value, label: t(`communication.formats.${value}`) }))}
        />
        <Textarea
          label={label('summary')}
          description={label('summaryHint')}
          rows={2}
          maxLength={200}
          value={summary}
          onChange={(event) => setSummary(event.currentTarget.value)}
        />
        <Text size="sm" fw={600}>
          {label('figures')}
        </Text>
        <Text size="sm" c="dimmed">
          {label('figuresHint')}
        </Text>
        <SimpleGrid cols={{ base: 2, sm: 4 }}>
          {FIGURES.map((name) => (
            <NumberInput
              key={name}
              label={t(`communication.figures.${name}`)}
              min={0}
              allowDecimal={false}
              allowNegative={false}
              thousandSeparator="."
              decimalSeparator=","
              value={figures[name]}
              onChange={(value) => setFigures((current) => ({ ...current, [name]: value }))}
            />
          ))}
        </SimpleGrid>
        <DateField
          label={label('asOf')}
          max={todayIso()}
          value={asOf}
          onChange={setAsOf}
          maw={220}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={() => props.onDone()}>
            {t('app.cancel')}
          </Button>
          <Button type="submit" loading={action.pending} disabled={!chosen}>
            {t('app.save')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}
