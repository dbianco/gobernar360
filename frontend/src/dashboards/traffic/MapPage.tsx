import { Stack, Text } from '@mantine/core'
import { lazy, Suspense, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { boundariesOf } from '../../platform/geo/asOf'
import { MapLoader } from '../../platform/geo/MapLoader'
import { UnzonedPanel } from '../../platform/geo/UnzonedPanel'
import { ZoneBreakdown } from '../../platform/geo/ZoneBreakdown'
import { currentYear } from '../../platform/years'
import { YearSelect } from '../../platform/YearSelect'
import { type Filters, IncidentFilters } from './IncidentFilters'
import { INCIDENTS } from './located'

const RecordsMap = lazy(() => import('../../platform/geo/RecordsMap'))

/** The incidents of a year on the map, for those who load them; for viewers, counts by zone. */
export function MapPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const [filters, setFilters] = useState<Filters>(() => ({
    q: '',
    year: currentYear(),
    kind: '',
    severity: '',
  }))

  if (!hasLevel(me, INCIDENTS.dashboard, INCIDENTS.individualLevel)) {
    const { year } = filters
    return (
      <Stack>
        <Text c="dimmed">{t('traffic.mapRestricted')}</Text>
        <YearSelect value={year} onChange={(chosen) => setFilters({ ...filters, year: chosen })} />
        <ZoneBreakdown kind={INCIDENTS} filters={{ year }} asOf={boundariesOf(year)} />
      </Stack>
    )
  }
  return (
    <Stack>
      <IncidentFilters
        value={filters}
        withPlace
        onChange={(changes) => setFilters((current) => ({ ...current, ...changes }))}
      />
      <Suspense fallback={<MapLoader />}>
        <RecordsMap
          kind={INCIDENTS}
          label={t('geo.map.labels.traffic.incidents')}
          filters={{ ...filters }}
        />
      </Suspense>
      <UnzonedPanel kind={INCIDENTS} title={t('geo.unzoned.titles.traffic.incidents')} />
    </Stack>
  )
}
