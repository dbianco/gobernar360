export const currentYear = () => new Date().getFullYear()

/** The month it is now, from 1. */
export function currentMonth(): number {
  return new Date().getMonth() + 1
}
