import { Box, Group, Text } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { formatHeadline, indicatorLabelKey } from '../../platform/indicators/format'
import { Sparkline } from '../../platform/indicators/Sparkline'
import type { IndicatorEvolution } from '../../platform/indicators/types'
import { StatusLight } from '../../platform/status/StatusLight'
import type { DatedStatus } from '../../platform/status/types'
import { currentMonth, currentYear } from '../../platform/years'
import type { DashboardEntry } from '../registry'
import classes from './AreaTile.module.css'

/** The indicator that speaks for a dashboard, or its first one with something to say. */
function headlineOf(entry: DashboardEntry, indicators: IndicatorEvolution[]) {
  const known = indicators.filter((indicator) => indicator.value !== null)
  return known.find((indicator) => indicator.key === entry.headline) ?? known[0]
}

/**
 * A dashboard on the overview: its latest light, its main number with the last twelve months
 * and how many of its targets it misses. The whole tile opens it.
 */
export function AreaTile(props: {
  entry: DashboardEntry
  indicators: IndicatorEvolution[]
  /** Newest first. */
  status: DatedStatus[]
}) {
  const { t } = useTranslation()
  const latest = props.status.at(0)
  const isOld = latest && (latest.year !== currentYear() || latest.month !== currentMonth())
  const headline = headlineOf(props.entry, props.indicators)
  const targets = props.indicators.filter((indicator) => indicator.on_track !== null)
  const missed = targets.filter((indicator) => !indicator.on_track).length
  const state = t(`status.states.${latest?.color ?? 'none'}`)

  return (
    <Link to={props.entry.basePath} className={classes.tile} data-dashboard={props.entry.key}>
      <Group gap="sm" wrap="nowrap">
        <StatusLight color={latest?.color ?? null} size={44} />
        <Box miw={0}>
          <Text fw={600} fz="lg" lh={1.25}>
            {t(props.entry.labelKey)}
          </Text>
          <Text c="dimmed" fz="0.9375rem">
            {isOld
              ? t('overview.stateOf', {
                  state,
                  month: t(`status.months.${latest.month}`).toLowerCase(),
                  year: latest.year,
                })
              : state}
          </Text>
        </Box>
      </Group>
      {headline ? (
        <>
          <Text fz="2rem" fw={600} lh={1.15} mt="md">
            {formatHeadline(headline.value, headline.unit)}
          </Text>
          <Text c="dimmed" mb="xs">
            {t(indicatorLabelKey(headline.key))}
          </Text>
          <Sparkline
            wide
            points={headline.series}
            label={t('indicators.sparkline', { name: t(indicatorLabelKey(headline.key)) })}
          />
        </>
      ) : (
        <Text c="dimmed" mt="md">
          {t('overview.noData')}
        </Text>
      )}
      {targets.length > 0 && (
        <Text fz="0.9375rem" mt="sm">
          {t('overview.missed', { count: missed })}
        </Text>
      )}
    </Link>
  )
}
