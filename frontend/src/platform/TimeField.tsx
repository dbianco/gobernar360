import { TextInput } from '@mantine/core'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { parseTime } from './times'

/**
 * An hour of the day, always of 24: the browser's own field follows the language of the browser
 * and may ask for "a. m." or "p. m.". `value` is "HH:MM" or '' for none; a form with half of one
 * is not sent.
 */
export function TimeField(props: {
  label: string
  value: string
  onChange: (value: string) => void
  disabled?: boolean
}) {
  const { t } = useTranslation()
  const input = useRef<HTMLInputElement>(null)
  const [text, setText] = useState(props.value)
  const [left, setLeft] = useState(false)
  const parsed = parseTime(text)
  const problem = text.trim() && !parsed ? t('app.time.invalid') : ''
  // Keeps the browser from sending the form, as its own field would.
  useEffect(() => input.current?.setCustomValidity(problem), [problem])

  return (
    <TextInput
      ref={input}
      label={props.label}
      placeholder={t('app.time.placeholder')}
      autoComplete="off"
      maxLength={8}
      disabled={props.disabled}
      error={left && problem}
      value={text}
      onChange={(event) => {
        const typed = event.currentTarget.value
        setLeft(false)
        setText(typed)
        props.onChange(parseTime(typed) ?? '')
      }}
      onInvalid={() => setLeft(true)}
      onBlur={() => {
        setLeft(true)
        if (parsed) setText(parsed)
      }}
    />
  )
}
