import { Alert, Anchor, Group, Loader, Stack, Text } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api, downloadUrl } from '../api/client'
import { errorMessage } from '../platform/errorMessage'
import { formatDateTime, formatTimestampDate } from '../platform/format'
import { describeChanges } from '../platform/openData/changes'
import type { PublicCatalogDataset, PublicVersion } from './types'

/**
 * The log of changes of a dataset, asked for when somebody opens it: each version with its
 * date, who made it, what changed and, when they are kept, its files.
 */
export function DatasetHistory({ slug, dataset }: { slug: string; dataset: PublicCatalogDataset }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const base = `/public/${encodeURIComponent(slug)}`
  const versions = useQuery({
    queryKey: ['public', slug, 'datasets', dataset.key, dataset.version.number],
    queryFn: () => api<PublicVersion[]>(`${base}/datasets/${dataset.key}/versions`),
    enabled: open,
    retry: false,
  })
  const label = (key: string, options = {}) => t(`public.catalog.${key}`, options)

  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>{label('history')}</summary>
      {versions.isLoading && <Loader size="sm" mt="xs" aria-label={t('app.loading')} />}
      {versions.isError && <Alert color="red">{errorMessage(versions.error)}</Alert>}
      {versions.data && (
        <Stack component="ol" gap="sm" mt="xs" p={0} style={{ listStyle: 'none' }}>
          {versions.data.map((version) => (
            <li key={version.number}>
              <Text size="sm" fw={500}>
                {label(version.label ? 'historyEntryOf' : 'historyEntry', {
                  number: version.number,
                  label: version.label,
                })}
              </Text>
              <Text size="sm">
                {label(version.author ? 'historyBy' : 'historyByPlatform', {
                  date: formatDateTime(version.published_at),
                  author: version.author,
                })}
              </Text>
              {version.note && <Text size="sm">{version.note}</Text>}
              <Text size="sm" c="dimmed">
                {describeChanges(t, version.changes, version.rows).join(' ')}{' '}
                {label('historyDataOf', { date: formatTimestampDate(version.data_modified_at) })}
              </Text>
              {version.withdrawn && <Text size="sm">{label('historyWithdrawn')}</Text>}
              <Group gap="sm">
                {version.downloads.map((download) => (
                  <Anchor
                    key={download.format}
                    size="sm"
                    href={downloadUrl(`${base}${download.path}`)}
                    aria-label={label('versionFileNamed', {
                      number: version.number,
                      title: dataset.title,
                      format: download.format.toUpperCase(),
                    })}
                  >
                    {download.format.toUpperCase()}
                  </Anchor>
                ))}
              </Group>
            </li>
          ))}
        </Stack>
      )}
    </details>
  )
}
