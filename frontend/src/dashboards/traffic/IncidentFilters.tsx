import { Group, NativeSelect } from '@mantine/core'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { SearchInput } from '../../platform/SearchInput'
import { YearSelect } from '../../platform/YearSelect'
import { KINDS, SEVERITIES } from './types'

export interface Filters {
  q: string
  year: number
  kind: string
  severity: string
}

/** What the list and the map of the incidents are narrowed by. */
export function IncidentFilters(props: {
  value: Filters
  onChange: (changes: Partial<Filters>) => void
  /** The place is not searched by whoever may not know it. */
  withPlace: boolean
  children?: ReactNode
}) {
  const { t } = useTranslation()
  const { value, onChange } = props
  const label = (key: string) => t(`traffic.list.${key}`)
  return (
    <Group align="flex-end">
      {props.withPlace && (
        <SearchInput
          value={value.q}
          onChange={(q) => onChange({ q })}
          placeholder={label('searchHint')}
        />
      )}
      <YearSelect value={value.year} onChange={(year) => onChange({ year })} />
      <NativeSelect
        label={label('kind')}
        value={value.kind}
        onChange={(event) => onChange({ kind: event.currentTarget.value })}
        data={[
          { value: '', label: t('app.all') },
          ...KINDS.map((kind) => ({ value: kind, label: t(`traffic.kinds.${kind}`) })),
        ]}
      />
      <NativeSelect
        label={label('severity')}
        value={value.severity}
        onChange={(event) => onChange({ severity: event.currentTarget.value })}
        data={[
          { value: '', label: label('allSeverities') },
          ...SEVERITIES.map((severity) => ({
            value: severity,
            label: t(`traffic.severities.${severity}`),
          })),
        ]}
      />
      {props.children}
    </Group>
  )
}
