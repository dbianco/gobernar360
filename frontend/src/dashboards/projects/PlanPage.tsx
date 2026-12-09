import { Alert, Anchor, Group, Loader, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router-dom'

import { activeMembership, hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { errorMessage } from '../../platform/errorMessage'
import { usePlan } from './api'
import { ProgressBar } from './ProgressBar'
import { useTerm } from './termContext'
import type { ObjectiveRow } from './types'

function ObjectiveCard({ objective }: { objective: ObjectiveRow }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`projects.plan.${key}`, options)
  const facts = [
    label('projects', { count: objective.projects }),
    objective.finished > 0 && label('finished', { count: objective.finished }),
    objective.delayed > 0 && label('delayed', { count: objective.delayed }),
    label('indicators', { count: objective.indicators }),
  ].filter(Boolean)
  return (
    <Paper withBorder p="md" component="article" aria-label={objective.name}>
      <Stack gap="xs" h="100%">
        <Anchor component={Link} to={`/d/projects/plan/${objective.id}`} fw={600}>
          {objective.name}
        </Anchor>
        {objective.description && <Text size="sm">{objective.description}</Text>}
        <Text size="sm" c="dimmed">
          {facts.join(' · ')}
        </Text>
        <div style={{ marginTop: 'auto' }}>
          <ProgressBar value={objective.progress} />
        </div>
      </Stack>
    </Paper>
  )
}

/** The plan of the term: its axes and objectives, with how much of each has been done. */
export function PlanPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const { term } = useTerm()
  const plan = usePlan(term.id)
  const label = (key: string, options = {}) => t(`projects.plan.${key}`, options)
  const isAdmin = hasLevel(me, 'projects', 'admin')
  const data = plan.data
  const { hash } = useLocation()

  // The home page leads to one axis, which is not there until the plan arrives.
  const loaded = data !== undefined
  useEffect(() => {
    if (loaded && hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [loaded, hash])

  if (plan.isError) return <Alert color="red">{errorMessage(plan.error)}</Alert>
  if (!data) return <Loader aria-label={t('app.loading')} />
  return (
    <Stack gap="xl">
      <Paper withBorder p="lg" component="section" aria-label={label('total')}>
        <Stack gap="xs">
          <Title order={3}>{label('total')}</Title>
          <ProgressBar value={data.progress} large />
          <Text size="sm" c="dimmed">
            {label('how')}
            {data.unmeasured > 0 && ` ${label('missing', { count: data.unmeasured })}`}
          </Text>
        </Stack>
      </Paper>
      {data.axes.length === 0 && <Text c="dimmed">{label('empty')}</Text>}
      {data.axes.map((axis) => (
        <Stack key={axis.id} id={axis.id} gap="sm" component="section" aria-label={axis.name}>
          <Group justify="space-between" gap="md">
            <Title order={3}>{axis.name}</Title>
            <div style={{ width: '16rem' }}>
              <ProgressBar value={axis.progress} />
            </div>
          </Group>
          {axis.objectives.length === 0 && <Text c="dimmed">{label('noObjectives')}</Text>}
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
            {axis.objectives.map((objective) => (
              <ObjectiveCard key={objective.id} objective={objective} />
            ))}
          </SimpleGrid>
        </Stack>
      ))}
      {isAdmin && (
        <Group gap="lg">
          <Anchor component={Link} to="/d/projects/parameters">
            {label('edit')}
          </Anchor>
          {activeMembership(me!)?.is_admin && (
            <Anchor component={Link} to="/admin/publication">
              {label('publish')}
            </Anchor>
          )}
        </Group>
      )}
    </Stack>
  )
}
