import type { IndicatorEvolution, SeriesPoint } from './types'

/** A line needs two months with a value; one alone would be a dot that says nothing. */
export const hasLine = (points: SeriesPoint[]) =>
  points.filter((point) => point.value !== null).length >= 2

/**
 * How much of the way to the target the value has covered, from 0 to 1. For an indicator
 * where less is better, a value at or under its target has covered all of it.
 */
export function targetProgress(
  indicator: Pick<IndicatorEvolution, 'value' | 'target' | 'higher_is_better'>,
): number | null {
  const { value, target, higher_is_better: higher } = indicator
  if (value === null || target === null || higher === null) return null
  if (higher) return target <= 0 ? 1 : Math.min(1, Math.max(0, value / target))
  if (value <= target) return 1
  return Math.min(1, Math.max(0, target / value))
}
