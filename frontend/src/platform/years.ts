export const currentYear = () => new Date().getFullYear()

/** The month it is now, from 1. */
export function currentMonth(): number {
  return new Date().getMonth() + 1
}

/** The months of a year, from 1. */
export const MONTHS = Array.from({ length: 12 }, (_, index) => index + 1)

/** The years a person may choose: next year down to ten years ago, newest first. */
export function selectableYears(): number[] {
  const newest = currentYear() + 1
  return Array.from({ length: 12 }, (_, index) => newest - index)
}
