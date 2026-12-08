import { Group, NativeSelect, Stack } from '@mantine/core'
import { lazy, Suspense, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { MapLoader } from '../../platform/geo/MapLoader'
import { UnzonedPanel } from '../../platform/geo/UnzonedPanel'
import { SearchInput } from '../../platform/SearchInput'
import { useAreas, useTypes } from './api'
import { COMPLAINTS } from './located'
import { ORIGINS, STATES } from './types'

const RecordsMap = lazy(() => import('../../platform/geo/RecordsMap'))

/** The complaints on the map, with the filters of their list. At first, those still open. */
export function MapPage() {
  const { t } = useTranslation()
  const [filters, setFilters] = useState({
    q: '',
    state: 'open',
    type_id: '',
    area_id: '',
    origin: '',
  })
  const types = useTypes()
  const areas = useAreas()
  const label = (key: string) => t(`complaints.list.${key}`)
  const change = (field: keyof typeof filters, value: string) =>
    setFilters((current) => ({ ...current, [field]: value }))
  const options = (items: { id: string; name: string }[] | undefined, all: string) => [
    { value: '', label: all },
    ...(items ?? []).map((item) => ({ value: item.id, label: item.name })),
  ]

  return (
    <Stack>
      <Group align="flex-end">
        <SearchInput
          value={filters.q}
          onChange={(value) => change('q', value)}
          placeholder={label('searchHint')}
        />
        <NativeSelect
          label={label('state')}
          value={filters.state}
          onChange={(event) => change('state', event.currentTarget.value)}
          data={[
            { value: '', label: label('allStates') },
            { value: 'open', label: label('openOnly') },
            ...STATES.map((state) => ({ value: state, label: t(`complaints.states.${state}`) })),
          ]}
        />
        <NativeSelect
          label={label('type')}
          value={filters.type_id}
          onChange={(event) => change('type_id', event.currentTarget.value)}
          data={options(types.data, label('allTypes'))}
        />
        <NativeSelect
          label={label('area')}
          value={filters.area_id}
          onChange={(event) => change('area_id', event.currentTarget.value)}
          data={options(areas.data, label('allAreas'))}
        />
        <NativeSelect
          label={label('origin')}
          value={filters.origin}
          onChange={(event) => change('origin', event.currentTarget.value)}
          data={[
            { value: '', label: label('allOrigins') },
            ...ORIGINS.map((origin) => ({
              value: origin,
              label: t(`complaints.origins.${origin}`),
            })),
          ]}
        />
      </Group>
      <Suspense fallback={<MapLoader />}>
        <RecordsMap
          kind={COMPLAINTS}
          label={t('geo.map.labels.complaints.complaints')}
          filters={filters}
        />
      </Suspense>
      <UnzonedPanel kind={COMPLAINTS} title={t('geo.unzoned.titles.complaints.complaints')} />
    </Stack>
  )
}
