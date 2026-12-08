import { Alert, Badge, Button, Group, Stack, Table, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { useConfirm } from '../confirmContext'
import { codeMessage, errorMessage } from '../errorMessage'
import { formatDateTime } from '../format'
import { HelpTh } from '../HelpTh'
import { Pager } from '../Pager'
import { fitPage, usePaging } from '../paging'
import { useAction } from '../useAction'
import { KEY, undoImport, useHistory } from './api'
import { JobProgress } from './JobProgress'
import type { ImportRecord } from './types'

const isRunning = (record: ImportRecord) => record.job?.state === 'running'

const COLOR = { draft: 'gray', applied: 'teal', undone: 'orange' }

/** The files loaded into a dashboard, which can be undone, and those left unfinished. */
export function ImportHistory(props: {
  dashboardKey: string
  refresh: string[]
  onResume: (id: string) => void
}) {
  const { t } = useTranslation()
  const paging = usePaging(`imports.${props.dashboardKey}`)
  const history = useHistory(props.dashboardKey, { limit: paging.limit, offset: paging.offset })
  fitPage(paging, history)
  const action = useAction([KEY, ...props.refresh])
  const confirm = useConfirm()
  const label = (key: string, options = {}) => t(`imports.${key}`, options)
  const help = (key: string) => t(`imports.help.${key}`)

  async function undo(record: ImportRecord) {
    const sure = await confirm({
      message: label('undoConfirm', { file: record.file_name }),
      confirmLabel: label('undo'),
      danger: true,
    })
    if (sure) await action.run(() => undoImport(record.id))
  }

  return (
    <Stack gap="xs" component="section" aria-label={label('history')}>
      <Title order={4}>{label('history')}</Title>
      {history.isError && <Alert color="red">{errorMessage(history.error)}</Alert>}
      {action.error && (
        <Alert color="red" withCloseButton onClose={action.clearError}>
          {action.error}
        </Alert>
      )}
      {history.data?.total === 0 && <Text c="dimmed">{label('noHistory')}</Text>}
      {history.data && history.data.items.length > 0 && (
        <Table.ScrollContainer minWidth={760}>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={help('file')}>{label('kind')}</HelpTh>
                <HelpTh help={help('author')}>{label('author')}</HelpTh>
                <HelpTh help={help('date')}>{label('date')}</HelpTh>
                <HelpTh help={help('result')}>{label('outcome')}</HelpTh>
                <HelpTh help={help('state')}>{label('state')}</HelpTh>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {history.data.items.map((record) => (
                <Table.Tr key={record.id}>
                  <Table.Td>
                    <Text size="sm">{record.file_name}</Text>
                    <Text size="xs" c="dimmed">
                      {record.kind_name}
                    </Text>
                  </Table.Td>
                  <Table.Td>{record.author ?? t('app.none')}</Table.Td>
                  <Table.Td>{formatDateTime(record.applied_at ?? record.created_at)}</Table.Td>
                  <Table.Td>
                    {record.preview ? label('summary', record.preview.counts) : t('app.none')}
                  </Table.Td>
                  <Table.Td>
                    {isRunning(record) ? (
                      <JobProgress
                        id={record.id}
                        fileName={record.file_name}
                        // What it loaded is to be seen in the rest of the dashboard.
                        onEnd={() => void action.run(() => Promise.resolve(true))}
                      />
                    ) : (
                      <>
                        <Badge variant="light" color={COLOR[record.status]}>
                          {label(`statuses.${record.status}`)}
                        </Badge>
                        {record.job?.error && (
                          <Text size="sm">
                            {label(`job.${record.job.step}Failed`, {
                              reason: codeMessage(record.job.error),
                            })}
                          </Text>
                        )}
                      </>
                    )}
                  </Table.Td>
                  <Table.Td>
                    <Group justify="flex-end">
                      {record.status === 'draft' && !isRunning(record) && (
                        <Button
                          size="compact-xs"
                          variant="default"
                          aria-label={label('resumeNamed', { file: record.file_name })}
                          onClick={() => props.onResume(record.id)}
                        >
                          {label('resume')}
                        </Button>
                      )}
                      {record.status === 'applied' && !isRunning(record) && (
                        <Button
                          size="compact-xs"
                          variant="subtle"
                          color="red"
                          disabled={action.pending}
                          aria-label={label('undoNamed', { file: record.file_name })}
                          onClick={() => void undo(record)}
                        >
                          {label('undo')}
                        </Button>
                      )}
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {history.data && <Pager {...paging.pager(history.data.total)} />}
    </Stack>
  )
}
