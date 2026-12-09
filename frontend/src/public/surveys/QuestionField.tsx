import { Button, Paper, Radio, Stack } from '@mantine/core'
import {
  IconMoodAngry,
  IconMoodHappy,
  IconMoodNeutral,
  IconMoodSad,
  IconMoodSmile,
} from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'

import type { PublicQuestion } from './api'
import classes from './QuestionField.module.css'

const FACES = [
  { rating: 1, Face: IconMoodAngry },
  { rating: 2, Face: IconMoodSad },
  { rating: 3, Face: IconMoodNeutral },
  { rating: 4, Face: IconMoodSmile },
  { rating: 5, Face: IconMoodHappy },
]

/** One question. None has to be answered, and an answer can be taken back. */
export function QuestionField(props: {
  question: PublicQuestion
  number: number
  value: string
  onChange: (value: string) => void
}) {
  const { t } = useTranslation()
  const { question, value, onChange } = props
  const id = `question-${question.id}`
  return (
    <Paper
      withBorder
      p="md"
      component="fieldset"
      m={0}
      miw={0}
      aria-labelledby={id}
      style={{ containerType: 'inline-size' }}
    >
      <Stack gap="sm">
        <div id={id} style={{ fontWeight: 600 }}>
          {props.number}. {question.text}
        </div>
        {question.kind === 'rating' ? (
          <div className={classes.rating}>
            {FACES.map(({ rating, Face }) => (
              <label key={rating} className={classes.face}>
                <input
                  type="radio"
                  name={id}
                  value={rating}
                  checked={value === String(rating)}
                  onChange={() => onChange(String(rating))}
                />
                <Face stroke={1.5} aria-hidden />
                {t(`surveys.ratings.${rating}`)}
              </label>
            ))}
          </div>
        ) : (
          question.options.map((option) => (
            <Radio
              key={option.id}
              name={id}
              label={option.text}
              checked={value === option.id}
              onChange={() => onChange(option.id)}
            />
          ))
        )}
        {value && (
          <Button
            variant="subtle"
            size="compact-xs"
            style={{ alignSelf: 'flex-start' }}
            aria-label={t('public.surveys.clearNamed', { number: props.number })}
            onClick={() => onChange('')}
          >
            {t('public.surveys.clear')}
          </Button>
        )}
      </Stack>
    </Paper>
  )
}
