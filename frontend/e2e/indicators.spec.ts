import { expect, type Page, test } from '@playwright/test'

import { goTo, login, logout, openUsers, tile } from './helpers.ts'

const headline = (page: Page) => page.getByRole('region', { name: 'Indicadores clave' })
const headlineCard = (page: Page, label: string) =>
  headline(page).locator('[data-indicator]').filter({ hasText: label })
const combined = (page: Page) => page.getByRole('region', { name: 'Indicadores combinados' })

async function openProjects(page: Page) {
  await goTo(page, 'Proyectos')
  await expect(headline(page)).toBeVisible()
}

async function setSofiasSocialAccess(page: Page, level: 'Lectura' | 'Sin acceso') {
  await openUsers(page)
  const access = page.getByRole('combobox', { name: 'Social: Sofía Sin Acceso' })
  await access.selectOption({ label: level })
  await expect(access).toHaveValue(level === 'Lectura' ? 'viewer' : '')
}

test('every headline card of the projects summary shows its evolution', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  await openProjects(page)

  const cards = headline(page).locator('[data-indicator]')
  await expect(cards).toHaveCount(7)
  for (const card of await cards.all()) {
    await expect(card).toContainText('mes anterior')
    await expect(card.getByRole('img', { name: /en los últimos 12 meses/ })).toBeVisible()
  }
  // The month's numbers sit under each light of the status strip.
  const strip = page.getByRole('region', { name: 'Estado mensual' })
  await strip.getByRole('button', { name: 'Ver valores mes a mes' }).click()
  await expect(strip.getByRole('row', { name: /Proyectos retrasados/ })).toBeVisible()

  await headline(page)
    .getByRole('button', { name: 'Ver la evolución de Proyectos retrasados' })
    .click()
  const detail = page.getByRole('dialog', { name: 'Proyectos retrasados' })
  // The series and its target line.
  await expect(detail.locator('.recharts-line')).toHaveCount(2)
  await detail.getByRole('button', { name: 'Ver como tabla' }).click()
  await expect(detail.getByRole('row')).toHaveCount(13)
  await expect(detail.getByRole('columnheader', { name: 'Meta' })).toBeVisible()
})

test('a target below the current number of delayed projects is missed', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  await openProjects(page)
  const delayed = headlineCard(page, 'Proyectos retrasados')
  // The demo's target is met.
  await expect(delayed).toContainText('En meta')
  const current = Number(await delayed.locator('p').nth(1).innerText())
  expect(current).toBeGreaterThan(0)

  await page.getByRole('tab', { name: 'Parámetros' }).click()
  await page.getByRole('tab', { name: 'Metas' }).click()
  const year = new Date().getFullYear()
  const row = page.getByRole('row', { name: /Proyectos retrasados/ })
  await row.getByRole('spinbutton', { name: `Meta ${year} de Proyectos retrasados` }).fill(
    String(current - 1),
  )
  await page.getByRole('button', { name: 'Guardar metas' }).click()
  await expect(page.getByRole('button', { name: 'Guardar metas' })).toHaveCount(0)

  await page.getByRole('tab', { name: 'Resumen' }).click()
  await expect(delayed).toContainText('Fuera de meta')
  await expect(delayed).toContainText(`1 por encima de la meta de ${current - 1}`)
})

test('combined indicators are shown only to members who see both dashboards', async ({
  page,
}) => {
  await login(page, 'admin@noetinger.test')
  await expect(combined(page).locator('[data-indicator]')).toHaveCount(2)
  await expect(combined(page)).toContainText('Trámites en línea por actor económico')
  await expect(combined(page)).toContainText('Prestaciones sociales del año por proyecto activo')
  await setSofiasSocialAccess(page, 'Lectura')
  await logout(page)

  try {
    await login(page, 'sinacceso@noetinger.test')
    await expect(tile(page, 'Social')).toContainText('Prestaciones del año')
    await expect(combined(page)).toHaveCount(0)
    const response = await page.request.get('/api/overview/combined')
    expect(await response.json()).toEqual([])
    await logout(page)
  } finally {
    // Later specs expect this member without any dashboard.
    await login(page, 'admin@noetinger.test')
    await setSofiasSocialAccess(page, 'Sin acceso')
  }
})

test('the overview has the dashboards in the groups of the menu', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  const area = (name: string) => page.getByRole('region', { name, exact: true })

  await expect(area('Gestión').getByRole('link')).toHaveCount(2)
  await expect(area('Economía').getByRole('link', { name: /^Presupuesto/ })).toBeVisible()
  await expect(area('Territorio').getByRole('link', { name: /^Desarrollo productivo/ })).toBeVisible()
  // The first thing is what one owes and is late.
  await page.getByRole('link', { name: 'Ver compromiso' }).click()
  await expect(page.getByText('Certificar la segunda etapa de la pavimentación')).toBeVisible()
})
