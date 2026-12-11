import { expect, it } from 'vitest'

import { makeEvolution } from '../../test/fixtures'
import { hasLine, targetProgress } from './progress'

const point = (value: number | null) => ({ year: 2026, month: 1, value, target: null })

const indicator = (value: number | null, target: number | null, higher: boolean | null) =>
  makeEvolution('projects.delayed', value, null, { target, higher_is_better: higher })

it('draws a line only from two months with a value', () => {
  expect(hasLine([])).toBe(false)
  expect(hasLine([point(3)])).toBe(false)
  expect(hasLine([point(3), point(null)])).toBe(false)
  expect(hasLine([point(3), point(null), point(4)])).toBe(true)
})

it('measures the way to the target of an indicator where more is better', () => {
  expect(targetProgress(indicator(30, 60, true))).toBe(0.5)
  expect(targetProgress(indicator(90, 60, true))).toBe(1)
  expect(targetProgress(indicator(0, 60, true))).toBe(0)
  expect(targetProgress(indicator(5, 0, true))).toBe(1)
})

it('measures it the other way where less is better', () => {
  expect(targetProgress(indicator(6, 4, false))).toBeCloseTo(0.667, 3)
  expect(targetProgress(indicator(4, 4, false))).toBe(1)
  expect(targetProgress(indicator(2, 4, false))).toBe(1)
  expect(targetProgress(indicator(3, 0, false))).toBe(0)
})

it('has no progress without a value, a target or a direction', () => {
  expect(targetProgress(indicator(null, 4, true))).toBeNull()
  expect(targetProgress(indicator(4, null, true))).toBeNull()
  expect(targetProgress(indicator(4, 4, null))).toBeNull()
})
