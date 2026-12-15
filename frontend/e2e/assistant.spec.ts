import { expect, test } from '@playwright/test'

import { goTo, login, logout } from './helpers.ts'

const ANSWER = 'Respuesta de prueba.'

test.describe.configure({ mode: 'serial' })

test('the operator loads the token of the provider and lets Noetinger use it', async ({ page }) => {
  await login(page, 'operador@gobernar360.test')
  await goTo(page, 'Plataforma')

  const installation = page.locator('form').filter({ has: page.getByLabel('Token del proveedor') })
  await installation.getByLabel('Token del proveedor').fill('sk-e2e-token')
  await installation.getByRole('button', { name: 'Guardar' }).click()
  await expect(installation.getByText('Cambios guardados.')).toBeVisible()
  // It is not shown again, only that there is one.
  await expect(installation.getByLabel('Token del proveedor')).toHaveValue('')
  await expect(installation.getByLabel('Token del proveedor')).toHaveAttribute(
    'placeholder',
    'Cargado',
  )

  await page.getByRole('link', { name: 'Noetinger' }).first().click()
  await expect(page.getByRole('switch', { name: 'Permitir el asistente' })).toBeChecked()
})

test('the administrator turns it on and writes what it should keep in mind', async ({ page }) => {
  await login(page, 'admin@noetinger.test')
  await goTo(page, 'Configuración')
  await page.getByRole('tab', { name: 'Asistente IA' }).click()

  await page.getByRole('switch', { name: 'Activar el asistente de IA' }).click({ force: true })
  await page.getByRole('textbox', { name: /Prompt del municipio/ }).fill('Prestá atención a obras.')
  await page.getByRole('button', { name: 'Guardar' }).click()

  await expect(page.getByText('Cambios guardados.')).toBeVisible()
})

test('a member reads the diagnosis, asks for another and asks a question', async ({ page }) => {
  await login(page, 'lectura@noetinger.test')
  await goTo(page, 'Asistente IA')

  await page.getByRole('button', { name: 'Generar informe de hoy' }).click()
  await expect(page.getByText(ANSWER)).toBeVisible()
  await expect(page.getByText(/te quedan 3 de 3 regeneraciones/)).toBeVisible()
  await expect(page.getByText(/Se envía a un proveedor externo de IA/)).toBeVisible()

  await page.getByRole('button', { name: 'Regenerar informe IA' }).click()
  await expect(page.getByText(/te quedan 2 de 3 regeneraciones/)).toBeVisible()

  // The chat folds away and opens again.
  const question = page.getByRole('textbox', { name: 'Tu pregunta' })
  await page.getByRole('button', { name: 'Ocultar el chat' }).click()
  await expect(question).toHaveCount(0)
  await page.getByRole('button', { name: 'Mostrar el chat' }).click()
  await question.fill('¿Qué cambió este mes?')
  await question.press('Enter')

  // The diagnosis and the answer are the fake's only text.
  await expect(page.getByText(ANSWER)).toHaveCount(2)
  await expect(page.getByRole('paragraph').filter({ hasText: '¿Qué cambió este mes?' })).toBeVisible()
  await expect(question).toHaveValue('')
  await logout(page)
})

test('a member who cannot open any dashboard has no assistant in the menu', async ({ page }) => {
  await login(page, 'sinacceso@noetinger.test')

  await expect(page.getByRole('link', { name: 'Resumen general', exact: true })).toBeVisible()
  await expect(
    page.getByRole('link', { name: 'Asistente IA', exact: true, includeHidden: true }),
  ).toHaveCount(0)
})
