import { Alert, Anchor, Badge, Group, Loader, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { IconClockPause } from '@tabler/icons-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { errorMessage } from '../../platform/errorMessage'
import { formatDate } from '../../platform/format'
import { HeadlineIndicators } from '../../platform/indicators/HeadlineIndicators'
import { StatusStrip } from '../../platform/status/StatusStrip'
import { currentYear } from '../../platform/years'
import { YearSelect } from '../../platform/YearSelect'
import { BASE_PATH, KEY, useSummary } from './api'
import type { AccountPulse, Summary } from './types'
import { WeeklyPosts } from './WeeklyPosts'
import { weeksBetween } from './weeks'

/** From how many days without a post an account is flagged. */
const SILENT_DAYS = 7

function Pulse({ account }: { account: AccountPulse }) {
  const { t } = useTranslation()
  const silent = account.days_since === null || account.days_since >= SILENT_DAYS
  return (
    <Paper withBorder p="md" aria-label={account.label}>
      <Stack gap={4}>
        <Text fw={600}>{account.label}</Text>
        <Text size="sm" c="dimmed">
          {t(`communication.networks.${account.network}`)} · {t(`communication.kinds.${account.kind}`)}
        </Text>
        <Text size="sm">
          {account.last_post_on === null
            ? t('communication.summary.neverPosted')
            : t('communication.summary.lastPost', { date: formatDate(account.last_post_on) })}
        </Text>
        {silent && (
          <Badge
            variant="light"
            color="orange"
            tt="none"
            leftSection={<IconClockPause size={12} aria-hidden />}
          >
            {account.days_since === null
              ? t('communication.summary.silentNever')
              : t('communication.summary.silent', { count: account.days_since })}
          </Badge>
        )}
      </Stack>
    </Paper>
  )
}

function Weekly({ data }: { data: Summary }) {
  const { t } = useTranslation()
  const mondays = data.weekly.map((row) => row.week_start).sort()
  if (mondays.length === 0) return null
  const weeks = weeksBetween(mondays[0], mondays[mondays.length - 1])
  return (
    <Stack gap="xs" component="section" aria-label={t('communication.summary.weekly')}>
      <Title order={3}>{t('communication.summary.weekly')}</Title>
      <SimpleGrid cols={{ base: 1, lg: 2 }}>
        {data.accounts.map((account) => (
          <WeeklyPosts
            key={account.account_id}
            title={account.label}
            weeks={weeks}
            counts={
              new Map(
                data.weekly
                  .filter((row) => row.account_id === account.account_id)
                  .map((row) => [row.week_start, row.posts]),
              )
            }
          />
        ))}
      </SimpleGrid>
    </Stack>
  )
}

/** How much each account posts, week by week, and who has gone quiet. */
export function SummaryPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const [year, setYear] = useState(currentYear)
  const summary = useSummary(year)
  const data = summary.data
  const noAccounts = data !== undefined && data.accounts.length === 0

  return (
    <Stack gap="xl">
      <StatusStrip dashboardKey={KEY} year={year} />
      <HeadlineIndicators dashboardKey={KEY} />
      <Group align="flex-end">
        <YearSelect value={year} onChange={setYear} />
      </Group>
      {summary.isLoading && <Loader aria-label={t('app.loading')} />}
      {summary.isError && <Alert color="red">{errorMessage(summary.error)}</Alert>}
      {noAccounts && (
        <Stack gap="xs">
          <Text c="dimmed">{t('communication.summary.empty')}</Text>
          {hasLevel(me, KEY, 'admin') && (
            <Anchor component={Link} to={`${BASE_PATH}/parameters`}>
              {t('communication.summary.goToParameters')}
            </Anchor>
          )}
        </Stack>
      )}
      {data && !noAccounts && (
        <>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
            {data.accounts.map((account) => (
              <Pulse key={account.account_id} account={account} />
            ))}
          </SimpleGrid>
          <Weekly data={data} />
        </>
      )}
    </Stack>
  )
}
