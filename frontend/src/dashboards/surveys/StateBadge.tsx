import { LabelledBadge } from '../../platform/LabelledBadge'
import type { State } from './types'

const COLORS: Record<State, string> = { draft: 'gray', open: 'teal', closed: 'blue' }

export function StateBadge({ state }: { state: State }) {
  return <LabelledBadge value={state} colors={COLORS} labels="surveys.states" />
}
