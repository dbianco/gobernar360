import { Alert, Badge, NativeSelect, Stack, Table, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../errorMessage'
import { HelpTh } from '../HelpTh'
import { Pager } from '../Pager'
import { usePaging } from '../paging'
import { useRows } from './api'
import { ROW_ACTIONS, type RowAction } from './types'

const COLOR: Record<RowAction, string> = {
  created: 'teal',
  updated: 'blue',
  skipped: 'gray',
  rejected: 'red',
}

/** What loading the file would do with each row; the rejected ones first, when there are. */
export function RowsTable(props: { id: string; version: number; hasRejected: boolean }) {
  const { t } = useTranslation()
  const paging = usePaging('imports.rows')
  const [shown, setShown] = useState<string>(props.hasRejected ? 'rejected' : '')
  const rows = useRows(props.id, props.version, {
    action: shown,
    limit: paging.limit,
    offset: paging.offset,
  })
  const label = (key: string, options = {}) => t(`imports.${key}`, options)

  return (
    <Stack gap="xs">
      <NativeSelect
        label={label('filter')}
        maw={240}
        value={shown}
        data={[
          { value: '', label: label('allRows') },
          ...ROW_ACTIONS.map((action) => ({ value: action, label: label(`counts.${action}`) })),
        ]}
        onChange={(event) => {
          setShown(event.currentTarget.value)
          paging.restart()
        }}
      />
      {rows.isError && <Alert color="red">{errorMessage(rows.error)}</Alert>}
      {rows.data?.total === 0 && <Text c="dimmed">{label('noRows')}</Text>}
      {rows.data && rows.data.items.length > 0 && (
        <Table.ScrollContainer minWidth={560}>
          <Table verticalSpacing={4}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={t('imports.help.line')}>{label('line')}</HelpTh>
                <HelpTh help={t('imports.help.row')}>{label('row')}</HelpTh>
                <HelpTh help={t('imports.help.action')}>{label('action')}</HelpTh>
                <HelpTh help={t('imports.help.problem')}>{label('problem')}</HelpTh>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.data.items.map((row) => (
                <Table.Tr key={row.line}>
                  <Table.Td>{row.line}</Table.Td>
                  <Table.Td>{row.label}</Table.Td>
                  <Table.Td>
                    <Badge variant="light" color={COLOR[row.action]}>
                      {label(`actions.${row.action}`)}
                    </Badge>
                  </Table.Td>
                  <Table.Td>
                    {row.problems.map(({ field, message }) => (
                      <Text key={`${field} ${message}`} size="sm">
                        {field ? label('fieldProblem', { field, message }) : message}
                      </Text>
                    ))}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {rows.data && <Pager {...paging.pager(rows.data.total)} />}
    </Stack>
  )
}
