import { Anchor, Table } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { formatDate, formatNumber, formatTimestampDate } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { BASE_PATH } from './api'
import { StateBadge } from './StateBadge'
import type { SurveyRow } from './types'

export function SurveysTable(props: { surveys: SurveyRow[]; label: string }) {
  const { t } = useTranslation()
  const label = (key: string) => t(`surveys.table.${key}`)
  return (
    <Table.ScrollContainer minWidth={640}>
      <Table highlightOnHover aria-label={props.label}>
        <Table.Thead>
          <Table.Tr>
            <HelpTh help={t('surveys.help.table.title')}>{label('title')}</HelpTh>
            <HelpTh help={t('surveys.help.table.state')}>{label('state')}</HelpTh>
            <HelpTh help={t('surveys.help.table.opened')}>{label('opened')}</HelpTh>
            <HelpTh help={t('surveys.help.table.until')}>{label('until')}</HelpTh>
            <HelpTh help={t('surveys.help.table.responses')} ta="right">
              {label('responses')}
            </HelpTh>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {props.surveys.map((survey) => (
            <Table.Tr key={survey.id}>
              <Table.Td>
                <Anchor component={Link} to={`${BASE_PATH}/surveys/${survey.id}`}>
                  {survey.title}
                </Anchor>
              </Table.Td>
              <Table.Td>
                <StateBadge state={survey.state} />
              </Table.Td>
              <Table.Td>{formatTimestampDate(survey.opened_at)}</Table.Td>
              <Table.Td>
                {survey.closed_at
                  ? formatTimestampDate(survey.closed_at)
                  : formatDate(survey.closes_on)}
              </Table.Td>
              <Table.Td ta="right">{formatNumber(survey.responses)}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  )
}
