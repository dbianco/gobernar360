import { Alert, Group, Loader, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { Suspense } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client'
import { errorMessage } from '../../platform/errorMessage'
import { ZoneProfile } from '../../platform/geo/ZoneProfile'
import { useCombinedIndicators } from '../../platform/indicators/api'
import { IndicatorGrid } from '../../platform/indicators/IndicatorCard'
import type { IndicatorEvolution } from '../../platform/indicators/types'
import { GROUP_ICONS, GROUPS } from '../../platform/navigation'
import type { DatedStatus } from '../../platform/status/types'
import { currentMonth, currentYear } from '../../platform/years'
import { dashboards } from '../registry'
import { AreaTile } from './AreaTile'
import { OverdueStrip } from './OverdueStrip'

interface DashboardOverview {
  dashboard_key: string
  /** The indicators the dashboard reports today, with their evolution. */
  indicators: IndicatorEvolution[]
  /** Recent status lights, newest first. */
  status: DatedStatus[]
}

/** Indicators that relate two dashboards; only those the member can see both sides of. */
function CombinedSection() {
  const { t } = useTranslation()
  const combined = useCombinedIndicators()
  if (!combined.data?.length) return null
  return (
    <Stack gap="sm" component="section" aria-label={t('overview.combined.title')}>
      <Group gap="sm" align="baseline">
        <Title order={3}>{t('overview.combined.title')}</Title>
        <Text size="sm" c="dimmed">
          {t('overview.combined.hint')}
        </Text>
      </Group>
      {/* They have no targets of their own. */}
      <IndicatorGrid indicators={combined.data} withTargets={false} />
    </Stack>
  )
}

/**
 * Home page: what the member owes and is late, and every dashboard they can see, in the same
 * groups as the menu. The indicators of each one are in its own summary.
 */
export function OverviewPage() {
  const { t } = useTranslation()
  const overview = useQuery({
    queryKey: ['overview'],
    queryFn: () => api<DashboardOverview[]>('/overview'),
  })
  const received = new Map(overview.data?.map((section) => [section.dashboard_key, section]))
  // In the order of the menu, not in that of the answer.
  const areas = GROUPS.map((group) => ({
    group,
    tiles: dashboards.flatMap((entry) => {
      const section = received.get(entry.key)
      return entry.group === group && section ? [{ entry, ...section }] : []
    }),
  })).filter(({ tiles }) => tiles.length > 0)

  return (
    <Stack gap="lg">
      <div>
        <Title order={2}>{t('overview.title')}</Title>
        <Text c="dimmed">
          {t('status.monthYear', {
            month: t(`status.months.${currentMonth()}`),
            year: currentYear(),
          })}
        </Text>
      </div>
      <OverdueStrip />
      {dashboards.map(({ key, overview: Block }) => {
        const section = received.get(key)
        return (
          Block &&
          section && (
            <Suspense key={key} fallback={null}>
              <Block indicators={section.indicators} />
            </Suspense>
          )
        )
      })}
      {overview.isLoading && <Loader aria-label={t('app.loading')} />}
      {overview.isError && <Alert color="red">{errorMessage(overview.error)}</Alert>}
      {overview.data?.length === 0 && (
        <Stack gap="xs" mt="lg">
          <Title order={4}>{t('overview.emptyTitle')}</Title>
          <Text c="dimmed">{t('overview.emptyBody')}</Text>
        </Stack>
      )}
      {areas.length > 0 && (
        <>
          <SimpleGrid
            cols={{ base: 1, sm: 2, xl: 4 }}
            spacing="lg"
            verticalSpacing="xl"
            component="section"
            aria-label={t('overview.lights')}
          >
            {areas.map(({ group, tiles }) => {
              const GroupIcon = GROUP_ICONS[group]
              return (
                <Stack key={group} gap="md" component="section" aria-label={t(`nav.groups.${group}`)}>
                  <Title order={3}>
                    <Group component="span" gap="xs" wrap="nowrap">
                      <GroupIcon size={22} stroke={1.5} aria-hidden />
                      {t(`nav.groups.${group}`)}
                    </Group>
                  </Title>
                  {tiles.map((tile) => (
                    <AreaTile
                      key={tile.entry.key}
                      entry={tile.entry}
                      indicators={tile.indicators}
                      status={tile.status}
                    />
                  ))}
                </Stack>
              )
            })}
          </SimpleGrid>
          <CombinedSection />
          <ZoneProfile />
        </>
      )}
    </Stack>
  )
}
