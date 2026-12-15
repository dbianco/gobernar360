import { Alert, Button, Group, Loader, Paper, Stack, Text, Title, Tooltip } from '@mantine/core'
import { IconRefresh, IconSparkles } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'

import { formatDate, formatDateTime } from '../format'
import { useGenerateReport, useRegenerateReport } from './api'
import { AssistantText } from './AssistantText'
import type { Report } from './types'

/** The day's diagnosis, and what can be done with it according to its state. */
export function ReportCard({ report }: { report: Report }) {
  const { t } = useTranslation()
  const generate = useGenerateReport()
  const regenerate = useRegenerateReport()
  const error = generate.error ?? regenerate.error
  const busy = generate.pending || regenerate.pending
  const generating = report.state === 'generating'
  const noneLeft = report.regenerations_left === 0
  const why = generating
    ? t('assistant.report.regenerateWhy.generating')
    : noneLeft
      ? t('assistant.report.regenerateWhy.none')
      : null

  return (
    <Paper withBorder p="lg" radius="md">
      <Stack gap="md">
        <Group justify="space-between" align="flex-start" wrap="wrap">
          <div>
            <Title order={3} size="h4">
              {t('assistant.report.title', { date: formatDate(report.day) })}
            </Title>
            {report.state === 'ready' && report.generated_at && (
              <Text size="sm" c="dimmed">
                {t('assistant.report.meta', {
                  time: formatDateTime(report.generated_at).slice(-5),
                  left: report.regenerations_left,
                  total: report.regenerations_cap,
                })}
              </Text>
            )}
          </div>
          {report.state === 'ready' || report.state === 'generating' ? (
            <Tooltip label={why} disabled={why === null}>
              <span>
                <Button
                  variant="default"
                  leftSection={<IconRefresh size={16} />}
                  disabled={generating || noneLeft}
                  loading={regenerate.pending}
                  onClick={() => void regenerate.run()}
                >
                  {t('assistant.report.regenerate')}
                </Button>
              </span>
            </Tooltip>
          ) : null}
        </Group>

        {report.outdated && (
          <Alert color="yellow" title={t('assistant.report.outdated.title')}>
            {t('assistant.report.outdated.text')}
          </Alert>
        )}
        {error && <Alert color="red">{error}</Alert>}

        {report.state === 'ready' && <AssistantText text={report.diagnosis} />}
        {generating && (
          <Group gap="sm">
            <Loader size="sm" />
            <Text>{t('assistant.report.generating')}</Text>
          </Group>
        )}
        {report.state === 'failed' && (
          <Alert color="red" title={t('assistant.report.failed.title')}>
            <Stack gap="xs" align="flex-start">
              <Text size="sm">
                {t([`assistant.report.failed.${report.error}`, 'assistant.report.failed.generic'])}
              </Text>
              <Button size="xs" loading={busy} onClick={() => void generate.run()}>
                {t('assistant.report.failed.retry')}
              </Button>
            </Stack>
          </Alert>
        )}
        {report.state === 'none' &&
          (report.dashboards.length > 0 ? (
            <Group>
              <Button
                leftSection={<IconSparkles size={16} />}
                loading={generate.pending}
                onClick={() => void generate.run()}
              >
                {t('assistant.report.generate')}
              </Button>
            </Group>
          ) : (
            <Text c="dimmed">{t('assistant.report.noDashboards')}</Text>
          ))}

        <Text size="xs" c="dimmed">
          {t('assistant.report.notice')}
        </Text>
      </Stack>
    </Paper>
  )
}
