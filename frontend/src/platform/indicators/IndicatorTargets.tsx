import {
  Alert,
  Button,
  Group,
  Loader,
  Progress,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../errorMessage'
import { HelpTh } from '../HelpTh'
import { YearSelect } from '../YearSelect'
import { currentYear } from '../years'
import { useEvolution, useSetTarget, useTargets } from './api'
import { directionKey, formatAmount, formatIndicator, indicatorLabelKey } from './format'
import { targetProgress } from './progress'
import type { IndicatorTarget, IndicatorUnit } from './types'

/** Ratios are typed as percentages: a target of 0.6 is entered as 60. */
const toInput = (value: number | null, unit: IndicatorUnit): string =>
  value === null ? '' : String(unit === 'ratio' ? Math.round(value * 1e6) / 1e4 : value)

function fromInput(text: string, unit: IndicatorUnit): number | null {
  if (text.trim() === '') return null
  const value = Number(text)
  return unit === 'ratio' ? value / 100 : value
}

/** What a typed text means for a target, and whether saving it would change anything. */
function reading(item: IndicatorTarget, edits: Record<string, string>) {
  const text = edits[item.key] ?? toInput(item.target, item.unit)
  const value = fromInput(text, item.unit)
  const invalid = value !== null && Number.isNaN(value)
  return { text, value, invalid, changed: !invalid && value !== item.target }
}

function TargetRow(props: {
  item: IndicatorTarget
  year: number
  today: number | null | undefined
  text: string
  value: number | null
  invalid: boolean
  changed: boolean
  onChange: (text: string) => void
}) {
  const { t } = useTranslation()
  const { item } = props
  const label = (key: string, options = {}) => t(`indicators.targets.${key}`, options)
  const name = t(indicatorLabelKey(item.key))
  const progress = props.invalid
    ? null
    : targetProgress({
        value: props.today ?? null,
        target: props.value,
        higher_is_better: item.higher_is_better,
      })
  const gap =
    props.today != null && props.value !== null
      ? formatAmount(props.value - props.today, item.unit)
      : null

  return (
    <Table.Tr bg={props.changed ? 'var(--mantine-color-orange-light)' : undefined}>
      <Table.Th scope="row" fw={400}>
        {name}
        <Text size="xs" c="dimmed">
          {t(`indicators.detail.${directionKey(item.higher_is_better)}`)}
        </Text>
      </Table.Th>
      <Table.Td>{props.today == null ? '—' : formatIndicator(props.today, item.unit)}</Table.Td>
      <Table.Td>
        <TextInput
          aria-label={label('inputLabel', { name, year: props.year })}
          type="number"
          step="any"
          w={140}
          value={props.text}
          error={props.invalid}
          onChange={(event) => props.onChange(event.currentTarget.value)}
          rightSection={item.unit && item.unit !== 'money' ? <Text size="xs">%</Text> : null}
        />
      </Table.Td>
      <Table.Td miw={140}>
        {props.value === null ? (
          <Text size="xs" c="dimmed">
            {label('noTarget')}
          </Text>
        ) : progress === null ? (
          <Text size="xs" c="dimmed">
            {label('noToday')}
          </Text>
        ) : (
          <>
            <Progress
              size="sm"
              value={Math.round(progress * 100)}
              color={progress === 1 ? 'teal' : 'orange'}
              aria-label={label('progress')}
            />
            <Text size="xs" c="dimmed">
              {progress === 1 ? label('met') : label('missing', { amount: gap?.replace('-', '') })}
            </Text>
          </>
        )}
      </Table.Td>
    </Table.Tr>
  )
}

/**
 * The targets of a dashboard's headline indicators, one per indicator and year, beside
 * where each indicator stands today. Edited together and saved with one button. For its
 * administrators, in the dashboard's parameters.
 */
export function IndicatorTargets(props: { dashboardKey: string }) {
  const { t } = useTranslation()
  const [year, setYear] = useState(currentYear)
  const [edits, setEdits] = useState<Record<string, string>>({})
  const [failed, setFailed] = useState<string[]>([])
  const targets = useTargets(props.dashboardKey, year)
  const evolution = useEvolution(props.dashboardKey)
  const change = useSetTarget(props.dashboardKey)
  const label = (key: string, options = {}) => t(`indicators.targets.${key}`, options)
  // Today's value only means something next to this year's target.
  const today = new Map(
    year === currentYear() ? (evolution.data ?? []).map((item) => [item.key, item.value]) : [],
  )

  const rows = (targets.data ?? []).map((item) => ({ item, ...reading(item, edits) }))
  const dirty = rows.filter((row) => row.changed)
  const nobodyMayBeSaved = dirty.length === 0 || change.pending || rows.some((row) => row.invalid)

  const changeYear = (next: number) => {
    setYear(next)
    setEdits({})
    setFailed([])
  }

  async function saveAll() {
    const refused: string[] = []
    for (const row of dirty) {
      const done = await change.set(year, row.item.key, row.value)
      if (done) {
        setEdits((previous) => {
          const { [row.item.key]: _saved, ...rest } = previous
          return rest
        })
      } else {
        refused.push(t(indicatorLabelKey(row.item.key)))
      }
    }
    setFailed(refused)
  }

  return (
    <Stack gap="sm" component="section" aria-label={label('title')}>
      <Title order={4}>{label('title')}</Title>
      <Text size="sm" c="dimmed">
        {label('hint')}
      </Text>
      <Group>
        <YearSelect value={year} onChange={changeYear} />
      </Group>
      {change.error && (
        <Alert color="red" withCloseButton onClose={change.clearError}>
          {change.error}
          {failed.length > 0 && ` ${label('notSaved', { names: failed.join(', ') })}`}
        </Alert>
      )}
      {targets.isError && <Alert color="red">{errorMessage(targets.error)}</Alert>}
      {targets.isLoading && <Loader size="sm" aria-label={t('app.loading')} />}
      {targets.data && (
        <Table.ScrollContainer minWidth={640}>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={label('help.indicator')}>{label('indicator')}</HelpTh>
                <HelpTh help={label('help.today')}>{label('today')}</HelpTh>
                <HelpTh help={label('help.target')}>{label('target', { year })}</HelpTh>
                <HelpTh help={label('help.progress')}>{label('progress')}</HelpTh>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((row) => (
                <TargetRow
                  key={`${year}/${row.item.key}`}
                  item={row.item}
                  year={year}
                  today={today.get(row.item.key)}
                  text={row.text}
                  value={row.value}
                  invalid={row.invalid}
                  changed={row.changed}
                  onChange={(text) => setEdits((previous) => ({ ...previous, [row.item.key]: text }))}
                />
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {dirty.length > 0 && (
        <Group justify="space-between" className="g360-savebar" role="group" aria-label={label('unsaved', { count: dirty.length })}>
          <Text fw={600}>{label('unsaved', { count: dirty.length })}</Text>
          <Group gap="xs">
            <Button variant="default" onClick={() => setEdits({})}>
              {label('discard')}
            </Button>
            <Button disabled={nobodyMayBeSaved} onClick={() => void saveAll()}>
              {label('saveAll')}
            </Button>
          </Group>
        </Group>
      )}
    </Stack>
  )
}
