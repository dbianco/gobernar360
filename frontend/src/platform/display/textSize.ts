/** Sizes of the letters, and how much each one enlarges them (see global.css). */
export const TEXT_SIZES = { small: 0.9, normal: 1, large: 1.15, larger: 1.3 } as const

export type TextSize = keyof typeof TEXT_SIZES

const STORAGE_KEY = 'g360-text-size'

/** The size in use: public/boot.js puts the one this browser chose in the page. */
export function readTextSize(): TextSize {
  const size = document.documentElement.dataset.textSize
  return size !== undefined && size in TEXT_SIZES ? (size as TextSize) : 'normal'
}

export function applyTextSize(size: TextSize) {
  document.documentElement.dataset.textSize = size
  try {
    window.localStorage.setItem(STORAGE_KEY, size)
  } catch {
    // Storage may be blocked: the choice lasts until the page is left.
  }
}
