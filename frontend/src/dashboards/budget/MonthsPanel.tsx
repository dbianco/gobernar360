import { Alert, Button, Group, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { formatMoney } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { send, useAction } from './api'
import { type LineDetail, type MonthAmounts, PHASES, type Phase } from './types'

/** The two amounts of a month, typed as decimals and sent as they are written. */
function MonthRow(props: {
  line: LineDetail
  month: MonthAmounts
  phases: readonly Phase[]
  onClose: () => void
}) {
  const { t } = useTranslation()
  const { month, phases } = props
  const action = useAction()
  const [values, setValues] = useState(() =>
    Object.fromEntries(phases.map((phase) => [phase, month[phase] ?? ''])),
  )
  const name = t(`status.months.${month.month}`)
  const form = `month-${month.month}`

  async function submit(event: FormEvent) {
    event.preventDefault()
    // An empty amount is one that was not loaded, which is not zero.
    const body = Object.fromEntries(phases.map((phase) => [phase, values[phase] || null]))
    const saved = await action.run(() =>
      send('PUT', `/lines/${props.line.id}/months/${month.month}`, body),
    )
    if (saved) props.onClose()
  }

  return (
    <Table.Tr>
      <Table.Td>
        <form id={form} onSubmit={(event) => void submit(event)} />
        {name}
        {action.error && <Alert color="red">{action.error}</Alert>}
      </Table.Td>
      {phases.map((phase) => (
        <Table.Td key={phase}>
          <TextInput
            form={form}
            size="xs"
            type="number"
            step="0.01"
            aria-label={t('budget.line.phaseOf', {
              phase: t(`budget.phases.${phase}`),
              month: name.toLowerCase(),
            })}
            value={values[phase]}
            onChange={(event) => {
              const value = event.currentTarget.value
              setValues((current) => ({ ...current, [phase]: value }))
            }}
          />
        </Table.Td>
      ))}
      <Table.Td>
        <Group gap="xs" justify="flex-end" wrap="nowrap">
          <Button form={form} type="submit" size="compact-xs" loading={action.pending}>
            {t('app.save')}
          </Button>
          <Button size="compact-xs" variant="default" onClick={props.onClose}>
            {t('app.cancel')}
          </Button>
        </Group>
      </Table.Td>
    </Table.Tr>
  )
}

/** What a line moved in each month of its year. */
export function MonthsPanel({ line, canEdit }: { line: LineDetail; canEdit: boolean }) {
  const { t } = useTranslation()
  const [editing, setEditing] = useState<number | null>(null)
  const phases = PHASES[line.kind]
  const label = (key: string, options = {}) => t(`budget.line.${key}`, options)

  return (
    <Stack gap="xs" component="section" aria-label={label('months')}>
      <Title order={4}>{label('months')}</Title>
      <Text size="sm" c="dimmed">
        {label('monthsHint')}
      </Text>
      <Table.ScrollContainer minWidth={520}>
        <Table verticalSpacing={4}>
          <Table.Thead>
            <Table.Tr>
              <HelpTh help={t('budget.help.line.month')}>{label('month')}</HelpTh>
              {phases.map((phase) => (
                <HelpTh key={phase} help={t('budget.help.line.phase')} ta="right">
                  {t(`budget.phases.${phase}`)}
                </HelpTh>
              ))}
              {canEdit && <Table.Th />}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {line.months.map((month) =>
              editing === month.month ? (
                <MonthRow
                  key={month.month}
                  line={line}
                  month={month}
                  phases={phases}
                  onClose={() => setEditing(null)}
                />
              ) : (
                <Table.Tr key={month.month}>
                  <Table.Td>{t(`status.months.${month.month}`)}</Table.Td>
                  {phases.map((phase) => (
                    <Table.Td key={phase} ta="right">
                      {formatMoney(month[phase], line.currency, 2)}
                    </Table.Td>
                  ))}
                  {canEdit && (
                    <Table.Td ta="right">
                      <Button
                        size="compact-xs"
                        variant="default"
                        aria-label={label('editMonth', {
                          month: t(`status.months.${month.month}`).toLowerCase(),
                        })}
                        onClick={() => setEditing(month.month)}
                      >
                        {t('app.edit')}
                      </Button>
                    </Table.Td>
                  )}
                </Table.Tr>
              ),
            )}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Stack>
  )
}
