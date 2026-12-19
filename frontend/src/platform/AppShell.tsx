import { AppShell as Shell, Box, Group, Text } from '@mantine/core'
import { useMediaQuery } from '@mantine/hooks'
import {
  IconBuildingCommunity,
  IconChecklist,
  IconDatabaseShare,
  IconFileReport,
  IconHelp,
  IconSparkles,
  IconLayoutDashboard,
  IconSettings,
  IconWorld,
} from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'
import { Link, Navigate, Outlet, useLocation } from 'react-router-dom'

import { dashboards } from '../dashboards/registry'
import { AccountMenu } from './AccountMenu'
import classes from './AppShell.module.css'
import { useAssistantStatus } from './assistant/api'
import { useAuth } from './authContext'
import { BottomMenu } from './BottomMenu'
import { HeaderNotices } from './commitments/HeaderNotices'
import { HeaderVisits } from './field/HeaderVisits'
import { DisplayTools } from './display/DisplayTools'
import {
  MunicipalityChooser,
  MunicipalitySwitcher,
  NoMunicipality,
  SuspendedMunicipality,
} from './MunicipalitySwitcher'
import { activeMembership, managesOpenData } from './access'
import { GROUPS, type GroupKey, type NavGroup, type NavItem } from './navigation'
import { SideMenu } from './SideMenu'
import type { Me } from './types'

type Translate = (key: string) => string

/** What the user may open, in the groups of the menu. */
function menuOf(me: Me, t: Translate, assistant: boolean) {
  const membership = activeMembership(me)
  const isAdmin = membership?.is_admin === true
  const granted = new Set(me.dashboards.map((dashboard) => dashboard.key))
  const item = (to: string, label: string, icon: NavItem['icon']): NavItem => ({ to, label, icon })
  const published: NavItem[] = [
    ...(isAdmin
      ? [
          item('/admin/reports', t('nav.reports'), IconFileReport),
          item('/admin/publication', t('nav.publication'), IconWorld),
        ]
      : []),
    ...(managesOpenData(me) ? [item('/open-data', t('nav.openData'), IconDatabaseShare)] : []),
  ]
  const itemsOf = (group: GroupKey) =>
    group === 'transparency'
      ? published
      : dashboards
          .filter((dashboard) => dashboard.group === group && granted.has(dashboard.key))
          .map((dashboard) => item(dashboard.basePath, t(dashboard.labelKey), dashboard.icon))
  const groups: NavGroup[] = membership
    ? GROUPS.map((key) => ({ key, items: itemsOf(key) })).filter(({ items }) => items.length > 0)
    : []
  return {
    overview: membership ? [item('/', t('nav.overview'), IconLayoutDashboard)] : [],
    assistant:
      membership && assistant ? [item('/assistant', t('nav.assistant'), IconSparkles)] : [],
    commitments: membership
      ? [
          item('/commitments', t('commitments.section'), IconChecklist),
        ]
      : [],
    groups,
    last: [
      ...(isAdmin ? [item('/admin/settings', t('nav.settings'), IconSettings)] : []),
      ...(me.user.is_platform_operator
        ? [item('/platform', t('nav.platform'), IconBuildingCommunity)]
        : []),
      item('/help', t('nav.help'), IconHelp),
    ],
  }
}

/**
 * Page frame for signed-in users: the menu limited to what they may see (at the side, or at
 * the bottom of a phone), what is theirs at the top, and the content.
 */
export function AppShell() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const location = useLocation()
  const onPhone = useMediaQuery('(max-width: 61.99em)', false, { getInitialValueInEffect: false })
  const membership = me ? activeMembership(me) : null
  // Only a municipality that turned it on offers it in the menu.
  const assistant = useAssistantStatus(membership !== null)
  if (!me) return null

  // Nothing to analyse for a member who cannot open any dashboard.
  const menu = menuOf(me, t, assistant.data?.available === true && me.dashboards.length > 0)
  // Pages that do not need an active municipality.
  const onPlatformPages = ['/platform', '/account'].some((path) =>
    location.pathname.startsWith(path),
  )

  let content = <Outlet />
  if (!membership && !onPlatformPages) {
    if (me.memberships.length > 0) content = <MunicipalityChooser />
    // Every municipality of the user is suspended by the platform operator.
    else if (me.suspended_municipalities.length > 0) content = <SuspendedMunicipality />
    // Operators who belong to no municipality only have the platform page.
    else if (me.user.is_platform_operator) content = <Navigate to="/platform" replace />
    else content = <NoMunicipality />
  }

  const switches = me.memberships.length > 1 && membership !== null
  return (
    <Shell
      layout="alt"
      header={{ height: { base: 64, md: 80 } }}
      navbar={{ width: 280, breakpoint: 'md', collapsed: { mobile: true } }}
      footer={{ height: 64, collapsed: !onPhone }}
      padding={{ base: 'md', md: 'xl' }}
    >
      <Shell.Header className={classes.header} withBorder={false}>
        <Group gap="xs" wrap="nowrap" miw={0}>
          {onPhone && (
            <Link to="/" aria-label={t('app.name')}>
              <img src="/apple-touch-icon.png" alt="" width={28} height={28} />
            </Link>
          )}
          {!onPhone && switches && <MunicipalitySwitcher />}
        </Group>
        <Group gap="xs" wrap="nowrap" style={{ flexShrink: 0 }}>
          <DisplayTools />
          {membership && <HeaderVisits />}
          {membership && <HeaderNotices />}
          <AccountMenu more={onPhone ? [...menu.assistant, ...menu.commitments, ...menu.last] : []} />
        </Group>
      </Shell.Header>

      {!onPhone && (
        <Shell.Navbar className={classes.side} withBorder={false}>
          <Link to="/" className={classes.brand}>
            <img src="/apple-touch-icon.png" alt="" />
            {t('app.name')}
          </Link>
          <div className={classes.municipality}>
            {!switches && membership?.municipality.name}
          </div>
          <SideMenu
            first={[...menu.overview, ...menu.assistant, ...menu.commitments]}
            groups={menu.groups}
            last={menu.last}
          />
        </Shell.Navbar>
      )}

      <Shell.Main className={classes.main}>
        {/* At the top of a phone there is no room for it. */}
        {onPhone && membership && (
          <Box mb="xs">
            {switches ? (
              <MunicipalitySwitcher />
            ) : (
              <Text c="dimmed">{membership.municipality.name}</Text>
            )}
          </Box>
        )}
        {content}
      </Shell.Main>

      {onPhone && (
        <Shell.Footer component="nav" className={classes.bottom} withBorder={false}>
          <BottomMenu groups={menu.groups} />
        </Shell.Footer>
      )}
    </Shell>
  )
}
