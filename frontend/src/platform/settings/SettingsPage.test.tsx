import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'

import App from '../../App'
import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { MAP_SETTINGS } from './testData'
import type { EmailTemplate, MunicipalitySettings } from './types'
import { answerConfirm } from '../../test/confirm'

const SETTINGS: MunicipalitySettings = {
  notification_emails: ['jefa@noetinger.test'],
  digest_emails: [],
  cidi_enabled: true,
  cidi_staff_enabled: false,
  cidi_residents_enabled: false,
  cidi_sign_in_available: true,
  sso_enabled: false,
  sso_available: true,
  ...MAP_SETTINGS,
}

const INVITATION: EmailTemplate = {
  key: 'invitation',
  subject: 'Te dieron acceso a {{municipality}}',
  html: '<p>Hola, {{name}}: <a href="{{link}}">elegí tu contraseña</a></p>',
  customized: false,
  variables: ['name', 'inviter', 'municipality', 'link', 'expires'],
  required: ['link'],
}
const RESET: EmailTemplate = {
  key: 'password_reset',
  subject: 'Elegí una contraseña nueva',
  html: '<p>{{link}}</p>',
  customized: true,
  variables: ['name', 'link', 'expires'],
  required: ['link'],
}

afterEach(() => vi.restoreAllMocks())

function renderSettings(settings = SETTINGS, templates = [INVITATION, RESET], tab = '') {
  mockApi('get', '/admin/settings', settings)
  mockApi('get', '/admin/email-templates', templates)
  return renderApp(<App />, { me: makeMe({ isAdmin: true }), route: `/admin/settings${tab}` })
}

const renderAccess = (settings = SETTINGS) => renderSettings(settings, undefined, '/access')
const tab = (key: string) => screen.getByRole('tab', { name: t(`settings.tabs.${key}`) })
const heading = (key: string) => screen.queryByRole('heading', { name: t(`settings.${key}.title`) })

it('has the users of the municipality in a tab', async () => {
  mockApi('get', '/overview', [])
  mockApi('get', '/admin/users', { items: [], total: 0 })
  mockApi('get', '/admin/dashboards', [])
  renderSettings()
  const user = userEvent.setup()

  expect(await screen.findByRole('heading', { name: t('settings.title') })).toBeInTheDocument()
  await user.click(screen.getByRole('tab', { name: t('settings.tabs.users') }))

  expect(await screen.findByRole('heading', { name: t('users.title') })).toBeInTheDocument()
})

it('is not reachable for members who are not administrators', async () => {
  mockApi('get', '/overview', [])
  renderApp(<App />, { me: makeMe({ isAdmin: false }), route: '/admin/settings' })

  expect(await screen.findByRole('heading', { name: t('overview.title') })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: t('settings.title') })).toBeNull()
})

it('saves the list of recipients typed with commas', async () => {
  const requests = mockApi('put', '/admin/settings', {
    ...SETTINGS,
    notification_emails: ['jefa@noetinger.test', 'prensa@example.test'],
  })
  renderSettings()
  const user = userEvent.setup()

  const field = await screen.findByLabelText(t('settings.recipients.label'))
  expect(field).toHaveValue('jefa@noetinger.test')
  await user.clear(field)
  await user.type(field, 'jefa@noetinger.test,  prensa@example.test ,')
  await user.click(screen.getByRole('button', { name: t('settings.recipients.save') }))

  expect(await screen.findByText(t('settings.saved'))).toBeInTheDocument()
  expect(requests[0].body).toEqual({
    notification_emails: ['jefa@noetinger.test', 'prensa@example.test'],
    sso_enabled: false,
  })
  expect(field).toHaveValue('jefa@noetinger.test, prensa@example.test')
})

it('points out malformed addresses without saving', async () => {
  const requests = mockApi('put', '/admin/settings', SETTINGS)
  renderSettings()
  const user = userEvent.setup()

  const field = await screen.findByLabelText(t('settings.recipients.label'))
  await user.type(field, ', no-es-un-email')
  await user.click(screen.getByRole('button', { name: t('settings.recipients.save') }))

  expect(
    await screen.findByText(t('settings.recipients.invalid', { emails: 'no-es-un-email' })),
  ).toBeInTheDocument()
  expect(requests).toHaveLength(0)
})

it('saves who receives the weekly digest', async () => {
  const requests = mockApi('put', '/admin/settings/digest', {
    ...SETTINGS,
    digest_emails: ['intendencia@noetinger.test'],
  })
  renderSettings()
  const user = userEvent.setup()

  const field = await screen.findByLabelText(t('settings.digest.label'))
  expect(field).toHaveValue('')
  await user.type(field, 'Intendencia@noetinger.test, Intendencia@noetinger.test')
  await user.click(screen.getByRole('button', { name: t('settings.digest.save') }))

  expect(await screen.findByText(t('settings.saved'))).toBeInTheDocument()
  expect(requests[0].body).toEqual({
    digest_emails: ['Intendencia@noetinger.test', 'Intendencia@noetinger.test'],
  })
  // As they were kept.
  expect(field).toHaveValue('intendencia@noetinger.test')
})

it('says why the recipients of the digest could not be saved', async () => {
  mockApiError('put', '/admin/settings/digest', 500, 'generic')
  renderSettings()
  const user = userEvent.setup()

  await user.type(await screen.findByLabelText(t('settings.digest.label')), 'a@b.test')
  await user.click(screen.getByRole('button', { name: t('settings.digest.save') }))

  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('turns single sign-on on for the municipality', async () => {
  const requests = mockApi('put', '/admin/settings', { ...SETTINGS, sso_enabled: true })
  renderAccess()
  const user = userEvent.setup()

  const toggle = await screen.findByRole('switch', {
    name: (name) => name.startsWith(t('settings.sso.label')),
  })
  expect(toggle).not.toBeChecked()
  await user.click(toggle)

  await waitFor(() => expect(toggle).toBeChecked())
  expect(requests[0].body).toEqual({
    notification_emails: ['jefa@noetinger.test'],
    sso_enabled: true,
  })
})

const renderCidi = (settings = SETTINGS) => renderSettings(settings, undefined, '/cidi')
const cidiSwitch = (who: string) =>
  screen.findByRole('switch', {
    name: (name) => name.startsWith(t(`settings.cidi.signIn.${who}.label`)),
  })

it('lets members or residents sign in with CiDi, each apart', async () => {
  const requests = mockApi('put', '/admin/settings/cidi', { ...SETTINGS, cidi_staff_enabled: true })
  renderCidi()
  const user = userEvent.setup()
  const staff = await cidiSwitch('cidi_staff_enabled')
  expect(staff).not.toBeChecked()
  await user.click(staff)
  await waitFor(() => expect(staff).toBeChecked())
  await user.click(await cidiSwitch('cidi_residents_enabled'))
  await waitFor(() => expect(requests).toHaveLength(2))
  expect(requests.map((request) => request.body)).toEqual([
    { cidi_enabled: true, cidi_staff_enabled: true, cidi_residents_enabled: false },
    { cidi_enabled: true, cidi_staff_enabled: true, cidi_residents_enabled: true },
  ])
})

it('says that the municipality must adhere to CiDi first', async () => {
  mockApiError('put', '/admin/settings/cidi', 422, 'cidi_not_ready')
  renderCidi()
  const user = userEvent.setup()
  await user.click(await cidiSwitch('cidi_residents_enabled'))
  expect(await screen.findByText(t('errors.cidi_not_ready'))).toBeInTheDocument()
})

it('where CiDi cannot be used it can only be turned off', async () => {
  renderCidi({ ...SETTINGS, cidi_sign_in_available: false, cidi_residents_enabled: true })
  expect(await screen.findByText(t('settings.cidi.signIn.unavailable'))).toBeInTheDocument()
  expect(await cidiSwitch('cidi_staff_enabled')).toBeDisabled()
  expect(await cidiSwitch('cidi_residents_enabled')).toBeEnabled()
})

const useSwitch = () =>
  screen.findByRole('switch', { name: (name) => name.startsWith(t('settings.cidi.enabled')) })

it('shows nothing of CiDi but its switch while the municipality does not use it', async () => {
  const requests = mockApi('put', '/admin/settings/cidi', SETTINGS)
  renderCidi({ ...SETTINGS, cidi_enabled: false })
  const user = userEvent.setup()
  expect(await useSwitch()).not.toBeChecked()
  expect(heading('notices')).toBeNull()
  expect(heading('cidi.signIn')).toBeNull()
  await user.click(await useSwitch())
  expect(await screen.findByRole('heading', { name: t('settings.notices.connection') })).toBeVisible()
  expect(heading('cidi.signIn')).toBeVisible()
  expect(requests[0].body).toMatchObject({ cidi_enabled: true })
})

it('stops using CiDi only after confirming what that means', async () => {
  const requests = mockApi('put', '/admin/settings/cidi', { ...SETTINGS, cidi_enabled: false })
  renderCidi()
  // Whoever turns it off may have signed in with it.
  const profile = mockApi('get', '/auth/me', makeMe({ isAdmin: true }))
  const user = userEvent.setup()
  await user.click(await useSwitch())
  expect(await screen.findByText(t('settings.cidi.offConfirm'))).toBeInTheDocument()
  await answerConfirm(user, false)
  expect(requests).toHaveLength(0)
  await user.click(await useSwitch())
  await answerConfirm(user, true)
  await waitFor(() => expect(profile.length).toBeGreaterThan(0))
  await waitFor(() => expect(heading('cidi.signIn')).toBeNull())
  expect(requests).toHaveLength(1)
})

it('says why it could not be changed', async () => {
  mockApiError('put', '/admin/settings/cidi', 500, 'generic')
  renderCidi({ ...SETTINGS, cidi_enabled: false })
  const user = userEvent.setup()
  await user.click(await useSwitch())
  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('explains that single sign-on needs a provider the platform does not have', async () => {
  renderAccess({ ...SETTINGS, sso_available: false })

  expect(await screen.findByText(t('settings.sso.unavailable'))).toBeInTheDocument()
  expect(
    screen.getByRole('switch', { name: (name) => name.startsWith(t('settings.sso.label')) }),
  ).toBeDisabled()
})

it('shows each email with its text, and whether it is the default', async () => {
  renderSettings()
  const user = userEvent.setup()

  expect(
    await screen.findByLabelText(t('settings.templates.subject'), { exact: false }),
  ).toHaveValue(INVITATION.subject)
  expect(screen.getByText(t('settings.templates.default'))).toBeInTheDocument()
  expect(await screen.findByText('elegí tu contraseña')).toBeInTheDocument()

  await user.selectOptions(
    screen.getByRole('combobox', { name: t('settings.templates.choose') }),
    t('settings.templates.keys.password_reset.label'),
  )

  expect(
    await screen.findByLabelText(t('settings.templates.subject'), { exact: false }),
  ).toHaveValue(RESET.subject)
  expect(screen.getByText(t('settings.templates.customized'))).toBeInTheDocument()
})

it('inserts a variable in the subject and saves the text', async () => {
  const requests = mockApi('put', '/admin/email-templates/invitation', {
    ...INVITATION,
    subject: 'Hola {{name}}',
    customized: true,
  })
  renderSettings()
  const user = userEvent.setup()
  const save = () => screen.getByRole('button', { name: t('settings.templates.save') })

  const subject = await screen.findByLabelText(t('settings.templates.subject'), { exact: false })
  expect(save()).toBeDisabled()
  await user.clear(subject)
  await user.type(subject, 'Hola ')
  await user.click(
    screen.getByRole('button', {
      name: t('settings.templates.insertNamed', { name: t('settings.variables.name') }),
    }),
  )
  await waitFor(() => expect(subject).toHaveValue('Hola {{name}}'))
  await user.click(save())

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(requests[0].body).toEqual({ subject: 'Hola {{name}}', html: INVITATION.html })
})

it('says which required variable a text lost', async () => {
  mockApi(
    'put',
    '/admin/email-templates/invitation',
    {
      error: {
        code: 'template_missing_variable',
        message: 'The text lacks required variables.',
        details: [{ field: 'html', message: 'link' }],
      },
    },
    422,
  )
  renderSettings()
  const user = userEvent.setup()

  await user.type(
    await screen.findByLabelText(t('settings.templates.subject'), { exact: false }),
    '!',
  )
  await user.click(screen.getByRole('button', { name: t('settings.templates.save') }))

  expect(
    await screen.findByText(t('settings.templates.missingVariables', { variables: '{{link}}' })),
  ).toBeInTheDocument()
})

it('sends the administrator a test of the text being edited', async () => {
  const requests = mockApi('post', '/admin/email-templates/invitation/test', null, 204)
  renderSettings()
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: t('settings.templates.test') }))

  expect(
    await screen.findByText(t('settings.templates.testSent', { email: 'ana@noetinger.test' })),
  ).toBeInTheDocument()
  expect(requests[0].body).toEqual({ subject: INVITATION.subject, html: INVITATION.html })
})

it('goes back to the default text after confirming', async () => {
  const requests = mockApi('delete', '/admin/email-templates/password_reset', RESET)
  renderSettings(SETTINGS, [{ ...RESET }])
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: t('settings.templates.restore') }))
  const question = await answerConfirm(user, true, t('settings.templates.restore'))

  await waitFor(() => expect(requests).toHaveLength(1))
  expect(question).toContain(t('settings.templates.restoreConfirm'))
})

it('offers the formatting tools of the editor', async () => {
  renderSettings()

  const toolbar = await screen.findByRole('toolbar', { name: t('settings.editor.toolbar') })

  for (const tool of ['bold', 'italic', 'bulletList', 'link']) {
    expect(
      within(toolbar).getByRole('button', { name: t(`settings.editor.${tool}`) }),
    ).toBeInTheDocument()
  }
})

it('shows an error when the texts cannot be loaded', async () => {
  mockApi('get', '/admin/settings', SETTINGS)
  mockApiError('get', '/admin/email-templates', 500, 'generic')
  renderApp(<App />, { me: makeMe({ isAdmin: true }), route: '/admin/settings' })

  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

const MILESTONES: EmailTemplate = {
  key: 'milestone_overdue',
  subject: 'Hitos vencidos en {{municipality}}',
  html: '<p>Hola:</p>{{items}}',
  customized: false,
  variables: ['municipality', 'month', 'items', 'account_link'],
  required: ['items'],
}
const insertButton = (variable: string) =>
  screen.getByRole('button', {
    name: t('settings.templates.insertNamed', { name: t(`settings.variables.${variable}`) }),
  })

it('inserts a variable in the body by default, and saves it', async () => {
  const saved = mockApi('put', '/admin/email-templates/invitation', {
    ...INVITATION,
    customized: true,
  })
  renderSettings()
  const user = userEvent.setup()
  await screen.findByText('elegí tu contraseña')

  await user.click(insertButton('inviter'))
  expect(await screen.findByText(t('settings.templates.unsaved'))).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: t('settings.templates.save') }))

  await waitFor(() => expect(saved).toHaveLength(1))
  expect((saved[0].body as { html: string }).html).toContain('{{inviter}}')
  expect((saved[0].body as { subject: string }).subject).toBe(INVITATION.subject)
})

it('never puts the list of alerts in the subject', async () => {
  renderSettings(SETTINGS, [MILESTONES])
  const user = userEvent.setup()
  const subject = await screen.findByLabelText(t('settings.templates.subject'), { exact: false })

  await user.click(subject)
  await user.click(insertButton('items'))

  expect(subject).toHaveValue(MILESTONES.subject)
  expect(screen.getByText(t('settings.templates.requiredHint'))).toBeInTheDocument()
})

it('asks before leaving an email with unsaved changes', async () => {
  renderSettings()
  const user = userEvent.setup()
  const subject = await screen.findByLabelText(t('settings.templates.subject'), { exact: false })
  await user.type(subject, ' ya')
  const chooser = screen.getByRole('combobox', { name: t('settings.templates.choose') })

  await user.selectOptions(chooser, t('settings.templates.keys.password_reset.label'))
  await answerConfirm(user, false, t('settings.templates.discardTitle'))
  expect(subject).toHaveValue(`${INVITATION.subject} ya`)

  await user.selectOptions(chooser, t('settings.templates.keys.password_reset.label'))
  await answerConfirm(user, true, t('settings.templates.discardTitle'))
  expect(await screen.findByDisplayValue(RESET.subject)).toBeInTheDocument()
})

it('keeps the text when going back to the default is not confirmed', async () => {
  const restored = mockApi('delete', '/admin/email-templates/password_reset', RESET)
  renderSettings(SETTINGS, [{ ...RESET }])
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: t('settings.templates.restore') }))
  await answerConfirm(user, false, t('settings.templates.restore'))

  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(restored).toHaveLength(0)
})

it('shows other errors of saving or testing as they come', async () => {
  mockApiError('post', '/admin/email-templates/invitation/test', 500, 'generic')
  renderSettings()
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: t('settings.templates.test') }))

  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('says why the recipients could not be saved', async () => {
  mockApiError('put', '/admin/settings', 500, 'generic')
  renderSettings()
  const user = userEvent.setup()

  await screen.findByLabelText(t('settings.recipients.label'))
  await user.click(screen.getByRole('button', { name: t('settings.recipients.save') }))

  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
  expect(screen.queryByText(t('settings.saved'))).toBeNull()
})

it('says why single sign-on could not be changed, and leaves it as it was', async () => {
  mockApiError('put', '/admin/settings', 500, 'generic')
  renderAccess()
  const user = userEvent.setup()

  const toggle = await screen.findByRole('switch', {
    name: (name) => name.startsWith(t('settings.sso.label')),
  })
  await user.click(toggle)

  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
  expect(toggle).not.toBeChecked()
})

it('says why the settings cannot be loaded', async () => {
  mockApiError('get', '/admin/settings', 500, 'generic')
  mockApi('get', '/admin/email-templates', [INVITATION])
  renderApp(<App />, { me: makeMe({ isAdmin: true }), route: '/admin/settings' })

  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
})

it('lets the notice and the error of an email be closed', async () => {
  mockApi('post', '/admin/email-templates/invitation/test', null, 204)
  renderSettings()
  const user = userEvent.setup()
  const closeOf = (text: string) =>
    within(screen.getByText(text).closest('[role="alert"]') as HTMLElement).getByRole('button')

  await user.click(await screen.findByRole('button', { name: t('settings.templates.test') }))
  const notice = t('settings.templates.testSent', { email: 'ana@noetinger.test' })
  await screen.findByText(notice)
  await user.click(closeOf(notice))
  expect(screen.queryByText(notice)).toBeNull()

  mockApiError('post', '/admin/email-templates/invitation/test', 500, 'generic')
  await user.click(screen.getByRole('button', { name: t('settings.templates.test') }))
  await screen.findByText(t('errors.generic'))
  await user.click(closeOf(t('errors.generic')))
  expect(screen.queryByText(t('errors.generic'))).toBeNull()
})

it('names no variable when the server does not say which ones a text lacks', async () => {
  mockApi(
    'put',
    '/admin/email-templates/invitation',
    { error: { code: 'template_unknown_variable', message: 'Unknown variables.' } },
    422,
  )
  renderSettings()
  const user = userEvent.setup()

  await user.type(
    await screen.findByLabelText(t('settings.templates.subject'), { exact: false }),
    '!',
  )
  await user.click(screen.getByRole('button', { name: t('settings.templates.save') }))

  expect(
    await screen.findByText(t('settings.templates.unknownVariables', { variables: '' })),
  ).toBeInTheDocument()
})

it('stays on the email already shown when it is chosen again', async () => {
  renderSettings()
  const user = userEvent.setup()
  const subject = await screen.findByLabelText(t('settings.templates.subject'), { exact: false })
  await user.type(subject, ' ya')

  await user.selectOptions(
    screen.getByRole('combobox', { name: t('settings.templates.choose') }),
    t('settings.templates.keys.invitation.label'),
  )

  expect(screen.queryByRole('dialog')).toBeNull()
  expect(subject).toHaveValue(`${INVITATION.subject} ya`)
})

it('finishes saving when the server stores the text it already had', async () => {
  // The server tidies the subject (here, a trailing space), so nothing changes for it.
  const requests = mockApi('put', '/admin/email-templates/password_reset', RESET)
  renderSettings(SETTINGS, [RESET])
  const user = userEvent.setup()
  const save = () => screen.getByRole('button', { name: t('settings.templates.save') })

  const subject = await screen.findByLabelText(t('settings.templates.subject'), { exact: false })
  await user.type(subject, ' ')
  expect(screen.getByText(t('settings.templates.unsaved'))).toBeInTheDocument()
  await user.click(save())

  await waitFor(() => expect(requests).toHaveLength(1))
  await waitFor(() => expect(save()).not.toHaveAttribute('data-loading'))
  expect(subject).toHaveValue(RESET.subject)
  expect(screen.queryByText(t('settings.templates.unsaved'))).toBeNull()
})

it('shows an example of addresses from the texts of the app', async () => {
  renderSettings()

  expect(await screen.findByLabelText(t('settings.recipients.label'))).toHaveAttribute(
    'placeholder',
    t('settings.recipients.placeholder'),
  )
})

it('orders what can be configured in tabs, each with its own address', async () => {
  const zones = mockApi('get', '/zones', [])
  renderSettings()
  const user = userEvent.setup()

  expect(await screen.findByLabelText(t('settings.recipients.label'))).toBeInTheDocument()
  const tabs = within(screen.getByRole('tablist', { name: t('settings.title') }))
  expect(tabs.getAllByRole('tab').map((one) => one.textContent)).toEqual([
    t('settings.tabs.emails'),
    t('settings.tabs.access'),
    t('settings.tabs.cidi'),
    t('settings.tabs.users'),
    t('settings.tabs.maps'),
    t('settings.tabs.ai'),
    t('settings.tabs.appearance'),
  ])
  expect(tab('emails')).toHaveAttribute('aria-selected', 'true')
  expect(heading('recipients')).toBeVisible()
  expect(await screen.findByRole('heading', { name: t('settings.templates.title') })).toBeVisible()
  expect(heading('sso')).toBeNull()
  expect(heading('map')).toBeNull()
  // Nothing of a tab is loaded until it is opened.
  expect(zones).toHaveLength(0)

  await user.click(tab('access'))
  expect(heading('sso')).toBeVisible()
  expect(heading('recipients')).toBeNull()
  await user.click(tab('maps'))
  expect(heading('map')).toBeVisible()
  expect(heading('sso')).toBeNull()
  // The zones are drawn below the kind of map.
  expect(await screen.findByRole('heading', { name: t('geo.zones.title') })).toBeVisible()
  await waitFor(() => expect(zones).toHaveLength(1))
})

it.each([
  ['', 'recipients'],
  ['/', 'recipients'],
  ['/access', 'sso'],
  ['/maps', 'map'],
  // The first tab has the address of the screen, also when somebody writes its name, and
  // so does one that does not exist.
  ['/emails', 'recipients'],
  ['/nothing', 'recipients'],
  ['/maps/more', 'recipients'],
])('opens the tab of the address "%s"', async (address, shown) => {
  renderSettings(SETTINGS, [INVITATION], address)

  expect(
    await screen.findByRole('heading', { name: t(`settings.${shown}.title`) }),
  ).toBeVisible()
  expect(screen.getAllByRole('tab', { selected: true })).toHaveLength(1)
})

it('keeps what was being typed in a tab while another is looked at', async () => {
  renderSettings()
  const user = userEvent.setup()
  const subject = await screen.findByLabelText(t('settings.templates.subject'), { exact: false })
  await user.type(screen.getByLabelText(t('settings.recipients.label')), ', otra@noetinger.test')
  await user.type(subject, ' ya')

  await user.click(tab('maps'))
  const background = screen.getByRole('combobox', { name: t('settings.map.background') })
  await user.selectOptions(background, t('settings.map.backgrounds.france.name'))
  await user.click(tab('emails'))

  expect(screen.getByLabelText(t('settings.recipients.label'))).toHaveValue(
    'jefa@noetinger.test, otra@noetinger.test',
  )
  expect(subject).toBeVisible()
  expect(subject).toHaveValue(`${INVITATION.subject} ya`)
  await user.click(tab('maps'))
  expect(screen.getByRole('combobox', { name: t('settings.map.background') })).toHaveValue('france')
})

it('says in every tab why the settings cannot be loaded', async () => {
  mockApiError('get', '/admin/settings', 500, 'generic')
  renderApp(<App />, { me: makeMe({ isAdmin: true }), route: '/admin/settings/maps' })
  const user = userEvent.setup()

  expect(await screen.findByText(t('errors.generic'))).toBeInTheDocument()
  expect(heading('map')).toBeNull()
  await user.click(tab('access'))
  expect(screen.getByText(t('errors.generic'))).toBeInTheDocument()
})

it.each([
  ['ana@noetinger.test', true],
  ['a@b.c', true],
  ['ana.g+avisos@noetinger.gob.ar', true],
  ['ana', false],
  ['ana@noetinger', false],
  ['@noetinger.test', false],
  ['ana@.test', false],
  ['ana@noetinger.', false],
  ['ana@@noetinger.test', false],
  ['ana@noetinger@x.test', false],
])('takes %s for an address: %s', async (address, valid) => {
  const saved = mockApi('put', '/admin/settings', SETTINGS)
  renderSettings()
  const user = userEvent.setup()
  const field = await screen.findByLabelText(t('settings.recipients.label'))

  fireEvent.change(field, { target: { value: `uno@noetinger.test; ${address}` } })
  await user.click(screen.getByRole('button', { name: t('settings.recipients.save') }))

  if (valid) {
    await waitFor(() => expect(saved).toHaveLength(1))
    expect(saved[0].body).toMatchObject({ notification_emails: ['uno@noetinger.test', address] })
  } else {
    const message = t('settings.recipients.invalid', { emails: address })
    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(saved).toHaveLength(0)
  }
})

it('names every address that is not one', async () => {
  renderSettings()
  const user = userEvent.setup()
  const field = await screen.findByLabelText(t('settings.recipients.label'))
  fireEvent.change(field, { target: { value: 'uno, dos\n tres@x.test' } })

  await user.click(screen.getByRole('button', { name: t('settings.recipients.save') }))

  expect(
    await screen.findByText(t('settings.recipients.invalid', { emails: 'uno, dos' })),
  ).toBeInTheDocument()
})

it('has the stored layers in a tab when Maps is enabled', async () => {
  mockApi('get', '/admin/settings', SETTINGS)
  mockApi('get', '/admin/email-templates', [])
  mockApi('get', '/dashboards/maps/cache', { total_bytes: 0, limit_mb: null, layers: [] })
  renderApp(<App />, {
    me: makeMe({ isAdmin: true, dashboards: { maps: 'admin' } }),
    route: '/admin/settings',
  })
  const user = userEvent.setup()

  await user.click(await screen.findByRole('tab', { name: t('settings.tabs.layers') }))

  expect(await screen.findByText(t('settings.layers.empty'))).toBeInTheDocument()
})

it('has no tab of layers without the Maps dashboard', async () => {
  renderSettings()

  await screen.findByRole('tab', { name: t('settings.tabs.maps') })
  expect(screen.queryByRole('tab', { name: t('settings.tabs.layers') })).toBeNull()
})

it('opens the assistant\'s settings in a tab of its own', async () => {
  mockApi('get', '/admin/settings/ai', {
    available: false,
    enabled: false,
    allowed: true,
    token_loaded: true,
    prompt: '',
    prompt_version: 1,
  })
  renderSettings()
  const user = userEvent.setup()

  await user.click(await screen.findByRole('tab', { name: t('settings.tabs.ai') }))

  expect(await screen.findByRole('switch', { name: t('settings.ai.enable') })).toBeInTheDocument()
})
