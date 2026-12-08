import { expect, test } from '@playwright/test'

import { accountMenu, allowCidi, beAtCidi, goTo, login, logout, openAccount, PASSWORD } from './helpers.ts'

// Signing in with the fake CiDi (backend: platform/cidi/fake_identity.py).

test.describe.configure({ mode: 'serial' })

const headers = { 'X-Requested-With': 'gobernar360' }

test('an administrator lets the team and the residents in once the municipality adhered', async ({
  page,
}) => {
  // It adheres, and lets nobody in yet.
  await allowCidi(page, false, false)
  await login(page, 'admin@noetinger.test')
  await goTo(page, 'Configuración')
  await page.getByRole('tab', { name: 'CiDi' }).click()
  const staff = page.getByRole('switch', { name: /Permitir que el equipo ingrese con CiDi/ })
  await staff.click()
  await expect(staff).toBeChecked()
  const residents = page.getByRole('switch', { name: /Permitir que los vecinos ingresen con CiDi/ })
  await residents.click()
  await expect(residents).toBeChecked()

  // Off, nobody is let in, and what was chosen is there when it is on again.
  const uses = page.getByRole('switch', { name: /Usar CiDi en este municipio/ })
  await uses.click()
  await page.getByRole('dialog').getByRole('button', { name: 'Dejar de usar CiDi' }).click()
  await expect(staff).toHaveCount(0)
  expect(await (await page.request.get('/api/auth/cidi')).json()).toEqual({ enabled: false })
  expect((await page.request.get('/api/cidi/residents/noetinger')).status()).toBe(404)
  await uses.click()
  await expect(staff).toBeChecked()
  await expect(residents).toBeChecked()
})

test('a member links their CiDi account and signs in with it', async ({ page }) => {
  test.slow()
  await page.goto('/login')
  await page.getByRole('link', { name: 'Ingresar con CiDi' }).click()
  await beAtCidi(page, 'Leo')
  await expect(page.getByText('Ninguna cuenta activa tiene vinculado ese CiDi')).toBeVisible()

  await login(page, 'lectura@noetinger.test')
  await openAccount(page)
  const panel = page.getByRole('region', { name: 'Ingresar con CiDi' })
  await panel.getByLabel('Contraseña actual').fill(PASSWORD)
  await panel.getByRole('button', { name: 'Vincular mi cuenta de CiDi' }).click()
  await beAtCidi(page, 'Leo')
  await expect(panel.getByText('Listo: ya podés ingresar con CiDi.')).toBeVisible()
  await logout(page)

  await page.getByRole('link', { name: 'Ingresar con CiDi' }).click()
  await beAtCidi(page, 'Leo')
  await expect(accountMenu(page)).toBeVisible()
  await expect(page.getByRole('banner').getByText('Leo Lectura')).toBeVisible()

  await openAccount(page)
  await panel.getByRole('button', { name: 'Desvincular' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Desvincular' }).click()
  // It was what they were signed in with.
  await expect(page.getByRole('heading', { name: 'Ingresar a la plataforma' })).toBeVisible()
})

test('an administrator needs their identity verified', async ({ page }) => {
  test.slow()
  await login(page, 'admin@noetinger.test')
  await openAccount(page)
  const panel = page.getByRole('region', { name: 'Ingresar con CiDi' })
  await panel.getByLabel('Contraseña actual').fill(PASSWORD)
  await panel.getByRole('button', { name: 'Vincular mi cuenta de CiDi' }).click()
  // Level 1.
  await beAtCidi(page, 'Carla')
  await expect(panel.getByText('Listo: ya podés ingresar con CiDi.')).toBeVisible()
  await logout(page)
  await page.getByRole('link', { name: 'Ingresar con CiDi' }).click()
  await beAtCidi(page, 'Carla')
  await expect(page.getByText('necesita una cuenta de CiDi de nivel 2')).toBeVisible()

  await login(page, 'admin@noetinger.test')
  await page.request.delete('/api/auth/cidi/link', { headers })
})

test('a resident signs in at the public page, and is nobody to the staff', async ({ page }) => {
  await page.goto('/p/noetinger')
  await page.getByRole('link', { name: 'Ingresar con CiDi' }).click()
  await page.getByRole('link', { name: 'Ingresar con CiDi' }).click()
  await page.getByRole('link', { name: 'Volver sin ingresar' }).click()
  await expect(page.getByText('Volviste sin ingresar a CiDi.')).toBeVisible()

  await page.getByRole('link', { name: 'Ingresar con CiDi' }).click()
  await beAtCidi(page, 'Vecina')
  await expect(page.getByText('Tu identidad está verificada (nivel 2).')).toBeVisible()
  expect((await page.request.get('/api/auth/me')).status()).toBe(401)
  expect((await page.request.get('/api/overview')).status()).toBe(401)

  await page.getByRole('button', { name: 'Cerrar sesión' }).click()
  await expect(page.getByRole('link', { name: 'Ingresar con CiDi' })).toBeVisible()
})
