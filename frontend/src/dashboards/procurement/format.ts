import { readAmount } from '../../platform/money/amounts'
import { formatDate } from '../../platform/format'
import type { Status, Tender } from './types'

/** 30711111118 -> 30-71111111-8 */
export function formatTaxId(digits: string): string {
  return digits.replace(/^(\d{2})(\d{8})(\d)$/, '$1-$2-$3')
}

/** What was typed, as it is sent: null when empty. A form with anything else is not sent. */
export function typedAmount(typed: string): string | null {
  const reading = readAmount(typed)
  return 'amount' in reading ? reading.amount : null
}

/** "15/12/2026" or, when the hour is known, "15/12/2026, 10:00". */
export function closingText(row: { closes_on: string | null; closes_at: string | null }): string {
  return [formatDate(row.closes_on), row.closes_at].filter(Boolean).join(', ')
}

/** Why a purchase cannot go to a state yet, as a key of its texts; null when it can. */
export function blockedMove(tender: Tender, to: string): string | null {
  const has = (status: string) => tender.awards.some((award) => award.status === status)
  if (to === 'active') {
    return tender.method !== 'direct' && !tender.closes_on ? 'needsClosing' : null
  }
  if (to === 'complete') {
    if (!has('active')) return 'needsAward'
    return has('pending') ? 'needsDecision' : null
  }
  if (['cancelled', 'unsuccessful', 'withdrawn'].includes(to)) {
    return has('active') || has('pending') ? 'hasAward' : null
  }
  return null
}

/** The latest of some ISO dates; null when there is none. */
export function latest(...dates: (string | null | undefined)[]): string | null {
  return dates.filter(Boolean).toSorted().at(-1) ?? null
}

/** The name of a move: opening a purchase that had ended is not the same as calling for offers. */
export function moveLabelKey(from: Status, to: Status): string {
  if (to === 'active' && !['planning', 'planned'].includes(from)) return 'reopen'
  return to
}
