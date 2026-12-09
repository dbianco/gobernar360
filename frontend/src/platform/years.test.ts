import { expect, it } from 'vitest'

import { MONTHS, selectableYears } from './years'

it('lists the months of a year from 1', () => {
  expect(MONTHS).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
})

it('offers next year down to ten years ago, newest first', () => {
  const years = selectableYears()
  expect(years).toHaveLength(12)
  expect(years[0]).toBe(new Date().getFullYear() + 1)
  expect(years.at(-1)).toBe(new Date().getFullYear() - 10)
})
