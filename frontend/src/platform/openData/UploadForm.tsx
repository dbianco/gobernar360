import {
  Alert,
  Button,
  Checkbox,
  FileInput,
  Group,
  List,
  NativeSelect,
  Paper,
  Stack,
  Table,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core'
import { IconFileTypeCsv } from '@tabler/icons-react'
import { type FormEvent, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api, ApiError } from '../../api/client'
import { DateField } from '../DateField'
import { errorMessage } from '../errorMessage'
import { EMPTY, formatNumber, todayIso } from '../format'
import { readText } from '../readText'
import { useAction } from '../useAction'
import type { ColumnReading, ColumnType, DatasetDetail, FileError, Preview } from './types'

const TYPES: ColumnType[] = ['string', 'integer', 'number', 'date']
const DECIMALS = 7

/** What the API takes of a column; the rest is what it says about the file. */
const asSent = ({ name, type, description, units, count, points_are_thousands }: ColumnReading) => {
  const numeric = type === 'integer' || type === 'number'
  return {
    name,
    type,
    description,
    units: numeric ? units : '',
    count: numeric && count,
    points_are_thousands: numeric && points_are_thousands,
  }
}

function FileErrors({ errors }: { errors: FileError[] }) {
  const { t } = useTranslation()
  return (
    <Alert color="red" title={t('openData.upload.hasErrors', { count: errors.length })}>
      <List size="sm">
        {errors.map((error, index) => (
          <List.Item key={index}>
            {t('openData.upload.line', { line: error.line })}{' '}
            {t(`openData.upload.errors.${error.code}`, {
              column: error.column,
              value: error.value,
            })}
          </List.Item>
        ))}
      </List>
    </Alert>
  )
}

/**
 * Uploads the next version of a dataset: the file is read by the server, which shows how it
 * understood it and what the public would see; nothing is published until it is confirmed.
 */
export function UploadForm(props: {
  dataset: DatasetDetail
  onDone: () => void
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const { dataset } = props
  const label = (key: string, options = {}) => t(`openData.upload.${key}`, options)
  const action = useAction(['publication'])
  const [file, setFile] = useState<File | null>(null)
  const [text, setText] = useState('')
  const [preview, setPreview] = useState<Preview | null>(null)
  const [columns, setColumns] = useState<ColumnReading[]>([])
  const [errors, setErrors] = useState<FileError[]>([])
  const [failure, setFailure] = useState<string | null>(null)
  const [updatedOn, setUpdatedOn] = useState(todayIso())
  const [note, setNote] = useState('')
  const [reviewed, setReviewed] = useState(false)
  // Only the answer to the last question counts.
  const asked = useRef(0)
  const base = `/publication/open-data/datasets/${dataset.key}`
  const personal = columns.filter((column) => column.personal)
  const visible = dataset.published && dataset.page_enabled

  async function look(csv: string, changed?: ColumnReading[]) {
    const question = ++asked.current
    setFailure(null)
    try {
      const answer = await api<Preview>(`${base}/preview`, {
        method: 'POST',
        body: { csv, columns: changed?.map(asSent) ?? null },
      })
      if (question !== asked.current) return
      setPreview(answer)
      // What was written meanwhile stays.
      setColumns((current) =>
        answer.columns.map((column, index) =>
          changed
            ? { ...column, description: current[index].description, units: current[index].units }
            : column,
        ),
      )
      setErrors([])
    } catch (caught) {
      if (question !== asked.current) return
      if (!changed) setPreview(null)
      if (caught instanceof ApiError && caught.code === 'dataset_file_invalid') {
        setErrors((caught.details ?? []) as unknown as FileError[])
      } else {
        setFailure(errorMessage(caught))
      }
    }
  }

  async function choose(next: File | null) {
    asked.current += 1
    setFile(next)
    setPreview(null)
    setColumns([])
    setErrors([])
    setFailure(null)
    setReviewed(false)
    if (!next) return
    try {
      const content = await readText(next)
      setText(content)
      await look(content)
    } catch {
      setFailure(label('unreadable'))
    }
  }

  /** Change a column; `again` when the server has to read the file another way. */
  function change(index: number, values: Partial<ColumnReading>, again = false) {
    const next = columns.map((column, i) => (i === index ? { ...column, ...values } : column))
    setColumns(next)
    if (again) void look(text, next)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const done = await action.run(() =>
      api<DatasetDetail>(`${base}/versions`, {
        method: 'POST',
        body: {
          csv: text,
          columns: columns.map(asSent),
          updated_on: updatedOn,
          note: note.trim(),
          reviewed,
        },
      }),
    )
    if (done) props.onDone()
  }

  const shown = (value: string | number | null) =>
    typeof value === 'number' ? formatNumber(value, DECIMALS) : (value ?? EMPTY)

  return (
    <Paper withBorder p="md" component="section" aria-label={label('title')}>
      <form onSubmit={(event) => void submit(event)}>
        <Stack>
          <Title order={4}>{label('title')}</Title>
          <Text size="sm" c="dimmed" maw={820}>
            {label('rules')}
          </Text>
          <FileInput
            label={label('file')}
            placeholder={label('choose')}
            accept=".csv,text/csv"
            leftSection={<IconFileTypeCsv size={18} aria-hidden />}
            clearable
            maw={520}
            value={file}
            onChange={(value) => void choose(value)}
          />
          {failure && <Alert color="red">{failure}</Alert>}
          {errors.length > 0 && <FileErrors errors={errors} />}
          {preview && (
            <>
              <Title order={5}>{label('columns')}</Title>
              <Text size="sm" c="dimmed" maw={820}>
                {label('columnsHint')}
              </Text>
              <Table.ScrollContainer minWidth={760}>
                <Table verticalSpacing="xs">
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>{label('column')}</Table.Th>
                      <Table.Th>{label('type')}</Table.Th>
                      <Table.Th>{label('meaning')}</Table.Th>
                      <Table.Th>{label('units')}</Table.Th>
                      <Table.Th>{label('count')}</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {columns.map((column, index) => {
                      const numeric = column.type === 'integer' || column.type === 'number'
                      const named = (key: string) => label(key, { column: column.name })
                      return (
                        <Table.Tr key={column.name}>
                          <Table.Td>
                            <Text size="sm" ff="monospace">
                              {column.name}
                            </Text>
                          </Table.Td>
                          <Table.Td>
                            <Stack gap={4}>
                              <NativeSelect
                                aria-label={named('typeNamed')}
                                value={column.type}
                                data={TYPES.map((type) => ({
                                  value: type,
                                  label: t(`openData.types.${type}`),
                                }))}
                                onChange={(event) =>
                                  change(
                                    index,
                                    { type: event.currentTarget.value as ColumnType },
                                    true,
                                  )
                                }
                              />
                              {column.ambiguous && numeric && (
                                <Checkbox
                                  size="xs"
                                  label={label('thousands')}
                                  aria-label={named('thousandsNamed')}
                                  checked={column.points_are_thousands}
                                  onChange={(event) => {
                                    const thousands = event.currentTarget.checked
                                    change(
                                      index,
                                      {
                                        points_are_thousands: thousands,
                                        type: thousands ? 'integer' : 'number',
                                      },
                                      true,
                                    )
                                  }}
                                />
                              )}
                            </Stack>
                          </Table.Td>
                          <Table.Td>
                            <TextInput
                              aria-label={named('meaningNamed')}
                              maxLength={300}
                              value={column.description}
                              onChange={(event) =>
                                change(index, { description: event.currentTarget.value })
                              }
                            />
                          </Table.Td>
                          <Table.Td>
                            <TextInput
                              aria-label={named('unitsNamed')}
                              maxLength={60}
                              disabled={!numeric}
                              value={numeric ? column.units : ''}
                              onChange={(event) =>
                                change(index, { units: event.currentTarget.value })
                              }
                              // A number with a unit is not taken for a document number.
                              onBlur={() => {
                                if (column.units !== preview.columns[index].units) {
                                  void look(text, columns)
                                }
                              }}
                            />
                          </Table.Td>
                          <Table.Td>
                            <Checkbox
                              aria-label={named('countNamed')}
                              disabled={!numeric}
                              checked={numeric && column.count}
                              onChange={(event) =>
                                change(index, { count: event.currentTarget.checked }, true)
                              }
                            />
                          </Table.Td>
                        </Table.Tr>
                      )
                    })}
                  </Table.Tbody>
                </Table>
              </Table.ScrollContainer>

              <Title order={5}>
                {label(preview.sample.length < preview.rows ? 'sampleFirst' : 'sample', {
                  count: preview.rows,
                  shown: preview.sample.length,
                })}
              </Title>
              <Table.ScrollContainer minWidth={480}>
                <Table verticalSpacing={4} striped aria-label={label('sampleTable')}>
                  <Table.Thead>
                    <Table.Tr>
                      {preview.columns.map((column) => (
                        <Table.Th key={column.name}>{column.name}</Table.Th>
                      ))}
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {preview.sample.map((row, index) => (
                      <Table.Tr key={index}>
                        {row.map((value, cell) => (
                          <Table.Td key={cell}>{shown(value)}</Table.Td>
                        ))}
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Table.ScrollContainer>

              {preview.rows_before !== null && (
                <Text size="sm">
                  {label('compared', { before: preview.rows_before, after: preview.rows })}
                </Text>
              )}
              {preview.columns_removed.length > 0 && (
                <Alert color="yellow">
                  {label('removes', { names: preview.columns_removed.join(', ') })}
                </Alert>
              )}
              {preview.masked > 0 && (
                <Text size="sm">{label('masked', { count: preview.masked })}</Text>
              )}
              {preview.withheld_total > 0 && (
                <Alert color="yellow">
                  {label('withheld', { count: preview.withheld_total })}{' '}
                  {preview.withheld
                    .map(({ line, column }) => label('cell', { line, column }))
                    .join('; ')}
                </Alert>
              )}
              {personal.length > 0 && (
                <Alert color="orange" title={label('personalTitle')}>
                  <Stack gap="xs">
                    <Text size="sm">
                      {label('personal', { names: personal.map((c) => c.name).join(', ') })}
                    </Text>
                    <Checkbox
                      required
                      label={label('reviewed')}
                      checked={reviewed}
                      onChange={(event) => setReviewed(event.currentTarget.checked)}
                    />
                  </Stack>
                </Alert>
              )}
              <DateField
                label={label('updatedOn')}
                required
                max={todayIso()}
                maw={320}
                value={updatedOn}
                onChange={setUpdatedOn}
              />
              <Textarea
                label={label('note')}
                description={label('noteHint')}
                rows={2}
                maxLength={500}
                maw={520}
                value={note}
                onChange={(event) => setNote(event.currentTarget.value)}
              />
              <Text size="sm">
                {label(visible ? 'signed' : 'signedLater', { name: dataset.signed_as })}
              </Text>
            </>
          )}
          {action.error && <Alert color="red">{action.error}</Alert>}
          <Group>
            <Button
              type="submit"
              disabled={!preview || errors.length > 0}
              loading={action.pending}
            >
              {label(visible ? 'publish' : 'keep')}
            </Button>
            <Button variant="default" onClick={props.onCancel}>
              {t('app.cancel')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  )
}
