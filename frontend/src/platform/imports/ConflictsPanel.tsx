import { Alert, Button, Group, Stack, Table, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../errorMessage'
import { HelpTh } from '../HelpTh'
import { Pager } from '../Pager'
import { usePaging } from '../paging'
import { useRows } from './api'
import type { ImportRow, RowDecision } from './types'

const DECISIONS: RowDecision[] = ['keep', 'replace']

/** What the file says otherwise of somebody already loaded, to decide row by row. */
export function ConflictsPanel(props: {
  id: string
  version: number
  pending: boolean
  onDecide: (row: ImportRow, decision: RowDecision | null) => void
}) {
  const { t } = useTranslation()
  const paging = usePaging('imports.conflicts')
  const rows = useRows(props.id, props.version, {
    conflicts: true,
    limit: paging.limit,
    offset: paging.offset,
  })
  const label = (key: string, options = {}) => t(`imports.conflicts.${key}`, options)
  const help = (key: string) => t(`imports.conflicts.help.${key}`)

  return (
    <Stack gap="xs" component="section" aria-label={label('title')}>
      <Title order={5}>{label('title')}</Title>
      <Text size="sm">{label('intro')}</Text>
      {rows.isError && <Alert color="red">{errorMessage(rows.error)}</Alert>}
      {rows.data && (
        <Table.ScrollContainer minWidth={720}>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={t('imports.help.line')}>{t('imports.line')}</HelpTh>
                <HelpTh help={help('who')}>{label('who')}</HelpTh>
                <HelpTh help={help('difference')}>{label('difference')}</HelpTh>
                <HelpTh help={help('choice')}>{label('choice')}</HelpTh>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.data.items.map((row) => (
                <Table.Tr key={row.line}>
                  <Table.Td>{row.line}</Table.Td>
                  <Table.Td>{row.label}</Table.Td>
                  <Table.Td>
                    {row.conflicts.map(({ field, current, given }) => (
                      <Text key={field} size="sm">
                        {label('is', { field, current, given })}
                      </Text>
                    ))}
                  </Table.Td>
                  <Table.Td>
                    <Group gap="xs" wrap="nowrap" role="group" aria-label={label('of', { line: row.line })}>
                      {DECISIONS.map((decision) => (
                        <Button
                          key={decision}
                          size="compact-sm"
                          variant={row.decision === decision ? 'filled' : 'default'}
                          aria-pressed={row.decision === decision}
                          disabled={props.pending}
                          // Pressing the one chosen leaves the row to the file's rule again.
                          onClick={() =>
                            props.onDecide(row, row.decision === decision ? null : decision)
                          }
                        >
                          {label(decision)}
                        </Button>
                      ))}
                    </Group>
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
