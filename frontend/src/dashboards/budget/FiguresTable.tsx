import { Anchor, Group, Progress, Table, Text } from '@mantine/core'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { formatMoney, formatRatio } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import type { Figures, LineKind } from './types'

export interface FiguresRow {
  key: string
  name: ReactNode
  /** Where its name leads. */
  to?: string
  hint?: string
  figures: Figures
}

function Share({ value }: { value: number | null }) {
  return (
    <Group gap="xs" wrap="nowrap" justify="flex-end">
      {value !== null && (
        <Progress
          value={Math.min(100, value * 100)}
          color={value > 1 ? 'red' : undefined}
          w={64}
          aria-hidden
        />
      )}
      <Text size="sm" miw={58} ta="right" c={value !== null && value > 1 ? 'red' : undefined}>
        {formatRatio(value)}
      </Text>
    </Group>
  )
}

/** What each area, entry or line has, executed and has left. */
export function FiguresTable(props: {
  kind: LineKind
  currency: string
  rows: FiguresRow[]
  /** The whole, in a last row. */
  total?: Figures
  /** What the rows are: the header of their names. */
  label: string
}) {
  const { t } = useTranslation()
  const label = (key: string) => t(`budget.figures.${key}`)
  const isExpense = props.kind === 'expense'
  const money = (value: string | null) => formatMoney(value, props.currency)

  const cells = (figures: Figures) => (
    <>
      <Table.Td ta="right">{money(figures.current)}</Table.Td>
      <Table.Td ta="right">{money(figures.executed)}</Table.Td>
      <Table.Td>
        <Share value={figures.executed_ratio} />
      </Table.Td>
      {isExpense && (
        <>
          <Table.Td ta="right">{money(figures.paid)}</Table.Td>
          <Table.Td ta="right">{formatRatio(figures.paid_ratio)}</Table.Td>
        </>
      )}
      <Table.Td ta="right" c={figures.available.startsWith('-') ? 'red' : undefined}>
        {money(figures.available)}
      </Table.Td>
    </>
  )

  return (
    <Table.ScrollContainer minWidth={760}>
      <Table highlightOnHover>
        <Table.Thead>
          <Table.Tr>
            <HelpTh help={t('budget.help.figures.name')}>{props.label}</HelpTh>
            <HelpTh help={t(`budget.help.figures.${isExpense ? 'current' : 'estimated'}`)} ta="right">
              {label(isExpense ? 'current' : 'estimated')}
            </HelpTh>
            <HelpTh help={t(`budget.help.figures.${isExpense ? 'committed' : 'collected'}`)} ta="right">
              {label(isExpense ? 'committed' : 'collected')}
            </HelpTh>
            <HelpTh
              help={t(`budget.help.figures.${isExpense ? 'committedRatio' : 'collectedRatio'}`)}
              ta="right"
            >
              {label(isExpense ? 'committedRatio' : 'collectedRatio')}
            </HelpTh>
            {isExpense && (
              <>
                <HelpTh help={t('budget.help.figures.paid')} ta="right">
                  {label('paid')}
                </HelpTh>
                <HelpTh help={t('budget.help.figures.paidRatio')} ta="right">
                  {label('paidRatio')}
                </HelpTh>
              </>
            )}
            <HelpTh help={t('budget.help.figures.available')} ta="right">
              {label('available')}
            </HelpTh>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {props.rows.map((row) => (
            <Table.Tr key={row.key}>
              <Table.Td>
                {row.to ? (
                  <Anchor component={Link} to={row.to} size="sm">
                    {row.name}
                  </Anchor>
                ) : (
                  row.name
                )}
                {row.hint && (
                  <Text size="xs" c="dimmed">
                    {row.hint}
                  </Text>
                )}
              </Table.Td>
              {cells(row.figures)}
            </Table.Tr>
          ))}
        </Table.Tbody>
        {props.total && (
          <Table.Tfoot>
            <Table.Tr fw={700}>
              <Table.Td>{label('total')}</Table.Td>
              {cells(props.total)}
            </Table.Tr>
          </Table.Tfoot>
        )}
      </Table>
    </Table.ScrollContainer>
  )
}
