import { expect, it } from 'vitest'

import { ApiError } from '../api/client'
import { t } from '../test/render'
import { errorMessage } from './errorMessage'

it('has the words for what the server answered', () => {
  expect(errorMessage(new ApiError(409, 'in_use', 'x'))).toBe(t('errors.in_use'))
})

it('speaks in general terms of codes it does not know and of what is not an answer', () => {
  expect(errorMessage(new ApiError(500, 'something_new', 'x'))).toBe(t('errors.generic'))
  expect(errorMessage(new Error('boom'))).toBe(t('errors.generic'))
  expect(errorMessage(null)).toBe(t('errors.generic'))
})

it('has the words for what the assistant refuses', () => {
  for (const code of [
    'assistant_unavailable',
    'assistant_limit',
    'report_not_ready',
    'conversation_outdated',
    'answer_pending',
  ]) {
    expect(errorMessage(new ApiError(409, code, 'x'))).toBe(t(`errors.${code}`))
    expect(t(`errors.${code}`)).not.toBe(t('errors.generic'))
  }
})
