import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { expect, it, vi } from 'vitest'

import { renderApp, t } from '../test/render'
import { TimeField } from './TimeField'
import { parseTime } from './times'

it.each([
  ['9', '09:00'],
  ['930', '09:30'],
  ['9:30', '09:30'],
  ['10.30', '10:30'],
  [' 10 30 hs. ', '10:30'],
  ['0', '00:00'],
  ['23:59', '23:59'],
  ['24', null],
  ['10:60', null],
  ['10:3', null],
  ['diez', null],
  ['', null],
])('reads "%s" as %s', (text, time) => {
  expect(parseTime(text)).toBe(time)
})

function Field({ onSubmit }: { onSubmit: (value: string) => void }) {
  const [value, setValue] = useState('08:00')
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        onSubmit(value)
      }}
    >
      <TimeField label="Hora" value={value} onChange={setValue} />
      <button type="submit">ok</button>
    </form>
  )
}

it('writes the hour it understood and does not send half of one', async () => {
  const onSubmit = vi.fn()
  renderApp(<Field onSubmit={onSubmit} />, { me: null })
  const user = userEvent.setup()
  const input = screen.getByRole('textbox', { name: 'Hora' })
  expect(input).toHaveValue('08:00')

  await user.clear(input)
  await user.type(input, '25')
  expect(screen.queryByText(t('app.time.invalid'))).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'ok' }))
  expect(screen.getByText(t('app.time.invalid'))).toBeInTheDocument()
  expect(onSubmit).not.toHaveBeenCalled()

  await user.clear(input)
  await user.type(input, '9.30')
  await user.tab()
  expect(input).toHaveValue('09:30')
  await user.click(screen.getByRole('button', { name: 'ok' }))
  await user.clear(input)
  await user.click(screen.getByRole('button', { name: 'ok' }))

  // Empty is no hour at all.
  expect(onSubmit.mock.calls).toEqual([['09:30'], ['']])
})
