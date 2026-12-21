import {
  IconBuildingStore,
  IconBriefcase,
  IconBulb,
  IconCar,
  IconFileText,
  IconGavel,
  IconHeartHandshake,
  IconLeaf,
  IconMap,
  IconMessageQuestion,
  IconMessageReport,
  IconReportMoney,
  IconShoppingCart,
  IconSpeakerphone,
  type Icon,
} from '@tabler/icons-react'
import { type ComponentType, lazy, type LazyExoticComponent } from 'react'

import type { LocatedKind } from '../platform/geo/types'
import type { IndicatorEvolution } from '../platform/indicators/types'
import type { DashboardGroup } from '../platform/navigation'
import { COMPLAINTS } from './complaints/located'
import { ACTORS } from './economic/located'
import { PROJECTS } from './projects/located'
import { HOUSEHOLDS } from './social/located'
import { INCIDENTS } from './traffic/located'

/** What a dashboard's block on the overview is given: its indicators, already asked for. */
export interface OverviewBlockProps {
  indicators: IndicatorEvolution[]
}

/**
 * A dashboard installed in the web app. To add one: create its folder next to
 * this file and append an entry here. Entries must not import each other.
 */
export interface DashboardEntry {
  /** Same key the API uses for grants. */
  key: string
  labelKey: string
  /** Shown in the menu and on the dashboard's status light. */
  icon: Icon
  basePath: string
  /** Where it is in the menu and on the overview. */
  group: DashboardGroup
  /** The indicator that speaks for it on the overview; the first one when it has no value. */
  headline?: string
  routes: LazyExoticComponent<ComponentType>
  /** Something more it says on the overview, over the tiles. */
  overview?: LazyExoticComponent<ComponentType<OverviewBlockProps>>
  /** Its records that have a place on the map. */
  located?: LocatedKind[]
}

export const dashboards: DashboardEntry[] = [
  {
    key: 'projects',
    labelKey: 'projects.title',
    icon: IconBulb,
    basePath: '/d/projects',
    group: 'management',
    headline: 'projects.average_progress',
    routes: lazy(() => import('./projects/routes')),
    overview: lazy(() => import('./projects/PlanOverview')),
    located: [PROJECTS],
  },
  {
    key: 'environment',
    labelKey: 'environment.title',
    icon: IconLeaf,
    basePath: '/d/environment',
    group: 'territory',
    headline: 'environment.load_completion',
    routes: lazy(() => import('./environment/routes')),
  },
  {
    key: 'economic',
    labelKey: 'economic.title',
    icon: IconBuildingStore,
    basePath: '/d/economic',
    group: 'territory',
    headline: 'economic.actors',
    routes: lazy(() => import('./economic/routes')),
    located: [ACTORS],
  },
  {
    key: 'social',
    labelKey: 'social.title',
    icon: IconHeartHandshake,
    basePath: '/d/social',
    group: 'community',
    headline: 'social.deliveries_year',
    routes: lazy(() => import('./social/routes')),
    located: [HOUSEHOLDS],
  },
  {
    key: 'procedures',
    labelKey: 'procedures.title',
    icon: IconFileText,
    basePath: '/d/procedures',
    group: 'community',
    headline: 'procedures.digital_ratio',
    routes: lazy(() => import('./procedures/routes')),
  },
  {
    key: 'complaints',
    labelKey: 'complaints.title',
    icon: IconMessageReport,
    basePath: '/d/complaints',
    group: 'community',
    headline: 'complaints.open',
    routes: lazy(() => import('./complaints/routes')),
    located: [COMPLAINTS],
  },
  {
    key: 'surveys',
    labelKey: 'surveys.title',
    icon: IconMessageQuestion,
    basePath: '/d/surveys',
    group: 'community',
    headline: 'surveys.satisfied_general',
    routes: lazy(() => import('./surveys/routes')),
  },
  {
    key: 'jobs',
    labelKey: 'jobs.title',
    icon: IconBriefcase,
    basePath: '/d/jobs',
    group: 'community',
    headline: 'jobs.open_offers',
    routes: lazy(() => import('./jobs/routes')),
  },
  {
    key: 'communication',
    labelKey: 'communication.title',
    icon: IconSpeakerphone,
    basePath: '/d/communication',
    group: 'community',
    headline: 'communication.achievements_told',
    routes: lazy(() => import('./communication/routes')),
  },
  {
    key: 'cabinet',
    labelKey: 'cabinet.title',
    icon: IconGavel,
    basePath: '/d/cabinet',
    group: 'management',
    headline: 'cabinet.on_time_ratio',
    routes: lazy(() => import('./cabinet/routes')),
  },
  {
    key: 'traffic',
    labelKey: 'traffic.title',
    icon: IconCar,
    basePath: '/d/traffic',
    group: 'territory',
    headline: 'traffic.incidents_year',
    routes: lazy(() => import('./traffic/routes')),
    located: [INCIDENTS],
  },
  {
    key: 'maps',
    labelKey: 'maps.title',
    icon: IconMap,
    basePath: '/d/maps',
    group: 'territory',
    routes: lazy(() => import('./maps/routes')),
  },
  {
    key: 'budget',
    labelKey: 'budget.title',
    icon: IconReportMoney,
    basePath: '/d/budget',
    group: 'finance',
    headline: 'budget.committed_ratio',
    routes: lazy(() => import('./budget/routes')),
  },
  {
    key: 'procurement',
    labelKey: 'procurement.title',
    icon: IconShoppingCart,
    basePath: '/d/procurement',
    group: 'finance',
    headline: 'procurement.awarded_year',
    routes: lazy(() => import('./procurement/routes')),
  },
]

/** Translation key of a dashboard's name, or undefined for a key this build does not know. */
export function dashboardLabelKey(key: string): string | undefined {
  return dashboards.find((dashboard) => dashboard.key === key)?.labelKey
}
