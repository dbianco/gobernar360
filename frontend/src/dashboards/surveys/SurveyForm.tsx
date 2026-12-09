import { Alert, Button, Group, Stack, Switch, Text, Textarea, TextInput, Title } from '@mantine/core'
import { IconPlus } from '@tabler/icons-react'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { DateField } from '../../platform/DateField'
import { todayIso } from '../../platform/format'
import { send, useAction } from './api'
import { draftOf, moved, newQuestion, questionBody } from './draft'
import { QuestionEditor } from './QuestionEditor'
import { MAX_QUESTIONS, type Survey } from './types'

/** Write a survey, or go on writing a draft. */
export function SurveyForm(props: {
  survey?: Survey
  onSaved: (survey: Survey) => void
  onCancel?: () => void
}) {
  const { t } = useTranslation()
  const { survey } = props
  const action = useAction()
  const [title, setTitle] = useState(survey?.title ?? '')
  const [intro, setIntro] = useState(survey?.intro ?? '')
  const [closesOn, setClosesOn] = useState(survey?.closes_on ?? '')
  const [listed, setListed] = useState(survey?.is_listed ?? true)
  const [asksZone, setAsksZone] = useState(survey?.asks_zone ?? false)
  const [questions, setQuestions] = useState(() => (survey ? draftOf(survey) : [newQuestion()]))
  const label = (key: string, options = {}) => t(`surveys.form.${key}`, options)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const body = {
      title,
      intro,
      closes_on: closesOn || null,
      is_listed: listed,
      asks_zone: asksZone,
      questions: questions.map(questionBody),
    }
    const saved = await action.run(() =>
      survey
        ? send<Survey>('PUT', `/surveys/${survey.id}`, body)
        : send<Survey>('POST', '/surveys', body),
    )
    if (saved) props.onSaved(saved)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack maw={720}>
        <TextInput
          label={label('title')}
          required
          withAsterisk={false}
          maxLength={200}
          value={title}
          onChange={(event) => setTitle(event.currentTarget.value)}
        />
        <Textarea
          label={label('intro')}
          description={label('introHint')}
          autosize
          minRows={2}
          maxLength={2000}
          value={intro}
          onChange={(event) => setIntro(event.currentTarget.value)}
        />
        <DateField
          label={label('closesOn')}
          value={closesOn}
          onChange={setClosesOn}
          min={todayIso()}
          maw={260}
        />
        <Switch
          label={label('listed')}
          description={label('listedHint')}
          checked={listed}
          onChange={(event) => setListed(event.currentTarget.checked)}
        />
        <Switch
          label={label('asksZone')}
          description={label('asksZoneHint')}
          checked={asksZone}
          onChange={(event) => setAsksZone(event.currentTarget.checked)}
        />

        <div>
          <Title order={4}>{label('questions')}</Title>
          <Text size="sm" c="dimmed">
            {label('questionsHint', { count: MAX_QUESTIONS })}
          </Text>
        </div>
        {questions.map((question, index) => (
          <QuestionEditor
            key={question.key}
            question={question}
            number={index + 1}
            last={index === questions.length - 1}
            onChange={(next) =>
              setQuestions(questions.map((old) => (old.key === next.key ? next : old)))
            }
            onMove={(by) => setQuestions(moved(questions, index, index + by))}
            onRemove={() => setQuestions(questions.filter((old) => old.key !== question.key))}
          />
        ))}
        {questions.length < MAX_QUESTIONS && (
          <Button
            variant="default"
            style={{ alignSelf: 'flex-start' }}
            leftSection={<IconPlus size={18} aria-hidden />}
            onClick={() => setQuestions([...questions, newQuestion()])}
          >
            {label('addQuestion')}
          </Button>
        )}

        {action.error && <Alert color="red">{action.error}</Alert>}
        <Group>
          <Button type="submit" loading={action.pending}>
            {label('save')}
          </Button>
          {props.onCancel && (
            <Button variant="default" onClick={props.onCancel}>
              {t('app.cancel')}
            </Button>
          )}
        </Group>
      </Stack>
    </form>
  )
}
