import { screen } from '@testing-library/react'
import { expect, it } from 'vitest'

import { renderApp, t } from '../test/render'
import { LabelledBadge } from './LabelledBadge'

it('writes the label of the value, in the color of the value', () => {
  renderApp(
    <LabelledBadge
      value={'open' as 'open' | 'closed'}
      colors={{ open: 'teal', closed: 'blue' }}
      labels="surveys.states"
      data-testid="badge"
    />,
  )
  const badge = screen.getByTestId('badge')
  expect(badge).toHaveTextContent(t('surveys.states.open'))
  expect(badge.getAttribute('style')).toContain('teal')
})
