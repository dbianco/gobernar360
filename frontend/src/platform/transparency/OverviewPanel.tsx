import { Alert, Anchor, Badge, Button, Group, Paper, Stack, Switch, Text, Title } from '@mantine/core'
import { IconDownload } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { api, downloadUrl } from '../../api/client'
import type { useAction } from '../useAction'
import type { Overview } from './types'

/** The tab where the data of each dataset is kept. */
const TABS: Record<string, string> = {
  'nomina-de-funcionarios': 'staff',
  'escala-salarial': 'salary',
  'ordenanza-presupuestaria': 'ordinances',
  'ordenanza-tarifaria': 'ordinances',
}

/** The four datasets: what each one is missing, whether it is shown, and the package. */
export function OverviewPanel(props: {
  overview: Overview
  action: ReturnType<typeof useAction>
}) {
  const { t } = useTranslation()
  const { overview, action } = props
  const label = (key: string, options = {}) => t(`transparency.overview.${key}`, options)
  const anyShown = overview.page_enabled && overview.datasets.some((d) => d.version && d.published)

  return (
    <Stack>
      {!overview.ready && (
        <Alert color="blue">
          {label('needsCatalog')}{' '}
          <Anchor component={Link} to="/open-data">
            {t('openData.section')}
          </Anchor>
        </Alert>
      )}
      {overview.ready && !overview.page_enabled && (
        <Alert color="yellow">{t('openData.needsPage')}</Alert>
      )}
      {action.error && (
        <Alert color="red" withCloseButton onClose={action.clearError}>
          {action.error}
        </Alert>
      )}
      {overview.datasets.map((dataset) => (
        <Paper key={dataset.key} withBorder p="md" data-dataset={dataset.key}>
          <Stack gap="xs">
            <Group justify="space-between" wrap="nowrap">
              <Group gap="xs">
                <Title order={3} fz="h4">
                  {dataset.title}
                </Title>
                <Badge
                  variant="light"
                  tt="none"
                  color={dataset.pending.length > 0 ? 'orange' : 'teal'}
                >
                  {label(dataset.pending.length > 0 ? 'pending' : 'upToDate')}
                </Badge>
              </Group>
              <Button
                component={Link}
                to={`/open-data/transparency/${TABS[dataset.key]}`}
                variant="default"
                size="xs"
                flex="none"
                aria-label={label('keepNamed', { title: dataset.title })}
              >
                {label('keep')}
              </Button>
            </Group>
            {dataset.pending.map((item) => (
              <Text key={item.code} size="sm">
                {label(`codes.${item.code}`, item.params)}
              </Text>
            ))}
            <Switch
              label={t('openData.show')}
              aria-label={t('openData.showNamed', { title: dataset.title })}
              checked={dataset.published}
              disabled={!overview.ready || action.pending}
              onChange={(event) => {
                const published = event.currentTarget.checked
                void action.run(() =>
                  api(`/publication/open-data/datasets/${dataset.key}`, {
                    method: 'PUT',
                    body: { published },
                  }),
                )
              }}
            />
            <Group gap="md">
              <Anchor component={Link} to={`/open-data/${dataset.key}`} size="sm">
                {label('details')}
              </Anchor>
              {overview.page_enabled && dataset.published && dataset.version && (
                <Anchor
                  component={Link}
                  to={`/p/${overview.slug}/datos#${dataset.key}`}
                  target="_blank"
                  size="sm"
                >
                  {t('openData.seePublic')}
                </Anchor>
              )}
            </Group>
          </Stack>
        </Paper>
      ))}
      <Paper withBorder p="md" component="section" aria-label={label('package')}>
        <Stack gap="xs">
          <Title order={3} fz="h4">
            {label('package')}
          </Title>
          <Text size="sm" maw={820}>
            {label('packageHint')}
          </Text>
          {anyShown ? (
            <Group>
              <Button
                component="a"
                href={downloadUrl('/transparency/package.zip')}
                leftSection={<IconDownload size={18} aria-hidden />}
              >
                {label('download')}
              </Button>
            </Group>
          ) : (
            <Text size="sm" c="dimmed">
              {label('nothingToHandOver')}
            </Text>
          )}
        </Stack>
      </Paper>
    </Stack>
  )
}
