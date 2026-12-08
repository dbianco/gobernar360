// One answer per browser is a courtesy, not a lock: whoever empties the storage, or opens a
// private window, can answer again. Browsers may also refuse it, and then nothing is remembered.

const DEVICE = 'g360.device'
const answeredKey = (code: string) => `g360.survey.${code}`

const madeUp = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) =>
    byte.toString(16).padStart(2, '0'),
  ).join('')

/** A number this browser made up for itself. It says nothing of who uses it. */
export function deviceNumber(): string {
  try {
    const known = window.localStorage.getItem(DEVICE)
    if (known) return known
    const fresh = madeUp()
    window.localStorage.setItem(DEVICE, fresh)
    return fresh
  } catch {
    return madeUp()
  }
}

export function wasAnswered(code: string): boolean {
  try {
    return window.localStorage.getItem(answeredKey(code)) !== null
  } catch {
    return false
  }
}

export function rememberAnswered(code: string) {
  try {
    window.localStorage.setItem(answeredKey(code), '1')
  } catch {
    // Not remembered.
  }
}
