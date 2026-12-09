import { LabelledBadge } from '../../platform/LabelledBadge'
import type { EffectiveStatus } from './types'

const COLORS: Record<EffectiveStatus, string> = {
  not_started: 'gray',
  in_progress: 'blue',
  delayed: 'red',
  finished: 'green',
}

/** Project status. The label always accompanies the color. */
export function StatusBadge({ status }: { status: EffectiveStatus }) {
  return <LabelledBadge value={status} colors={COLORS} labels="projects.status" />
}
