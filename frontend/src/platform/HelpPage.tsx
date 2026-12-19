import { Accordion, Badge, Group, Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { activeMembership, hasLevel, managesOpenData } from './access'
import { useAuth } from './authContext'

type Audience = 'admin' | 'operator' | 'openData'

/**
 * The topics, in reading order. Their texts are under `guide.sections` in the locale. A topic
 * with a `dashboard` is read only by whoever can open that dashboard.
 */
const SECTIONS: { key: string; audience?: Audience; dashboard?: string }[] = [
  { key: 'start' },
  { key: 'levels' },
  { key: 'overview' },
  { key: 'dashboards' },
  { key: 'commitments' },
  { key: 'visits' },
  { key: 'zones' },
  { key: 'maps', dashboard: 'maps' },
  { key: 'budget', dashboard: 'budget' },
  { key: 'procurement', dashboard: 'procurement' },
  { key: 'surveys', dashboard: 'surveys' },
  { key: 'traffic', dashboard: 'traffic' },
  { key: 'jobs', dashboard: 'jobs' },
  { key: 'communication', dashboard: 'communication' },
  { key: 'notifications' },
  { key: 'assistant' },
  { key: 'settings', audience: 'admin' },
  { key: 'reports', audience: 'admin' },
  { key: 'openData', audience: 'openData' },
  { key: 'transparency', audience: 'openData' },
  { key: 'notices', audience: 'admin' },
  { key: 'assistantSettings', audience: 'admin' },
  { key: 'operator', audience: 'operator' },
]

/** How to use the site. Each person reads the topics that apply to what they can do. */
export function HelpPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const isAdmin = me ? activeMembership(me)?.is_admin === true : false
  const isOperator = me?.user.is_platform_operator === true
  const reads = { admin: isAdmin, operator: isOperator, openData: managesOpenData(me) }
  const visible = SECTIONS.filter(
    ({ audience, dashboard }) =>
      (!audience || reads[audience]) &&
      (!dashboard || hasLevel(me, dashboard, 'viewer')),
  )

  return (
    <Stack maw={860}>
      <Title order={2}>{t('guide.title')}</Title>
      <Text c="dimmed">{t('guide.intro')}</Text>
      <Accordion variant="separated" defaultValue="start">
        {visible.map(({ key, audience }) => {
          const paragraphs = t(`guide.sections.${key}.body`, { returnObjects: true }) as string[]
          return (
            <Accordion.Item key={key} value={key}>
              <Accordion.Control>
                <Group gap="sm">
                  <Text fw={500}>{t(`guide.sections.${key}.title`)}</Text>
                  {audience && audience !== 'openData' && (
                    <Badge variant="light" color="gray">
                      {t(audience === 'admin' ? 'guide.adminOnly' : 'guide.operatorOnly')}
                    </Badge>
                  )}
                </Group>
              </Accordion.Control>
              <Accordion.Panel>
                <Stack gap="xs">
                  {paragraphs.map((text) => (
                    <Text key={text}>{text}</Text>
                  ))}
                </Stack>
              </Accordion.Panel>
            </Accordion.Item>
          )
        })}
      </Accordion>
    </Stack>
  )
}
