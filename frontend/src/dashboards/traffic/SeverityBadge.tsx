import { LabelledBadge } from '../../platform/LabelledBadge'
import type { Severity } from './types'

const COLORS: Record<Severity, string> = { fatal: 'red', injured: 'orange', damage: 'gray' }

export function SeverityBadge({ severity }: { severity: Severity }) {
  return <LabelledBadge value={severity} colors={COLORS} labels="traffic.severities" />
}
