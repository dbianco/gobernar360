import { afterEach, expect, it, vi } from 'vitest'

import {
  formatBytes,
  formatDate,
  formatDni,
  formatMillions,
  formatMoney,
  formatNumber,
  formatPercent,
  formatRatio,
  todayIso,
} from './format'

afterEach(() => vi.useRealTimers())

it('writes numbers the Argentine way, with one decimal unless asked', () => {
  expect(formatNumber(1234567.891)).toBe('1.234.567,9')
  expect(formatNumber(1234.5678, 2)).toBe('1.234,57')
  expect(formatNumber(0)).toBe('0')
  expect(formatNumber(null)).toBe('—')
  expect(formatNumber(undefined)).toBe('—')
})

it('writes percentages and ratios', () => {
  expect(formatPercent(42)).toBe('42 %')
  expect(formatPercent(0)).toBe('0 %')
  expect(formatPercent(null)).toBe('—')
  expect(formatRatio(0.256)).toBe('25,6 %')
  expect(formatRatio(0)).toBe('0 %')
  expect(formatRatio(undefined)).toBe('—')
})

it('writes money in pesos without cents', () => {
  expect(formatMoney('85000000.00')).toMatch(/^\$\s?85\.000\.000$/)
  expect(formatMoney(1234.6)).toMatch(/^\$\s?1\.235$/)
  expect(formatMoney(0)).toMatch(/^\$\s?0$/)
  expect(formatMoney(null)).toBe('—')
})

it('writes large amounts of money in millions, and small ones in full', () => {
  expect(formatMillions('4779000000.00')).toMatch(/^\$\s?4\.779 M$/)
  expect(formatMillions(3839909615)).toMatch(/^\$\s?3\.839,9 M$/)
  expect(formatMillions('939090385')).toMatch(/^\$\s?939,1 M$/)
  expect(formatMillions(35000000)).toMatch(/^\$\s?35 M$/)
  expect(formatMillions(-2500000)).toMatch(/^[-−]\$?\s?2,5 M$|^-\$\s?2,5 M$/)
  expect(formatMillions(999999)).toMatch(/^\$\s?999\.999$/)
  expect(formatMillions(0)).toMatch(/^\$\s?0$/)
  expect(formatMillions(null)).toBe('—')
  expect(formatMillions(1500000, 'USD')).toMatch(/^US\$\s?1,5 M$/)
})

it('writes money of another currency, and with its cents when they matter', () => {
  expect(formatMoney('1234.5', 'USD')).toMatch(/^US\$\s?1\.235$/)
  expect(formatMoney('1234.5', 'ARS', 2)).toMatch(/^\$\s?1\.234,50$/)
})

it('writes money with its two cents when they are asked for', () => {
  expect(formatMoney(2520977.5, 'ARS', 2)).toMatch(/^\$\s?2\.520\.977,50$/)
  expect(formatMoney(1680200, 'ARS', 2)).toMatch(/^\$\s?1\.680\.200,00$/)
})

it('writes ISO dates as day/month/year', () => {
  expect(formatDate('2026-03-09')).toBe('09/03/2026')
  expect(formatDate(null)).toBe('—')
  expect(formatDate('')).toBe('—')
})

it('writes documents with dots', () => {
  expect(formatDni('12345678')).toBe('12.345.678')
  expect(formatDni('1234567')).toBe('1.234.567')
  expect(formatDni('123')).toBe('123')
  expect(formatDni(null)).toBe('—')
})

it('gives today in Argentine time', () => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-01-06T02:59:59Z'))
  expect(todayIso()).toBe('2026-01-05')

  vi.setSystemTime(new Date('2026-01-06T03:00:00Z'))
  expect(todayIso()).toBe('2026-01-06')
})

it('writes the size of a file in the unit that suits it', () => {
  expect(formatBytes(0)).toBe('0 B')
  expect(formatBytes(999)).toBe('999 B')
  expect(formatBytes(1000)).toBe('1 kB')
  expect(formatBytes(2069)).toBe('2,1 kB')
  expect(formatBytes(999_900)).toBe('999,9 kB')
  expect(formatBytes(1_000_000)).toBe('1 MB')
  expect(formatBytes(3_460_000)).toBe('3,5 MB')
})
