import { Alert, Anchor, Button, Group, Loader, Modal, Stack, Switch, Text, Title } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { useConfirm } from '../../platform/confirmContext'
import { DateField } from '../../platform/DateField'
import { errorMessage } from '../../platform/errorMessage'
import { Field } from '../../platform/Field'
import { formatDate, formatTimestampDate, todayIso } from '../../platform/format'
import { SharePanel } from '../../platform/SharePanel'
import { BASE_PATH, KEY, send, useAction, useSurvey } from './api'
import { ResultsPanel } from './ResultsPanel'
import { StateBadge } from './StateBadge'
import { SurveyForm } from './SurveyForm'
import type { Survey } from './types'

/** Until when it can be answered and whether the public page shows it, while it is open. */
function OpenSettings({ survey, onDone }: { survey: Survey; onDone: () => void }) {
  const { t } = useTranslation()
  const action = useAction()
  const [closesOn, setClosesOn] = useState(survey.closes_on ?? '')
  const [listed, setListed] = useState(survey.is_listed)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const body = { closes_on: closesOn || null, is_listed: listed }
    if (await action.run(() => send('PATCH', `/surveys/${survey.id}`, body))) onDone()
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        <DateField
          label={t('surveys.form.closesOn')}
          value={closesOn}
          onChange={setClosesOn}
          min={todayIso()}
        />
        <Switch
          label={t('surveys.form.listed')}
          description={t('surveys.form.listedHint')}
          checked={listed}
          onChange={(event) => setListed(event.currentTarget.checked)}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onDone}>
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

/** What a draft asks, as the residents will read it. */
function Questions({ survey }: { survey: Survey }) {
  const { t } = useTranslation()
  return (
    <Stack gap="xs" component="section" aria-label={t('surveys.form.questions')}>
      <Title order={4}>{t('surveys.form.questions')}</Title>
      {survey.questions.length === 0 && <Text c="dimmed">{t('surveys.detail.noQuestions')}</Text>}
      <ol style={{ margin: 0, paddingInlineStart: '1.5rem' }}>
        {survey.questions.map((question) => (
          <li key={question.id}>
            <Text>{question.text}</Text>
            <Text size="sm" c="dimmed">
              {question.kind === 'rating'
                ? question.topic
                  ? t('surveys.detail.ratingAbout', {
                      topic: t(`surveys.topics.${question.topic}`),
                    })
                  : t('surveys.detail.rating')
                : question.options.map((option) => option.text).join(' · ')}
            </Text>
          </li>
        ))}
      </ol>
    </Stack>
  )
}

/** One survey: while a draft, what it will ask; once open, how to share it and what was answered. */
export function SurveyPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const confirm = useConfirm()
  const survey = useSurvey(id)
  const action = useAction()
  const [dialog, setDialog] = useState<'edit' | 'settings' | null>(null)
  const label = (key: string, options = {}) => t(`surveys.detail.${key}`, options)

  if (survey.isError) return <Alert color="red">{errorMessage(survey.error)}</Alert>
  const data = survey.data
  if (!data) return <Loader aria-label={t('app.loading')} />
  const isEditor = hasLevel(me, KEY, 'editor')
  const isAdmin = hasLevel(me, KEY, 'admin')
  const isDraft = data.state === 'draft'

  async function ask(key: 'open' | 'close' | 'remove', danger: boolean) {
    return confirm({
      message: label(`${key}Confirm`, { count: data!.responses }),
      confirmLabel: label(key),
      danger,
    })
  }
  async function move(key: 'open' | 'close', path: string) {
    if (await ask(key, false)) await action.run(() => send('POST', `/surveys/${id}/${path}`))
  }
  async function copy() {
    const made = await action.run(() => send<Survey>('POST', `/surveys/${id}/copies`))
    if (made) navigate(`${BASE_PATH}/surveys/${made.id}`)
  }
  async function remove() {
    if (!(await ask('remove', true))) return
    // Left before its queries are asked again, which would say that it is not there.
    await action.run(async () => {
      await send('DELETE', `/surveys/${id}`)
      navigate(`${BASE_PATH}/surveys`)
    })
  }

  return (
    <Stack>
      <Anchor component={Link} to={`${BASE_PATH}/surveys`} size="sm">
        {label('back')}
      </Anchor>
      <Group gap="sm">
        <Title order={3}>{data.title}</Title>
        <StateBadge state={data.state} />
      </Group>
      {action.error && <Alert color="red">{action.error}</Alert>}
      {isDraft && dialog === 'edit' ? (
        <SurveyForm
          survey={data}
          onSaved={() => setDialog(null)}
          onCancel={() => setDialog(null)}
        />
      ) : (
        <>
          {isEditor && (
            <Group gap="xs" component="section" aria-label={label('actions')}>
              {isDraft && isAdmin && (
                <Button
                  disabled={data.questions.length === 0}
                  onClick={() => void move('open', 'opening')}
                >
                  {label('open')}
                </Button>
              )}
              {isDraft && (
                <Button variant="default" onClick={() => setDialog('edit')}>
                  {t('app.edit')}
                </Button>
              )}
              {data.state === 'open' && isAdmin && (
                <>
                  <Button variant="default" onClick={() => setDialog('settings')}>
                    {label('settings')}
                  </Button>
                  <Button variant="default" onClick={() => void move('close', 'closing')}>
                    {label('close')}
                  </Button>
                </>
              )}
              <Button variant="default" onClick={() => void copy()}>
                {label('copy')}
              </Button>
              {(isDraft || isAdmin) && (
                <Button variant="subtle" color="red" onClick={() => void remove()}>
                  {label('remove')}
                </Button>
              )}
            </Group>
          )}
          {isDraft && !isAdmin && isEditor && <Text c="dimmed">{label('adminOpens')}</Text>}
          {data.intro && <Field label={label('intro')}>{data.intro}</Field>}
          <Group gap="xl">
            {data.opened_at && (
              <Field label={label('opened')}>{formatTimestampDate(data.opened_at)}</Field>
            )}
            <Field label={label('until')}>
              {data.closed_at
                ? formatTimestampDate(data.closed_at)
                : data.closes_on
                  ? formatDate(data.closes_on)
                  : label('noEnd')}
            </Field>
            <Field label={label('listed')}>{t(data.is_listed ? 'app.yes' : 'app.no')}</Field>
            <Field label={label('asksZone')}>{t(data.asks_zone ? 'app.yes' : 'app.no')}</Field>
          </Group>
          {data.state === 'open' &&
            (data.path ? (
              <SharePanel path={data.path} name={label('qrName')} />
            ) : (
              <Alert color="orange">{label('noPage')}</Alert>
            ))}
          {isDraft ? <Questions survey={data} /> : <ResultsPanel surveyId={data.id} />}
        </>
      )}
      <Modal opened={dialog === 'settings'} onClose={() => setDialog(null)} title={label('settings')}>
        {dialog === 'settings' && <OpenSettings survey={data} onDone={() => setDialog(null)} />}
      </Modal>
    </Stack>
  )
}
