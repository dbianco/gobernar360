import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { CatalogTree } from './CatalogTree'

const PARENTS = [
  { id: 'c1', name: 'Capacitación', uses: 3 },
  { id: 'c2', name: 'Empleo', uses: 0 },
]
const CHILDREN: Record<string, { id: string; name: string; uses: number }[]> = {
  c1: [
    { id: 's1', name: 'Oficios', uses: 1 },
    { id: 's2', name: 'Gestión', uses: 0 },
  ],
  c2: [],
}

function renderTree() {
  const handlers = {
    onAddParent: vi.fn(async () => true),
    onAddChild: vi.fn(async () => true),
    parentLevel: { onRename: vi.fn(async () => true), onDelete: vi.fn(async () => true) },
    childLevel: { onRename: vi.fn(async () => true), onDelete: vi.fn(async () => true) },
  }
  renderApp(
    <CatalogTree
      parents={PARENTS}
      childrenOf={(parent) => CHILDREN[parent.id]}
      addParentLabel="Nueva categoría"
      addChildLabel={(parent) => `Nueva subcategoría de ${parent.name}`}
      {...handlers}
    />,
    { me: makeMe() },
  )
  return handlers
}

const toggle = (name: string) =>
  screen.getByRole('button', { name: t('app.tree.toggle', { name }) })
const actions = (name: string) =>
  screen.getByRole('button', { name: t('app.tree.actions', { name }) })

it('folds away the children of each parent until it is opened', async () => {
  renderTree()
  const user = userEvent.setup()

  expect(await screen.findByText('Capacitación')).toBeInTheDocument()
  expect(toggle('Capacitación')).toHaveAttribute('aria-expanded', 'false')
  expect(screen.getByText(t('app.tree.children', { count: 2 }))).toBeInTheDocument()

  await user.click(toggle('Capacitación'))

  expect(toggle('Capacitación')).toHaveAttribute('aria-expanded', 'true')
  await waitFor(() => expect(screen.getByText('Oficios')).toBeVisible())
  expect(screen.getByText(t('app.tree.uses', { count: 1 }))).toBeVisible()
})

it('adds a child with the field of its own parent, and a parent with the last one', async () => {
  const { onAddChild, onAddParent } = renderTree()
  const user = userEvent.setup()

  await user.click(toggle('Capacitación'))
  await user.type(
    await screen.findByRole('textbox', { name: 'Nueva subcategoría de Capacitación' }),
    'Idiomas{Enter}',
  )
  await user.type(screen.getByRole('textbox', { name: 'Nueva categoría' }), 'Cultura{Enter}')

  await waitFor(() => expect(onAddChild).toHaveBeenCalledWith(PARENTS[0], 'Idiomas'))
  expect(onAddParent).toHaveBeenCalledWith('Cultura')
})

it('renames a parent and a child from their menus', async () => {
  const { parentLevel, childLevel } = renderTree()
  const user = userEvent.setup()

  await user.click(actions('Empleo'))
  await user.click(await screen.findByRole('menuitem', { name: t('app.tree.rename') }))
  const field = screen.getByRole('textbox', { name: t('app.list.renameNamed', { name: 'Empleo' }) })
  await user.clear(field)
  await user.type(field, 'Trabajo{Enter}')
  await waitFor(() => expect(parentLevel.onRename).toHaveBeenCalledWith(PARENTS[1], 'Trabajo'))

  await user.click(toggle('Capacitación'))
  await user.click(await screen.findByRole('button', { name: t('app.tree.actions', { name: 'Gestión' }) }))
  await user.click(await screen.findByRole('menuitem', { name: t('app.tree.rename') }))
  await user.click(screen.getByRole('button', { name: t('app.cancel') }))
  expect(childLevel.onRename).not.toHaveBeenCalled()
})

it('deletes what nobody uses and refuses what is in use, saying by how many', async () => {
  const { parentLevel, childLevel } = renderTree()
  const user = userEvent.setup()

  await user.click(actions('Capacitación'))
  const blocked = await screen.findByRole('menuitem', {
    name: t('app.tree.deleteBlocked', { count: 3 }),
  })
  expect(blocked).toBeDisabled()
  await user.keyboard('{Escape}')

  await user.click(actions('Empleo'))
  await user.click(await screen.findByRole('menuitem', { name: t('app.delete') }))
  expect(parentLevel.onDelete).toHaveBeenCalledWith(PARENTS[1])

  await user.click(toggle('Capacitación'))
  await user.click(await screen.findByRole('button', { name: t('app.tree.actions', { name: 'Gestión' }) }))
  await user.click(await screen.findByRole('menuitem', { name: t('app.delete') }))
  expect(childLevel.onDelete).toHaveBeenCalledWith(CHILDREN.c1[1])
})

it('says when there is nothing yet', async () => {
  renderApp(
    <CatalogTree
      parents={[]}
      childrenOf={() => []}
      addParentLabel="Nueva categoría"
      addChildLabel={() => 'x'}
      onAddParent={vi.fn()}
      onAddChild={vi.fn()}
      parentLevel={{ onRename: vi.fn(), onDelete: vi.fn() }}
      childLevel={{ onRename: vi.fn(), onDelete: vi.fn() }}
    />,
    { me: makeMe() },
  )

  expect(await screen.findByText(t('app.list.empty'))).toBeInTheDocument()
})
