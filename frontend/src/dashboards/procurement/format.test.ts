import { expect, it } from 'vitest'

import { blockedMove, closingText, latest, moveLabelKey, typedAmount } from './format'
import { formatTaxId } from '../../platform/parties/types'
import { makeAward, makeTender } from './testData'

it('writes a CUIT with its dashes', () => {
  expect(formatTaxId('30700000016')).toBe('30-70000001-6')
  expect(formatTaxId('')).toBe('')
})

it('sends an amount as it was understood', () => {
  expect(typedAmount('1.234,5')).toBe('1234.50')
  expect(typedAmount('')).toBeNull()
})

it('says when a call closes, with its hour if it has one', () => {
  expect(closingText({ closes_on: '2026-11-10', closes_at: '10:00' })).toBe('10/11/2026, 10:00')
  expect(closingText({ closes_on: '2026-11-10', closes_at: null })).toBe('10/11/2026')
})

const pending = makeAward({ status: 'pending' })
const active = makeAward()
const over = makeAward({ status: 'cancelled' })

it.each([
  ['active', { closes_on: null }, 'needsClosing'],
  ['active', { closes_on: null, method: 'direct' }, null],
  ['active', {}, null],
  ['complete', {}, 'needsAward'],
  ['complete', { awards: [pending] }, 'needsAward'],
  ['complete', { awards: [active, pending] }, 'needsDecision'],
  ['complete', { awards: [active, over] }, null],
  ['cancelled', { awards: [pending] }, 'hasAward'],
  ['unsuccessful', { awards: [active] }, 'hasAward'],
  ['withdrawn', { awards: [over] }, null],
  ['planned', {}, null],
] as const)('knows what keeps a purchase from going to %s: %o', (to, fields, reason) => {
  expect(blockedMove(makeTender(fields as never), to)).toBe(reason)
})

it('tells opening a call from opening again what had ended', () => {
  expect(moveLabelKey('planning', 'active')).toBe('active')
  expect(moveLabelKey('planned', 'active')).toBe('active')
  expect(moveLabelKey('complete', 'active')).toBe('reopen')
  expect(moveLabelKey('active', 'complete')).toBe('complete')
})

it('gives the latest of some dates', () => {
  expect(latest('2026-11-01', null, '2026-11-10', undefined)).toBe('2026-11-10')
  expect(latest(null, undefined)).toBeNull()
})
