import { Badge } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import type { Severity } from './types'

const COLORS: Record<Severity, string> = { fatal: 'red', injured: 'orange', damage: 'gray' }

export function SeverityBadge({ severity }: { severity: Severity }) {
  const { t } = useTranslation()
  return (
    <Badge variant="light" color={COLORS[severity]}>
      {t(`traffic.severities.${severity}`)}
    </Badge>
  )
}
