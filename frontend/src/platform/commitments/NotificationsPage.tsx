import { Alert, Anchor, Button, Group, Loader, Stack, Table, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { errorMessage } from '../errorMessage'
import { formatTimestampDate } from '../format'
import { HelpTh } from '../HelpTh'
import { Pager } from '../Pager'
import { useLocalTable } from '../paging'
import { SearchInput } from '../SearchInput'
import { markRead, PATH, useCommitmentAction, useNotifications } from './api'
import { newsText } from './news'
import type { Notice } from './types'

/** Everything one was told, the unread in bold; what was read stays, dimmed. */
function Feed(props: { rows: Notice[]; pending: boolean; onRead: (row: Notice) => void }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`notices.${key}`, options)
  const title = label('sections.news')
  const table = useLocalTable(
    'notices.news',
    props.rows,
    (row) => `${row.description} ${row.actor ?? ''}`,
  )

  return (
    <Stack gap="xs" component="section" aria-label={title}>
      <Title order={3}>{title}</Title>
      <Text size="sm" c="dimmed">
        {label('hints.news')}
      </Text>
      {table.hasItems ? (
        <SearchInput
          value={table.query}
          onChange={table.setQuery}
          placeholder={label('searchHint')}
        />
      ) : (
        <Text>{label('empty.news')}</Text>
      )}
      {table.hasItems && table.total === 0 && <Text c="dimmed">{t('app.noMatches')}</Text>}
      {table.rows.length > 0 && (
        <Table.ScrollContainer minWidth={640}>
          <Table highlightOnHover aria-label={title}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={label('help.news')}>{label('news')}</HelpTh>
                <HelpTh help={label('help.commitment')}>{label('commitment')}</HelpTh>
                <HelpTh help={label('help.when')}>{label('when')}</HelpTh>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {table.rows.map((row) => (
                <Table.Tr key={row.id} c={row.read ? 'dimmed' : undefined}>
                  <Table.Td fw={row.read ? undefined : 700}>
                    {newsText(t, { kind: row.kind, actor: row.actor, at: row.at })}
                  </Table.Td>
                  <Table.Td>
                    <Anchor component={Link} to={`${PATH}/${row.commitment_id}`}>
                      {row.description}
                    </Anchor>
                  </Table.Td>
                  <Table.Td>{formatTimestampDate(row.at)}</Table.Td>
                  <Table.Td ta="right">
                    {row.read ? (
                      <Text size="xs">{label('wasRead')}</Text>
                    ) : (
                      <Button
                        size="compact-xs"
                        variant="subtle"
                        disabled={props.pending}
                        aria-label={label('readNamed', { name: row.description })}
                        onClick={() => props.onRead(row)}
                      >
                        {label('read')}
                      </Button>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      <Pager {...table.pager} />
    </Stack>
  )
}

/** What changed in the commitments one owes or follows: what was read stays on the list. */
export function NotificationsPage() {
  const { t } = useTranslation()
  const notifications = useNotifications()
  const action = useCommitmentAction()
  const data = notifications.data
  const hasNews = (data?.recent ?? []).some((row) => !row.read)
  const read = (row?: Notice) => void action.run(() => markRead(row?.commitment_id))

  return (
    <Stack gap="lg">
      <Group justify="space-between">
        <Title order={2}>{t('notices.title')}</Title>
        {hasNews && (
          <Button variant="default" loading={action.pending} onClick={() => read()}>
            {t('notices.readAll')}
          </Button>
        )}
      </Group>
      {notifications.isLoading && <Loader aria-label={t('app.loading')} />}
      {notifications.isError && <Alert color="red">{errorMessage(notifications.error)}</Alert>}
      {action.error && <Alert color="red">{action.error}</Alert>}
      {data && <Feed rows={data.recent} pending={action.pending} onRead={read} />}
    </Stack>
  )
}
