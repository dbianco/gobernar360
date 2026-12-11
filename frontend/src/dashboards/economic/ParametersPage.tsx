import {
  Alert,
  Button,
  Group,
  Loader,
  Modal,
  SimpleGrid,
  Stack,
  Table,
  Text,
} from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { HelpTh } from '../../platform/HelpTh'
import { EditableList } from '../../platform/EditableList'
import { CatalogTree } from '../../platform/params/CatalogTree'
import { ParameterSection } from '../../platform/params/ParameterSection'
import { ParameterTabs } from '../../platform/params/ParameterTabs'
import { errorMessage } from '../../platform/errorMessage'
import { IndicatorTargets } from '../../platform/indicators/IndicatorTargets'
import {
  send,
  useAction,
  useActorTypes,
  useSectors,
  useToolCategories,
  useToolSubcategories,
  useTools,
} from './api'
import { ToolForm } from './ToolForm'
import type { Named, Tool } from './types'
import { Pager } from '../../platform/Pager'
import { useLocalTable } from '../../platform/paging'
import { SearchInput } from '../../platform/SearchInput'

/** The municipality's own lists and the tools it offers. Dashboard admins only. */
export function ParametersPage() {
  const { t } = useTranslation()
  const actorTypes = useActorTypes()
  const sectors = useSectors()
  const categories = useToolCategories()
  const subcategories = useToolSubcategories()
  const tools = useTools()
  const action = useAction()
  const [editing, setEditing] = useState<Tool | 'new' | null>(null)
  const label = (key: string, options = {}) => t(`economic.parameters.${key}`, options)
  const table = useLocalTable(
    'economic.tools',
    tools.data,
    (tool) => `${tool.name} ${tool.category.name}`,
  )

  const failed = [actorTypes, sectors, categories, subcategories, tools].find((q) => q.isError)
  if (failed) return <Alert color="red">{errorMessage(failed.error)}</Alert>
  if (!actorTypes.data || !sectors.data || !categories.data || !subcategories.data || !tools.data) {
    return <Loader aria-label={t('app.loading')} />
  }

  const catalog = (path: string, items: Named[], addLabel: string) => (
    <EditableList
      items={items}
      addLabel={addLabel}
      onAdd={(name) => action.run(() => send('POST', path, { name }))}
      onRename={(item, name) => action.run(() => send('PATCH', `${path}/${item.id}`, { name }))}
      onDelete={(item) => action.run(() => send('DELETE', `${path}/${item.id}`))}
    />
  )

  const lists = (
    <>
      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="xl">
        <ParameterSection title={label('actorTypes')} description={label('actorTypesHint')}>
          {catalog('/actor-types', actorTypes.data, label('newActorType'))}
        </ParameterSection>
        <ParameterSection title={label('sectors')} description={label('sectorsHint')}>
          {catalog('/sectors', sectors.data, label('newSector'))}
        </ParameterSection>
      </SimpleGrid>
      <ParameterSection title={label('categories')} description={label('categoriesHint')}>
        <CatalogTree
          parents={categories.data}
          childrenOf={(category) =>
            subcategories.data.filter((item) => item.category_id === category.id)
          }
          addParentLabel={label('newCategory')}
          addChildLabel={(category) => label('newSubcategoryFor', { name: category.name })}
          onAddParent={(name) => action.run(() => send('POST', '/tool-categories', { name }))}
          onAddChild={(category, name) =>
            action.run(() =>
              send('POST', '/tool-subcategories', { category_id: category.id, name }),
            )
          }
          parentLevel={{
            onRename: (item, name) =>
              action.run(() => send('PATCH', `/tool-categories/${item.id}`, { name })),
            onDelete: (item) => action.run(() => send('DELETE', `/tool-categories/${item.id}`)),
          }}
          childLevel={{
            onRename: (item, name) =>
              action.run(() => send('PATCH', `/tool-subcategories/${item.id}`, { name })),
            onDelete: (item) =>
              action.run(() => send('DELETE', `/tool-subcategories/${item.id}`)),
          }}
        />
      </ParameterSection>
    </>
  )

  const toolsTab = (
    <ParameterSection title={label('tools')} description={label('toolsHint')}>
      <Group justify="flex-end">
        {categories.data.length > 0 && (
          <Button onClick={() => setEditing('new')}>{label('addTool')}</Button>
        )}
      </Group>
      {categories.data.length === 0 && <Text c="dimmed">{label('needsCategory')}</Text>}
      {categories.data.length > 0 && tools.data.length === 0 && (
        <Text c="dimmed">{label('noTools')}</Text>
      )}
      {table.hasItems && (
        <SearchInput
          value={table.query}
          onChange={table.setQuery}
          placeholder={label('searchHint')}
        />
      )}
      {table.hasItems && table.total === 0 && <Text c="dimmed">{t('app.noMatches')}</Text>}
      {table.rows.length > 0 && (
        <Table.ScrollContainer minWidth={640}>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={t('economic.help.parametersPage.name')}>{label('name')}</HelpTh>
                <HelpTh help={t('economic.help.parametersPage.category')}>
                  {label('category')}
                </HelpTh>
                <HelpTh help={t('economic.help.parametersPage.subcategory')}>
                  {label('subcategory')}
                </HelpTh>
                <HelpTh help={t('economic.help.parametersPage.audience')}>
                  {label('audience')}
                </HelpTh>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {table.rows.map((tool) => (
                <Table.Tr key={tool.id}>
                  <Table.Td>{tool.name}</Table.Td>
                  <Table.Td>{tool.category.name}</Table.Td>
                  <Table.Td>{tool.subcategory?.name ?? t('app.none')}</Table.Td>
                  <Table.Td>{t(`economic.audiences.${tool.audience}`)}</Table.Td>
                  <Table.Td>
                    <Group gap="xs" justify="flex-end" wrap="nowrap">
                      <Button
                        size="compact-xs"
                        variant="default"
                        aria-label={label('editNamed', { name: tool.name })}
                        onClick={() => setEditing(tool)}
                      >
                        {t('app.edit')}
                      </Button>
                      <Button
                        size="compact-xs"
                        variant="subtle"
                        color="red"
                        aria-label={label('deleteNamed', { name: tool.name })}
                        onClick={() => void action.run(() => send('DELETE', `/tools/${tool.id}`))}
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
    </ParameterSection>
  )

  return (
    <Stack gap="xl">
      {action.error && <Alert color="red">{action.error}</Alert>}
      <ParameterTabs
        tabs={[
          { value: 'lists', label: label('tabs.lists'), content: lists },
          { value: 'tools', label: label('tabs.tools'), count: tools.data.length, content: toolsTab },
          { value: 'targets', label: label('tabs.targets'), content: <IndicatorTargets dashboardKey="economic" /> },
        ]}
      />
      <Modal
        opened={editing !== null}
        onClose={() => setEditing(null)}
        title={label(editing === 'new' ? 'addTool' : 'editTool')}
      >
        {editing !== null && (
          <ToolForm
            categories={categories.data}
            subcategories={subcategories.data}
            tool={editing === 'new' ? undefined : editing}
            onDone={() => setEditing(null)}
          />
        )}
      </Modal>
    </Stack>
  )
}
