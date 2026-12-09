import { Alert, Button, Group, Loader, SimpleGrid, Stack, Table, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { CountBarChart } from '../../platform/CountBarChart'
import { errorMessage } from '../../platform/errorMessage'
import { formatNumber, formatRatio } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { StatCard } from '../../platform/StatCard'
import { resultsCsv, useResults } from './api'
import type { QuestionResults, Results } from './types'

function QuestionPanel({ question }: { question: QuestionResults }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`surveys.results.${key}`, options)
  return (
    <Stack gap="xs">
      <CountBarChart
        title={question.text}
        valueLabel={label('answers')}
        rows={
          question.answers === 0
            ? []
            : question.bars.map((bar) => ({
                name: bar.text ?? t(`surveys.ratings.${bar.rating}`),
                count: bar.count,
              }))
        }
      />
      {question.satisfied !== null && (
        <SimpleGrid cols={2}>
          <StatCard
            label={label('satisfied')}
            value={formatRatio(question.satisfied)}
            hint={label('satisfiedHint', { count: question.answers })}
          />
          <StatCard
            label={label('average')}
            value={formatNumber(question.average, 2)}
            hint={label('averageHint')}
          />
        </SimpleGrid>
      )}
    </Stack>
  )
}

/** How satisfied each zone is. Those with few answers are hidden, from everybody. */
function ZonesTable({ results }: { results: Results }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`surveys.results.${key}`, options)
  const rated = results.questions.filter((question) => question.kind === 'rating')
  const hidden = t('geo.breakdown.hidden')
  return (
    <Stack gap="xs" component="section" aria-label={label('byZone')}>
      <Title order={4}>{label('byZone')}</Title>
      <Table.ScrollContainer minWidth={480}>
        <Table aria-label={label('byZone')}>
          <Table.Thead>
            <Table.Tr>
              <HelpTh help={t('surveys.help.zones.zone')}>{t('geo.zone')}</HelpTh>
              <HelpTh help={t('surveys.help.zones.responses')} ta="right">
                {label('responses')}
              </HelpTh>
              {rated.map((question) => (
                <HelpTh
                  key={question.id}
                  help={t('surveys.help.zones.satisfied', { question: question.text })}
                  ta="right"
                >
                  {question.topic
                    ? t(`surveys.topics.${question.topic}`)
                    : label('question', { number: results.questions.indexOf(question) + 1 })}
                </HelpTh>
              ))}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {results.zones.map((row) => (
              <Table.Tr key={row.zone ?? ''}>
                <Table.Td>{row.zone ?? label('noZone')}</Table.Td>
                <Table.Td ta="right">
                  {row.responses === null ? hidden : formatNumber(row.responses)}
                </Table.Td>
                {row.ratings.map((rating) => (
                  <Table.Td key={rating.question_id} ta="right">
                    {rating.answers === null ? hidden : formatRatio(rating.satisfied)}
                  </Table.Td>
                ))}
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
      <Text size="xs" c="dimmed">
        {label('hiddenNote', { count: results.threshold })}
      </Text>
    </Stack>
  )
}

/** What residents answered, added up. */
export function ResultsPanel({ surveyId }: { surveyId: string }) {
  const { t } = useTranslation()
  const results = useResults(surveyId)
  const label = (key: string, options = {}) => t(`surveys.results.${key}`, options)
  const data = results.data
  return (
    <Stack component="section" aria-label={label('title')}>
      <Group justify="space-between">
        <Title order={3}>{label('title')}</Title>
        {data?.enough && (
          <Button component="a" href={resultsCsv(surveyId)} variant="default" size="xs">
            {label('download')}
          </Button>
        )}
      </Group>
      {results.isLoading && <Loader aria-label={t('app.loading')} />}
      {results.isError && <Alert color="red">{errorMessage(results.error)}</Alert>}
      {data && (
        <Text>
          {label('count', { count: data.responses })} {label('notSample')}
        </Text>
      )}
      {data && !data.enough && (
        <Alert color="gray">{label('tooFew', { count: data.threshold })}</Alert>
      )}
      {data?.enough && (
        <SimpleGrid cols={{ base: 1, lg: 2 }} spacing="lg" verticalSpacing="xl">
          {data.questions.map((question) => (
            <QuestionPanel key={question.id} question={question} />
          ))}
        </SimpleGrid>
      )}
      {data && data.zones.length > 0 && <ZonesTable results={data} />}
    </Stack>
  )
}
