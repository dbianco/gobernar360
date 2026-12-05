import { Alert, Anchor, Badge, Button, Group, Loader, Modal, NativeSelect, Stack, Table, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { useConfirm } from '../../platform/confirmContext'
import { errorMessage } from '../../platform/errorMessage'
import { formatMoney, formatRatio } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { Pager } from '../../platform/Pager'
import { fitPage, usePaging } from '../../platform/paging'
import { SearchInput } from '../../platform/SearchInput'
import {
  BASE_PATH,
  KEY,
  send,
  useAction,
  useCategories,
  useClassifications,
  useLines,
} from './api'
import { AmountsModal } from './AmountsModal'
import { BudgetForm } from './BudgetForm'
import { LineForm } from './LineForm'
import { type Budget, type Classification, LINE_KINDS } from './types'
import { useShownBudget } from './useShownBudget'

/** The classification whose entries are the areas: the first of those of who spends. */
function areasOf(classifications: Classification[] | undefined): Classification | undefined {
  return classifications
    ?.filter(({ concept }) => concept === 'administrative')
    .sort((a, b) => a.level - b.level)[0]
}

function LinesTable({ budget, canEdit }: { budget: Budget; canEdit: boolean }) {
  const { t } = useTranslation()
  const [correcting, setCorrecting] = useState<string | null>(null)
  const { params, setParams } = useShownBudget()
  const [q, setQuery] = useState('')
  const paging = usePaging('budget.lines')
  const classifications = useClassifications()
  const areas = areasOf(classifications.data)
  const categories = useCategories()
  const filters = {
    kind: params.get('kind') ?? '',
    category_id: params.get('category_id') ?? '',
  }
  const lines = useLines(budget.id, { ...filters, q, limit: paging.limit, offset: paging.offset })
  fitPage(paging, lines)
  const label = (key: string) => t(`budget.list.${key}`)
  const help = (key: string) => t(`budget.help.${key}`)
  const money = (value: string | null) => formatMoney(value, budget.currency)
  // Both kinds together share the column of what each one executed.
  const ratio =
    { expense: 'committedRatio', resource: 'collectedRatio' }[filters.kind] ?? 'executedRatio'
  const filtered = q !== '' || filters.kind !== '' || filters.category_id !== ''

  function filter(changes: Record<string, string>) {
    setParams(changes)
    paging.restart()
  }

  return (
    <Stack>
      <Group align="flex-end">
        <SearchInput
          value={q}
          onChange={(value) => {
            setQuery(value)
            paging.restart()
          }}
          placeholder={label('searchHint')}
        />
        <NativeSelect
          label={label('kind')}
          value={filters.kind}
          data={[
            { value: '', label: label('allKinds') },
            ...LINE_KINDS.map((value) => ({ value, label: t(`budget.kinds.${value}`) })),
          ]}
          onChange={(event) => filter({ kind: event.currentTarget.value })}
        />
        {areas && (
          <NativeSelect
            label={label('area')}
            value={filters.category_id}
            data={[
              { value: '', label: label('allAreas') },
              ...(categories.data ?? [])
                .filter((entry) => entry.classification_id === areas.id)
                .map((entry) => ({ value: entry.id, label: entry.name })),
            ]}
            onChange={(event) => filter({ category_id: event.currentTarget.value })}
          />
        )}
      </Group>
      {lines.isLoading && <Loader aria-label={t('app.loading')} />}
      {lines.isError && <Alert color="red">{errorMessage(lines.error)}</Alert>}
      {lines.data?.total === 0 && (
        <Text c="dimmed">{label(filtered ? 'empty' : 'noLines')}</Text>
      )}
      {lines.data && lines.data.items.length > 0 && (
        <Table.ScrollContainer minWidth={900}>
          <Table highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={help('list.code')}>{label('code')}</HelpTh>
                <HelpTh help={help('list.name')}>{label('name')}</HelpTh>
                <HelpTh help={help('list.kind')}>{label('kind')}</HelpTh>
                <HelpTh help={help('list.area')}>{label('area')}</HelpTh>
                <HelpTh help={help('figures.current')} ta="right">
                  {t('budget.figures.current')}
                </HelpTh>
                <HelpTh help={help(`figures.${ratio}`)} ta="right">
                  {t(`budget.figures.${ratio}`)}
                </HelpTh>
                <HelpTh help={help('figures.available')} ta="right">
                  {t('budget.figures.available')}
                </HelpTh>
                {canEdit && <Table.Th />}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {lines.data.items.map((line) => (
                <Table.Tr key={line.id}>
                  <Table.Td>
                    <Anchor component={Link} to={`${BASE_PATH}/lines/${line.id}`}>
                      {line.code}
                    </Anchor>
                  </Table.Td>
                  <Table.Td>
                    <Group gap="xs" wrap="nowrap">
                      {line.name}
                      {line.kind === 'expense' && line.figures.available.startsWith('-') && (
                        <Badge variant="light" color="red" miw="max-content">
                          {label('exceeded')}
                        </Badge>
                      )}
                    </Group>
                  </Table.Td>
                  <Table.Td>{t(`budget.kind.${line.kind}`)}</Table.Td>
                  <Table.Td>
                    {line.categories.find((entry) => entry.classification_id === areas?.id)?.name ??
                      t('app.none')}
                  </Table.Td>
                  <Table.Td ta="right">{money(line.figures.current)}</Table.Td>
                  <Table.Td ta="right">{formatRatio(line.figures.executed_ratio)}</Table.Td>
                  <Table.Td ta="right">{money(line.figures.available)}</Table.Td>
                  {canEdit && (
                    <Table.Td ta="right">
                      <Button
                        size="compact-xs"
                        variant="default"
                        miw="max-content"
                        aria-label={t('budget.amounts.editNamed', { name: line.name })}
                        onClick={() => setCorrecting(line.id)}
                      >
                        {t('budget.amounts.edit')}
                      </Button>
                    </Table.Td>
                  )}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {lines.data && <Pager {...paging.pager(lines.data.total)} />}
      <AmountsModal lineId={correcting} onClose={() => setCorrecting(null)} />
    </Stack>
  )
}

/** The lines of a year's budget, with what can be done with the budget itself. */
export function LinesPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const { budgets, budget, setParams } = useShownBudget()
  const [open, setOpen] = useState<'new' | 'edit' | 'line' | null>(null)
  const action = useAction()
  const confirm = useConfirm()
  const canEdit = hasLevel(me, KEY, 'editor')
  const label = (key: string, options = {}) => t(`budget.list.${key}`, options)
  const close = () => setOpen(null)

  async function remove(shown: Budget) {
    const sure = await confirm({
      message: label('deleteBudgetConfirm', { year: shown.year }),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (sure && (await action.run(() => send('DELETE', `/budgets/${shown.id}`)))) {
      setParams({ year: '', through: '', kind: '', category_id: '' })
    }
  }

  return (
    <Stack>
      {budgets.isLoading && <Loader aria-label={t('app.loading')} />}
      {budgets.isError && <Alert color="red">{errorMessage(budgets.error)}</Alert>}
      {action.error && <Alert color="red">{action.error}</Alert>}
      <Group justify="space-between" align="flex-end">
        <Group align="flex-end">
          {budget && (
            <NativeSelect
              label={t('budget.summary.budget')}
              value={String(budget.year)}
              data={budgets.data!.map(({ year }) => String(year))}
              onChange={(event) => setParams({ year: event.currentTarget.value })}
            />
          )}
          {budget?.ordinance && (
            <Text size="sm" c="dimmed" pb={8}>
              {label('ordinance', { ordinance: budget.ordinance })}
            </Text>
          )}
        </Group>
        <Group gap="xs">
          {budget && canEdit && (
            <Button onClick={() => setOpen('line')}>{label('create')}</Button>
          )}
          {budget && canEdit && (
            <Button variant="default" onClick={() => setOpen('edit')}>
              {label('editBudget')}
            </Button>
          )}
          {canEdit && (
            <Button variant="default" onClick={() => setOpen('new')}>
              {label('newBudget')}
            </Button>
          )}
          {budget && hasLevel(me, KEY, 'admin') && (
            <Button variant="subtle" color="red" onClick={() => void remove(budget)}>
              {label('deleteBudget')}
            </Button>
          )}
        </Group>
      </Group>
      {budgets.data?.length === 0 && <Text c="dimmed">{t('budget.summary.emptyTitle')}</Text>}
      {budget && <LinesTable key={budget.id} budget={budget} canEdit={canEdit} />}
      <Modal
        opened={open === 'new' || open === 'edit'}
        onClose={close}
        title={label(open === 'edit' ? 'editBudget' : 'newBudget')}
      >
        {(open === 'new' || open === 'edit') && (
          <BudgetForm
            budget={open === 'edit' ? budget : undefined}
            onSaved={(saved) => {
              close()
              setParams({ year: String(saved.year) })
            }}
            onCancel={close}
          />
        )}
      </Modal>
      <Modal opened={open === 'line'} onClose={close} title={label('createTitle')} size="lg">
        {open === 'line' && <LineForm budget={budget!} onSaved={close} onCancel={close} />}
      </Modal>
    </Stack>
  )
}
