import { Badge } from '@mantine/core'
import { useTranslation } from 'react-i18next'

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
  const { t } = useTranslation()
  const colors: Record<string, string> = COLORS[props.of]
  return (
    <Badge
      variant="light"
      color={colors[props.status]}
      miw="max-content"
      style={{ textTransform: 'none' }}
    >
      {t(`procurement.statuses.${props.of}.${props.status}`)}
    </Badge>
  )
}
