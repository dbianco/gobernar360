import { Badge } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import type { State } from './types'

const COLORS: Record<State, string> = { draft: 'gray', open: 'teal', closed: 'blue' }

export function StateBadge({ state }: { state: State }) {
  const { t } = useTranslation()
  return (
    <Badge variant="light" color={COLORS[state]} tt="none">
      {t(`surveys.states.${state}`)}
    </Badge>
  )
}
