import {
  Alert,
  Anchor,
  Badge,
  Button,
  Group,
  List,
  NativeSelect,
  NumberInput,
  Paper,
  SimpleGrid,
  Stack,
  Switch,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { IconDownload } from '@tabler/icons-react'
import { useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError, downloadUrl } from '../../api/client'
import { useConfirm } from '../confirmContext'
import { codeMessage } from '../errorMessage'
import { formatMoney, formatNumber } from '../format'
import { HelpTh } from '../HelpTh'
import { StatCard } from '../StatCard'
import { useAction } from '../useAction'
import {
  applyImport,
  changeKind,
  decideRow,
  discardImport,
  KEY,
  rejectedPath,
  rememberColumns,
  saveSettings,
} from './api'
import { ConflictsPanel } from './ConflictsPanel'
import { JobProgress } from './JobProgress'
import { RowsTable } from './RowsTable'
import type { ImportDraft, ImportJob, ImportOption, ImportSettings, OptionValue } from './types'
import { ROW_ACTIONS } from './types'

/** Something said once for the whole file. */
function OptionField(props: {
  option: ImportOption
  value: OptionValue
  onChange: (value: OptionValue) => void
}) {
  const { option, value, onChange } = props
  const shared = { label: option.label, description: option.hint || undefined }
  // Typed, not chosen: it is sent when the field is left.
  const [typed, setTyped] = useState<number | string>(Number(value))
  if (option.kind === 'switch') {
    return (
      <Switch
        {...shared}
        checked={value === true}
        onChange={(event) => onChange(event.currentTarget.checked)}
      />
    )
  }
  if (option.kind === 'integer') {
    return (
      <NumberInput
        {...shared}
        allowDecimal={false}
        allowNegative={false}
        value={typed}
        onChange={setTyped}
        onBlur={() => typed !== '' && typed !== value && onChange(Number(typed))}
      />
    )
  }
  return (
    <NativeSelect
      {...shared}
      value={String(value ?? '')}
      data={option.choices}
      onChange={(event) => onChange(event.currentTarget.value)}
    />
  )
}

/** Keeps the columns chosen under a name, for the next file with the same headers. */
function RememberForm({ id }: { id: string }) {
  const { t } = useTranslation()
  const [name, setName] = useState('')
  const [saved, setSaved] = useState(false)
  const action = useAction([KEY])
  const label = (key: string) => t(`imports.${key}`)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaved(false)
    if (!name.trim()) return
    setSaved((await action.run(() => rememberColumns(id, name.trim()))) !== undefined)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack gap="xs">
        {action.error && <Alert color="red">{action.error}</Alert>}
        <Group align="flex-end" gap="xs">
          <TextInput
            size="xs"
            label={label('rememberName')}
            description={label('rememberHint')}
            maxLength={100}
            value={name}
            onChange={(event) => setName(event.currentTarget.value)}
          />
          <Button type="submit" size="xs" variant="default" loading={action.pending}>
            {label('remember')}
          </Button>
          {saved && <Text size="sm">{label('remembered')}</Text>}
        </Group>
      </Stack>
    </form>
  )
}

/**
 * A file before it is loaded: how to read it, and what loading it would do with each row.
 * Every choice is checked again at once; nothing is loaded until it is confirmed.
 */
export function DraftPanel(props: {
  initial: ImportDraft
  refresh: string[]
  onApplied: () => void
  onDiscarded: () => void
}) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState(props.initial)
  // How many times it was checked: the rows listed are those of the last one.
  const [version, setVersion] = useState(0)
  const checking = useAction([])
  const applying = useAction([KEY, ...props.refresh])
  // A large file is left working: its progress takes the place of the button.
  const [working, setWorking] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)
  const queryClient = useQueryClient()
  const confirm = useConfirm()
  const label = (key: string, options = {}) => t(`imports.${key}`, options)
  const { settings, preview } = draft

  async function check(
    // Null asks the API to find it again.
    changes: { [Key in keyof ImportSettings]?: ImportSettings[Key] | null },
  ) {
    show(await checking.run(() => saveSettings(draft.id, { ...settings, ...changes })))
  }

  function show(next: ImportDraft | undefined) {
    if (!next) return
    setDraft(next)
    setVersion((current) => current + 1)
  }

  function chooseColumn(field: string, value: string) {
    const columns = Object.fromEntries(
      // A column is one field: giving it to another takes it from the one that had it.
      Object.entries(settings.columns).filter(
        ([key, index]) => key !== field && String(index) !== value,
      ),
    )
    if (value !== '') columns[field] = Number(value)
    void check({ columns })
  }

  async function apply() {
    setFailure(null)
    const done = await applying.run(async () => {
      try {
        return await applyImport(draft.id)
      } catch (error) {
        // What the file would do is not what was shown: show it again before anything else.
        if (error instanceof ApiError && error.code === 'import_outdated') await check({})
        throw error
      }
    })
    if (done?.job) setWorking(true)
    else if (done) props.onApplied()
  }

  async function ended(job: ImportJob) {
    setWorking(false)
    await Promise.all(
      [KEY, ...props.refresh].map((key) => queryClient.invalidateQueries({ queryKey: [key] })),
    )
    if (job.state === 'done') return props.onApplied()
    setFailure(codeMessage(job.error ?? 'generic'))
    // As above: what was shown is no longer what it would do.
    if (job.error === 'import_outdated') await check({})
  }

  async function discard() {
    const sure = await confirm({
      message: label('discardConfirm', { file: draft.file_name }),
      confirmLabel: label('discard'),
      danger: true,
    })
    // Nothing else changes, and refreshing this file's rows would look for what is gone.
    if (sure && (await checking.run(() => discardImport(draft.id)))) props.onDiscarded()
  }

  const toLoad = preview ? preview.counts.created + preview.counts.updated : 0
  const rejected = preview?.counts.rejected ?? 0

  return (
    <Stack gap="lg">
      <Group justify="space-between">
        <div>
          <Title order={4}>{draft.file_name}</Title>
          <Text size="sm" c="dimmed">
            {draft.kind_name}
          </Text>
        </div>
        <Button variant="default" disabled={working} onClick={() => void discard()}>
          {label('discard')}
        </Button>
      </Group>

      {draft.better_kind && (
        <Alert color="orange" title={label('otherKind', { kind: draft.better_kind.name })}>
          <Stack gap="xs" align="flex-start">
            <Text size="sm">{label('otherKindHint', { kind: draft.kind_name })}</Text>
            <Button
              size="xs"
              loading={checking.pending}
              onClick={() =>
                void checking.run(() => changeKind(draft.id, draft.better_kind!.kind)).then(show)
              }
            >
              {label('readAs', { kind: draft.better_kind.name })}
            </Button>
          </Stack>
        </Alert>
      )}

      <Paper withBorder p="md" component="section" aria-label={label('reading')}>
        <Stack>
          <Title order={5}>{label('reading')}</Title>
          {checking.error && <Alert color="red">{checking.error}</Alert>}
          <SimpleGrid cols={{ base: 1, xs: 2, md: 3 }}>
            {draft.sheets.length > 1 && (
              <NativeSelect
                label={label('sheet')}
                value={String(settings.sheet)}
                data={draft.sheets.map((name, index) => ({ value: String(index), label: name }))}
                onChange={(event) =>
                  void check({ sheet: Number(event.currentTarget.value), header_row: null, columns: null })
                }
              />
            )}
            <OptionField
              key={`${draft.kind}/${settings.sheet}/${settings.header_row}`}
              option={{
                key: 'header_row',
                label: label('headerRow'),
                kind: 'integer',
                hint: '',
                choices: [],
              }}
              value={settings.header_row}
              onChange={(value) => void check({ header_row: Number(value), columns: null })}
            />
            {draft.options.map((option) => (
              <OptionField
                key={`${draft.kind}/${option.key}`}
                option={option}
                value={settings.options[option.key]}
                onChange={(value) =>
                  void check({ options: { ...settings.options, [option.key]: value } })
                }
              />
            ))}
          </SimpleGrid>
          <Title order={6}>{label('columns')}</Title>
          <Table.ScrollContainer minWidth={560}>
            <Table verticalSpacing={4}>
              <Table.Thead>
                <Table.Tr>
                  <HelpTh help={t('imports.help.field')}>{label('field')}</HelpTh>
                  <HelpTh help={t('imports.help.column')}>{label('column')}</HelpTh>
                  <HelpTh help={t('imports.help.sample')}>{label('sample')}</HelpTh>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {draft.fields.map((field) => {
                  const column = draft.columns[settings.columns[field.key]]
                  return (
                    <Table.Tr key={field.key}>
                      <Table.Td>
                        {field.label}
                        {field.required && (
                          <Text span size="xs" c="dimmed">{` (${label('requiredMark')})`}</Text>
                        )}
                      </Table.Td>
                      <Table.Td>
                        <NativeSelect
                          size="xs"
                          aria-label={label('columnOf', { field: field.label })}
                          value={column ? String(column.index) : ''}
                          data={[
                            { value: '', label: label('notInFile') },
                            ...draft.columns.map(({ index, header }) => ({
                              value: String(index),
                              label: header,
                            })),
                          ]}
                          onChange={(event) => chooseColumn(field.key, event.currentTarget.value)}
                        />
                      </Table.Td>
                      <Table.Td>
                        <Text size="xs" c="dimmed" lineClamp={1}>
                          {column?.sample.filter(Boolean).join(' · ')}
                        </Text>
                      </Table.Td>
                    </Table.Tr>
                  )
                })}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
          <RememberForm id={draft.id} />
        </Stack>
      </Paper>

      {draft.missing.length > 0 && (
        <Alert color="yellow">{label('missing', { fields: draft.missing.join(', ') })}</Alert>
      )}
      {preview && (
        <Stack component="section" aria-label={label('result')}>
          <Title order={5}>{label('result')}</Title>
          <SimpleGrid cols={{ base: 2, md: 4 }}>
            {ROW_ACTIONS.map((action) => (
              <StatCard
                key={action}
                label={label(`counts.${action}`)}
                value={formatNumber(preview.counts[action])}
              />
            ))}
          </SimpleGrid>
          {preview.notes.length > 0 && (
            <List size="sm">
              {preview.notes.map((note) => (
                <List.Item key={note}>{note}</List.Item>
              ))}
            </List>
          )}
          {preview.totals.length > 0 && (
            <Stack gap={4}>
              <Text size="sm">{label('totals')}</Text>
              <Group gap="xs">
                {preview.totals.map((total) => (
                  <Badge key={total.label} variant="light" color="gray" size="lg" tt="none">
                    {`${total.label}: ${formatMoney(total.amount, total.currency, 2)}`}
                  </Badge>
                ))}
              </Group>
            </Stack>
          )}
          {preview.conflicts > 0 && (
            <ConflictsPanel
              id={draft.id}
              version={version}
              pending={checking.pending}
              onDecide={(row, decision) =>
                void checking.run(() => decideRow(draft.id, row.line, decision)).then(show)
              }
            />
          )}
          <RowsTable key={version} id={draft.id} version={version} hasRejected={rejected > 0} />
          {rejected > 0 && (
            <Alert color="orange">
              <Stack gap="xs">
                {label('applyPartial', { count: rejected })}
                <Anchor size="sm" href={downloadUrl(rejectedPath(draft.id))}>
                  <Group gap={6} component="span">
                    <IconDownload size={16} aria-hidden />
                    {label('downloadRejected')}
                  </Group>
                </Anchor>
              </Stack>
            </Alert>
          )}
          {(applying.error ?? failure) && (
            <Alert color="red">{applying.error ?? failure}</Alert>
          )}
          {working && <JobProgress id={draft.id} fileName={draft.file_name} onEnd={ended} />}
          <Group display={working ? 'none' : undefined}>
            {toLoad > 0 ? (
              <Button
                loading={applying.pending}
                disabled={checking.pending}
                onClick={() => void apply()}
              >
                {label('apply', { count: toLoad })}
              </Button>
            ) : (
              <Text>{label('nothing')}</Text>
            )}
          </Group>
        </Stack>
      )}
    </Stack>
  )
}
