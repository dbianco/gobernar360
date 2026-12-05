import { useSearchParams } from 'react-router-dom'

import { currentYear } from '../../platform/years'
import { useBudgets } from './api'

/**
 * The budget being looked at, kept in the address (`?year=2026`) so a link opens the same
 * one: the year asked for or, without it, the latest that has started.
 */
export function useShownBudget() {
  const budgets = useBudgets()
  const [params, setParams] = useSearchParams()
  const asked = Number(params.get('year'))
  const budget =
    budgets.data?.find(({ year }) => year === asked) ??
    budgets.data?.find(({ year }) => year <= currentYear()) ??
    budgets.data?.[0]

  return {
    budgets,
    budget,
    params,
    /** Changes part of the address; an empty value is taken out of it. */
    setParams: (changes: Record<string, string>) =>
      setParams(
        (current) => {
          const next = new URLSearchParams(current)
          for (const [key, value] of Object.entries(changes)) {
            if (value) next.set(key, value)
            else next.delete(key)
          }
          return next
        },
        { replace: true },
      ),
  }
}
