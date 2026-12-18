import { Alert, Anchor, Button, Group, Loader, Modal, NativeSelect, Stack, Table, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { errorMessage } from '../../platform/errorMessage'
import { formatDate, formatNumber } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { Pager } from '../../platform/Pager'
import { fitPage, usePaging } from '../../platform/paging'
import { SearchInput } from '../../platform/SearchInput'
import { selectableYears } from '../../platform/years'
import { BASE_PATH, KEY, useAccounts, usePosts } from './api'
import { PostForm } from './PostForm'
import { FORMATS } from './types'

/** The posts loaded, newest first. */
export function PostsPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const navigate = useNavigate()
  const [filters, setFilters] = useState({ q: '', account_id: '', format: '', year: '' })
  const [creating, setCreating] = useState(false)
  const paging = usePaging('communication.posts')
  const accounts = useAccounts()
  const posts = usePosts({ ...filters, limit: paging.limit, offset: paging.offset })
  fitPage(paging, posts)
  const label = (key: string) => t(`communication.posts.${key}`)
  const help = (key: string) => t(`communication.help.posts.${key}`)
  const filtered = Object.values(filters).some(Boolean)
  const change = (changes: Partial<typeof filters>) => {
    setFilters((current) => ({ ...current, ...changes }))
    paging.restart()
  }

  return (
    <Stack>
      <Group justify="space-between" align="flex-end">
        <Group align="flex-end">
          <SearchInput
            value={filters.q}
            onChange={(q) => change({ q })}
            placeholder={label('searchHint')}
          />
          <NativeSelect
            label={label('account')}
            value={filters.account_id}
            onChange={(event) => change({ account_id: event.currentTarget.value })}
            data={[
              { value: '', label: label('allAccounts') },
              ...(accounts.data ?? []).map((account) => ({ value: account.id, label: account.label })),
            ]}
          />
          <NativeSelect
            label={label('format')}
            value={filters.format}
            onChange={(event) => change({ format: event.currentTarget.value })}
            data={[
              { value: '', label: label('allFormats') },
              ...FORMATS.map((value) => ({ value, label: t(`communication.formats.${value}`) })),
            ]}
          />
          <NativeSelect
            label={t('app.year')}
            value={filters.year}
            onChange={(event) => change({ year: event.currentTarget.value })}
            data={[{ value: '', label: label('allYears') }, ...selectableYears().map(String)]}
          />
        </Group>
        {hasLevel(me, KEY, 'editor') && (
          <Button onClick={() => setCreating(true)}>{label('create')}</Button>
        )}
      </Group>
      {posts.isLoading && <Loader aria-label={t('app.loading')} />}
      {posts.isError && <Alert color="red">{errorMessage(posts.error)}</Alert>}
      {posts.data?.total === 0 && <Text c="dimmed">{label(filtered ? 'noMatches' : 'empty')}</Text>}
      {posts.data && posts.data.items.length > 0 && (
        <Table.ScrollContainer minWidth={760}>
          <Table highlightOnHover aria-label={label('tableLabel')}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={help('publishedOn')}>{label('publishedOn')}</HelpTh>
                <HelpTh help={help('account')}>{label('account')}</HelpTh>
                <HelpTh help={help('format')}>{label('format')}</HelpTh>
                <HelpTh help={help('summary')}>{label('summary')}</HelpTh>
                <HelpTh help={help('reach')} ta="right">
                  {label('reach')}
                </HelpTh>
                <HelpTh help={help('interactions')} ta="right">
                  {label('interactions')}
                </HelpTh>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {posts.data.items.map((post) => (
                <Table.Tr key={post.id}>
                  <Table.Td>
                    <Anchor component={Link} to={`${BASE_PATH}/posts/${post.id}`}>
                      {formatDate(post.published_on)}
                    </Anchor>
                  </Table.Td>
                  <Table.Td>{post.account_label}</Table.Td>
                  <Table.Td>{t(`communication.formats.${post.format}`)}</Table.Td>
                  <Table.Td>{post.summary}</Table.Td>
                  <Table.Td ta="right">{formatNumber(post.reach)}</Table.Td>
                  <Table.Td ta="right">{formatNumber(post.interactions)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {posts.data && <Pager {...paging.pager(posts.data.total)} />}
      <Modal opened={creating} onClose={() => setCreating(false)} title={label('create')} size="lg">
        {creating && (
          <PostForm
            onDone={(saved) => {
              setCreating(false)
              if (saved) navigate(`${BASE_PATH}/posts/${saved.id}`)
            }}
          />
        )}
      </Modal>
    </Stack>
  )
}
