import { Badge } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import type { OfferState } from './types'

const COLORS: Record<OfferState, string> = {
  open: 'teal',
  expired: 'yellow',
  filled: 'blue',
  closed: 'gray',
}

export function OfferBadge({ state }: { state: OfferState }) {
  const { t } = useTranslation()
  return (
    <Badge variant="light" color={COLORS[state]}>
      {t(`jobs.offerStates.${state}`)}
    </Badge>
  )
}
