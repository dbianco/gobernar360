import {
  Alert,
  Anchor,
  Badge,
  Button,
  Group,
  Loader,
  Modal,
  Paper,
  Stack,
  Switch,
  Text,
  Title,
} from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'

import { api, downloadUrl } from '../../api/client'
import { errorMessage } from '../errorMessage'
import { formatTimestampDate } from '../format'
import { useAction } from '../useAction'
import { CatalogForm } from './CatalogForm'
import { type Details, DetailsFields } from './DetailsFields'
import type { DatasetDetail, DatasetItem, OpenData } from './types'

const NEW: Details = {
  title: '',
  description: '',
  source: '',
  themes: [],
  keywords: [],
  periodicity: 'eventual',
}

function NewDatasetForm({ data, onCancel }: { data: OpenData; onCancel: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const action = useAction(['publication'])
  const [details, setDetails] = useState(NEW)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const created = await action.run(() =>
      api<DatasetDetail>('/publication/open-data/datasets', { method: 'POST', body: details }),
    )
    // What comes next is its file.
    if (created) void navigate(`/open-data/${created.key}`)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        <Text size="sm" c="dimmed">
          {t('openData.newHint')}
        </Text>
        <DetailsFields
          value={details}
          onChange={setDetails}
          themes={data.themes}
          periodicities={data.periodicities}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onCancel}>
            {t('app.cancel')}
          </Button>
          <Button type="submit" loading={action.pending}>
            {t('openData.create')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

function Dataset(props: {
  dataset: DatasetItem
  disabled: boolean
  run: ReturnType<typeof useAction>['run']
}) {
  const { t } = useTranslation()
  const { dataset } = props
  const label = (key: string, options = {}) => t(`openData.${key}`, options)
  const version = dataset.version
  const facts = [
    version
      ? label('version', {
          number: version.number,
          date: formatTimestampDate(version.published_at),
          author: version.author ?? t('datasetChanges.byPlatform'),
        })
      : label('noVersion'),
    label('rows', { count: dataset.rows }),
    dataset.modified_at &&
      label('modified', { date: formatTimestampDate(dataset.modified_at) }),
  ].filter(Boolean)

  return (
    <Paper withBorder p="md" data-dataset={dataset.key}>
      <Stack gap="xs">
        <Group justify="space-between" align="flex-start" wrap="nowrap">
          <Stack gap={2}>
            <Group gap="xs">
              <Title order={4}>{dataset.title}</Title>
              <Badge variant="light" color="gray" tt="none">
                {dataset.dashboard
                  ? label('fromDashboard', { name: dataset.dashboard })
                  : label(`origin.${dataset.origin}`)}
              </Badge>
            </Group>
            <Text size="sm">{dataset.description}</Text>
          </Stack>
          <Button
            component={Link}
            to={`/open-data/${dataset.key}`}
            variant="default"
            size="xs"
            style={{ flexShrink: 0 }}
            aria-label={label('manageNamed', { title: dataset.title })}
          >
            {label('manage')}
          </Button>
        </Group>
        <Text size="sm" c="dimmed">
          {dataset.rows === 0
            ? t([
                `openData.empty.${dataset.key}`,
                dataset.own ? 'openData.empty.own' : 'openData.empty.other',
              ])
            : facts.join(' · ')}
        </Text>
        {dataset.withheld > 0 && (
          <Text size="sm">{label('withheld', { count: dataset.withheld })}</Text>
        )}
        <Switch
          label={label('show')}
          aria-label={label('showNamed', { title: dataset.title })}
          checked={dataset.published}
          disabled={props.disabled}
          onChange={(event) => {
            const published = event.currentTarget.checked
            void props.run(() =>
              api(`/publication/open-data/datasets/${dataset.key}`, {
                method: 'PUT',
                body: { published },
              }),
            )
          }}
        />
      </Stack>
    </Paper>
  )
}

/**
 * The open-data catalogue for whoever manages it: how it is presented and its datasets, those
 * of the platform and the municipality's own.
 */
export function OpenDataPage() {
  const { t } = useTranslation()
  const openData = useQuery({
    // Under the page's key: what it publishes is also what the indicator history has.
    queryKey: ['publication', 'open-data'],
    queryFn: () => api<OpenData>('/publication/open-data'),
  })
  const action = useAction(['publication'])
  const [presenting, setPresenting] = useState(false)
  const [adding, setAdding] = useState(false)
  const label = (key: string) => t(`openData.${key}`)
  const data = openData.data

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{label('section')}</Title>
        {data && (
          <Group gap="xs">
            {data.ready && (
              <Button variant="default" onClick={() => setPresenting(!presenting)}>
                {label(presenting ? 'closeCatalog' : 'editCatalog')}
              </Button>
            )}
            <Button disabled={!data.ready} onClick={() => setAdding(true)}>
              {label('new')}
            </Button>
          </Group>
        )}
      </Group>
      <Text size="sm" c="dimmed" maw={820}>
        {label('intro')}
      </Text>
      {action.error && (
        <Alert color="red" withCloseButton onClose={action.clearError}>
          {action.error}
        </Alert>
      )}
      {openData.isLoading && <Loader aria-label={t('app.loading')} />}
      {openData.isError && <Alert color="red">{errorMessage(openData.error)}</Alert>}
      {data && (
        <>
          {data.page_enabled && data.ready && (
            <Group>
              <Anchor component={Link} to={`/p/${data.slug}/datos`} target="_blank">
                {label('open')}
              </Anchor>
              <Anchor href={downloadUrl(`/public/${data.slug}/data.json`)} target="_blank">
                {label('openFile')}
              </Anchor>
            </Group>
          )}
          {!data.ready && <Alert color="blue">{label('needsCatalog')}</Alert>}
          {data.ready && !data.page_enabled && <Alert color="yellow">{label('needsPage')}</Alert>}
          {(!data.ready || presenting) && (
            // Keyed so a saved change starts the form from what the server kept.
            <CatalogForm key={JSON.stringify(data.catalog)} data={data} run={action.run} />
          )}
          <Paper withBorder p="md" component="section" aria-label={t('transparency.title')}>
            <Group justify="space-between">
              <Text size="sm" maw={680}>
                {t('transparency.invitation')}
              </Text>
              <Button component={Link} to="/open-data/transparency" variant="default">
                {t('transparency.title')}
              </Button>
            </Group>
          </Paper>
          {data.datasets.map((dataset) => (
            <Dataset
              key={dataset.key}
              dataset={dataset}
              disabled={!data.ready || action.pending}
              run={action.run}
            />
          ))}
          <Modal opened={adding} onClose={() => setAdding(false)} title={label('new')} size="lg">
            <NewDatasetForm data={data} onCancel={() => setAdding(false)} />
          </Modal>
        </>
      )}
    </Stack>
  )
}
