import {
  ActionIcon,
  Alert,
  Button,
  Group,
  Loader,
  Modal,
  Stack,
  Table,
  Text,
  TextInput,
} from '@mantine/core'
import { IconPencil, IconPlus, IconTrash } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client'
import { errorMessage } from '../errorMessage'
import { EMPTY, formatDate, formatMoney, todayIso } from '../format'
import { Pager } from '../Pager'
import { useLocalTable } from '../paging'
import { SearchInput } from '../SearchInput'
import { NamesPanel } from './NamesPanel'
import { OfficialForm } from './OfficialForm'
import { ReadTemplate } from './ReadTemplate'
import { SaveProblem } from './SaveProblem'
import type { Official, Scale, ScaleItem, Staff } from './types'
import { useSave } from './useSave'

/** What tells a post of the scale, however it was typed, as the server does. */
const salaryKey = (post: string, category: string) =>
  [post, category].map((text) => text.toLowerCase().split(/\s+/).filter(Boolean).join(' ')).join('/')

const asSent = (row: Official): Official => ({
  last_name: row.last_name,
  first_name: row.first_name,
  level: row.level,
  post: row.post,
  category: row.category,
  duties: row.duties,
  reports_to: row.reports_to,
  start_date: row.start_date,
  end_date: row.end_date,
})

/** The list as it is being changed: it is saved whole, as one version. */
function StaffTable({ staff, posts }: { staff: Staff; posts: ScaleItem[] }) {
  const { t } = useTranslation()
  const action = useSave()
  const label = (key: string, options = {}) => t(`transparency.staff.${key}`, options)
  const saved = staff.rows.map(asSent)
  const [rows, setRows] = useState<Official[]>(saved)
  const [editing, setEditing] = useState<number | 'new' | null>(null)
  const [note, setNote] = useState('')
  const table = useLocalTable(
    'transparency-staff',
    rows.map((official, index) => ({ official, index })),
    ({ official }) => `${official.first_name} ${official.last_name} ${official.post}`,
  )
  const changed = JSON.stringify(rows) !== JSON.stringify(saved)
  const paid = new Map(posts.map((item) => [salaryKey(item.post, item.category), item.basic_salary]))
  const today = todayIso()

  function state(official: Official): string {
    if (official.start_date && official.start_date > today) {
      return label('from', { date: formatDate(official.start_date) })
    }
    if (!official.end_date) return label('inOffice')
    const key = official.end_date < today ? 'until' : 'inOfficeUntil'
    return label(key, { date: formatDate(official.end_date) })
  }

  function keep(official: Official) {
    setRows(
      editing === 'new'
        ? [...rows, official]
        : rows.map((row, index) => (index === editing ? official : row)),
    )
    setEditing(null)
  }

  return (
    <Stack>
      <ReadTemplate<Official> url="/transparency/staff/read" onRead={setRows} />
      <Group justify="space-between" align="flex-end">
        <SearchInput
          value={table.query}
          onChange={table.setQuery}
          placeholder={label('searchHint')}
        />
        <Button
          leftSection={<IconPlus size={18} aria-hidden />}
          variant="default"
          onClick={() => setEditing('new')}
        >
          {label('add')}
        </Button>
      </Group>
      {rows.length === 0 && <Text c="dimmed">{label('none')}</Text>}
      {rows.length > 0 && table.total === 0 && <Text c="dimmed">{t('app.noMatches')}</Text>}
      {table.total > 0 && (
        <Table.ScrollContainer minWidth={760}>
          <Table verticalSpacing="xs">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{label('person')}</Table.Th>
                <Table.Th>{t('transparency.fields.post')}</Table.Th>
                <Table.Th>{t('transparency.fields.category')}</Table.Th>
                <Table.Th ta="right">{t('transparency.salary.basicSalary')}</Table.Th>
                <Table.Th>{label('state')}</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {table.rows.map(({ official, index }) => {
                const name = `${official.first_name} ${official.last_name}`
                const salary = paid.get(salaryKey(official.post, official.category))
                return (
                  <Table.Tr key={index}>
                    <Table.Td>
                      {official.last_name}, {official.first_name}
                    </Table.Td>
                    <Table.Td>{official.post}</Table.Td>
                    <Table.Td>{official.category || EMPTY}</Table.Td>
                    <Table.Td ta="right">
                      {salary === undefined ? label('noSalary') : formatMoney(salary, 'ARS', 2)}
                    </Table.Td>
                    <Table.Td>{state(official)}</Table.Td>
                    <Table.Td>
                      <Group gap={4} wrap="nowrap" justify="flex-end">
                        <ActionIcon
                          variant="subtle"
                          color="gray"
                          aria-label={label('edit', { name })}
                          onClick={() => setEditing(index)}
                        >
                          <IconPencil size={18} aria-hidden />
                        </ActionIcon>
                        <ActionIcon
                          variant="subtle"
                          color="red"
                          aria-label={label('remove', { name })}
                          onClick={() => setRows(rows.filter((_, i) => i !== index))}
                        >
                          <IconTrash size={18} aria-hidden />
                        </ActionIcon>
                      </Group>
                    </Table.Td>
                  </Table.Tr>
                )
              })}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      <Pager {...table.pager} />
      <SaveProblem error={action.error} named={action.named} />
      {changed && (
        <Alert color="blue" title={label('unsaved')}>
          <Stack gap="sm">
            <TextInput
              label={t('openData.upload.note')}
              description={t('transparency.noteHint')}
              maxLength={500}
              value={note}
              onChange={(event) => setNote(event.currentTarget.value)}
            />
            <Group>
              <Button
                loading={action.pending}
                onClick={() =>
                  void action.save(() =>
                    api('/transparency/staff', {
                      method: 'PUT',
                      body: { rows, base: staff.revision, note: note.trim() },
                    }),
                  )
                }
              >
                {label('save')}
              </Button>
              <Button variant="default" onClick={() => setRows(saved)}>
                {label('discard')}
              </Button>
            </Group>
          </Stack>
        </Alert>
      )}
      <Modal
        opened={editing !== null}
        onClose={() => setEditing(null)}
        title={label(editing === 'new' ? 'add' : 'editing')}
        size="lg"
      >
        <OfficialForm
          official={typeof editing === 'number' ? rows[editing] : null}
          posts={posts}
          onDone={keep}
          onCancel={() => setEditing(null)}
        />
      </Modal>
    </Stack>
  )
}

/** The staff list, and what the municipality decided about its names. */
export function StaffPanel() {
  const { t } = useTranslation()
  const staff = useQuery({
    queryKey: ['transparency', 'staff'],
    queryFn: () => api<Staff>('/transparency/staff'),
  })
  const scales = useQuery({
    queryKey: ['transparency', 'salary-scales'],
    queryFn: () => api<Scale[]>('/transparency/salary-scales'),
  })
  const failed = staff.error ?? scales.error
  if (failed) return <Alert color="red">{errorMessage(failed)}</Alert>
  if (!staff.data || !scales.data) return <Loader aria-label={t('app.loading')} />

  return (
    <Stack>
      <Text size="sm" maw={820}>
        {t('transparency.staff.intro')}
      </Text>
      <NamesPanel staff={staff.data} />
      {/* Keyed so a saved change starts the table from what the server kept. */}
      <StaffTable
        key={staff.data.revision}
        staff={staff.data}
        posts={scales.data.find((scale) => scale.in_force)?.items ?? []}
      />
    </Stack>
  )
}
