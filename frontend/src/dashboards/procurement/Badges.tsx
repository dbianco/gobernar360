import { LabelledBadge } from '../../platform/LabelledBadge'
import type { AwardStatus, ContractStatus, OfferStatus, Status } from './types'

const COLORS = {
  tender: {
    planning: 'gray',
    planned: 'blue',
    active: 'cyan',
    complete: 'teal',
    unsuccessful: 'orange',
    cancelled: 'red',
    withdrawn: 'dark',
  } satisfies Record<Status, string>,
  offer: {
    valid: 'teal',
    disqualified: 'red',
    withdrawn: 'gray',
  } satisfies Record<OfferStatus, string>,
  award: {
    pending: 'yellow',
    active: 'teal',
    cancelled: 'red',
    unsuccessful: 'gray',
  } satisfies Record<AwardStatus, string>,
  contract: {
    pending: 'yellow',
    active: 'teal',
    cancelled: 'red',
    terminated: 'gray',
  } satisfies Record<ContractStatus, string>,
}

/** The state of a purchase or of one of its parts, always with its name. */
export function StateBadge(
  props:
    | { of: 'tender'; status: Status }
    | { of: 'offer'; status: OfferStatus }
    | { of: 'award'; status: AwardStatus }
    | { of: 'contract'; status: ContractStatus },
) {
  const colors: Record<string, string> = COLORS[props.of]
  return (
    <LabelledBadge
      value={props.status}
      colors={colors}
      labels={`procurement.statuses.${props.of}`}
      miw="max-content"
    />
  )
}
