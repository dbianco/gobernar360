import { ActionIcon, Badge, Button, Collapse, Group, Menu, Stack, Text, TextInput } from '@mantine/core'
import { IconChevronRight, IconDots } from '@tabler/icons-react'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { AddForm, type ListItem } from '../EditableList'
import classes from './CatalogTree.module.css'

/** What can be done to the items of one level of the tree. */
export interface TreeLevel {
  onRename: (item: ListItem, name: string) => Promise<unknown>
  onDelete: (item: ListItem) => Promise<unknown>
}

function Rename(props: {
  item: ListItem
  onSave: (name: string) => Promise<unknown>
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const [name, setName] = useState(props.item.name)
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (name.trim() && (await props.onSave(name.trim()))) props.onCancel()
  }
  return (
    <form onSubmit={(event) => void submit(event)}>
      <Group gap="xs">
        <TextInput
          aria-label={t('app.list.renameNamed', { name: props.item.name })}
          autoFocus
          maxLength={200}
          value={name}
          onChange={(event) => setName(event.currentTarget.value)}
        />
        <Button type="submit" size="compact-sm">
          {t('app.save')}
        </Button>
        <Button size="compact-sm" variant="default" onClick={props.onCancel}>
          {t('app.cancel')}
        </Button>
      </Group>
    </form>
  )
}

/** The `⋯` menu of an item: rename, perhaps add a child, and delete unless it is in use. */
function ItemMenu(props: {
  item: ListItem
  onRename: () => void
  onAddChild?: () => void
  addChildLabel?: string
  onDelete: () => void
}) {
  const { t } = useTranslation()
  const inUse = (props.item.uses ?? 0) > 0
  return (
    <Menu position="bottom-end" withinPortal>
      <Menu.Target>
        <ActionIcon
          variant="subtle"
          color="gray"
          aria-label={t('app.tree.actions', { name: props.item.name })}
        >
          <IconDots size={18} aria-hidden />
        </ActionIcon>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Item onClick={props.onRename}>{t('app.tree.rename')}</Menu.Item>
        {props.onAddChild && <Menu.Item onClick={props.onAddChild}>{props.addChildLabel}</Menu.Item>}
        <Menu.Item color="red" disabled={inUse} onClick={props.onDelete}>
          {inUse ? t('app.tree.deleteBlocked', { count: props.item.uses }) : t('app.delete')}
        </Menu.Item>
      </Menu.Dropdown>
    </Menu>
  )
}

function Child(props: { item: ListItem; level: TreeLevel }) {
  const { t } = useTranslation()
  const [renaming, setRenaming] = useState(false)
  const { item } = props
  if (renaming) {
    return (
      <Rename
        item={item}
        onSave={(name) => props.level.onRename(item, name)}
        onCancel={() => setRenaming(false)}
      />
    )
  }
  return (
    <Group justify="space-between" wrap="nowrap" className={classes.child}>
      <Text>{item.name}</Text>
      <Group gap="xs" wrap="nowrap">
        {item.uses !== undefined && (
          <Text size="sm" c="dimmed">
            {t('app.tree.uses', { count: item.uses })}
          </Text>
        )}
        <ItemMenu
          item={item}
          onRename={() => setRenaming(true)}
          onDelete={() => void props.level.onDelete(item)}
        />
      </Group>
    </Group>
  )
}

function Parent(props: {
  item: ListItem
  items: ListItem[]
  level: TreeLevel
  childLevel: TreeLevel
  addChildLabel: string
  onAddChild: (name: string) => Promise<unknown>
}) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const [renaming, setRenaming] = useState(false)
  const { item } = props
  return (
    <div className={classes.node}>
      <Group wrap="nowrap" gap="xs" className={classes.head}>
        <ActionIcon
          variant="subtle"
          color="gray"
          aria-expanded={open}
          aria-label={t('app.tree.toggle', { name: item.name })}
          onClick={() => setOpen(!open)}
        >
          <IconChevronRight
            size={18}
            aria-hidden
            className={open ? classes.open : undefined}
          />
        </ActionIcon>
        {renaming ? (
          <Rename
            item={item}
            onSave={(name) => props.level.onRename(item, name)}
            onCancel={() => setRenaming(false)}
          />
        ) : (
          <Text fw={600} style={{ flex: 1 }}>
            {item.name}
          </Text>
        )}
        {!renaming && (
          <>
            <Badge variant="light" color="gray" size="sm">
              {t('app.tree.children', { count: props.items.length })}
            </Badge>
            <ItemMenu
              item={item}
              onRename={() => setRenaming(true)}
              onAddChild={() => setOpen(true)}
              addChildLabel={props.addChildLabel}
              onDelete={() => void props.level.onDelete(item)}
            />
          </>
        )}
      </Group>
      <Collapse expanded={open}>
        <Stack gap="xs" className={classes.body}>
          {props.items.map((child) => (
            <Child key={child.id} item={child} level={props.childLevel} />
          ))}
          <AddForm label={props.addChildLabel} onAdd={props.onAddChild} />
        </Stack>
      </Collapse>
    </div>
  )
}

/**
 * A two-level catalog (categories and their subcategories, axes and their objectives):
 * each parent folds away its children, with one add field per level and the actions of
 * each item in a menu. What is in use cannot be deleted, and the menu says by how many.
 */
export function CatalogTree(props: {
  parents: ListItem[]
  childrenOf: (parent: ListItem) => ListItem[]
  parentLevel: TreeLevel
  childLevel: TreeLevel
  addParentLabel: string
  addChildLabel: (parent: ListItem) => string
  onAddParent: (name: string) => Promise<unknown>
  onAddChild: (parent: ListItem, name: string) => Promise<unknown>
}) {
  const { t } = useTranslation()
  return (
    <Stack gap="xs">
      {props.parents.length === 0 && <Text c="dimmed">{t('app.list.empty')}</Text>}
      {props.parents.map((parent) => (
        <Parent
          key={parent.id}
          item={parent}
          items={props.childrenOf(parent)}
          level={props.parentLevel}
          childLevel={props.childLevel}
          addChildLabel={props.addChildLabel(parent)}
          onAddChild={(name) => props.onAddChild(parent, name)}
        />
      ))}
      <AddForm label={props.addParentLabel} onAdd={props.onAddParent} />
    </Stack>
  )
}
