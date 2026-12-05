import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { type ComponentProps, useState } from 'react'
import { expect, it, vi } from 'vitest'

import { renderApp, t } from '../../test/render'
import { MoneyInput } from './MoneyInput'

const label = (key: string, options = {}) => t(`app.money.${key}`, options)

function Field(props: Partial<ComponentProps<typeof MoneyInput>> & { onSubmit?: () => void }) {
  const { onSubmit, ...rest } = props
  const [value, setValue] = useState('')
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        onSubmit?.()
      }}
    >
      <MoneyInput label="Importe" currency="ARS" value={value} onChange={setValue} {...rest} />
      <button type="submit">ok</button>
    </form>
  )
}

const input = () => screen.getByRole('textbox', { name: 'Importe' })

it('says how it understood an amount and then writes it that way', async () => {
  renderApp(<Field />, { me: null })
  const user = userEvent.setup()
  expect(input()).toHaveAccessibleDescription('')

  // The mistake this is for: a dot that was meant as the decimal comma.
  await user.type(input(), '1.234')
  expect(input()).toHaveAccessibleDescription(/^Se lee \$\s1\.234,00$/)
  await user.tab()
  expect(input()).toHaveValue('1.234,00')
  // Nothing under the field moves when it is left: it is when the form is about to be sent.
  expect(input()).toHaveAccessibleDescription(/^Se lee \$\s1\.234,00$/)

  await user.clear(input())
  await user.type(input(), '1234.5')
  expect(screen.getByText(/^Se lee \$\s1\.234,50$/)).toBeInTheDocument()
})

it.each([
  ['mil', 'invalid'],
  ['1,234567', 'tooManyDecimals'],
  ['-5', 'negative'],
])('does not send %s', async (typed, problem) => {
  const onSubmit = vi.fn()
  renderApp(<Field onSubmit={onSubmit} />, { me: null })
  const user = userEvent.setup()

  await user.type(input(), typed)
  await user.tab()

  expect(screen.getByText(label(problem))).toBeInTheDocument()
  expect(input()).toHaveValue(typed)
  expect(input()).toBeInvalid()
  await user.click(screen.getByRole('button', { name: 'ok' }))
  expect(onSubmit).not.toHaveBeenCalled()

  await user.clear(input())
  await user.type(input(), '5')
  await user.click(screen.getByRole('button', { name: 'ok' }))
  expect(onSubmit).toHaveBeenCalledOnce()
})

it('takes away where it may', async () => {
  renderApp(<Field allowNegative />, { me: null })

  await userEvent.type(input(), '(5)')
  await userEvent.tab()

  expect(input()).toHaveValue('-5,00')
  expect(input()).toBeValid()
})
