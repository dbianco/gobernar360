import { Alert, Group, Loader, NativeSelect, Stack, Table, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { GridCell } from '../../platform/GridCell'
import { HelpTh } from '../../platform/HelpTh'
import { errorMessage } from '../../platform/errorMessage'
import { YearSelect } from '../../platform/YearSelect'
import { send, useAction, useValues, useVariables } from './api'
import { numberText, parseNumber } from './numbers'
import { CATEGORIES, type Category, MONTHS, type Variable, WHOLE_YEAR } from './types'
import { currentYear } from './years'
import { Pager } from '../../platform/Pager'
import { useLocalTable } from '../../platform/paging'
import { SearchInput } from '../../platform/SearchInput'

/** Grid where the values of a year are loaded, one row per variable. */
export function EntryPage() {
  const { t } = useTranslation()
  const [year, setYear] = useState(currentYear)
  const [category, setCategory] = useState<Category | ''>('')
  const variables = useVariables()
  const values = useValues(year)
  const action = useAction()
  const label = (key: string) => t(`environment.entry.${key}`)
  const [search, setSearch] = useState('')
  const visible = (variables.data ?? []).filter(
    (variable) => category === '' || variable.subcategory.category === category,
  )
  const searchable = (variable: Variable) => `${variable.name} ${variable.subcategory.name}`
  const monthly = useLocalTable(
    'environment.entry.monthly',
    visible.filter((variable) => variable.frequency === 'monthly'),
    searchable,
    search,
  )
  const annual = useLocalTable(
    'environment.entry.annual',
    visible.filter((variable) => variable.frequency === 'annual'),
    searchable,
    search,
  )

  const failed = [variables, values].find((query) => query.isError)
  if (failed) return <Alert color="red">{errorMessage(failed.error)}</Alert>

  const stored = new Map(
    (values.data ?? []).map((value) => [`${value.variable_id}:${value.period}`, value.value]),
  )

  const cell = (variable: Variable, period: number) => (
    <GridCell
      // Keyed by year so an unsaved edit never carries over to another year.
      key={`${variable.id}:${period}:${year}`}
      label={t('environment.entry.cell', {
        variable: variable.name,
        period: period === WHOLE_YEAR ? year : t(`environment.monthNames.${period}`),
      })}
      stored={numberText(stored.get(`${variable.id}:${period}`))}
      parse={parseNumber}
      onSave={async (value) =>
        (await action.run(async () => {
          await send('PUT', '/values', { variable_id: variable.id, year, period, value })
          return true
        })) ?? false
      }
    />
  )
  const nameCell = (variable: Variable) => (
    <Table.Th scope="row" fw={400} miw={220}>
      <Text size="sm">{variable.name}</Text>
      <Text size="xs" c="dimmed">
        {[variable.subcategory.name, variable.unit].filter(Boolean).join(' · ')}
      </Text>
    </Table.Th>
  )

  return (
    <Stack>
      <Group align="flex-end">
        <SearchInput value={search} onChange={setSearch} placeholder={label('searchHint')} />
        <YearSelect value={year} onChange={setYear} />
        <NativeSelect
          label={label('category')}
          value={category}
          onChange={(event) => setCategory(event.currentTarget.value as Category | '')}
          data={[
            { value: '', label: t('app.all') },
            ...CATEGORIES.map((value) => ({
              value,
              label: t(`environment.categories.${value}`),
            })),
          ]}
        />
      </Group>
      <Text size="sm" c="dimmed">
        {label('hint')}
      </Text>
      {action.error && <Alert color="red">{action.error}</Alert>}
      {(variables.isLoading || values.isLoading) && <Loader aria-label={t('app.loading')} />}
      {variables.data && values.data && visible.length === 0 && (
        <Text c="dimmed">{label('empty')}</Text>
      )}
      {values.data && visible.length > 0 && monthly.total + annual.total === 0 && (
        <Text c="dimmed">{t('app.noMatches')}</Text>
      )}
      {values.data && monthly.rows.length > 0 && (
        <Stack gap="xs" component="section">
          <Title order={4}>{label('monthly')}</Title>
          <Table.ScrollContainer minWidth={1240}>
            <Table verticalSpacing={4} horizontalSpacing={4}>
              <Table.Thead>
                <Table.Tr>
                  <HelpTh help={t('environment.help.entryPage.variable')}>
                    {label('variable')}
                  </HelpTh>
                  {MONTHS.map((month) => (
                    <Table.Th key={month}>{t(`environment.monthsShort.${month}`)}</Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {monthly.rows.map((variable) => (
                  <Table.Tr key={variable.id}>
                    {nameCell(variable)}
                    {MONTHS.map((month) => (
                      <Table.Td key={month}>{cell(variable, month)}</Table.Td>
                    ))}
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
          <Pager {...monthly.pager} />
        </Stack>
      )}
      {values.data && annual.rows.length > 0 && (
        <Stack gap="xs" component="section">
          <Title order={4}>{label('annual')}</Title>
          <Table verticalSpacing={4} maw={480}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={t('environment.help.entryPage.variable')}>{label('variable')}</HelpTh>
                <Table.Th>{year}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {annual.rows.map((variable) => (
                <Table.Tr key={variable.id}>
                  {nameCell(variable)}
                  <Table.Td>{cell(variable, WHOLE_YEAR)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          <Pager {...annual.pager} />
        </Stack>
      )}
    </Stack>
  )
}
