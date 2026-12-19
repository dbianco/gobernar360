import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from '../App'
import { AccountMenu } from './AccountMenu'
import { AppShell } from './AppShell'
import { MunicipalitySwitcher } from './MunicipalitySwitcher'
import { makeOpenData } from './openData/testData'
import { MAP_SETTINGS } from './settings/testData'
import { FIRST } from './field/testData'
import { makeMe, NOETINGER, SAIRA } from '../test/fixtures'
import { renderApp, t } from '../test/render'
import { mockApi, mockApiError } from '../test/server'

const navigation = async () => within(await screen.findByRole('navigation'))

/** Sign out from the menu of the user's name. */
async function signOut() {
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: t('account.menu', { name: 'Ana Gómez' }) }))
  await user.click(await screen.findByRole('menuitem', { name: t('app.logout') }))
}

/** Pretend the screen is as narrow as a phone's. */
function onAPhone() {
  vi.spyOn(window, 'matchMedia').mockImplementation(
    (query) =>
      ({
        matches: query.includes('max-width'),
        media: query,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      }) as unknown as MediaQueryList,
  )
}
afterEach(() => vi.restoreAllMocks())

it('lists only the dashboards granted to the user', async () => {
  mockApi('get', '/overview', [])
  renderApp(<App />, { me: makeMe({ dashboards: { projects: 'viewer', unknown: 'admin' } }) })

  const nav = await navigation()

  expect(nav.getByRole('link', { name: t('nav.overview') })).toBeInTheDocument()
  expect(nav.getByRole('link', { name: t('projects.title') })).toBeInTheDocument()
  expect(nav.getByRole('link', { name: t('commitments.section') })).toHaveAttribute(
    'href',
    '/commitments',
  )
  expect(nav.queryByRole('link', { name: t('field.title') })).toBeNull()
  // Only the name, the overview, the commitments, the one dashboard this build knows about,
  // and help: the visits are an icon of the header.
  expect(nav.getAllByRole('link')).toHaveLength(5)
})

it('has the visits as an icon of the header, with how many are pending', async () => {
  mockApi('get', '/overview', [])
  mockApi('get', '/field/visits', [
    { ...FIRST, id: 'v-1' },
    { ...FIRST, id: 'v-2', state: 'done' },
  ])
  renderApp(<App />, { me: makeMe({ dashboards: { projects: 'viewer' } }) })

  const icon = await screen.findByRole('link', { name: t('field.headerLabel', { count: 1 }) })

  expect(icon).toHaveAttribute('href', '/visits')
  expect((await navigation()).queryByRole('link', { name: t('field.title') })).toBeNull()
})

it('offers the assistant only where the municipality turned it on', async () => {
  mockApi('get', '/assistant/status', { available: true })
  renderApp(<App />, { me: makeMe({ dashboards: { projects: 'viewer' } }) })

  const nav = await navigation()

  expect(await nav.findByRole('link', { name: t('nav.assistant') })).toHaveAttribute(
    'href',
    '/assistant',
  )
})

it('has no assistant in the menu for a member who cannot open any dashboard', async () => {
  mockApi('get', '/assistant/status', { available: true })
  renderApp(<App />, { me: makeMe() })

  const nav = await navigation()

  await nav.findByRole('link', { name: t('nav.overview') })
  expect(nav.queryByRole('link', { name: t('nav.assistant') })).not.toBeInTheDocument()
})

it('has no assistant in the menu when the municipality did not turn it on', async () => {
  renderApp(<App />, { me: makeMe({ dashboards: { projects: 'viewer' } }) })

  const nav = await navigation()

  await nav.findByRole('link', { name: t('nav.overview') })
  expect(nav.queryByRole('link', { name: t('nav.assistant') })).not.toBeInTheDocument()
})

it('does not list dashboards the user has no access to', async () => {
  mockApi('get', '/overview', [])
  renderApp(<App />, { me: makeMe() })

  const nav = await navigation()

  expect(nav.queryByRole('link', { name: t('projects.title') })).not.toBeInTheDocument()
})

it('hides the users link from non-admin members', async () => {
  mockApi('get', '/overview', [])
  renderApp(<App />, { me: makeMe() })

  const nav = await navigation()

  expect(nav.queryByRole('link', { name: t('nav.settings') })).not.toBeInTheDocument()
  expect(nav.queryByRole('link', { name: t('nav.settings') })).not.toBeInTheDocument()
  expect(nav.queryByRole('link', { name: t('nav.platform') })).not.toBeInTheDocument()
})

it('shows the configuration link to municipality admins, with the users and zones inside it', async () => {
  mockApi('get', '/overview', [])
  renderApp(<App />, { me: makeMe({ isAdmin: true }) })

  const nav = await navigation()

  expect(nav.queryByRole('link', { name: 'Usuarios' })).toBeNull()
  expect(nav.queryByRole('link', { name: 'Zonas' })).toBeNull()
  expect(nav.getByRole('link', { name: t('nav.settings') })).toHaveAttribute(
    'href',
    '/admin/settings',
  )
})

it('shows the municipality switcher only with several memberships', async () => {
  mockApi('get', '/overview', [])
  const single = renderApp(<App />, { me: makeMe() })
  await navigation()
  expect(screen.queryByDisplayValue(NOETINGER.name)).not.toBeInTheDocument()
  expect(screen.getByText(NOETINGER.name)).toBeInTheDocument()
  single.unmount()

  renderApp(<App />, { me: makeMe({ municipalities: [NOETINGER, SAIRA] }) })

  expect(await screen.findByDisplayValue(NOETINGER.name)).toBeInTheDocument()
})

it('asks which municipality to work with when none is active', async () => {
  const me = makeMe({ municipalities: [NOETINGER, SAIRA], active: null })
  const requests = mockApi('post', '/auth/active-municipality', {
    ...me,
    active_municipality_id: SAIRA.id,
  })
  mockApi('get', '/overview', [])
  renderApp(<App />, { me })

  expect(await screen.findByText(t('municipality.choose'))).toBeInTheDocument()
  await userEvent.setup().click(screen.getByRole('button', { name: SAIRA.name }))

  expect(await screen.findByRole('heading', { name: t('overview.title') })).toBeInTheDocument()
  expect(requests[0].body).toEqual({ municipality_id: SAIRA.id })
})

it('explains the situation to a user without any municipality', async () => {
  renderApp(<App />, { me: makeMe({ municipalities: [] }) })

  expect(await screen.findByText(t('municipality.noneTitle'))).toBeInTheDocument()
})

it('blocks direct navigation to a dashboard the user cannot see', async () => {
  renderApp(<App />, { me: makeMe(), route: '/d/projects' })

  expect(await screen.findByText(t('dashboards.forbiddenTitle'))).toBeInTheDocument()
})

it('signs the user out', async () => {
  mockApi('get', '/overview', [])
  const requests = mockApi('post', '/auth/logout', null, 204)
  renderApp(<App />, { me: makeMe() })

  await signOut()

  expect(await screen.findByRole('heading', { name: t('login.title') })).toBeInTheDocument()
  expect(requests).toHaveLength(1)
})

it('returns to the login page when the session has expired', async () => {
  mockApiError('get', '/overview', 401, 'not_authenticated')
  renderApp(<App />, { me: makeMe() })

  expect(await screen.findByRole('heading', { name: t('login.title') })).toBeInTheDocument()
})

it('signs out locally even when the request fails', async () => {
  mockApi('get', '/overview', [])
  mockApiError('post', '/auth/logout', 500, 'generic')
  renderApp(<App />, { me: makeMe() })

  await signOut()

  expect(await screen.findByRole('heading', { name: t('login.title') })).toBeInTheDocument()
})

it('gives every navigation link an icon', async () => {
  mockApi('get', '/overview', [])
  renderApp(<App />, {
    me: makeMe({
      isAdmin: true,
      isOperator: true,
      dashboards: { projects: 'admin', environment: 'admin', economic: 'admin', social: 'admin' },
    }),
  })

  const menu = (await navigation()).getAllByRole('link', { hidden: true })

  // The name, overview, commitments, four dashboards, reports, public page, open data,
  // settings, platform and help.
  expect(menu).toHaveLength(13)
  for (const link of menu.slice(1)) expect(link.querySelector('svg')).not.toBeNull()
})

it('offers reports and the public page to municipality admins only', async () => {
  mockApi('get', '/overview', [])
  renderApp(<App />, { me: makeMe({ dashboards: { projects: 'admin' } }) })

  const links = (await navigation()).getAllByRole('link').map((link) => link.textContent)

  expect(links).not.toContain(t('nav.reports'))
  expect(links).not.toContain(t('nav.publication'))
})

it.each(['/admin/reports', '/admin/publication'])(
  'sends a member who is not an administrator from %s to the overview',
  async (route) => {
    mockApi('get', '/overview', [])
    renderApp(<App />, { me: makeMe({ dashboards: { projects: 'admin' } }), route })

    expect(await screen.findByRole('heading', { name: t('overview.title') })).toBeInTheDocument()
  },
)

it.each([
  ['/admin/reports', 'reports.title', '/reports'],
  ['/admin/publication', 'publication.title', '/publication'],
])('opens %s for a municipality administrator', async (route, title, path) => {
  const publication = { enabled: false, slug: 'x', small_count_threshold: 5, dashboards: [] }
  mockApi('get', path, path === '/reports' ? [] : publication)
  renderApp(<App />, { me: makeMe({ isAdmin: true }), route })

  expect(await screen.findByRole('heading', { name: t(title), level: 2 })).toBeInTheDocument()
})

it('opens the open data for whoever was given them, and for nobody else', async () => {
  mockApi('get', '/publication/open-data', makeOpenData())
  renderApp(<App />, { me: makeMe({ managesOpenData: true }), route: '/open-data' })

  expect(await screen.findByRole('heading', { name: t('openData.section'), level: 2 }))
    .toBeInTheDocument()
  const nav = await navigation()
  expect(nav.getByRole('link', { name: t('nav.openData') })).toHaveAttribute('href', '/open-data')
  expect(nav.queryByRole('link', { name: t('nav.publication') })).not.toBeInTheDocument()
})

it.each(['/open-data', '/open-data/compras', '/open-data/transparency/staff'])(
  'sends a member without the permission from %s to the overview',
  async (route) => {
    renderApp(<App />, { me: makeMe({ dashboards: { projects: 'admin' } }), route })

    expect(await screen.findByRole('heading', { name: t('overview.title') })).toBeInTheDocument()
    expect((await navigation()).queryByRole('link', { name: t('nav.openData') }))
      .not.toBeInTheDocument()
  },
)

it('changes the municipality from the switcher', async () => {
  const me = makeMe({ municipalities: [NOETINGER, SAIRA] })
  const requests = mockApi('post', '/auth/active-municipality', {
    ...me,
    active_municipality_id: SAIRA.id,
  })
  renderApp(<App />, { me })
  const user = userEvent.setup()

  await user.click(await screen.findByDisplayValue(NOETINGER.name))
  await user.click(await screen.findByRole('option', { name: SAIRA.name }))

  expect(await screen.findByDisplayValue(SAIRA.name)).toBeInTheDocument()
  expect(requests[0].body).toEqual({ municipality_id: SAIRA.id })
})

it('opens the configuration at /admin, and the old addresses of users and zones in it', async () => {
  mockApi('get', '/admin/settings', { ...MAP_SETTINGS, sso_enabled: false } as never)
  mockApi('get', '/admin/email-templates', [])
  mockApi('get', '/admin/users', { items: [], total: 0 })
  mockApi('get', '/admin/dashboards', [])
  const home = renderApp(<App />, { me: makeMe({ isAdmin: true }), route: '/admin' })

  expect(await screen.findByRole('tab', { name: t('settings.tabs.emails') })).toHaveAttribute(
    'aria-selected',
    'true',
  )
  home.unmount()

  const users = renderApp(<App />, { me: makeMe({ isAdmin: true }), route: '/admin/users' })
  expect(await screen.findByRole('tab', { name: t('settings.tabs.users') })).toHaveAttribute(
    'aria-selected',
    'true',
  )
  users.unmount()

  renderApp(<App />, { me: makeMe({ isAdmin: true }), route: '/admin/zones' })
  expect(await screen.findByRole('tab', { name: t('settings.tabs.maps') })).toHaveAttribute(
    'aria-selected',
    'true',
  )
})

it('has a help link for everyone, which opens the guide', async () => {
  const { unmount } = renderApp(<App />, { me: makeMe(), route: '/help' })
  expect(await screen.findByRole('heading', { name: t('guide.title') })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: t('nav.help') })).toHaveAttribute('href', '/help')
  unmount()
})

it('shows what one owes and follows beside the name, and their pages', async () => {
  mockApi('get', '/commitments', { items: [], total: 0 })
  mockApi('get', '/notifications', { mine: [], others: [], recent: [] })
  renderApp(<App />, { me: makeMe() })
  const user = userEvent.setup()

  await user.click(
    await screen.findByRole('link', { name: t('notices.newsLabel', { count: 0 }) }),
  )
  expect(await screen.findByRole('heading', { name: t('notices.title') })).toBeInTheDocument()
  await user.click((await navigation()).getByRole('link', { name: t('commitments.section') }))
  expect(
    await screen.findByRole('heading', { name: t('commitments.section') }),
  ).toBeInTheDocument()
})

it('has no notices without a municipality to have them in', async () => {
  renderApp(<App />, { me: makeMe({ municipalities: [], active: null }) })

  expect(await screen.findByText(t('municipality.noneTitle'))).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: t('notices.newsLabel', { count: 0 }) })).toBeNull()
  expect(screen.queryByRole('link', { name: t('commitments.section') })).toBeNull()
})

it('shows nothing of the frame to whoever is signed out', async () => {
  renderApp(
    <>
      <AppShell />
      <MunicipalitySwitcher />
      <AccountMenu more={[]} />
      <p>signed out</p>
    </>,
    { me: null },
  )

  expect(await screen.findByText('signed out')).toBeInTheDocument()
  expect(screen.queryByRole('navigation')).toBeNull()
  // The menu alone has nobody's name.
  expect(
    screen.getByRole('button', { name: t('account.menu', { name: '' }).trim() }),
  ).toBeInTheDocument()
  expect(screen.queryByRole('combobox')).toBeNull()
})

describe('the groups of the menu', () => {
  const me = makeMe({
    isAdmin: true,
    dashboards: { projects: 'viewer', cabinet: 'viewer', budget: 'viewer', social: 'viewer' },
  })
  const group = async (key: string) =>
    (await navigation()).getByRole('button', { name: t(`nav.groups.${key}`) })
  const open = async () =>
    (await navigation())
      .getAllByRole('button')
      .filter((button) => button.getAttribute('aria-expanded') === 'true')
      .map((button) => button.textContent)

  it('are closed on the overview and open one at a time', async () => {
    mockApi('get', '/overview', [])
    renderApp(<App />, { me })
    const user = userEvent.setup()
    const nav = await navigation()
    expect(await open()).toEqual([])
    expect(nav.queryByRole('link', { name: t('projects.title') })).toBeNull()

    await user.click(await group('management'))

    expect(nav.getByRole('link', { name: t('projects.title') })).toHaveAttribute(
      'href',
      '/d/projects',
    )
    expect(nav.getByRole('link', { name: t('cabinet.title') })).toBeInTheDocument()

    await user.click(await group('transparency'))

    expect(await open()).toEqual([t('nav.groups.transparency')])
    await user.click(await group('transparency'))
    expect(await open()).toEqual([])
  })

  it('start with the one of the page open, and mark the page', async () => {
    mockApi('get', '/reports', [])
    renderApp(<App />, { me, route: '/admin/reports' })

    expect(await open()).toEqual([t('nav.groups.transparency')])
    expect(
      (await navigation()).getByRole('link', { name: t('nav.reports') }),
    ).toHaveAttribute('aria-current', 'page')
    expect(
      (await navigation()).getByRole('link', { name: t('nav.overview') }),
    ).not.toHaveAttribute('aria-current')
  })

  it('are not there for a single thing: it is in the menu by itself', async () => {
    mockApi('get', '/overview', [])
    renderApp(<App />, { me })

    const nav = await navigation()
    expect(nav.getByRole('link', { name: t('budget.title') })).toBeInTheDocument()
    expect(nav.queryByRole('button', { name: t('nav.groups.finance') })).toBeNull()
    // Nothing of it can be seen: neither the group nor an empty place.
    expect(nav.queryByRole('button', { name: t('nav.groups.territory') })).toBeNull()
  })

  it('are at the bottom on a phone, with the rest in the menu of the name', async () => {
    onAPhone()
    mockApi('get', '/overview', [])
    mockApi('get', '/commitments', { items: [], total: 0 })
    renderApp(<App />, { me })
    const user = userEvent.setup()
    const nav = await navigation()
    expect(nav.getByRole('link', { name: t('nav.home') })).toHaveAttribute('aria-current', 'page')
    expect(nav.queryByRole('link', { name: t('nav.help') })).toBeNull()

    await user.click(nav.getByRole('button', { name: t('nav.groupsShort.transparency') }))
    expect(await screen.findByRole('menuitem', { name: t('nav.publication') })).toHaveAttribute(
      'href',
      '/admin/publication',
    )
    await user.keyboard('{Escape}')

    await user.click(
      screen.getByRole('button', { name: t('account.menu', { name: 'Ana Gómez' }) }),
    )
    for (const name of [t('nav.settings'), t('nav.help'), t('account.link')]) {
      expect(await screen.findByRole('menuitem', { name })).toBeInTheDocument()
    }
    await user.click(screen.getByRole('menuitem', { name: t('commitments.section') }))
    expect(
      await screen.findByRole('heading', { name: t('commitments.section') }),
    ).toBeInTheDocument()
    expect(nav.getByRole('link', { name: t('nav.home') })).not.toHaveAttribute('aria-current')
  })

  it('mark on a phone the page that is open', async () => {
    onAPhone()
    mockApi('get', '/reports', [])
    renderApp(<App />, { me, route: '/admin/reports' })
    const button = (await navigation()).getByRole('button', {
      name: t('nav.groupsShort.transparency'),
    })
    expect(button).toHaveAttribute('data-active', 'true')

    await userEvent.click(button)

    expect(await screen.findByRole('menuitem', { name: t('nav.reports') })).toHaveAttribute(
      'aria-current',
      'page',
    )
  })

  it('leave the municipality over the page on a phone, to be read or changed', async () => {
    onAPhone()
    mockApi('get', '/overview', [])
    const one = renderApp(<App />, { me })
    await navigation()
    expect(screen.getByText(NOETINGER.name)).toBeInTheDocument()
    one.unmount()

    renderApp(<App />, { me: makeMe({ municipalities: [NOETINGER, SAIRA] }) })
    expect(await screen.findByDisplayValue(NOETINGER.name)).toBeInTheDocument()
  })
})
