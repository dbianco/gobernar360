import {
  Alert,
  Anchor,
  Badge,
  Button,
  Code,
  Group,
  List,
  Loader,
  Paper,
  Stack,
  Switch,
  Table,
  Text,
  Textarea,
  Title,
} from '@mantine/core'
import { IconDownload, IconUpload } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { api, downloadUrl } from '../../api/client'
import { useConfirm } from '../confirmContext'
import { DateField } from '../DateField'
import { errorMessage } from '../errorMessage'
import { formatDateTime, formatTimestampDate, todayIso } from '../format'
import { useAction } from '../useAction'
import { describeChanges } from './changes'
import { type Details, DetailsFields } from './DetailsFields'
import type { DatasetDetail, OpenData } from './types'
import { UploadForm } from './UploadForm'

type Run = ReturnType<typeof useAction>['run']

/** The day of a moment as it is shown, for a date field. */
function isoDay(moment: string | null): string {
  if (!moment) return ''
  const [day, month, year] = formatTimestampDate(moment).split('/')
  return `${year}-${month}-${day}`
}

function DetailsForm({ dataset, choices, run }: {
  dataset: DatasetDetail
  choices: OpenData
  run: Run
}) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`openData.${key}`, options)
  const [details, setDetails] = useState<Details>({
    title: dataset.title,
    description: dataset.description,
    source: dataset.source,
    themes: dataset.themes,
    keywords: dataset.keywords,
    periodicity: dataset.periodicity_key,
  })
  const dataDay = isoDay(dataset.modified_at)
  const [updatedOn, setUpdatedOn] = useState(dataDay)
  const [note, setNote] = useState('')

  function submit(event: FormEvent) {
    event.preventDefault()
    void run(() =>
      api(`/publication/open-data/datasets/${dataset.key}/details`, {
        method: 'PUT',
        body: {
          ...details,
          updated_on: updatedOn && updatedOn !== dataDay ? updatedOn : null,
          note: note.trim(),
        },
      }),
    )
  }

  return (
    <Paper withBorder p="md" component="section" aria-label={label('details.section')}>
      <form onSubmit={submit}>
        <Stack maw={620}>
          <Title order={3}>{label('details.section')}</Title>
          <DetailsFields
            value={details}
            onChange={setDetails}
            themes={choices.themes}
            periodicities={choices.periodicities}
            periodicityFixed={dataset.periodicity_fixed}
          />
          {dataset.rows === 0 ? null : dataset.external ? (
            <DateField
              label={label('details.updatedOn')}
              max={todayIso()}
              maw={320}
              value={updatedOn}
              onChange={setUpdatedOn}
            />
          ) : (
            <Text size="sm">
              {label('modified', { date: formatTimestampDate(dataset.modified_at) })}.{' '}
              {label('details.updatedByPlatform')}
            </Text>
          )}
          <Textarea
            label={label('upload.note')}
            description={label('upload.noteHint')}
            rows={2}
            maxLength={500}
            value={note}
            onChange={(event) => setNote(event.currentTarget.value)}
          />
          <Text size="sm">
            {label(
              dataset.version && dataset.published && dataset.page_enabled
                ? 'upload.signed'
                : 'upload.signedLater',
              { name: dataset.signed_as },
            )}
          </Text>
          <Group>
            <Button type="submit">{label('details.save')}</Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  )
}

/** The text that tells where the data of a dataset comes from. */
function whereFrom(dataset: DatasetDetail): string {
  if (dataset.kept_in) return `data.keptIn.${dataset.kept_in}`
  if (dataset.own && dataset.rows === 0) return 'empty.own'
  if (dataset.origin === 'file') return 'data.fromFile'
  return dataset.external ? 'data.fromPlatform' : 'data.fromDashboards'
}

function DataSection({ dataset, run }: { dataset: DatasetDetail; run: Run }) {
  const { t } = useTranslation()
  const confirm = useConfirm()
  const [uploading, setUploading] = useState(false)
  const label = (key: string, options = {}) => t(`openData.${key}`, options)
  const base = `/publication/open-data/datasets/${dataset.key}`

  async function goBack() {
    const confirmed = await confirm({
      title: label('data.goBack'),
      message: label('data.goBackConfirm'),
    })
    if (confirmed) void run(() => api(`${base}/file`, { method: 'DELETE' }))
  }

  return (
    <Stack component="section" aria-label={label('data.section')}>
      <Title order={3}>{label('data.section')}</Title>
      <Text size="sm" maw={820}>
        {label(whereFrom(dataset))}
      </Text>
      {dataset.rows > 0 && (
        <details>
          <summary>
            {t('public.catalog.content', {
              rows: t('public.catalog.rows', { count: dataset.rows }),
              columns: t('public.catalog.columns', { count: dataset.column_details.length }),
            })}
          </summary>
          <List size="sm" mt="xs" spacing={4}>
            {dataset.column_details.map((column) => (
              <List.Item key={column.name}>
                <Code>{column.name}</Code> ({t(`openData.types.${column.type}`).toLowerCase()}
                {column.units && `, ${column.units.toLowerCase()}`}) {column.description}
                {column.count && ` ${label('data.counts')}`}
              </List.Item>
            ))}
          </List>
        </details>
      )}
      {dataset.withheld > 0 && (
        <Text size="sm">{label('withheld', { count: dataset.withheld })}</Text>
      )}
      {dataset.kept_in === 'transparency' && (
        <Anchor component={Link} to="/open-data/transparency">
          {label('data.goToTransparency')}
        </Anchor>
      )}
      {dataset.external && !uploading && (
        <Group>
          <Button
            leftSection={<IconUpload size={18} aria-hidden />}
            onClick={() => setUploading(true)}
          >
            {label(dataset.rows > 0 ? 'data.upload' : 'data.uploadFirst')}
          </Button>
          {dataset.rows > 0 && (
            <Button
              component="a"
              href={downloadUrl(`${base}/file.csv`)}
              variant="default"
              leftSection={<IconDownload size={18} aria-hidden />}
            >
              {label('data.download')}
            </Button>
          )}
          {dataset.replaced && (
            <Button variant="default" onClick={() => void goBack()}>
              {label('data.goBack')}
            </Button>
          )}
        </Group>
      )}
      {uploading && (
        <UploadForm
          dataset={dataset}
          onDone={() => setUploading(false)}
          onCancel={() => setUploading(false)}
        />
      )}
    </Stack>
  )
}

function VersionsSection({ dataset, run }: { dataset: DatasetDetail; run: Run }) {
  const { t } = useTranslation()
  const confirm = useConfirm()
  const label = (key: string, options = {}) => t(`openData.versions.${key}`, options)

  async function withdraw(number: number) {
    const confirmed = await confirm({
      title: label('withdrawNamed', { number }),
      message: label('withdrawConfirm'),
      confirmLabel: label('withdraw'),
      danger: true,
    })
    if (!confirmed) return
    void run(() =>
      api(`/publication/open-data/datasets/${dataset.key}/versions/${number}/files`, {
        method: 'DELETE',
      }),
    )
  }

  return (
    <Stack component="section" aria-label={label('section')}>
      <Title order={3}>{label('section')}</Title>
      <Text size="sm" c="dimmed" maw={820}>
        {label('hint')}
      </Text>
      {dataset.versions.length === 0 ? (
        <Text size="sm">{label('none')}</Text>
      ) : (
        <Table.ScrollContainer minWidth={720}>
          <Table verticalSpacing="sm">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{label('number')}</Table.Th>
                <Table.Th>{label('published')}</Table.Th>
                <Table.Th>{label('author')}</Table.Th>
                <Table.Th>{label('changes')}</Table.Th>
                <Table.Th>{label('dataOf')}</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {dataset.versions.map((version, index) => (
                <Table.Tr key={version.number}>
                  <Table.Td>{version.number}</Table.Td>
                  <Table.Td>{formatDateTime(version.published_at)}</Table.Td>
                  <Table.Td>{version.author ?? t('datasetChanges.byPlatform')}</Table.Td>
                  <Table.Td>
                    {version.note && <Text size="sm">{version.note}</Text>}
                    {describeChanges(t, version.changes, version.rows).map((text) => (
                      <Text key={text} size="sm" c="dimmed">
                        {text}
                      </Text>
                    ))}
                  </Table.Td>
                  <Table.Td>{formatTimestampDate(version.data_modified_at)}</Table.Td>
                  <Table.Td>
                    {version.withdrawn && <Text size="sm">{label('withdrawn')}</Text>}
                    {index > 0 && version.available && (
                      <Button
                        size="compact-xs"
                        variant="default"
                        aria-label={label('withdrawNamed', { number: version.number })}
                        onClick={() => void withdraw(version.number)}
                      >
                        {label('withdraw')}
                      </Button>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
    </Stack>
  )
}

/** One dataset of the catalogue: its data, what it says of itself and its versions. */
export function DatasetPage() {
  const { t } = useTranslation()
  const { key = '' } = useParams()
  const navigate = useNavigate()
  const confirm = useConfirm()
  const base = `/publication/open-data/datasets/${encodeURIComponent(key)}`
  const dataset = useQuery({
    queryKey: ['publication', 'open-data', key],
    queryFn: () => api<DatasetDetail>(base),
    retry: false,
  })
  const choices = useQuery({
    queryKey: ['publication', 'open-data'],
    queryFn: () => api<OpenData>('/publication/open-data'),
  })
  const action = useAction(['publication'])
  // Refreshes nothing by itself: this dataset would be asked for again.
  const deletion = useAction([])
  const queryClient = useQueryClient()
  const label = (name: string, options = {}) => t(`openData.${name}`, options)
  const data = dataset.data
  const failed = dataset.error ?? choices.error

  async function remove(found: DatasetDetail) {
    const confirmed = await confirm({
      title: label('delete'),
      message: label('deleteConfirm', { title: found.title }),
      confirmLabel: label('delete'),
      danger: true,
    })
    if (!confirmed) return
    const done = await deletion.run(async () => {
      await api(base, { method: 'DELETE' })
      return true
    })
    if (!done) return
    await queryClient.invalidateQueries({ queryKey: ['publication', 'open-data'], exact: true })
    void navigate('/open-data')
  }

  return (
    <Stack gap="lg">
      <Anchor component={Link} to="/open-data" size="sm">
        {label('back')}
      </Anchor>
      {action.error && (
        <Alert color="red" withCloseButton onClose={action.clearError}>
          {action.error}
        </Alert>
      )}
      {deletion.error && <Alert color="red">{deletion.error}</Alert>}
      {(dataset.isLoading || choices.isLoading) && <Loader aria-label={t('app.loading')} />}
      {failed && <Alert color="red">{errorMessage(failed)}</Alert>}
      {data && choices.data && (
        <>
          <Stack gap="xs">
            <Group gap="xs">
              <Title order={2}>{data.title}</Title>
              <Badge variant="light" color="gray" tt="none">
                {data.dashboard
                  ? label('fromDashboard', { name: data.dashboard })
                  : label(`origin.${data.origin}`)}
              </Badge>
            </Group>
            <Text size="sm" c="dimmed">
              {data.version
                ? label('version', {
                    number: data.version.number,
                    date: formatTimestampDate(data.version.published_at),
                    author: data.version.author ?? t('datasetChanges.byPlatform'),
                  })
                : label('noVersion')}
              {' · '}
              {label('address', { key: data.key })}
            </Text>
            <Switch
              label={label('show')}
              checked={data.published}
              disabled={action.pending || !choices.data.ready}
              onChange={(event) => {
                const published = event.currentTarget.checked
                void action.run(() => api(base, { method: 'PUT', body: { published } }))
              }}
            />
            {!data.page_enabled && <Text size="sm">{label('needsPage')}</Text>}
            {data.page_enabled && !data.published && (
              <Text size="sm">{label('hiddenHint')}</Text>
            )}
            {data.page_enabled && data.published && data.rows > 0 && (
              <Anchor
                component={Link}
                to={`/p/${data.slug}/datos#${data.key}`}
                target="_blank"
                size="sm"
              >
                {label('seePublic')}
              </Anchor>
            )}
          </Stack>
          <DataSection dataset={data} run={action.run} />
          <DetailsForm
            // Keyed so a saved change starts the form from what the server kept.
            key={JSON.stringify([data.title, data.versions.length, data.modified_at, data.origin])}
            dataset={data}
            choices={choices.data}
            run={action.run}
          />
          <VersionsSection dataset={data} run={action.run} />
          {data.own && (
            <Group>
              <Button color="red" variant="light" onClick={() => void remove(data)}>
                {label('delete')}
              </Button>
            </Group>
          )}
        </>
      )}
    </Stack>
  )
}
