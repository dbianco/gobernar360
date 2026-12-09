import { LabelledBadge } from '../../platform/LabelledBadge'
import type { OfferState } from './types'

const COLORS: Record<OfferState, string> = {
  open: 'teal',
  expired: 'yellow',
  filled: 'blue',
  closed: 'gray',
}

export function OfferBadge({ state }: { state: OfferState }) {
  return <LabelledBadge value={state} colors={COLORS} labels="jobs.offerStates" />
}
