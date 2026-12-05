import { Alert, Button, Group, Loader, Modal, NativeSelect, Paper, Stack, Table, Text, Textarea, TextInput, Title } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useConfirm } from '../../platform/confirmContext'
import { errorMessage } from '../../platform/errorMessage'
import { HelpTh } from '../../platform/HelpTh'
import { IndicatorTargets } from '../../platform/indicators/IndicatorTargets'
import { Pager } from '../../platform/Pager'
import { useLocalTable } from '../../platform/paging'
import { SearchInput } from '../../platform/SearchInput'
import { KEY, send, useAction, useCategories, useClassifications } from './api'
import { APPLIES_TO, type Category, type Classification, COFOG, CONCEPTS } from './types'

function FormButtons(props: { pending: boolean; onCancel: () => void }) {
  const { t } = useTranslation()
  return (
    <Group justify="flex-end">
      <Button variant="default" onClick={props.onCancel}>
        {t('app.cancel')}
      </Button>
      <Button type="submit" loading={props.pending}>
        {t('app.save')}
      </Button>
    </Group>
  )
}

function ClassificationForm(props: { classification?: Classification; onDone: () => void }) {
  const { t } = useTranslation()
  const { classification } = props
  const action = useAction()
  const [values, setValues] = useState({
    name: classification?.name ?? '',
    concept: classification?.concept ?? 'administrative',
    level: String(classification?.level ?? 1),
    applies_to: classification?.applies_to ?? 'both',
  })
  const label = (key: string) => t(`budget.parameters.${key}`)
  const set = (field: keyof typeof values) => (event: { currentTarget: { value: string } }) => {
    const value = event.currentTarget.value
    setValues((current) => ({ ...current, [field]: value }))
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const body = { ...values, level: Number(values.level) }
    const saved = await action.run(() =>
      classification
        ? send('PATCH', `/classifications/${classification.id}`, body)
        : send('POST', '/classifications', body),
    )
    if (saved) props.onDone()
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        <TextInput
          label={label('name')}
          required
          maxLength={200}
          value={values.name}
          onChange={set('name')}
        />
        <NativeSelect
          label={label('concept')}
          description={label('conceptHint')}
          value={values.concept}
          data={CONCEPTS.map((value) => ({ value, label: t(`budget.concepts.${value}`) }))}
          onChange={set('concept')}
        />
        <TextInput
          label={label('level')}
          description={label('levelHint')}
          type="number"
          min={1}
          max={9}
          required
          value={values.level}
          onChange={set('level')}
        />
        <NativeSelect
          label={label('appliesTo')}
          value={values.applies_to}
          data={APPLIES_TO.map((value) => ({ value, label: t(`budget.appliesTo.${value}`) }))}
          onChange={set('applies_to')}
        />
        <FormButtons pending={action.pending} onCancel={props.onDone} />
      </Stack>
    </form>
  )
}

function CategoryForm(props: {
  classification: Classification
  category?: Category
  onDone: () => void
}) {
  const { t } = useTranslation()
  const { classification, category } = props
  const action = useAction()
  const [values, setValues] = useState({
    code: category?.code ?? '',
    name: category?.name ?? '',
    description: category?.description ?? '',
    cofog: category?.cofog ?? '',
  })
  const label = (key: string) => t(`budget.parameters.${key}`)
  const set = (field: keyof typeof values) => (event: { currentTarget: { value: string } }) => {
    const value = event.currentTarget.value
    setValues((current) => ({ ...current, [field]: value }))
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const body = { ...values, cofog: values.cofog || null }
    const saved = await action.run(() =>
      category
        ? send('PATCH', `/categories/${category.id}`, body)
        : send('POST', '/categories', { ...body, classification_id: classification.id }),
    )
    if (saved) props.onDone()
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        <TextInput
          label={label('code')}
          maxLength={50}
          value={values.code}
          onChange={set('code')}
        />
        <TextInput
          label={label('name')}
          required
          maxLength={200}
          value={values.name}
          onChange={set('name')}
        />
        {classification.concept === 'administrative' && (
          <Textarea
            label={label('description')}
            description={label('descriptionHint')}
            rows={3}
            maxLength={1000}
            value={values.description}
            onChange={set('description')}
          />
        )}
        {classification.concept === 'functional' && (
          <NativeSelect
            label={label('cofog')}
            description={label('cofogHint')}
            value={values.cofog}
            data={[
              { value: '', label: label('noCofog') },
              ...COFOG.map((value) => ({ value, label: t(`budget.cofog.${value}`) })),
            ]}
            onChange={set('cofog')}
          />
        )}
        <FormButtons pending={action.pending} onCancel={props.onDone} />
      </Stack>
    </form>
  )
}

/** The entries of a classification. */
function Entries({ classification }: { classification: Classification }) {
  const { t } = useTranslation()
  const categories = useCategories(classification.id)
  const action = useAction()
  const [editing, setEditing] = useState<Category | 'new' | null>(null)
  const label = (key: string, options = {}) => t(`budget.parameters.${key}`, options)
  const table = useLocalTable(
    'budget.entries',
    categories.data,
    (entry) => `${entry.code} ${entry.name}`,
  )
  const described = classification.concept === 'administrative'
  const compared = classification.concept === 'functional'

  return (
    <Stack gap="xs" component="section" aria-label={label('entriesOf', { name: classification.name })}>
      {categories.isLoading && <Loader size="sm" aria-label={t('app.loading')} />}
      {categories.isError && <Alert color="red">{errorMessage(categories.error)}</Alert>}
      {action.error && <Alert color="red">{action.error}</Alert>}
      {categories.data?.length === 0 && <Text c="dimmed">{label('noEntries')}</Text>}
      {table.hasItems && (
        <SearchInput
          value={table.query}
          onChange={table.setQuery}
          placeholder={label('searchHint')}
        />
      )}
      {table.hasItems && table.total === 0 && <Text c="dimmed">{t('app.noMatches')}</Text>}
      {table.rows.length > 0 && (
        <Table.ScrollContainer minWidth={520}>
          <Table verticalSpacing={4}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={t('budget.help.entries.code')}>{label('code')}</HelpTh>
                <HelpTh help={t('budget.help.entries.name')}>{label('name')}</HelpTh>
                {described && (
                  <HelpTh help={t('budget.help.entries.description')}>{label('description')}</HelpTh>
                )}
                {compared && (
                  <HelpTh help={t('budget.help.entries.cofog')}>{label('cofog')}</HelpTh>
                )}
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {table.rows.map((entry) => (
                <Table.Tr key={entry.id}>
                  <Table.Td>{entry.code || t('app.none')}</Table.Td>
                  <Table.Td>{entry.name}</Table.Td>
                  {described && <Table.Td>{entry.description || t('app.none')}</Table.Td>}
                  {compared && (
                    <Table.Td>
                      {entry.cofog ? t(`budget.cofog.${entry.cofog}`) : t('app.none')}
                    </Table.Td>
                  )}
                  <Table.Td>
                    <Group gap="xs" justify="flex-end" wrap="nowrap">
                      <Button
                        size="compact-xs"
                        variant="default"
                        aria-label={label('editNamed', { name: entry.name })}
                        onClick={() => setEditing(entry)}
                      >
                        {t('app.edit')}
                      </Button>
                      <Button
                        size="compact-xs"
                        variant="subtle"
                        color="red"
                        aria-label={label('deleteNamed', { name: entry.name })}
                        onClick={() =>
                          void action.run(() => send('DELETE', `/categories/${entry.id}`))
                        }
                      >
                        {t('app.delete')}
                      </Button>
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      <Pager {...table.pager} />
      <Group>
        <Button
          size="xs"
          variant="default"
          aria-label={label('addEntryTo', { name: classification.name })}
          onClick={() => setEditing('new')}
        >
          {label('addEntry')}
        </Button>
      </Group>
      <Modal
        opened={editing !== null}
        onClose={() => setEditing(null)}
        title={label(editing === 'new' ? 'addEntry' : 'editEntry')}
      >
        {editing !== null && (
          <CategoryForm
            classification={classification}
            category={editing === 'new' ? undefined : editing}
            onDone={() => setEditing(null)}
          />
        )}
      </Modal>
    </Stack>
  )
}

/** How the municipality classifies its budget, and the targets of the dashboard's indicators. */
export function ParametersPage() {
  const { t } = useTranslation()
  const classifications = useClassifications()
  const action = useAction()
  const confirm = useConfirm()
  const [editing, setEditing] = useState<Classification | 'new' | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  const label = (key: string, options = {}) => t(`budget.parameters.${key}`, options)

  async function remove(classification: Classification) {
    const sure = await confirm({
      message: `${label('deleteNamed', { name: classification.name })}.`,
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (sure) await action.run(() => send('DELETE', `/classifications/${classification.id}`))
  }

  return (
    <Stack gap="xl">
      <Stack gap="sm" component="section" aria-label={label('classifications')}>
        <Group justify="space-between" align="flex-start">
          <div>
            <Title order={4}>{label('classifications')}</Title>
            <Text size="sm" c="dimmed">
              {label('classificationsHint')}
            </Text>
          </div>
          <Button onClick={() => setEditing('new')}>{label('add')}</Button>
        </Group>
        {classifications.isLoading && <Loader aria-label={t('app.loading')} />}
        {classifications.isError && (
          <Alert color="red">{errorMessage(classifications.error)}</Alert>
        )}
        {action.error && <Alert color="red">{action.error}</Alert>}
        {classifications.data?.length === 0 && (
          <Stack gap="xs" align="flex-start">
            <Text>{label('empty')}</Text>
            <Button
              variant="default"
              loading={action.pending}
              onClick={() => void action.run(() => send('POST', '/classifications/model'))}
            >
              {label('useModel')}
            </Button>
          </Stack>
        )}
        {classifications.data?.map((classification) => {
          const shown = open === classification.id
          return (
            <Paper key={classification.id} withBorder p="sm">
              <Stack gap="sm">
                <Group justify="space-between">
                  <div>
                    <Text fw={500}>{classification.name}</Text>
                    <Text size="xs" c="dimmed">
                      {[
                        t(`budget.concepts.${classification.concept}`),
                        `${label('level')} ${classification.level}`,
                        t(`budget.appliesTo.${classification.applies_to}`),
                      ].join(' · ')}
                    </Text>
                  </div>
                  <Group gap="xs">
                    <Button
                      size="compact-sm"
                      variant="light"
                      aria-expanded={shown}
                      onClick={() => setOpen(shown ? null : classification.id)}
                    >
                      {label('entriesOf', { name: classification.name })}
                    </Button>
                    <Button
                      size="compact-sm"
                      variant="default"
                      aria-label={label('editNamed', { name: classification.name })}
                      onClick={() => setEditing(classification)}
                    >
                      {t('app.edit')}
                    </Button>
                    <Button
                      size="compact-sm"
                      variant="subtle"
                      color="red"
                      aria-label={label('deleteNamed', { name: classification.name })}
                      onClick={() => void remove(classification)}
                    >
                      {t('app.delete')}
                    </Button>
                  </Group>
                </Group>
                {shown && <Entries classification={classification} />}
              </Stack>
            </Paper>
          )
        })}
      </Stack>
      <IndicatorTargets dashboardKey={KEY} />
      <Modal
        opened={editing !== null}
        onClose={() => setEditing(null)}
        title={label(editing === 'new' ? 'add' : 'edit')}
      >
        {editing !== null && (
          <ClassificationForm
            classification={editing === 'new' ? undefined : editing}
            onDone={() => setEditing(null)}
          />
        )}
      </Modal>
    </Stack>
  )
}
