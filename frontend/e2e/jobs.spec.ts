import { expect, type Page, test } from '@playwright/test'

import { goTo, login, logout } from './helpers.ts'

const TITLE = 'Maestro heladero'
const DNI = '44123987'

test.describe.configure({ mode: 'serial' })

async function openOffers(page: Page, email: string) {
  await login(page, email)
  await goTo(page, 'Empleo')
  await page.getByRole('tab', { name: 'Ofertas' }).click()
}

test('an offer is loaded, somebody applies and is hired', async ({ page }) => {
  test.slow()
  await openOffers(page, 'carga@noetinger.test')
  await page.getByRole('button', { name: 'Nueva oferta' }).click()
  const form = page.getByRole('dialog')
  await form.getByRole('combobox', { name: 'Empleador' }).fill('espiga')
  await page.getByRole('option', { name: /Panadería La Espiga/ }).click()
  await form.getByRole('textbox', { name: /^Puesto/ }).fill(TITLE)
  await form.getByLabel('Qué se pide').fill('Temporada de verano.')
  await form.getByRole('button', { name: 'Guardar' }).click()
  await expect(page.getByRole('heading', { name: TITLE })).toBeVisible()

  await page.getByRole('button', { name: 'Sumar una persona' }).click()
  await page.getByRole('button', { name: 'Cargar persona nueva' }).click()
  const person = page.getByRole('dialog')
  await person.getByLabel('DNI').fill(DNI)
  await person.getByRole('textbox', { name: 'Nombre' }).fill('Valeria')
  await person.getByRole('textbox', { name: 'Apellido' }).fill('Montes')
  await person.getByLabel('Perfil').fill('Heladería artesanal.')
  await person.getByRole('button', { name: 'Guardar' }).click()
  await expect(person).toBeHidden()

  const applied = page.getByRole('table', { name: 'Quiénes se postularon' })
  await expect(applied.getByRole('link', { name: 'Montes, Valeria' })).toBeVisible()
  await applied.getByLabel('Estado de Montes, Valeria').selectOption({ label: 'Contratada' })
  await expect(page.getByText('1 de 1 cubierto')).toBeVisible()
})

test('a viewer sees how many applied and nobody who did', async ({ page }) => {
  await openOffers(page, 'lectura@noetinger.test')
  await expect(page.getByRole('tab', { name: 'Personas' })).toHaveCount(0)
  await page.getByRole('link', { name: TITLE }).click()
  await expect(page.getByText('Se postuló 1 persona. Convocadas: 0. Contratadas: 1.')).toBeVisible()
  await expect(page.getByText('Montes')).toHaveCount(0)
  const id = page.url().split('/').pop()
  const refused = await page.request.get(`/api/dashboards/jobs/offers/${id}/applications`)
  expect(refused.status()).toBe(403)
})

test('residents read the offers an administrator chose, and nothing of who applied', async ({ page }) => {
  test.slow()
  await login(page, 'admin@noetinger.test')
  await goTo(page, 'Página pública')
  const shown = page.getByRole('checkbox', { name: new RegExp(TITLE) })
  if ((await shown.count()) === 0 || !(await shown.isEnabled())) {
    await page.getByRole('switch', { name: /Empleo/ }).first().click()
  }
  await shown.click()
  await expect(shown).toBeChecked()
  await logout(page)

  await page.goto('/p/noetinger')
  const offer = page.getByRole('article', { name: TITLE })
  await expect(offer).toContainText('Panadería La Espiga')
  await expect(offer).toContainText('Temporada de verano.')
  await expect(page.getByText('Acercate a la Oficina de Empleo')).toBeVisible()
  await expect(page.getByText('Montes')).toHaveCount(0)

  await openOffers(page, 'carga@noetinger.test')
  await page.getByRole('link', { name: TITLE }).click()
  await page.getByRole('button', { name: 'Marcar como cubierta' }).click()
  await expect(page.getByRole('button', { name: 'Volver a abrir' })).toBeVisible()
  await page.goto('/p/noetinger')
  await expect(page.getByRole('article', { name: TITLE })).toHaveCount(0)
})
