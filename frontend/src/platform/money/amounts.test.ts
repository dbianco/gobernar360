import { expect, it } from 'vitest'

import { amountText, cents, pesos, readAmount } from './amounts'

// The same as a file's: `backend/tests/imports/test_values.py`.
it.each([
  ['1234', '1234.00'],
  ['1234.5', '1234.50'],
  ['1234,56', '1234.56'],
  // In Argentina a dot before three digits separates thousands.
  ['1.234', '1234.00'],
  ['12.345.678', '12345678.00'],
  ['12.345.678,90', '12345678.90'],
  ['12,345,678.90', '12345678.90'],
  ['12,345,678', '12345678.00'],
  ['$ 1.234,50', '1234.50'],
  ['ARS 1.234,50', '1234.50'],
  ['1.234.567,8', '1234567.80'],
  ['1234,560', '1234.56'],
  ['-1.234,50', '-1234.50'],
  ['\u22121.234,50', '-1234.50'],
  ['(1.234,50)', '-1234.50'],
  ['1.234,50-', '-1234.50'],
  ['0', '0.00'],
  ['-0', '0.00'],
  ['007', '7.00'],
  ['9999999999999999,99', '9999999999999999.99'],
])('reads %s to the cent', (typed, amount) => {
  expect(readAmount(typed)).toEqual({ amount })
})

it.each([
  '',
  'ochenta',
  '1.23.456',
  '1234.567.890',
  '1,2,3',
  '1.234,56.78',
  '12-34',
  '$',
  '-',
  '1 peso',
  '(5',
  '1.234.567,8,9',
])('does not guess what "%s" is', (typed) => {
  expect(readAmount(typed)).toEqual({ problem: 'invalid' })
})

it.each(['1234,567', '1.234,567', '0,001'])('does not round %s', (typed) => {
  expect(readAmount(typed)).toEqual({ problem: 'tooManyDecimals' })
})

it.each([
  [null, ''],
  ['0.00', '0,00'],
  ['999.90', '999,90'],
  ['-1234567.89', '-1.234.567,89'],
  ['9999999999999999.99', '9.999.999.999.999.999,99'],
])('writes %s as people do', (amount, text) => {
  expect(amountText(amount)).toBe(text)
  if (amount) expect(readAmount(text)).toEqual({ amount })
})

it('adds amounts up without losing a cent', () => {
  expect(cents('9999999999999999.99') + cents('0.01')).toBe(1000000000000000000n)
  expect(pesos(cents('-1234.50'))).toBe(-1234.5)
})
