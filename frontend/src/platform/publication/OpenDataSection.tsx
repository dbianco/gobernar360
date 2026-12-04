import {
  Alert,
  Anchor,
  Button,
  Group,
  Loader,
  Paper,
  Select,
  Stack,
  Switch,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { api, downloadUrl } from '../../api/client'
import { errorMessage } from '../errorMessage'
import { formatTimestampDate } from '../format'
import { useAction } from '../useAction'

interface Catalog {
  title: string
  description: string
  publisher_name: string
  publisher_email: string
  license: string
}

interface DatasetChoice {
  key: string
  title: string
  description: string
  /** The dashboard that offers it; null for the platform's own. */
  dashboard: string | null
  periodicity: string
  columns: { name: string; description: string }[]
  /** What would go out today; with none it is not in the catalogue, chosen or not. */
  rows: number
  /** Cells left empty for naming somebody of the people registry. */
  withheld: number
  modified_at: string | null
  published: boolean
}

export interface OpenData {
  page_enabled: boolean
  slug: string
  /** False until the catalogue is saved once: what it holds until then is suggested. */
  ready: boolean
  catalog: Catalog
  licenses: { key: string; name: string; url: string }[]
  datasets: DatasetChoice[]
}

type Run = ReturnType<typeof useAction>['run']

function CatalogForm({ data, run }: { data: OpenData; run: Run }) {
  const { t } = useTranslation()
  const [catalog, setCatalog] = useState(data.catalog)
  const [saved, setSaved] = useState(false)
  const label = (key: string) => t(`openData.${key}`)
  const change = (values: Partial<Catalog>) => setCatalog((current) => ({ ...current, ...values }))
  const license = data.licenses.find((item) => item.key === catalog.license)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaved(false)
    const done = await run(() =>
      api('/publication/open-data/catalog', { method: 'PUT', body: catalog }),
    )
    setSaved(done !== undefined)
  }

  return (
    <Paper withBorder p="md">
      <form onSubmit={(event) => void submit(event)}>
        <Stack maw={520}>
          <Title order={5}>{label('catalog')}</Title>
          <TextInput
            label={label('title')}
            required
            maxLength={200}
            value={catalog.title}
            onChange={(event) => change({ title: event.currentTarget.value })}
          />
          <Textarea
            label={label('description')}
            required
            rows={3}
            maxLength={1500}
            value={catalog.description}
            onChange={(event) => change({ description: event.currentTarget.value })}
          />
          <TextInput
            label={label('publisherName')}
            required
            maxLength={200}
            value={catalog.publisher_name}
            onChange={(event) => change({ publisher_name: event.currentTarget.value })}
          />
          <TextInput
            type="email"
            label={label('publisherEmail')}
            description={label('publisherEmailHint')}
            required
            maxLength={320}
            value={catalog.publisher_email}
            onChange={(event) => change({ publisher_email: event.currentTarget.value })}
          />
          <Select
            label={label('license')}
            description={label('licenseHint')}
            required
            allowDeselect={false}
            data={data.licenses.map((item) => ({ value: item.key, label: item.name }))}
            value={catalog.license}
            onChange={(value) => value && change({ license: value })}
          />
          {license && (
            <Anchor href={license.url} target="_blank" rel="noreferrer" size="sm">
              {label('readLicense')}
            </Anchor>
          )}
          <Group>
            <Button type="submit">{label('save')}</Button>
            {saved && <Text size="sm">{label('saved')}</Text>}
          </Group>
        </Stack>
      </form>
    </Paper>
  )
}

function Dataset(props: { dataset: DatasetChoice; disabled: boolean; run: Run }) {
  const { t } = useTranslation()
  const { dataset } = props
  const label = (key: string, options = {}) => t(`openData.${key}`, options)
  const facts = [
    dataset.dashboard && label('fromDashboard', { name: dataset.dashboard }),
    label('rows', { count: dataset.rows }),
    dataset.periodicity,
    dataset.modified_at &&
      label('modified', { date: formatTimestampDate(dataset.modified_at) }),
  ].filter(Boolean)

  return (
    <Paper withBorder p="md" data-dataset={dataset.key}>
      <Stack gap="xs">
        <Switch
          label={label('publish', { title: dataset.title })}
          description={dataset.description}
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
        {dataset.rows === 0 ? (
          <Text size="sm" c="dimmed">
            {t([`openData.empty.${dataset.key}`, 'openData.empty.other'])}
          </Text>
        ) : (
          <>
            <Text size="sm" c="dimmed">
              {facts.join(' · ')}
            </Text>
            <Text size="sm" c="dimmed">
              {label('columns', { names: dataset.columns.map((item) => item.name).join(', ') })}
            </Text>
          </>
        )}
        {dataset.withheld > 0 && (
          <Text size="sm">{label('withheld', { count: dataset.withheld })}</Text>
        )}
      </Stack>
    </Paper>
  )
}

/** The open-data catalogue: how it is presented and which datasets are in it. */
export function OpenDataSection() {
  const { t } = useTranslation()
  const openData = useQuery({
    // Under the page's key: what it publishes is also what the indicator history has.
    queryKey: ['publication', 'open-data'],
    queryFn: () => api<OpenData>('/publication/open-data'),
  })
  const action = useAction(['publication'])
  const label = (key: string) => t(`openData.${key}`)
  const data = openData.data

  return (
    <Stack gap="sm" component="section" aria-label={label('section')}>
      <Title order={4}>{label('section')}</Title>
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
          {/* Keyed so a saved change starts the form from what the server kept. */}
          <CatalogForm key={JSON.stringify(data.catalog)} data={data} run={action.run} />
          {!data.ready && <Text size="sm">{label('needsCatalog')}</Text>}
          {data.ready && !data.page_enabled && <Text size="sm">{label('needsPage')}</Text>}
          {data.datasets.map((dataset) => (
            <Dataset
              key={dataset.key}
              dataset={dataset}
              disabled={!data.ready || action.pending}
              run={action.run}
            />
          ))}
        </>
      )}
    </Stack>
  )
}
