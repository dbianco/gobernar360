import { expect, type Page, test } from '@playwright/test'

import { choosePerson, goTo, login, logout } from './helpers.ts'

const OBJECTIVE = 'Digitalizar los trámites municipales'

test.describe.configure({ mode: 'serial' })

async function openPlan(page: Page) {
  await goTo(page, 'Proyectos')
  await page.getByRole('tab', { name: 'Plan de gobierno' }).click()
  await expect(page.getByRole('region', { name: 'Avance del plan' })).toBeVisible()
}

async function openObjective(page: Page) {
  await openPlan(page)
  await page.getByRole('link', { name: OBJECTIVE }).click()
  await expect(page.getByRole('heading', { name: OBJECTIVE })).toBeVisible()
}

/** The numbers of a column, without those that have none. */
async function column(page: Page, table: string, position: number): Promise<number[]> {
  const cells = page.getByRole('table', { name: table }).locator(`tbody td:nth-child(${position})`)
  await expect(cells.first()).toBeVisible()
  return (await cells.allInnerTexts()).filter((text) => /\d/.test(text)).map((text) => parseInt(text))
}

/** The large figure of the objective. */
const shown = async (page: Page) =>
  parseInt(await page.getByText(/^\d+ %$/).first().innerText())

async function byHand(page: Page): Promise<number> {
  const parts = [...(await column(page, 'Proyectos', 3)), ...(await column(page, 'Indicadores', 5))]
  expect(parts.length).toBeGreaterThan(3)
  return Math.round(parts.reduce((sum, part) => sum + part, 0) / parts.length)
}

test('an objective is the average of what measures it, and changes with a project', async ({
  page,
}) => {
  test.slow()
  await login(page, 'admin@noetinger.test')
  await openObjective(page)
  expect(await shown(page)).toBe(await byHand(page))

  // Finishing one of its projects, and leaving it as it was.
  const before = await shown(page)
  const unfinished = page
    .getByRole('table', { name: 'Proyectos' })
    .getByRole('row')
    .filter({ hasNotText: '100 %' })
    .getByRole('link')
    .first()
  const name = await unfinished.innerText()
  await unfinished.click()
  const status = async (value: string) => {
    await expect(page.getByRole('heading', { name })).toBeVisible()
    await page.getByRole('button', { name: 'Editar', exact: true }).first().click()
    const form = page.getByRole('dialog')
    const field = form.getByLabel('Estado')
    const old = await field.inputValue()
    await field.selectOption(value)
    await form.getByRole('button', { name: 'Guardar' }).click()
    await expect(form).toBeHidden()
    return old
  }
  const old = await status('finished')
  await page.getByRole('link', { name: OBJECTIVE }).click()
  await expect(
    page.getByRole('row', { name: new RegExp(name) }).getByText('100 %'),
  ).toBeVisible()
  expect(await shown(page)).toBeGreaterThan(before)
  expect(await shown(page)).toBe(await byHand(page))
  await page.getByRole('link', { name }).click()
  await status(old)
})

test('an administrator measures it with an indicator of another dashboard', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  await openObjective(page)
  await page.getByRole('button', { name: 'Agregar indicador de un tablero' }).click()
  const dialog = page.getByRole('dialog')
  await dialog
    .getByLabel('Indicador')
    .selectOption({ label: 'Conformes con la limpieza y la recolección' })
  await dialog.getByRole('button', { name: 'Agregar' }).click()
  await expect(dialog).toBeHidden()
  const row = page.getByRole('row', { name: /Conformes con la limpieza/ })
  await expect(row).toContainText('Encuestas')
  expect(await shown(page)).toBe(await byHand(page))

  await row.getByRole('button', { name: /^Quitar/ }).click()
  await expect(row).toHaveCount(0)
})

test('a commitment can be about an objective', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  await goTo(page, 'Compromisos')
  await page.getByRole('button', { name: 'Nuevo compromiso' }).click()
  const form = page.getByRole('dialog')
  await form.getByLabel('Qué hay que hacer').fill('Definir los trámites que faltan')
  await choosePerson(
    page,
    form.getByRole('combobox', { name: 'Responsable' }),
    'carla',
    'Carla Carga',
  )
  await form.getByLabel('Fecha comprometida').fill('15/01/2030')
  await form.getByLabel('Vinculado a').selectOption({ label: 'Proyectos: objetivo del plan' })
  await form.getByRole('combobox', { name: 'Cuál' }).fill('Digitalizar')
  await page.getByRole('option', { name: OBJECTIVE }).click()
  await form.getByRole('button', { name: 'Guardar' }).click()
  await expect(form).toBeHidden()

  await openObjective(page)
  await expect(page.getByRole('region', { name: 'Compromisos' })).toContainText(
    'Definir los trámites que faltan',
  )
})

test('the plan is on the public page only while the municipality shows it', async ({ page }) => {
  test.slow()
  const plan = page.getByRole('region', { name: 'Plan de gobierno' })
  const lights = page.getByRole('region', { name: 'Estado de los tableros' })
  await page.goto('/p/noetinger')
  await expect(lights).toBeVisible()
  await expect(plan).toHaveCount(0)

  await login(page, 'admin@noetinger.test')
  await openPlan(page)
  const progress = await page.getByRole('region', { name: 'Avance del plan' }).innerText()
  await page.getByRole('link', { name: 'Mostrar el plan en la página pública' }).click()
  const toggle = page.getByRole('checkbox', { name: /Publicar Plan de gobierno: Gestión/ })
  await expect(toggle).not.toBeChecked()
  await toggle.click()
  await expect(toggle).toBeChecked()
  await logout(page)

  await page.goto('/p/noetinger')
  await expect(plan).toContainText(/(\d+ %)/.exec(progress)![1])
  const objective = plan.getByRole('article', { name: OBJECTIVE })
  await objective.getByText('Ver con qué se mide').click()
  await expect(objective.getByText('Trámites disponibles en línea', { exact: false })).toBeVisible()

  await login(page, 'admin@noetinger.test')
  await page.goto('/admin/publication')
  await toggle.click()
  await expect(toggle).not.toBeChecked()
  await page.goto('/p/noetinger')
  await expect(lights).toBeVisible()
  await expect(plan).toHaveCount(0)
})

test('the home page says how the plan is going and leads to each axis', async ({ page }) => {
  await login(page, 'lectura@noetinger.test')
  const block = page.getByRole('region', { name: 'Plan de gobierno' })
  const total = /(\d+ %)/.exec(await block.locator('[data-indicator]').innerText())![1]
  await block.getByRole('link', { name: 'Modernización del Estado' }).click()
  await expect(page.getByRole('region', { name: 'Avance del plan' })).toContainText(total)
  await expect(page.getByRole('region', { name: 'Modernización del Estado' })).toBeInViewport()
})

test('whoever only reads sees the plan and changes nothing', async ({ page }) => {
  await login(page, 'lectura@noetinger.test')
  await openObjective(page)
  await expect(page.getByRole('button', { name: 'Editar' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Agregar indicador de un tablero' })).toHaveCount(0)
})
