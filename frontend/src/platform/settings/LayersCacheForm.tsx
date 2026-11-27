import { Alert, Button, Group, NumberInput, Stack, Table, Text, Title } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client'
import { useConfirm } from '../confirmContext'
import { errorMessage } from '../errorMessage'
import { formatDate, formatNumber } from '../format'
import { Pager } from '../Pager'
import { PAGE_SIZES, useLocalTable } from '../paging'
import { SearchInput } from '../SearchInput'
import { useAction } from '../useAction'
import { useSettingsScope } from './scope'
import type { CachedLayers } from './types'

const BYTES_PER_MB = 1024 * 1024
// The same limit the API has.
const MAX_LIMIT_MB = 100000
const CACHE_KEY = 'maps-layer-cache'
const CACHE_PATH = '/dashboards/maps/cache'

const megabytes = (bytes: number, digits: number) => formatNumber(bytes / BYTES_PER_MB, digits)
const day = (moment: string | null) => formatDate(moment?.slice(0, 10))

/** The space the stored map layers take, deleting them, and the limit of that space. */
export function LayersCacheForm() {
  const { t } = useTranslation()
  const confirm = useConfirm()
  const { base } = useSettingsScope()
  const cache = useQuery({
    queryKey: [CACHE_KEY],
    queryFn: () => api<CachedLayers>(CACHE_PATH),
  })
  const removal = useAction([CACHE_KEY])
  const saving = useAction([CACHE_KEY])
  const table = useLocalTable('settings.layers', cache.data?.layers, (item) => item.title)
  const [typed, setTyped] = useState<number | string | null>(null)
  const [saved, setSaved] = useState(false)
  const label = (name: string, options = {}) => t(`settings.layers.${name}`, options)

  const layers = cache.data?.layers ?? []
  // Until something is typed, the field shows what is saved.
  const limit = typed ?? cache.data?.limit_mb ?? ''
  const valid =
    limit === '' || (typeof limit === 'number' && limit >= 0 && limit <= MAX_LIMIT_MB)
  const long = layers.length > PAGE_SIZES[0] || table.query !== ''

  async function remove(key: string, title: string) {
    const go = await confirm({
      message: label('confirmDelete', { name: title }),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (go) await removal.run(() => api(`${CACHE_PATH}/${key}`, { method: 'DELETE' }))
  }

  async function removeAll() {
    const go = await confirm({
      message: label('confirmDeleteAll'),
      confirmLabel: label('deleteAll'),
      danger: true,
    })
    if (go) await removal.run(() => api(CACHE_PATH, { method: 'DELETE' }))
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaved(false)
    const done = await saving.run(() =>
      api(`${base}/settings/map-layers`, {
        method: 'PUT',
        body: { map_cache_limit_mb: limit === '' ? null : Number(limit) },
      }),
    )
    if (done !== undefined) {
      setTyped(null)
      setSaved(true)
    }
  }

  return (
    <Stack>
      <Title order={3}>{label('title')}</Title>
      <Text size="sm">{label('intro')}</Text>
      {cache.isError && <Alert color="red">{errorMessage(cache.error)}</Alert>}
      {removal.error && <Alert color="red">{removal.error}</Alert>}
      {cache.data && (
        <>
          <Group justify="space-between">
            <Text fw={500}>{label('total', { size: megabytes(cache.data.total_bytes, 1) })}</Text>
            {layers.length > 0 && (
              <Button color="red" variant="light" onClick={() => void removeAll()}>
                {label('deleteAll')}
              </Button>
            )}
          </Group>
          {layers.length === 0 ? (
            <Text c="dimmed">{label('empty')}</Text>
          ) : (
            <Stack gap="xs">
              {long && (
                <SearchInput
                  value={table.query}
                  onChange={table.setQuery}
                  placeholder={label('searchHint')}
                />
              )}
              {long && table.total === 0 && <Text c="dimmed">{t('app.noMatches')}</Text>}
              <Table.ScrollContainer minWidth={700}>
                <Table>
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>{label('columns.title')}</Table.Th>
                      <Table.Th>{label('columns.features')}</Table.Th>
                      <Table.Th>{label('columns.size')}</Table.Th>
                      <Table.Th>{label('columns.fetched')}</Table.Th>
                      <Table.Th>{label('columns.expires')}</Table.Th>
                      <Table.Th>{label('columns.lastUsed')}</Table.Th>
                      <Table.Th>{label('columns.status')}</Table.Th>
                      <Table.Th />
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {table.rows.map((item) => (
                      <Table.Tr key={item.key}>
                        <Table.Td>{item.title}</Table.Td>
                        <Table.Td>{formatNumber(item.feature_count, 0)}</Table.Td>
                        <Table.Td>{label('size', { size: megabytes(item.bytes, 2) })}</Table.Td>
                        <Table.Td>{day(item.fetched_at)}</Table.Td>
                        <Table.Td>{day(item.expires_at)}</Table.Td>
                        <Table.Td>{day(item.last_used_at)}</Table.Td>
                        <Table.Td>{label(`statuses.${item.status}`)}</Table.Td>
                        <Table.Td>
                          <Button
                            size="compact-xs"
                            variant="subtle"
                            color="red"
                            aria-label={label('deleteNamed', { name: item.title })}
                            onClick={() => void remove(item.key, item.title)}
                          >
                            {t('app.delete')}
                          </Button>
                        </Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Table.ScrollContainer>
              <Pager {...table.pager} />
            </Stack>
          )}
          <form onSubmit={(event) => void submit(event)}>
            <Stack>
              {saved && <Alert color="green">{t('settings.saved')}</Alert>}
              {saving.error && <Alert color="red">{saving.error}</Alert>}
              <NumberInput
                label={label('limit')}
                description={label('limitHint', { max: MAX_LIMIT_MB })}
                value={limit}
                min={0}
                max={MAX_LIMIT_MB}
                allowDecimal={false}
                allowNegative={false}
                clampBehavior="none"
                error={valid ? undefined : label('limitInvalid', { max: MAX_LIMIT_MB })}
                maw={420}
                onChange={(value) => {
                  setTyped(value)
                  setSaved(false)
                }}
              />
              <Group justify="flex-end">
                <Button type="submit" loading={saving.pending} disabled={!valid}>
                  {label('save')}
                </Button>
              </Group>
            </Stack>
          </form>
        </>
      )}
    </Stack>
  )
}
