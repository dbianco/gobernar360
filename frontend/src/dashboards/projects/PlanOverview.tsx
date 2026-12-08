import { Anchor, Group, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { IndicatorCard } from '../../platform/indicators/IndicatorCard'
import type { OverviewBlockProps } from '../registry'
import { useLatestPlan } from './api'
import { ProgressBar } from './ProgressBar'

const INDICATOR = 'projects.plan_progress'

/**
 * The government plan on the home page: how much of it has been done, month by month, and how each
 * axis is going. Nothing until something measures it: its own tab says what is missing.
 */
export default function PlanOverview({ indicators }: OverviewBlockProps) {
  const { t } = useTranslation()
  const progress = indicators.find((indicator) => indicator.key === INDICATOR)
  const plan = useLatestPlan(progress !== undefined)
  const label = (key: string) => t(`projects.plan.${key}`)
  // It adds to the page: without it, the rest is still there.
  if (!progress || !plan.data) return null
  return (
    <Stack gap="sm" component="section" aria-label={label('title')}>
      <Group justify="space-between" align="baseline" gap="sm">
        <Group gap="sm" align="baseline">
          <Title order={3}>{label('title')}</Title>
          <Text c="dimmed">{plan.data.term.name}</Text>
        </Group>
        <Anchor component={Link} to="/d/projects/plan">
          {label('see')}
        </Anchor>
      </Group>
      <SimpleGrid cols={{ base: 1, md: 2 }}>
        <IndicatorCard indicator={progress} label={label('total')} />
        <Paper withBorder p="md">
          <Stack gap="md" justify="space-evenly" h="100%">
            {plan.data.axes.map((axis) => (
              <div key={axis.id}>
                <Anchor component={Link} to={`/d/projects/plan#${axis.id}`} c="inherit">
                  {axis.name}
                </Anchor>
                <ProgressBar value={axis.progress} />
              </div>
            ))}
          </Stack>
        </Paper>
      </SimpleGrid>
    </Stack>
  )
}
