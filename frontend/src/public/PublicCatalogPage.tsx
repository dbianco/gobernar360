import {
  Alert,
  Anchor,
  Badge,
  Code,
  Container,
  Group,
  List,
  Loader,
  Paper,
  Stack,
  Text,
  Title,
} from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useParams } from 'react-router-dom'

import { api, ApiError, downloadUrl } from '../api/client'
import { DisplayTools } from '../platform/display/DisplayTools'
import { errorMessage } from '../platform/errorMessage'
import { formatBytes, formatDate, formatTimestampDate } from '../platform/format'
import { DatasetHistory } from './DatasetHistory'
import type { PublicCatalog, PublicCatalogDataset, PublicResource } from './types'

/** The other files of a dataset, each with its formats: earlier scales, ordinances. */
function Resources({ slug, resources }: { slug: string; resources: PublicResource[] }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`public.catalog.${key}`, options)
  const titles = [...new Set(resources.map((item) => item.title))]

  return (
    <Stack gap={4}>
      <Text size="sm" fw={500}>
        {label('others')}
      </Text>
      {titles.map((title) => (
        <Group key={title} gap="sm">
          <Text size="sm">{title}</Text>
          {resources
            .filter((item) => item.title === title)
            .map((item) =>
              item.path && item.format ? (
                <Anchor
                  key={item.format}
                  size="sm"
                  href={downloadUrl(`/public/${encodeURIComponent(slug)}${item.path}`)}
                  aria-label={label('resourceNamed', { title, format: item.format.toUpperCase() })}
                >
                  {item.format.toUpperCase()} ({formatBytes(item.bytes ?? 0)})
                </Anchor>
              ) : (
                <Anchor
                  key="link"
                  size="sm"
                  href={item.link ?? undefined}
                  target="_blank"
                  rel="noreferrer"
                  aria-label={label('resourceLinkNamed', { title })}
                >
                  {label('resourceLink')}
                </Anchor>
              ),
            )}
        </Group>
      ))}
    </Stack>
  )
}

function Dataset({ slug, dataset }: { slug: string; dataset: PublicCatalogDataset }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`public.catalog.${key}`, options)

  return (
    <Paper
      withBorder
      p="md"
      component="article"
      id={dataset.key}
      aria-labelledby={`${dataset.key}-title`}
    >
      <Stack gap="xs">
        <Title order={2} fz="h3" id={`${dataset.key}-title`}>
          {dataset.title}
        </Title>
        <Text>{dataset.description}</Text>
        <Group gap="xs">
          {dataset.themes.map((theme) => (
            <Badge key={theme} variant="light" tt="none">
              {theme}
            </Badge>
          ))}
        </Group>
        <Stack gap={2}>
          <Text size="sm">
            {label('modified', { date: formatTimestampDate(dataset.modified_at) })}
          </Text>
          <Text size="sm">
            {label(dataset.version.author ? 'version' : 'versionByPlatform', {
              number: dataset.version.number,
              date: formatTimestampDate(dataset.version.published_at),
              author: dataset.version.author,
            })}
          </Text>
          <Text size="sm" c="dimmed">
            {label('periodicity', { value: dataset.periodicity.toLowerCase() })}
          </Text>
          {dataset.label && (
            <Text size="sm">{label('label', { label: dataset.label })}</Text>
          )}
          {dataset.temporal && (
            <Text size="sm" c="dimmed">
              {label('temporal', {
                from: formatDate(dataset.temporal[0]),
                to: formatDate(dataset.temporal[1]),
              })}
            </Text>
          )}
          {dataset.source && (
            <Text size="sm" c="dimmed">
              {label('source', { name: dataset.source })}
            </Text>
          )}
        </Stack>
        <Group gap="md">
          {dataset.downloads.map((download) => (
            <Anchor
              key={download.format}
              href={downloadUrl(`/public/${encodeURIComponent(slug)}${download.path}`)}
              // The description of the API is to be read; the others are files to keep.
              target={download.format === 'api' ? '_blank' : undefined}
              aria-label={label(`downloadOf.${download.format}`, { title: dataset.title })}
            >
              {label(`download.${download.format}`, {
                size: download.bytes === null ? '' : formatBytes(download.bytes),
              })}
            </Anchor>
          ))}
        </Group>
        {dataset.resources.length > 0 && <Resources slug={slug} resources={dataset.resources} />}
        <details>
          <summary>
            {label('content', {
              rows: label('rows', { count: dataset.rows }),
              columns: label('columns', { count: dataset.columns.length }),
            })}
          </summary>
          <List size="sm" mt="xs" spacing={4}>
            {dataset.columns.map((column) => (
              <List.Item key={column.name}>
                <Code>{column.name}</Code>{' '}
                {column.units && `(${column.units.toLowerCase()}) `}
                {column.description}
              </List.Item>
            ))}
          </List>
        </details>
        <DatasetHistory slug={slug} dataset={dataset} />
      </Stack>
    </Paper>
  )
}

/**
 * A municipality's open-data catalogue, for anyone and without signing in: each dataset with
 * what it has, when it changed, its licence and its files.
 */
export function PublicCatalogPage() {
  const { t } = useTranslation()
  const { slug = '' } = useParams()
  const { hash } = useLocation()
  const catalog = useQuery({
    queryKey: ['public', slug, 'datasets'],
    queryFn: () => api<PublicCatalog>(`/public/${encodeURIComponent(slug)}/datasets`),
    retry: false,
  })
  const notFound = catalog.error instanceof ApiError && catalog.error.status === 404
  const data = catalog.data
  const label = (key: string, options = {}) => t(`public.catalog.${key}`, options)

  // Portals link to one dataset, which is not there until the catalogue arrives.
  const loaded = data !== undefined
  useEffect(() => {
    if (loaded && hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [loaded, hash])

  return (
    <Container size="md" py="md">
      <Group justify="flex-end">
        <DisplayTools />
      </Group>
      {catalog.isLoading && <Loader aria-label={t('app.loading')} />}
      {notFound && (
        <Stack gap="xs">
          <Title order={1}>{t('public.notFoundTitle')}</Title>
          <Text c="dimmed">{t('public.notFoundBody')}</Text>
        </Stack>
      )}
      {catalog.isError && !notFound && <Alert color="red">{errorMessage(catalog.error)}</Alert>}
      {data && (
        <Stack gap="lg">
          <Stack gap={4} component="header">
            <Anchor component={Link} to={`/p/${data.slug}`} size="sm">
              {label('back', { name: data.name })}
            </Anchor>
            <Title order={1}>{data.title}</Title>
            <Text size="lg">{data.description}</Text>
            <Text size="sm">
              {label('license')}{' '}
              <Anchor href={data.license.url} target="_blank" rel="noreferrer">
                {data.license.name}
              </Anchor>
            </Text>
            <Text size="sm">
              {label('publisher', { name: data.publisher_name })}{' '}
              <Anchor href={`mailto:${data.publisher_email}`}>{data.publisher_email}</Anchor>
            </Text>
          </Stack>

          {data.datasets.length === 0 && <Text c="dimmed">{label('empty')}</Text>}
          {data.datasets.map((dataset) => (
            <Dataset key={dataset.key} slug={data.slug} dataset={dataset} />
          ))}

          <Stack gap={2} component="footer">
            <Text size="xs" c="dimmed">
              {label('harvest')}{' '}
              <Anchor
                size="xs"
                href={downloadUrl(`/public/${encodeURIComponent(data.slug)}/data.json`)}
              >
                data.json
              </Anchor>
            </Text>
            <Text size="xs" c="dimmed">
              {t('public.poweredBy')}
            </Text>
          </Stack>
        </Stack>
      )}
    </Container>
  )
}
