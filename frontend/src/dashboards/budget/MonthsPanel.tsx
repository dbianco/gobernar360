import { Button, Group, Stack, Table, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { formatMoney } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { type LineDetail, PHASES } from './types'

/** What a line moved in each month of its year. */
export function MonthsPanel(props: {
  line: LineDetail
  /** Opens the correction of its amounts, for whoever may. */
  onCorrect?: () => void
}) {
  const { t } = useTranslation()
  const { line, onCorrect } = props
  const phases = PHASES[line.kind]
  const label = (key: string) => t(`budget.line.${key}`)

  return (
    <Stack gap="xs" component="section" aria-label={label('months')}>
      <Group justify="space-between">
        <Title order={4}>{label('months')}</Title>
        {onCorrect && (
          <Button size="xs" variant="default" onClick={onCorrect}>
            {t('budget.amounts.edit')}
          </Button>
        )}
      </Group>
      <Text size="sm" c="dimmed">
        {label('monthsHint')}
      </Text>
      <Table.ScrollContainer minWidth={420}>
        <Table verticalSpacing={4}>
          <Table.Thead>
            <Table.Tr>
              <HelpTh help={t('budget.help.line.month')}>{label('month')}</HelpTh>
              {phases.map((phase) => (
                <HelpTh key={phase} help={t('budget.help.line.phase')} ta="right">
                  {t(`budget.phases.${phase}`)}
                </HelpTh>
              ))}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {line.months.map((month) => (
              <Table.Tr key={month.month}>
                <Table.Td>{t(`status.months.${month.month}`)}</Table.Td>
                {phases.map((phase) => (
                  <Table.Td key={phase} ta="right">
                    {formatMoney(month[phase], line.currency, 2)}
                  </Table.Td>
                ))}
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Stack>
  )
}
