/**
 * Amounts as people write them, read by the same rules as a file's
 * (`backend/src/gobernar360/platform/imports/values.py`; both tests share their cases). Always
 * text: an amount never becomes a float on its way to the API.
 */

export type AmountProblem = 'invalid' | 'tooManyDecimals'
export type Reading = { amount: string } | { problem: AmountProblem }

/**
 * "1.234.567,89" and "1,234,567.89" as "1234567.89"; null when it cannot be told. A single dot
 * before exactly three digits separates thousands, as it does in Argentina; a comma never does.
 */
function plainDigits(digits: string): string | null {
  const dots = digits.split('.').length - 1
  const commas = digits.split(',').length - 1
  let thousands: string
  let whole = digits
  let fraction = ''
  if (dots > 0 && commas > 0) {
    const at = Math.max(digits.lastIndexOf('.'), digits.lastIndexOf(','))
    thousands = digits[at] === '.' ? ',' : '.'
    whole = digits.slice(0, at)
    fraction = digits.slice(at + 1)
    if (whole.includes(digits[at])) return null
  } else if (dots > 1 || commas > 1 || (dots === 1 && digits.split('.')[1].length === 3)) {
    thousands = dots > 0 ? '.' : ','
  } else {
    return digits.replace(',', '.')
  }
  const groups = whole.split(thousands)
  if (groups[0].length > 3 || groups.slice(1).some((group) => group.length !== 3)) return null
  return groups.join('') + (fraction && `.${fraction}`)
}

/** What was typed, as the decimal it is sent as ("1234.50"), or why it is not an amount. */
export function readAmount(typed: string): Reading {
  const text = typed.replace(/\s|\$|ARS/gi, '').replace('\u2212', '-')
  const signed = /^-(.*)$|^(.*)-$|^\((.*)\)$/.exec(text)
  const digits = signed ? (signed[1] ?? signed[2] ?? signed[3]) : text
  const plain = /^\d+(?:[.,]\d+)*$/.test(digits) ? plainDigits(digits) : null
  if (plain === null) return { problem: 'invalid' }
  const [whole, fraction = ''] = plain.split('.')
  if (/[^0]/.test(fraction.slice(2))) return { problem: 'tooManyDecimals' }
  const amount = `${whole.replace(/^0+(?=\d)/, '')}.${fraction.slice(0, 2).padEnd(2, '0')}`
  return { amount: signed && /[1-9]/.test(amount) ? `-${amount}` : amount }
}

/** "1234.50" as people write it, "1.234,50", to the cent however long it is. */
export function amountText(amount: string | null): string {
  if (amount === null) return ''
  const [whole, cents] = amount.split('.')
  return `${whole.replace(/\B(?=(\d{3})+(?!\d))/g, '.')},${cents}`
}

/** A decimal in cents, to add amounts up exactly. */
export const cents = (amount: string): bigint => BigInt(amount.replace('.', ''))

/** Cents as a number of pesos, only to be shown. */
export const pesos = (value: bigint): number => Number(value) / 100
