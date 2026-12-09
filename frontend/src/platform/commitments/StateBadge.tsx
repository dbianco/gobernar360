import { LabelledBadge } from '../LabelledBadge'
import type { State } from './types'

const COLORS: Record<State, string> = {
  overdue: 'red',
  open: 'blue',
  done: 'green',
  dropped: 'gray',
}

export function StateBadge({ state }: { state: State }) {
  return <LabelledBadge value={state} colors={COLORS} labels="commitments.states" miw="max-content" />
}
