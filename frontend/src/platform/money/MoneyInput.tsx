import { TextInput } from '@mantine/core'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { formatMoney } from '../format'
import { amountText, readAmount } from './amounts'

/**
 * An amount typed with commas or dots, as anybody writes it. Under it is how it was understood,
 * which is where a misplaced one shows; leaving it writes it that way. A form with something
 * that is not an amount is not sent.
 */
export function MoneyInput(props: {
  /** What is typed: `readAmount` turns it into what is sent. */
  value: string
  onChange: (value: string) => void
  currency: string
  label?: string
  'aria-label'?: string
  description?: string
  required?: boolean
  allowNegative?: boolean
  disabled?: boolean
  placeholder?: string
  size?: 'xs' | 'sm'
}) {
  const { t } = useTranslation()
  const input = useRef<HTMLInputElement>(null)
  const [typed, setTyped] = useState(false)
  const { value, onChange, currency, allowNegative = false, ...field } = props
  const label = (key: string, options = {}) => t(`app.money.${key}`, options)
  const reading = value.trim() ? readAmount(value) : null

  let problem = ''
  if (reading && 'problem' in reading) problem = label(reading.problem)
  else if (reading && !allowNegative && reading.amount.startsWith('-')) problem = label('negative')
  const amount = reading && 'amount' in reading && !problem ? reading.amount : null
  // Keeps the browser from sending the form, as its own number field would.
  useEffect(() => input.current?.setCustomValidity(problem), [problem])

  return (
    <TextInput
      {...field}
      ref={input}
      inputMode="decimal"
      autoComplete="off"
      maxLength={40}
      styles={{ input: { textAlign: 'right' } }}
      inputWrapperOrder={['label', 'input', 'error', 'description']}
      value={value}
      error={problem || undefined}
      description={
        // Once typed it stays, also when the field is left: if the line went away then, what is
        // under it would move while it is being clicked, and the click be lost.
        typed && amount !== null
          ? label('reads', { amount: formatMoney(amount, currency, 2) })
          : field.description
      }
      onChange={(event) => {
        setTyped(true)
        onChange(event.currentTarget.value)
      }}
      onBlur={() => amount !== null && onChange(amountText(amount))}
    />
  )
}
