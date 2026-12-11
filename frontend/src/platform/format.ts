const LOCALE = 'es-AR'
const TIME_ZONE = 'America/Argentina/Buenos_Aires'
export const EMPTY = '—'

export function formatNumber(value: number | null | undefined, maximumFractionDigits = 1): string {
  if (value === null || value === undefined) return EMPTY
  return new Intl.NumberFormat(LOCALE, { maximumFractionDigits }).format(value)
}

/** A value already expressed in percent, e.g. 42 -> "42 %". */
export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined) return EMPTY
  return `${formatNumber(value)} %`
}

/** A 0..1 ratio shown as a percentage, e.g. 0.256 -> "25,6 %". */
export function formatRatio(value: number | null | undefined): string {
  if (value === null || value === undefined) return EMPTY
  return formatPercent(value * 100)
}

/** An amount of money, in whole units unless its cents are asked for. */
export function formatMoney(
  value: string | number | null | undefined,
  currency = 'ARS',
  decimals = 0,
): string {
  if (value === null || value === undefined) return EMPTY
  return new Intl.NumberFormat(LOCALE, {
    style: 'currency',
    currency,
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(Number(value))
}

const MILLION = 1_000_000

/**
 * An amount for a headline, where people read its size and not its last digit: from a
 * million up, in millions ("$ 4.779 M", "$ 3.839,9 M"); below it, in full like `formatMoney`.
 */
export function formatMillions(value: string | number | null | undefined, currency = 'ARS'): string {
  if (value === null || value === undefined) return EMPTY
  const amount = Number(value)
  if (Math.abs(amount) < MILLION) return formatMoney(amount, currency)
  return `${new Intl.NumberFormat(LOCALE, {
    style: 'currency',
    currency,
    minimumFractionDigits: 0,
    maximumFractionDigits: 1,
  }).format(amount / MILLION)} M`
}

/** The size of a file: 440 B, 2,1 kB, 3 MB. */
export function formatBytes(bytes: number): string {
  if (bytes < 1000) return `${bytes} B`
  if (bytes < 1_000_000) return `${formatNumber(bytes / 1000)} kB`
  return `${formatNumber(bytes / 1_000_000)} MB`
}

/** An ISO date (YYYY-MM-DD) as DD/MM/YYYY, without time-zone shifts. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return EMPTY
  const [year, month, day] = value.split('-')
  return `${day}/${month}/${year}`
}

/** An ISO moment as DD/MM/YYYY HH:mm in Argentine time. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return EMPTY
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat(LOCALE, {
      timeZone: TIME_ZONE,
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
    })
      .formatToParts(new Date(value))
      .map((part) => [part.type, part.value]),
  )
  return `${parts.day}/${parts.month}/${parts.year} ${parts.hour}:${parts.minute}`
}

/** 12345678 -> 12.345.678 */
export function formatDni(dni: string | null): string {
  return dni ? dni.replace(/\B(?=(\d{3})+(?!\d))/g, '.') : EMPTY
}

/**
 * Today's date as YYYY-MM-DD in Argentine time, which is what the API goes by: a browser set to
 * another time zone would offer tomorrow's date and have it refused.
 */
export function todayIso(): string {
  // Swedish writes dates as ISO does.
  return new Intl.DateTimeFormat('sv-SE', { timeZone: TIME_ZONE }).format(new Date())
}

/** The date of an ISO timestamp, in the browser's time zone, as DD/MM/YYYY. */
export function formatTimestampDate(value: string | null | undefined): string {
  if (!value) return EMPTY
  return new Intl.DateTimeFormat(LOCALE, {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  }).format(new Date(value))
}
