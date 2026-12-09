import { Alert, Button, NativeSelect, Stack, Text, Title, VisuallyHidden } from '@mantine/core'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router-dom'

import { ApiError } from '../../api/client'
import { errorMessage } from '../../platform/errorMessage'
import { formatDate } from '../../platform/format'
import { Frame } from '../Frame'
import { type Answers, type PublicSurvey, sendAnswers, usePublicSurvey } from './api'
import { deviceNumber, rememberAnswered, wasAnswered } from './device'
import { QuestionField } from './QuestionField'

function Thanks({ survey, now }: { survey: PublicSurvey; /** Whether it was just sent. */ now: boolean }) {
  const { t } = useTranslation()
  const heading = useRef<HTMLHeadingElement>(null)
  // What was on the screen is gone: whoever listens to it has to be told what is there now.
  useEffect(() => {
    if (!now) return
    window.scrollTo(0, 0)
    heading.current?.focus()
  }, [now])
  return (
    <Stack gap="xs">
      <Title order={2} ref={heading} tabIndex={-1} style={{ outline: 'none' }}>
        {t(now ? 'public.surveys.thanks' : 'public.surveys.already')}
      </Title>
      <Text>{t('public.surveys.thanksBody', { name: survey.name })}</Text>
    </Stack>
  )
}

function SurveyForm(props: { survey: PublicSurvey; code: string; onDone: (now: boolean) => void }) {
  const { t } = useTranslation()
  const { survey, code } = props
  const [answers, setAnswers] = useState<Answers>({})
  const [zone, setZone] = useState('')
  const [website, setWebsite] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const label = (key: string, options = {}) => t(`public.surveys.${key}`, options)
  const answered = Object.values(answers).filter(Boolean).length

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSending(true)
    setError(null)
    try {
      await sendAnswers(survey, code, { answers, zone_id: zone, website, device: deviceNumber() })
      rememberAnswered(code)
      props.onDone(true)
    } catch (caught) {
      setSending(false)
      if (caught instanceof ApiError && caught.code === 'already_answered') {
        rememberAnswered(code)
        props.onDone(false)
        return
      }
      setError(errorMessage(caught))
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack gap="md">
        {survey.intro && <Text style={{ whiteSpace: 'pre-wrap' }}>{survey.intro}</Text>}
        <Text size="sm" c="dimmed">
          {label('anonymous')}
          {survey.closes_on && ` ${label('until', { date: formatDate(survey.closes_on) })}`}
        </Text>
        {survey.questions.map((question, index) => (
          <QuestionField
            key={question.id}
            question={question}
            number={index + 1}
            value={answers[question.id] ?? ''}
            onChange={(value) => setAnswers((current) => ({ ...current, [question.id]: value }))}
          />
        ))}
        {survey.zones.length > 0 && (
          <NativeSelect
            label={label('zone')}
            description={label('zoneHint')}
            value={zone}
            onChange={(event) => setZone(event.currentTarget.value)}
            data={[
              { value: '', label: label('noZone') },
              ...survey.zones.map(({ id, name }) => ({ value: id, label: name })),
            ]}
          />
        )}
        <VisuallyHidden aria-hidden>
          <input
            type="text"
            name="website"
            tabIndex={-1}
            autoComplete="off"
            value={website}
            onChange={(event) => setWebsite(event.currentTarget.value)}
          />
        </VisuallyHidden>
        {error && (
          <Alert color="red" role="alert">
            {error}
          </Alert>
        )}
        <Button type="submit" size="md" fullWidth loading={sending} disabled={answered === 0}>
          {label('send')}
        </Button>
        <Text size="sm" c="dimmed" role="status">
          {label('progress', { count: answered, total: survey.questions.length })}
        </Text>
      </Stack>
    </form>
  )
}

/** Anybody with its address answers a survey, without an account and without saying who they are. */
export default function PublicSurveyPage() {
  const { t } = useTranslation()
  const { slug = '', code = '' } = useParams()
  const survey = usePublicSurvey(slug, code)
  // 'before': in another visit, from this browser.
  const [done, setDone] = useState<'now' | 'before' | null>(() =>
    wasAnswered(code) ? 'before' : null,
  )
  return (
    <Frame
      form={survey}
      title={survey.data?.title ?? ''}
      notFound={{ title: t('public.surveys.closedTitle'), body: t('public.surveys.closedBody') }}
    >
      {(data) =>
        done ? (
          <Thanks survey={data} now={done === 'now'} />
        ) : (
          <SurveyForm
            survey={data}
            code={code}
            onDone={(now) => setDone(now ? 'now' : 'before')}
          />
        )
      }
    </Frame>
  )
}
