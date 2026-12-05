import {
  Alert,
  Anchor,
  Button,
  FileInput,
  Group,
  Loader,
  Modal,
  NativeSelect,
  Radio,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { IconFileTypePdf } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api, downloadUrl } from '../../api/client'
import { useConfirm } from '../confirmContext'
import { DateField } from '../DateField'
import { errorMessage } from '../errorMessage'
import { formatBytes, formatDate, todayIso } from '../format'
import { currentYear } from '../years'
import { SaveProblem } from './SaveProblem'
import type { Ordinance, OrdinanceKind } from './types'
import { useSave } from './useSave'

const KINDS: OrdinanceKind[] = ['budget', 'tariff']
const YEARS = 20
/** Where the document is: kept here, attached now, or published somewhere else. */
type Where = 'keep' | 'file' | 'link'

const address = (kind: OrdinanceKind, year: number) => `/transparency/ordinances/${kind}/${year}`

function OrdinanceForm(props: {
  kind: OrdinanceKind
  /** Null for one of another year. */
  ordinance: Ordinance | null
  /** Years that already have theirs. */
  taken: number[]
  onDone: () => void
}) {
  const { t } = useTranslation()
  const { kind, ordinance } = props
  const action = useSave()
  const label = (key: string, options = {}) => t(`transparency.ordinances.${key}`, options)
  const years = Array.from({ length: YEARS }, (_, index) => currentYear() + 1 - index)
  const free = years.filter((item) => !props.taken.includes(item))
  const [year, setYear] = useState(
    ordinance?.year ?? (free.includes(currentYear()) ? currentYear() : free[0]),
  )
  const [number, setNumber] = useState(ordinance?.number ?? '')
  const [approvedOn, setApprovedOn] = useState(ordinance?.approved_on ?? '')
  const [link, setLink] = useState(ordinance?.link ?? '')
  const [file, setFile] = useState<File | null>(null)
  const [note, setNote] = useState('')
  const hasDocument = ordinance?.bytes != null
  const [where, setWhere] = useState<Where>(
    hasDocument ? 'keep' : ordinance?.link ? 'link' : 'file',
  )

  async function submit(event: FormEvent) {
    event.preventDefault()
    const told = { number: number.trim(), approved_on: approvedOn || null, note: note.trim() }
    const saved = await action.save(() =>
      where === 'file'
        ? api(`${address(kind, year)}/file`, {
            method: 'PUT',
            query: told,
            file: file as File,
          })
        : api(address(kind, year), {
            method: 'PUT',
            body: { ...told, link: where === 'link' ? link.trim() : '' },
          }),
    )
    if (saved) props.onDone()
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {!ordinance && (
          <NativeSelect
            label={label('year')}
            description={label('yearHint')}
            value={String(year)}
            data={free.map(String)}
            onChange={(event) => setYear(Number(event.currentTarget.value))}
          />
        )}
        <TextInput
          label={label('number')}
          placeholder={label('numberHint', { year })}
          maxLength={100}
          value={number}
          onChange={(event) => setNumber(event.currentTarget.value)}
        />
        <DateField
          label={label('approvedOn')}
          max={todayIso()}
          value={approvedOn}
          onChange={setApprovedOn}
        />
        <Radio.Group
          label={label('where')}
          value={where}
          onChange={(value) => setWhere(value as Where)}
        >
          <Stack gap="xs" mt="xs">
            {hasDocument && <Radio value="keep" label={label('keepDocument')} />}
            <Radio value="file" label={label(hasDocument ? 'replaceDocument' : 'attach')} />
            <Radio value="link" label={label('useLink')} />
          </Stack>
        </Radio.Group>
        {where === 'file' && (
          <FileInput
            label={label('document')}
            description={label('documentHint')}
            placeholder={label('choose')}
            required
            accept=".pdf,application/pdf"
            leftSection={<IconFileTypePdf size={18} aria-hidden />}
            clearable
            value={file}
            onChange={setFile}
          />
        )}
        {where === 'link' && (
          <TextInput
            type="url"
            label={label('link')}
            placeholder="https://"
            required
            maxLength={1000}
            value={link}
            onChange={(event) => setLink(event.currentTarget.value)}
          />
        )}
        <TextInput
          label={t('openData.upload.note')}
          description={t('transparency.noteHint')}
          maxLength={500}
          value={note}
          onChange={(event) => setNote(event.currentTarget.value)}
        />
        <SaveProblem error={action.error} named={action.named} />
        <Group justify="flex-end">
          <Button variant="default" onClick={props.onDone}>
            {t('app.cancel')}
          </Button>
          <Button type="submit" loading={action.pending} disabled={where === 'file' && !file}>
            {t('app.save')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

function KindSection({ kind, ordinances }: { kind: OrdinanceKind; ordinances: Ordinance[] }) {
  const { t } = useTranslation()
  const confirm = useConfirm()
  const action = useSave()
  const label = (key: string, options = {}) => t(`transparency.ordinances.${key}`, options)
  const [editing, setEditing] = useState<Ordinance | 'new' | null>(null)

  async function remove(ordinance: Ordinance) {
    const title = label('deleteNamed', { title: label(`one.${kind}`), year: ordinance.year })
    const confirmed = await confirm({
      title,
      message: label('deleteConfirm'),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (!confirmed) return
    await action.save(() => api(address(kind, ordinance.year), { method: 'DELETE' }))
  }

  return (
    <Stack component="section" aria-label={label(`many.${kind}`)}>
      <Group justify="space-between">
        <Title order={3}>{label(`many.${kind}`)}</Title>
        <Button variant="default" onClick={() => setEditing('new')}>
          {label('add', { title: label(`one.${kind}`).toLowerCase() })}
        </Button>
      </Group>
      <SaveProblem error={action.error} named={[]} />
      {ordinances.length === 0 ? (
        <Text c="dimmed">{label('none')}</Text>
      ) : (
        <Table.ScrollContainer minWidth={640}>
          <Table verticalSpacing="xs">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{label('year')}</Table.Th>
                <Table.Th>{label('number')}</Table.Th>
                <Table.Th>{label('approvedOn')}</Table.Th>
                <Table.Th>{label('document')}</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {ordinances.map((ordinance) => {
                const named = (key: string) =>
                  label(key, { title: label(`one.${kind}`), year: ordinance.year })
                return (
                  <Table.Tr key={ordinance.year}>
                    <Table.Td>{ordinance.year}</Table.Td>
                    <Table.Td>{ordinance.number}</Table.Td>
                    <Table.Td>{formatDate(ordinance.approved_on)}</Table.Td>
                    <Table.Td>
                      {ordinance.bytes === null ? (
                        <Anchor href={ordinance.link} target="_blank" rel="noreferrer" size="sm">
                          {label('openLink')}
                        </Anchor>
                      ) : (
                        <Anchor
                          href={downloadUrl(`${address(kind, ordinance.year)}/file`)}
                          target="_blank"
                          size="sm"
                        >
                          {label('openDocument', { size: formatBytes(ordinance.bytes) })}
                        </Anchor>
                      )}
                    </Table.Td>
                    <Table.Td>
                      <Group gap="xs" justify="flex-end" wrap="nowrap">
                        <Button
                          size="compact-xs"
                          variant="default"
                          aria-label={named('editNamed')}
                          onClick={() => setEditing(ordinance)}
                        >
                          {label('edit')}
                        </Button>
                        <Button
                          size="compact-xs"
                          variant="subtle"
                          color="red"
                          aria-label={named('deleteNamed')}
                          onClick={() => void remove(ordinance)}
                        >
                          {t('app.delete')}
                        </Button>
                      </Group>
                    </Table.Td>
                  </Table.Tr>
                )
              })}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      <Modal
        opened={editing !== null}
        onClose={() => setEditing(null)}
        title={
          editing === 'new' || editing === null
            ? label('add', { title: label(`one.${kind}`).toLowerCase() })
            : label('editNamed', { title: label(`one.${kind}`), year: editing.year })
        }
      >
        <OrdinanceForm
          kind={kind}
          ordinance={editing === 'new' ? null : editing}
          taken={ordinances.map((item) => item.year)}
          onDone={() => setEditing(null)}
        />
      </Modal>
    </Stack>
  )
}

/** The budget and the tariff ordinances, one per year: a document or a link. */
export function OrdinancesPanel() {
  const { t } = useTranslation()
  const ordinances = useQuery({
    queryKey: ['transparency', 'ordinances'],
    queryFn: () => api<Ordinance[]>('/transparency/ordinances'),
  })
  if (ordinances.error) return <Alert color="red">{errorMessage(ordinances.error)}</Alert>
  if (!ordinances.data) return <Loader aria-label={t('app.loading')} />

  return (
    <Stack gap="xl">
      <Text size="sm" maw={820}>
        {t('transparency.ordinances.intro')}
      </Text>
      {KINDS.map((kind) => (
        <KindSection
          key={kind}
          kind={kind}
          ordinances={ordinances.data.filter((item) => item.kind === kind)}
        />
      ))}
    </Stack>
  )
}
