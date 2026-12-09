import { expect, test } from '@playwright/test'

import { goTo, login, sidebar } from './helpers.ts'

const REASON = 'Cambio de gestión: se revisa el convenio.'

test('a suspended municipality stops its signed-in admin at the next click, and resuming brings them back', async ({
  browser,
}) => {
  // The commune's administrator is already working in one browser.
  const adminContext = await browser.newContext()
  const admin = await adminContext.newPage()
  await login(admin, 'admin@comuna-demo.test')
  await goTo(admin, 'Proyectos')
  await expect(admin.getByRole('heading', { name: 'Proyectos', level: 2 })).toBeVisible()

  // The operator suspends it from another one.
  const operatorContext = await browser.newContext()
  const operator = await operatorContext.newPage()
  await login(operator, 'operador@gobernar360.test')
  await operator.getByRole('link', { name: 'Configurar Comuna Demo' }).click()
  await operator.getByRole('button', { name: 'Suspender municipio' }).click()
  const dialog = operator.getByRole('dialog')
  await dialog.getByRole('textbox', { name: 'Motivo' }).fill(REASON)
  await dialog.getByRole('button', { name: 'Suspender municipio' }).click()
  await expect(operator.getByText(`Motivo: ${REASON}`)).toBeVisible()
  await expect(operator.getByText('Desde el', { exact: false })).toContainText(
    'Operador de la plataforma',
  )
  await operator.getByRole('link', { name: '← Municipios' }).click()
  await expect(operator.getByRole('row', { name: /Comuna Demo/ })).toContainText('Suspendido')

  // The admin's next click says so, and nothing of the commune stays on screen.
  await goTo(admin, 'Resumen general')
  await expect(admin.getByRole('heading', { name: 'Comuna Demo está suspendido' })).toBeVisible()
  await expect(sidebar(admin).getByRole('link', { name: 'Proyectos', includeHidden: true })).toHaveCount(0)
  const refused = await admin.request.get('/api/overview')
  expect(refused.status()).toBe(403)
  expect((await refused.json()).error.code).toBe('municipality_suspended')

  // Resuming restores everything as it was, in the same session.
  await operator.getByRole('link', { name: 'Configurar Comuna Demo' }).click()
  await operator.getByRole('button', { name: 'Reanudar municipio' }).click()
  await expect(operator.getByText('Activo: sus usuarios pueden trabajar.')).toBeVisible()

  await admin.getByRole('button', { name: 'Volver a intentar' }).click()
  await goTo(admin, 'Proyectos')
  await expect(admin.getByRole('heading', { name: 'Proyectos', level: 2 })).toBeVisible()
  expect((await admin.request.get('/api/overview')).status()).toBe(200)

  await adminContext.close()
  await operatorContext.close()
})

test('the operator takes a complete copy of a municipality and then deletes it', async ({
  page,
}) => {
  const name = 'Municipio de Paso'
  await login(page, 'operador@gobernar360.test')
  const created = await page.request.post('/api/platform/municipalities', {
    headers: { 'X-Requested-With': 'gobernar360' },
    data: { name, slug: 'municipio-de-paso', kind: 'commune' },
  })
  expect(created.status()).toBe(201)
  await page.reload()
  await page.getByRole('link', { name: `Configurar ${name}` }).click()
  const remove = page.getByRole('button', { name: 'Eliminar municipio' })
  await expect(remove).toBeDisabled()

  await page.getByRole('button', { name: 'Suspender municipio' }).click()
  const asking = page.getByRole('dialog')
  await asking.getByRole('textbox', { name: 'Motivo' }).fill('Se muda a su propia instalación.')
  await asking.getByRole('button', { name: 'Suspender municipio' }).click()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Descargar copia completa' }).click()
  expect((await download).suggestedFilename()).toMatch(
    /^municipio-de-paso-\d{4}-\d{2}-\d{2}\.zip$/,
  )

  await remove.click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('textbox', { name: `Para confirmar, escribí ${name}` }).fill(name)
  await dialog.getByRole('button', { name: 'Eliminar municipio' }).click()

  await expect(page.getByRole('heading', { name: 'Municipios de la plataforma' })).toBeVisible()
  await expect(page.getByRole('row', { name: new RegExp(name) })).toHaveCount(0)
})
