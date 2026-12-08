import {
  IconCoins,
  IconEye,
  IconMapPin,
  IconTargetArrow,
  IconUsers,
  type Icon,
} from '@tabler/icons-react'

/** The groups of the menu, in order; the overview shows the dashboards in the same ones. */
export const GROUPS = ['management', 'finance', 'community', 'territory', 'transparency'] as const

export type GroupKey = (typeof GROUPS)[number]

/** The groups dashboards can be in: what is published is not one of them. */
export type DashboardGroup = Exclude<GroupKey, 'transparency'>

export const GROUP_ICONS: Record<GroupKey, Icon> = {
  management: IconTargetArrow,
  finance: IconCoins,
  community: IconUsers,
  territory: IconMapPin,
  transparency: IconEye,
}

export interface NavItem {
  to: string
  label: string
  icon: Icon
}

export interface NavGroup {
  key: GroupKey
  items: NavItem[]
}

export const isActive = (pathname: string, to: string) =>
  to === '/' ? pathname === '/' : pathname === to || pathname.startsWith(`${to}/`)
