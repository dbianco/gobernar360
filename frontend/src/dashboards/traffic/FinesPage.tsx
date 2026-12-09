import { Alert, Anchor, Group, Loader, Stack, Table, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { errorMessage } from '../../platform/errorMessage'
import { formatNumber } from '../../platform/format'
import { GridCell } from '../../platform/GridCell'
import { HelpTh } from '../../platform/HelpTh'
import { currentYear } from '../../platform/years'
import { YearSelect } from '../../platform/YearSelect'
import { BASE_PATH, csv, KEY, send, useAction, useFines, useInfractions } from './api'
import { parseCount } from './counts'
import type { Infraction } from './types'

const MONTHS = Array.from({ length: 12 }, (_, index) => index + 1)

/** How many fines of each kind were made each month. Those who load them type them here. */
export function FinesPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const [year, setYear] = useState(currentYear)
  const infractions = useInfractions()
  const fines = useFines(year)
  const action = useAction()
  const canEdit = hasLevel(me, KEY, 'editor')
  const label = (key: string, options = {}) => t(`traffic.fines.${key}`, options)

  const failed = [infractions, fines].find((query) => query.isError)
  if (failed) return <Alert color="red">{errorMessage(failed.error)}</Alert>

  const counts = new Map(
    (fines.data ?? []).map((row) => [`${row.infraction_id}:${row.month}`, row.count]),
  )
  /** The sum of what is loaded; null when nothing is. */
  const sum = (keys: string[]) => {
    const found = keys.flatMap((key) => counts.get(key) ?? [])
    return found.length > 0 ? found.reduce((total, count) => total + count, 0) : null
  }
  const rows = infractions.data ?? []

  const cell = (infraction: Infraction, month: number) => {
    const count = counts.get(`${infraction.id}:${month}`)
    if (!canEdit) return formatNumber(count)
    return (
      <GridCell
        // Keyed by year so an unsaved edit never carries over to another year.
        key={`${infraction.id}:${month}:${year}`}
        label={label('cell', { infraction: infraction.name, month: t(`status.months.${month}`) })}
        short
        stored={count === undefined ? '' : String(count)}
        parse={parseCount}
        onSave={async (value) =>
          (await action.run(async () => {
            await send('PUT', '/fines', {
              infraction_id: infraction.id,
              year,
              month,
              count: value,
            })
            return true
          })) ?? false
        }
      />
    )
  }

  return (
    <Stack>
      <Group align="flex-end" gap="lg">
        <YearSelect value={year} onChange={setYear} />
        <Anchor href={csv('fines', year)}>{label('download')}</Anchor>
      </Group>
      <Text size="sm" c="dimmed">
        {label(canEdit ? 'editHint' : 'hint')}
      </Text>
      {action.error && <Alert color="red">{action.error}</Alert>}
      {(infractions.isLoading || fines.isLoading) && <Loader aria-label={t('app.loading')} />}
      {infractions.data && rows.length === 0 && (
        <Text c="dimmed">
          {label('noInfractions')}{' '}
          {hasLevel(me, KEY, 'admin') && (
            <Anchor component={Link} to={`${BASE_PATH}/parameters`}>
              {label('goToParameters')}
            </Anchor>
          )}
        </Text>
      )}
      {fines.data && rows.length > 0 && (
        <Table.ScrollContainer minWidth={canEdit ? 1040 : 900}>
          <Table verticalSpacing={4} horizontalSpacing={4} aria-label={label('tableLabel')}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={t('traffic.help.fines.infraction')}>{label('infraction')}</HelpTh>
                {MONTHS.map((month) => (
                  <Table.Th key={month} ta="right">
                    {t(`status.monthsShort.${month}`)}
                  </Table.Th>
                ))}
                <HelpTh help={t('traffic.help.fines.total')} ta="right">
                  {label('total')}
                </HelpTh>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((infraction) => (
                <Table.Tr key={infraction.id}>
                  <Table.Th scope="row" fw={400} miw={200}>
                    {infraction.name}
                  </Table.Th>
                  {MONTHS.map((month) => (
                    <Table.Td key={month} ta="right">
                      {cell(infraction, month)}
                    </Table.Td>
                  ))}
                  <Table.Td ta="right" fw={600}>
                    {formatNumber(sum(MONTHS.map((month) => `${infraction.id}:${month}`)))}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
            <Table.Tfoot>
              <Table.Tr>
                <Table.Th scope="row">{label('total')}</Table.Th>
                {MONTHS.map((month) => (
                  <Table.Td key={month} ta="right" fw={600}>
                    {formatNumber(sum(rows.map((infraction) => `${infraction.id}:${month}`)))}
                  </Table.Td>
                ))}
                <Table.Td ta="right" fw={600}>
                  {formatNumber(sum([...counts.keys()]))}
                </Table.Td>
              </Table.Tr>
            </Table.Tfoot>
          </Table>
        </Table.ScrollContainer>
      )}
    </Stack>
  )
}
