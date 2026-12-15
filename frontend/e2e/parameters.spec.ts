import { expect, test } from '@playwright/test'

import { goTo, login } from './helpers.ts'

// One story: each step needs the one before.
test.describe.configure({ mode: 'serial' })

const SECTOR = 'Sector de prueba (e2e)'

test('an administrator adds a sector, sees how many actors use it and removes it', async ({
  page,
}) => {
  await login(page, 'admin@noetinger.test')
  await goTo(page, 'Producción')
  await page.getByRole('tab', { name: 'Parámetros' }).click()

  // The lists are in the first tab, each saying what it is for.
  await expect(page.getByText(/El rubro al que pertenece cada actor/)).toBeVisible()
  const field = page.getByRole('textbox', { name: 'Nuevo sector' })
  await field.fill(SECTOR)
  await field.press('Enter')
  const added = page.getByRole('listitem').filter({ hasText: SECTOR })
  await expect(added).toBeVisible()
  await expect(added.getByText('0', { exact: true })).toBeVisible()

  // A sector some actor belongs to cannot be removed: its button is off and says why.
  const used = page.getByRole('listitem').filter({ hasText: 'Alimentos' })
  await expect(used.getByRole('button', { name: 'Eliminar Alimentos' })).toBeDisabled()

  await added.getByRole('button', { name: `Eliminar ${SECTOR}` }).click()
  await expect(added).toHaveCount(0)
})

test('the targets of two indicators are saved with one button', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  await goTo(page, 'Producción')
  await page.getByRole('tab', { name: 'Parámetros' }).click()
  await page.getByRole('tab', { name: 'Metas' }).click()

  const year = new Date().getFullYear()
  const first = page.getByRole('spinbutton', { name: new RegExp(`^Meta ${year} de`) }).nth(0)
  const second = page.getByRole('spinbutton', { name: new RegExp(`^Meta ${year} de`) }).nth(1)
  await first.fill('21')
  await second.fill('22')
  await expect(page.getByText('2 metas modificadas sin guardar')).toBeVisible()

  await page.getByRole('button', { name: 'Guardar metas' }).click()
  await expect(page.getByRole('button', { name: 'Guardar metas' })).toHaveCount(0)
  await expect(first).toHaveValue('21')
  await expect(second).toHaveValue('22')
})

test('the title and the sections of a dashboard stay under the header while scrolling', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 500 })
  await login(page, 'admin@noetinger.test')
  await goTo(page, 'Proyectos')
  await page.getByRole('tab', { name: 'Proyectos', exact: true }).click()
  await page.evaluate('window.scrollTo(0, document.body.scrollHeight)')

  const title = page.getByRole('heading', { level: 2, name: 'Proyectos' })
  await expect(title).toBeInViewport()
  await expect(page.getByRole('tab', { name: 'Parámetros' })).toBeInViewport()
})
