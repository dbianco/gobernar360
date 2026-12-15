import { Alert, Center, Loader, Stack } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../errorMessage'
import { PageHead } from '../PageHead'
import { useAssistantReport } from './api'
import { ChatCard } from './ChatCard'
import { ReportCard } from './ReportCard'

export function AssistantPage() {
  const { t } = useTranslation()
  const report = useAssistantReport()

  return (
    <Stack gap="lg">
      <PageHead title={t('assistant.title')} />
      {report.isError && <Alert color="red">{errorMessage(report.error)}</Alert>}
      {report.isPending && (
        <Center>
          <Loader />
        </Center>
      )}
      {report.data && <ReportCard report={report.data} />}
      {/* Questions are about a report that exists. */}
      {report.data?.state === 'ready' && <ChatCard />}
    </Stack>
  )
}
