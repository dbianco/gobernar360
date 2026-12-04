import {
  ActionIcon,
  Alert,
  Badge,
  Button,
  Group,
  Loader,
  NativeSelect,
  NumberInput,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { IconPlus, IconTrash } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client'
import { useConfirm } from '../confirmContext'
import { errorMessage } from '../errorMessage'
import { formatMoney } from '../format'
import { currentYear } from '../years'
import { ReadTemplate } from './ReadTemplate'
import { SaveProblem } from './SaveProblem'
import type { Scale, ScaleItem } from './types'
import { useSave } from './useSave'

/** A row being edited: its salary is a text while it is typed. */
interface Row {
  post: string
  category: string
  basic_salary: number | string
}

const EMPTY_ROW: Row = { post: '', category: '', basic_salary: '' }
const CENTS = 2
const MONTHS = Array.from({ length: 12 }, (_, index) => index + 1)

function thisMonth(): string {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
}

/** The scale of a month, whole: it is saved at once, as one version. */
function ScaleForm(props: {
  /** Null for a new one, which starts from the last there is. */
  scale: Scale | null
  scales: Scale[]
  onDone: (month: string) => void
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const { scale, scales } = props
  const action = useSave()
  const label = (key: string, options = {}) => t(`transparency.salary.${key}`, options)
  const [month, setMonth] = useState(scale?.month ?? thisMonth())
  const [rows, setRows] = useState<Row[]>(scale?.items ?? scales[0]?.items ?? [EMPTY_ROW])
  const [raise, setRaise] = useState<number | string>('')
  const [note, setNote] = useState('')
  const [year, number] = month.split('-').map(Number)
  const taken = !scale && scales.some((other) => other.month === month)
  const years = [currentYear() + 1, ...Array.from({ length: 10 }, (_, i) => currentYear() - i)]

  const change = (index: number, values: Partial<Row>) =>
    setRows(rows.map((row, i) => (i === index ? { ...row, ...values } : row)))

  function applyRaise() {
    const factor = 1 + Number(raise) / 100
    setRows(
      rows.map((row) =>
        row.basic_salary === ''
          ? row
          : { ...row, basic_salary: Number((Number(row.basic_salary) * factor).toFixed(CENTS)) },
      ),
    )
    setRaise('')
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const saved = await action.save(() =>
      api(`/transparency/salary-scales/${month}`, {
        method: 'PUT',
        body: { items: rows, base: scale?.revision ?? null, note: note.trim() },
      }),
    )
    if (saved) props.onDone(month)
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {scale ? (
          <Title order={3}>{label('editing', { label: scale.label })}</Title>
        ) : (
          <>
            <Title order={3}>{label('new')}</Title>
            <Group align="flex-end">
              <NativeSelect
                label={label('month')}
                value={String(number)}
                data={MONTHS.map((item) => ({
                  value: String(item),
                  label: t(`status.months.${item}`),
                }))}
                onChange={(event) =>
                  setMonth(`${year}-${event.currentTarget.value.padStart(2, '0')}`)
                }
              />
              <NativeSelect
                label={label('year')}
                value={String(year)}
                data={years.map(String)}
                onChange={(event) =>
                  setMonth(`${event.currentTarget.value}-${String(number).padStart(2, '0')}`)
                }
              />
            </Group>
            {taken && <Alert color="yellow">{label('taken')}</Alert>}
            {scales.length > 0 && (
              <Text size="sm" c="dimmed">
                {label('copied', { label: scales[0].label })}
              </Text>
            )}
          </>
        )}
        <ReadTemplate<ScaleItem>
          url="/transparency/salary-scales/read"
          onRead={(read) =>
            setRows(read.map((row) => ({ ...row, basic_salary: Number(row.basic_salary) })))
          }
        />
        <Group align="flex-end" gap="xs">
          <NumberInput
            label={label('raise')}
            suffix=" %"
            decimalSeparator=","
            decimalScale={CENTS}
            min={-99}
            max={1000}
            w={180}
            value={raise}
            onChange={setRaise}
          />
          <Button variant="default" disabled={raise === ''} onClick={applyRaise}>
            {label('applyRaise')}
          </Button>
        </Group>
        <Table.ScrollContainer minWidth={640}>
          <Table verticalSpacing={4}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{label('post')}</Table.Th>
                <Table.Th>{label('category')}</Table.Th>
                <Table.Th>{label('basicSalary')}</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((row, index) => {
                const named = (key: string) => label(key, { row: index + 1 })
                return (
                  <Table.Tr key={index}>
                    <Table.Td>
                      <TextInput
                        aria-label={named('postOf')}
                        required
                        maxLength={200}
                        value={row.post}
                        onChange={(event) => change(index, { post: event.currentTarget.value })}
                      />
                    </Table.Td>
                    <Table.Td>
                      <TextInput
                        aria-label={named('categoryOf')}
                        maxLength={100}
                        value={row.category}
                        onChange={(event) => change(index, { category: event.currentTarget.value })}
                      />
                    </Table.Td>
                    <Table.Td>
                      <NumberInput
                        aria-label={named('basicSalaryOf')}
                        required
                        hideControls
                        prefix="$ "
                        thousandSeparator="."
                        decimalSeparator=","
                        decimalScale={CENTS}
                        fixedDecimalScale
                        min={0}
                        value={row.basic_salary}
                        onChange={(basic_salary) => change(index, { basic_salary })}
                      />
                    </Table.Td>
                    <Table.Td>
                      <ActionIcon
                        variant="subtle"
                        color="red"
                        aria-label={named('removeRow')}
                        onClick={() => setRows(rows.filter((_, i) => i !== index))}
                      >
                        <IconTrash size={18} aria-hidden />
                      </ActionIcon>
                    </Table.Td>
                  </Table.Tr>
                )
              })}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
        <Group>
          <Button
            variant="default"
            leftSection={<IconPlus size={18} aria-hidden />}
            onClick={() => setRows([...rows, EMPTY_ROW])}
          >
            {label('addRow')}
          </Button>
        </Group>
        <TextInput
          label={t('openData.upload.note')}
          description={t('transparency.noteHint')}
          maxLength={500}
          maw={620}
          value={note}
          onChange={(event) => setNote(event.currentTarget.value)}
        />
        <SaveProblem error={action.error} named={action.named} />
        <Group>
          <Button type="submit" disabled={rows.length === 0 || taken} loading={action.pending}>
            {label('save')}
          </Button>
          <Button variant="default" onClick={props.onCancel}>
            {t('app.cancel')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

/** The salary scales: the one in force, the earlier ones and a new one from the last. */
export function SalaryPanel() {
  const { t } = useTranslation()
  const confirm = useConfirm()
  const action = useSave()
  const label = (key: string, options = {}) => t(`transparency.salary.${key}`, options)
  const scales = useQuery({
    queryKey: ['transparency', 'salary-scales'],
    queryFn: () => api<Scale[]>('/transparency/salary-scales'),
  })
  const [chosen, setChosen] = useState<string | null>(null)
  const [editing, setEditing] = useState<'new' | 'chosen' | null>(null)
  if (scales.isLoading) return <Loader aria-label={t('app.loading')} />
  if (scales.error) return <Alert color="red">{errorMessage(scales.error)}</Alert>

  const found = scales.data ?? []
  const scale =
    found.find((item) => item.month === chosen) ?? found.find((item) => item.in_force) ?? found[0]
  const state = (item: Scale) => {
    if (item.in_force) return label('inForce')
    return item.month > thisMonth() ? label('toCome') : label('earlier')
  }

  async function remove(item: Scale) {
    const title = label('delete')
    const confirmed = await confirm({
      title,
      message: label('deleteConfirm', { label: item.label }),
      confirmLabel: title,
      danger: true,
    })
    if (!confirmed) return
    await action.save(() =>
      api(`/transparency/salary-scales/${item.month}`, { method: 'DELETE' }),
    )
  }

  if (editing) {
    return (
      <ScaleForm
        scale={editing === 'new' ? null : scale}
        scales={found}
        onDone={(month) => {
          setChosen(month)
          setEditing(null)
        }}
        onCancel={() => setEditing(null)}
      />
    )
  }
  return (
    <Stack>
      <Text size="sm" maw={820}>
        {label('intro')}
      </Text>
      <SaveProblem error={action.error} named={[]} />
      <Group align="flex-end">
        {scale && (
          <NativeSelect
            label={label('scale')}
            value={scale.month}
            data={found.map((item) => ({
              value: item.month,
              label: `${item.label} (${state(item).toLowerCase()})`,
            }))}
            onChange={(event) => setChosen(event.currentTarget.value)}
          />
        )}
        <Button onClick={() => setEditing('new')}>{label('new')}</Button>
      </Group>
      {!scale && <Text c="dimmed">{label('none')}</Text>}
      {scale && (
        <>
          <Group gap="xs">
            <Title order={3}>{label('titled', { label: scale.label })}</Title>
            <Badge variant="light" tt="none" color={scale.in_force ? 'teal' : 'gray'}>
              {state(scale)}
            </Badge>
          </Group>
          <Table.ScrollContainer minWidth={340}>
            <Table verticalSpacing="xs" maw={820}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{label('post')}</Table.Th>
                  <Table.Th>{label('category')}</Table.Th>
                  <Table.Th ta="right">{label('basicSalary')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {scale.items.map((item) => (
                  <Table.Tr key={`${item.post}/${item.category}`}>
                    <Table.Td>{item.post}</Table.Td>
                    <Table.Td>{item.category}</Table.Td>
                    <Table.Td ta="right">{formatMoney(item.basic_salary, 'ARS', 2)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
          <Group>
            <Button variant="default" onClick={() => setEditing('chosen')}>
              {label('edit')}
            </Button>
            <Button variant="light" color="red" onClick={() => void remove(scale)}>
              {label('delete')}
            </Button>
          </Group>
        </>
      )}
    </Stack>
  )
}
