// "12" or "1.200"; never a decimal nor a negative.
const PLAIN = /^\d{1,7}$/
const GROUPED = /^\d{1,3}(\.\d{3})+$/

/** A count as typed: null for none, undefined when it is not one. */
export function parseCount(typed: string): number | null | undefined {
  const text = typed.trim()
  if (text === '') return null
  if (!PLAIN.test(text) && !GROUPED.test(text)) return undefined
  return Number(text.replaceAll('.', ''))
}
