import {
  ActionIcon,
  Button,
  Group,
  NativeSelect,
  Paper,
  SegmentedControl,
  Stack,
  Text,
  TextInput,
} from '@mantine/core'
import { IconArrowDown, IconArrowUp, IconPlus, IconX } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'

import type { DraftQuestion } from './draft'
import { MAX_OPTIONS, MIN_OPTIONS, type QuestionKind, type Topic, TOPICS } from './types'

/** One question of a draft: what it asks, how it is answered and, of a rating, what it measures. */
export function QuestionEditor(props: {
  question: DraftQuestion
  number: number
  last: boolean
  onChange: (question: DraftQuestion) => void
  onMove: (by: -1 | 1) => void
  onRemove: () => void
}) {
  const { t } = useTranslation()
  const { question, number } = props
  const label = (key: string, options = {}) => t(`surveys.form.${key}`, options)
  const change = (changes: Partial<DraftQuestion>) => props.onChange({ ...question, ...changes })
  const option = (index: number, text: string) =>
    change({ options: question.options.map((old, at) => (at === index ? text : old)) })

  return (
    <Paper withBorder p="md" component="section" aria-label={label('question', { number })}>
      <Stack gap="sm">
        <Group justify="space-between" wrap="nowrap">
          <Text fw={600}>{label('question', { number })}</Text>
          <Group gap={4} wrap="nowrap">
            <ActionIcon
              variant="subtle"
              disabled={number === 1}
              aria-label={label('moveUp', { number })}
              onClick={() => props.onMove(-1)}
            >
              <IconArrowUp size={18} />
            </ActionIcon>
            <ActionIcon
              variant="subtle"
              disabled={props.last}
              aria-label={label('moveDown', { number })}
              onClick={() => props.onMove(1)}
            >
              <IconArrowDown size={18} />
            </ActionIcon>
            <Button size="compact-sm" variant="subtle" color="red" onClick={props.onRemove}
              aria-label={label('removeQuestion', { number })}
            >
              {t('app.delete')}
            </Button>
          </Group>
        </Group>
        <TextInput
          label={label('text')}
          placeholder={label('textExample')}
          required
          withAsterisk={false}
          maxLength={300}
          value={question.text}
          onChange={(event) => change({ text: event.currentTarget.value })}
        />
        <SegmentedControl
          aria-label={label('kind')}
          value={question.kind}
          onChange={(value) => change({ kind: value as QuestionKind })}
          data={(['rating', 'choice'] as const).map((kind) => ({
            value: kind,
            label: t(`surveys.kinds.${kind}`),
          }))}
          style={{ alignSelf: 'flex-start' }}
        />
        {question.kind === 'rating' ? (
          <NativeSelect
            label={label('topic')}
            description={label('topicHint')}
            maw={420}
            value={question.topic}
            onChange={(event) => change({ topic: event.currentTarget.value as Topic | '' })}
            data={[
              { value: '', label: label('noTopic') },
              ...TOPICS.map((topic) => ({ value: topic, label: t(`surveys.topics.${topic}`) })),
            ]}
          />
        ) : (
          <Stack gap="xs" role="group" aria-label={label('options')}>
            <Text size="sm" fw={500}>
              {label('options')}
            </Text>
            {question.options.map((text, index) => (
              // They have no identity but their place: moving one is writing it again.
              <Group key={index} gap="xs" wrap="nowrap">
                <TextInput
                  flex={1}
                  maw={420}
                  aria-label={label('option', { number: index + 1 })}
                  placeholder={label('option', { number: index + 1 })}
                  required
                  maxLength={200}
                  value={text}
                  onChange={(event) => option(index, event.currentTarget.value)}
                />
                <ActionIcon
                  variant="subtle"
                  color="red"
                  disabled={question.options.length <= MIN_OPTIONS}
                  aria-label={label('removeOption', { number: index + 1 })}
                  onClick={() =>
                    change({ options: question.options.filter((_, at) => at !== index) })
                  }
                >
                  <IconX size={18} />
                </ActionIcon>
              </Group>
            ))}
            {question.options.length < MAX_OPTIONS && (
              <Button
                size="compact-sm"
                variant="subtle"
                style={{ alignSelf: 'flex-start' }}
                leftSection={<IconPlus size={16} aria-hidden />}
                onClick={() => change({ options: [...question.options, ''] })}
              >
                {label('addOption')}
              </Button>
            )}
          </Stack>
        )}
      </Stack>
    </Paper>
  )
}
