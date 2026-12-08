import { Group, List, NativeSelect, Paper, Progress, Stack, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { formatNumber, formatPercent } from '../platform/format'
import type { PublicObjective, PublicPlan } from './types'

function Done({ value, size = 'lg' }: { value: number | null; size?: 'lg' | 'xl' }) {
  const { t } = useTranslation()
  if (value === null) return <Text c="dimmed">{t('public.contents.plan.unmeasured')}</Text>
  return (
    <Group gap="sm" wrap="nowrap">
      {/* The number says it: the bar is only to compare. */}
      <Progress value={value} size={size} flex={1} aria-hidden />
      <Text fw={600} miw="3.25rem" ta="right">
        {formatPercent(value)}
      </Text>
    </Group>
  )
}

function Objective({ objective }: { objective: PublicObjective }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`public.contents.plan.${key}`, options)
  const { projects, indicators, measures } = objective
  const figure = (value: number | null) => formatNumber(value, 2)
  return (
    <Paper withBorder p="md" component="article" aria-label={objective.name}>
      <Stack gap="xs">
        <Title order={4}>{objective.name}</Title>
        {objective.description && (
          <Text style={{ whiteSpace: 'pre-wrap' }}>{objective.description}</Text>
        )}
        <Done value={objective.progress} />
        {objective.projects_total > 0 && (
          <Text size="sm" c="dimmed">
            {label('projects', { count: objective.projects_total })}
            {objective.projects_finished > 0 &&
              `, ${label('finished', { count: objective.projects_finished })}`}
          </Text>
        )}
        {projects.length + indicators.length + measures.length > 0 && (
          <details>
            <summary>{label('detail')}</summary>
            <List size="sm" mt="xs" spacing={4}>
              {projects.map((project) => (
                <List.Item key={project.name}>
                  {project.name}: {t(`projects.status.${project.status}`).toLowerCase()},{' '}
                  {formatPercent(project.progress)}
                </List.Item>
              ))}
              {indicators.map((indicator) => (
                <List.Item key={indicator.name}>
                  {label(indicator.target === null ? 'indicatorNoTarget' : 'indicator', {
                    name: indicator.name,
                    current: figure(indicator.current),
                    target: figure(indicator.target),
                    unit: indicator.unit,
                  })}
                </List.Item>
              ))}
              {measures.map((measure) => (
                <List.Item key={measure.name}>
                  {measure.name}:{' '}
                  {measure.progress === null
                    ? label('unmeasured').toLowerCase()
                    : label('ofTarget', { percent: formatPercent(measure.progress) })}
                </List.Item>
              ))}
            </List>
          </details>
        )}
      </Stack>
    </Paper>
  )
}

/** What the municipality committed to, and how much of it has been done. */
export function PublicPlanSection({ plans }: { plans: PublicPlan[] }) {
  const { t } = useTranslation()
  const [chosen, setChosen] = useState(0)
  const label = (key: string, options = {}) => t(`public.contents.plan.${key}`, options)
  const plan = plans[chosen]
  return (
    <Stack gap="md" component="section" aria-label={label('title')}>
      <Group justify="space-between" align="flex-end">
        <Title order={2}>{label('title')}</Title>
        {plans.length > 1 && (
          <NativeSelect
            aria-label={label('term')}
            value={String(chosen)}
            onChange={(event) => setChosen(Number(event.currentTarget.value))}
            data={plans.map((one, index) => ({ value: String(index), label: one.name }))}
          />
        )}
      </Group>
      <Text>{label('intro', { from: plan.start_year, to: plan.end_year })}</Text>
      <Paper withBorder p="md">
        <Text fw={600} mb={4}>
          {label('total')}
        </Text>
        <Done value={plan.progress} size="xl" />
      </Paper>
      {plan.axes.map((axis) => (
        <Stack key={axis.name} gap="sm" component="section" aria-label={axis.name}>
          <Title order={3}>{axis.name}</Title>
          {axis.objectives.map((objective) => (
            <Objective key={objective.name} objective={objective} />
          ))}
        </Stack>
      ))}
    </Stack>
  )
}
