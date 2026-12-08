import {
  Alert,
  Anchor,
  Button,
  Container,
  Group,
  Loader,
  Paper,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from '@mantine/core'
import { IconLayoutDashboard } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router-dom'

import { api, ApiError, downloadUrl } from '../api/client'
import { dashboards as installed } from '../dashboards/registry'
import { DisplayTools } from '../platform/display/DisplayTools'
import { errorMessage } from '../platform/errorMessage'
import { formatDate, formatTimestampDate } from '../platform/format'
import { StatusCard } from '../platform/status/StatusCard'
import { formPath, trackingPath, useComplaintForm } from './complaints/api'
import { PublicBudgetSection } from './PublicBudgetSection'
import { PublicIndicatorCard } from './PublicIndicatorCard'
import { PublicJobsSection } from './PublicJobsSection'
import { PublicPlanSection } from './PublicPlanSection'
import { PublicProcurementSection } from './PublicProcurementSection'
import { useResidentDoor } from './residentDoor'
import { surveyPath, useListedSurveys } from './surveys/api'
import type { PublicSite } from './types'

/** The way in for residents, while the municipality takes complaints from here. */
function ComplaintsSection({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const form = useComplaintForm(slug)
  if (!form.data?.is_open) return null
  return (
    <Paper withBorder p="lg" component="section" aria-label={t('public.complaints.sectionTitle')}>
      <Group justify="space-between" gap="md">
        <div>
          <Title order={2}>{t('public.complaints.sectionTitle')}</Title>
          <Text>{t('public.complaints.sectionBody')}</Text>
        </div>
        <Group gap="sm">
          <Button component={Link} to={formPath(slug)}>
            {t('public.complaints.report')}
          </Button>
          <Button component={Link} to={trackingPath(slug)} variant="default">
            {t('public.complaints.followOne')}
          </Button>
        </Group>
      </Group>
    </Paper>
  )
}

/** What the municipality is asking its residents now. */
function SurveysSection({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const surveys = useListedSurveys(slug)
  if (!surveys.data?.length) return null
  return (
    <Paper withBorder p="lg" component="section" aria-label={t('public.surveys.sectionTitle')}>
      <Title order={2}>{t('public.surveys.sectionTitle')}</Title>
      <Text mb="sm">{t('public.surveys.sectionBody')}</Text>
      <Stack gap="sm">
        {surveys.data.map((survey) => (
          <Group key={survey.code} gap="sm">
            <Button component={Link} to={surveyPath(slug, survey.code)} variant="default">
              {survey.title}
            </Button>
            {survey.closes_on && (
              <Text size="sm" c="dimmed">
                {t('public.surveys.until', { date: formatDate(survey.closes_on) })}
              </Text>
            )}
          </Group>
        ))}
      </Stack>
    </Paper>
  )
}

/** Where residents sign in with CiDi, while the municipality lets them. */
function ResidentLink({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const door = useResidentDoor(slug)
  if (!door.data) return null
  return (
    <Anchor component={Link} to={`/p/${slug}/cidi`}>
      {t('public.cidi.link')}
    </Anchor>
  )
}

/**
 * A municipality's public transparency page, for anyone and without signing in: the lights
 * and indicators it published and its published monthly reports.
 */
export function PublicPage() {
  const { t } = useTranslation()
  const { slug = '' } = useParams()
  const site = useQuery({
    queryKey: ['public', slug],
    queryFn: () => api<PublicSite>(`/public/${encodeURIComponent(slug)}`),
    retry: false,
  })
  const notFound = site.error instanceof ApiError && site.error.status === 404
  const data = site.data
  const monthName = (year: number, month: number) =>
    t('status.monthYear', { month: t(`status.months.${month}`), year }).toLowerCase()

  return (
    <Container size="lg" py="md">
      <Group justify="flex-end">
        <ResidentLink slug={slug} />
        <DisplayTools />
      </Group>
      {site.isLoading && <Loader aria-label={t('app.loading')} />}
      {notFound && (
        <Stack gap="xs">
          <Title order={1}>{t('public.notFoundTitle')}</Title>
          <Text c="dimmed">{t('public.notFoundBody')}</Text>
        </Stack>
      )}
      {site.isError && !notFound && <Alert color="red">{errorMessage(site.error)}</Alert>}
      {data && (
        <Stack gap="xl">
          <Stack gap={2} component="header">
            <Text size="sm" c="dimmed" tt="uppercase">
              {t(`public.${data.kind}`)}
            </Text>
            <Title order={1}>{data.name}</Title>
            <Text size="lg">{t('public.subtitle')}</Text>
          </Stack>

          <ComplaintsSection slug={data.slug} />
          <SurveysSection slug={data.slug} />

          {data.dashboards.length > 0 && (
            <Stack gap="sm" component="section" aria-label={t('public.lights')}>
              <Title order={2}>{t('public.lights')}</Title>
              <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
                {data.dashboards.map((dashboard) => {
                  const entry = installed.find((item) => item.key === dashboard.key)
                  return (
                    <StatusCard
                      key={dashboard.key}
                      name={entry ? t(entry.labelKey) : dashboard.name}
                      icon={entry?.icon ?? IconLayoutDashboard}
                      status={[...dashboard.lights].reverse().slice(0, 6)}
                    />
                  )
                })}
              </SimpleGrid>
            </Stack>
          )}

          {data.indicators.length > 0 && (
            <Stack gap="sm" component="section" aria-label={t('public.indicators')}>
              <Title order={2}>{t('public.indicators')}</Title>
              <SimpleGrid cols={{ base: 1, xs: 2, md: 3 }}>
                {data.indicators.map((indicator) => (
                  <PublicIndicatorCard key={indicator.key} indicator={indicator} />
                ))}
              </SimpleGrid>
            </Stack>
          )}

          {data.contents.projects && <PublicPlanSection plans={data.contents.projects.plans} />}

          {data.contents.jobs && <PublicJobsSection jobs={data.contents.jobs} />}

          {data.contents.budget && <PublicBudgetSection budgets={data.contents.budget.budgets} />}

          {data.contents.procurement && (
            <PublicProcurementSection tenders={data.contents.procurement.tenders} />
          )}

          {data.datasets.length > 0 && (
            <Stack gap="sm" component="section" aria-label={t('public.datasets')}>
              <Title order={2}>{t('public.datasets')}</Title>
              <Text>{t('public.datasetsIntro')}</Text>
              {data.datasets.map((dataset) => (
                <Group key={dataset.key} gap="sm">
                  <Text fw={500}>{dataset.title}</Text>
                  <Text size="sm" c="dimmed">
                    {t('public.datasetUpdated', {
                      date: formatTimestampDate(dataset.updated_at),
                    })}
                  </Text>
                  <Anchor
                    href={downloadUrl(
                      `/public/${encodeURIComponent(data.slug)}/datasets/${dataset.key}`,
                    )}
                    target="_blank"
                  >
                    {t('public.datasetDownload')}
                  </Anchor>
                </Group>
              ))}
            </Stack>
          )}

          <Stack gap="sm" component="section" aria-label={t('public.reports')}>
            <Title order={2}>{t('public.reports')}</Title>
            {data.reports.length === 0 && <Text c="dimmed">{t('public.noReports')}</Text>}
            {data.reports.map((report) => (
              <Group key={`${report.year}-${report.month}`} gap="sm">
                <Text fw={500}>
                  {t('public.report', { month: monthName(report.year, report.month) })}
                </Text>
                <Text size="sm" c="dimmed">
                  {t('public.reportVersion', {
                    version: report.version,
                    date: formatTimestampDate(report.closed_at),
                  })}
                </Text>
                <Anchor
                  href={downloadUrl(
                    `/public/${encodeURIComponent(data.slug)}` +
                      `/reports/${report.year}/${report.month}`,
                  )}
                  target="_blank"
                >
                  {t('public.download')}
                </Anchor>
              </Group>
            ))}
          </Stack>

          {data.catalog_datasets > 0 && (
            <Stack gap="sm" component="section" aria-label={t('public.openData')}>
              <Title order={2}>{t('public.openData')}</Title>
              <Text>{t('public.openDataBody', { count: data.catalog_datasets })}</Text>
              <Anchor component={Link} to={`/p/${data.slug}/datos`}>
                {t('public.openDataLink')}
              </Anchor>
            </Stack>
          )}

          <Stack gap={2} component="footer">
            {data.small_count_threshold > 1 && (
              <Text size="xs" c="dimmed">
                {t('public.note', {
                  count: data.small_count_threshold,
                  last: data.small_count_threshold - 1,
                })}
              </Text>
            )}
            <Text size="xs" c="dimmed">
              {t('public.poweredBy')}
            </Text>
          </Stack>
        </Stack>
      )}
    </Container>
  )
}
