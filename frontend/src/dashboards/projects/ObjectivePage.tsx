import {
  Alert,
  Anchor,
  Badge,
  Button,
  Group,
  Loader,
  Modal,
  NativeSelect,
  Stack,
  Table,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router-dom'

import { dashboardLabelKey } from '../registry'
import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { SubjectCommitments } from '../../platform/commitments/SubjectCommitments'
import { errorMessage } from '../../platform/errorMessage'
import { formatNumber, formatPercent } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { formatIndicator } from '../../platform/indicators/format'
import { send, useAction, useMeasurable, useObjective } from './api'
import { ProgressBar } from './ProgressBar'
import { StatusBadge } from './StatusBadge'
import type { Measure, ObjectiveDetail } from './types'

/** What it is called and what the municipality commits to. */
function TextsForm({ objective, onDone }: { objective: ObjectiveDetail; onDone: () => void }) {
  const { t } = useTranslation()
  const action = useAction()
  const [name, setName] = useState(objective.name)
  const [description, setDescription] = useState(objective.description)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const body = { name, description }
    if (await action.run(() => send('PATCH', `/objectives/${objective.id}`, body))) onDone()
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        <TextInput
          label={t('projects.plan.name')}
          required
          withAsterisk={false}
          maxLength={200}
          value={name}
          onChange={(event) => setName(event.currentTarget.value)}
        />
        <Textarea
          label={t('projects.plan.commitment')}
          description={t('projects.plan.commitmentHint')}
          autosize
          minRows={3}
          maxLength={1000}
          value={description}
          onChange={(event) => setDescription(event.currentTarget.value)}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onDone}>
            {t('app.cancel')}
          </Button>
          <Button type="submit" loading={action.pending}>
            {t('app.save')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

/** Choose an indicator of any dashboard the administrator sees. */
function MeasureForm({ objective, onDone }: { objective: ObjectiveDetail; onDone: () => void }) {
  const { t } = useTranslation()
  const action = useAction()
  const measurable = useMeasurable()
  const used = new Set(objective.measures.map((measure) => measure.indicator_key))
  const offered = (measurable.data ?? []).filter((one) => !used.has(one.indicator_key))
  const [key, setKey] = useState('')
  const dashboardsOffered = [...new Set(offered.map((one) => one.dashboard_key))]

  async function submit(event: FormEvent) {
    event.preventDefault()
    const saved = await action.run(() =>
      send('POST', `/objectives/${objective.id}/measures`, { indicator_key: key }),
    )
    if (saved) onDone()
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        {measurable.isError && <Alert color="red">{errorMessage(measurable.error)}</Alert>}
        <NativeSelect
          label={t('projects.plan.indicator')}
          description={t('projects.plan.indicatorHint')}
          required
          withAsterisk={false}
          value={key}
          onChange={(event) => setKey(event.currentTarget.value)}
          data={[
            { value: '', label: t('projects.form.choose') },
            ...dashboardsOffered.map((dashboard) => ({
              group: t(dashboardLabelKey(dashboard) ?? dashboard),
              items: offered
                .filter((one) => one.dashboard_key === dashboard)
                .map((one) => ({
                  value: one.indicator_key,
                  label: t(`overview.indicators.${one.indicator_key}`),
                })),
            })),
          ]}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onDone}>
            {t('app.cancel')}
          </Button>
          <Button type="submit" loading={action.pending}>
            {t('app.add')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

/** Everything that says how an objective is going, and what each thing adds to its progress. */
export function ObjectivePage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const { id = '' } = useParams()
  const objective = useObjective(id)
  const action = useAction()
  const [dialog, setDialog] = useState<'texts' | 'measure' | null>(null)
  const isAdmin = hasLevel(me, 'projects', 'admin')
  const label = (key: string, options = {}) => t(`projects.plan.${key}`, options)
  const close = () => setDialog(null)
  const data = objective.data

  if (objective.isError) return <Alert color="red">{errorMessage(objective.error)}</Alert>
  if (!data) return <Loader aria-label={t('app.loading')} />

  const nameOf = (measure: Measure) =>
    measure.access === 'visible'
      ? t(`overview.indicators.${measure.indicator_key}`)
      : label('restricted')
  const remove = (measure: Measure) =>
    action.run(async () => {
      await send('DELETE', `/measures/${measure.id}`)
      return true
    })
  const withUnit = (value: number | null, unit: string) =>
    value === null ? t('app.none') : `${formatNumber(value, 2)} ${unit}`.trim()

  return (
    <Stack gap="lg">
      <Anchor component={Link} to="/d/projects/plan" size="sm">
        {label('back')}
      </Anchor>
      <Group justify="space-between" align="flex-start">
        <div>
          <Text size="sm" c="dimmed">
            {data.axis.name}
          </Text>
          <Title order={3}>{data.name}</Title>
        </div>
        {isAdmin && (
          <Button variant="default" onClick={() => setDialog('texts')}>
            {t('app.edit')}
          </Button>
        )}
      </Group>
      {action.error && <Alert color="red">{action.error}</Alert>}
      <Text c={data.description ? undefined : 'dimmed'} style={{ whiteSpace: 'pre-wrap' }}>
        {data.description || label('noCommitment')}
      </Text>
      <div style={{ maxWidth: '32rem' }}>
        <ProgressBar value={data.progress} large />
      </div>
      <Text size="sm" c="dimmed">
        {label('objectiveHow')}
      </Text>

      <Stack gap="xs" component="section" aria-label={label('projectsTitle')}>
        <Title order={4}>{label('projectsTitle')}</Title>
        {data.projects.length === 0 ? (
          <Text c="dimmed">{label('noProjects')}</Text>
        ) : (
          <Table.ScrollContainer minWidth={480}>
            <Table aria-label={label('projectsTitle')}>
              <Table.Thead>
                <Table.Tr>
                  <HelpTh help={t('projects.help.plan.project')}>{t('projects.list.name')}</HelpTh>
                  <HelpTh help={t('projects.help.plan.status')}>{label('status')}</HelpTh>
                  <HelpTh help={t('projects.help.plan.projectProgress')} ta="right">
                    {t('projects.list.progress')}
                  </HelpTh>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.projects.map((project) => (
                  <Table.Tr key={project.id}>
                    <Table.Td>
                      <Anchor component={Link} to={`/d/projects/projects/${project.id}`}>
                        {project.name}
                      </Anchor>
                    </Table.Td>
                    <Table.Td>
                      <Group gap="xs">
                        <StatusBadge status={project.effective_status} />
                        {project.by_hand && (
                          <Badge variant="outline" color="gray" tt="none">
                            {label('byHand')}
                          </Badge>
                        )}
                      </Group>
                    </Table.Td>
                    <Table.Td ta="right">{formatPercent(project.progress)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Stack>

      <Stack gap="xs" component="section" aria-label={label('indicatorsTitle')}>
        <Group justify="space-between">
          <Title order={4}>{label('indicatorsTitle')}</Title>
          {isAdmin && (
            <Button size="xs" variant="default" onClick={() => setDialog('measure')}>
              {label('addMeasure')}
            </Button>
          )}
        </Group>
        {data.indicators.length + data.measures.length === 0 ? (
          <Text c="dimmed">{label('noIndicators')}</Text>
        ) : (
          <Table.ScrollContainer minWidth={640}>
            <Table aria-label={label('indicatorsTitle')}>
              <Table.Thead>
                <Table.Tr>
                  <HelpTh help={t('projects.help.plan.indicator')}>{label('indicator')}</HelpTh>
                  <HelpTh help={t('projects.help.plan.baseline')} ta="right">
                    {t('projects.indicators.baseline')}
                  </HelpTh>
                  <HelpTh help={t('projects.help.plan.value')} ta="right">
                    {t('projects.indicators.currentValue')}
                  </HelpTh>
                  <HelpTh help={t('projects.help.plan.target')} ta="right">
                    {t('projects.indicators.target')}
                  </HelpTh>
                  <HelpTh help={t('projects.help.plan.indicatorProgress')} ta="right">
                    {t('projects.list.progress')}
                  </HelpTh>
                  {isAdmin && <Table.Th />}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.indicators.map((indicator) => (
                  <Table.Tr key={indicator.id}>
                    <Table.Td>{indicator.name}</Table.Td>
                    <Table.Td ta="right">{withUnit(indicator.baseline, indicator.unit)}</Table.Td>
                    <Table.Td ta="right">
                      {withUnit(indicator.current_value, indicator.unit)}
                    </Table.Td>
                    <Table.Td ta="right">{withUnit(indicator.target, indicator.unit)}</Table.Td>
                    <Table.Td ta="right">{formatPercent(indicator.progress)}</Table.Td>
                    {isAdmin && <Table.Td />}
                  </Table.Tr>
                ))}
                {data.measures.map((measure) => (
                  <Table.Tr key={measure.id}>
                    <Table.Td>
                      {nameOf(measure)}
                      {measure.dashboard_key && (
                        <Text size="xs" c="dimmed">
                          {t(dashboardLabelKey(measure.dashboard_key) ?? measure.dashboard_key)}
                        </Text>
                      )}
                    </Table.Td>
                    <Table.Td ta="right">{t('app.none')}</Table.Td>
                    <Table.Td ta="right">{formatIndicator(measure.value, measure.unit)}</Table.Td>
                    <Table.Td ta="right">{formatIndicator(measure.target, measure.unit)}</Table.Td>
                    <Table.Td ta="right">{formatPercent(measure.progress)}</Table.Td>
                    {isAdmin && (
                      <Table.Td ta="right">
                        <Button
                          size="compact-xs"
                          variant="subtle"
                          color="red"
                          aria-label={label('removeMeasureNamed', { name: nameOf(measure) })}
                          onClick={() => void remove(measure)}
                        >
                          {label('removeMeasure')}
                        </Button>
                      </Table.Td>
                    )}
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Stack>

      <SubjectCommitments
        subject={{ dashboard_key: 'projects', kind: 'objective', ref: data.id }}
      />

      <Modal opened={dialog === 'texts'} onClose={close} title={label('editTitle')} size="lg">
        {dialog === 'texts' && <TextsForm objective={data} onDone={close} />}
      </Modal>
      <Modal opened={dialog === 'measure'} onClose={close} title={label('addMeasure')}>
        {dialog === 'measure' && <MeasureForm objective={data} onDone={close} />}
      </Modal>
    </Stack>
  )
}
