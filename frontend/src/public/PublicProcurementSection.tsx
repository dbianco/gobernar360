import { Group, NativeSelect, Paper, Stack, Text, TextInput, Title } from '@mantine/core'
import { IconSearch } from '@tabler/icons-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { formatDate, formatMoney } from '../platform/format'
import { Pager } from '../platform/Pager'
import { useLocalTable } from '../platform/paging'
import type { PublicTender } from './types'

function Tender({ tender }: { tender: PublicTender }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) =>
    t(`public.contents.procurement.${key}`, options)
  const until = [formatDate(tender.closes_on), tender.closes_at].filter(Boolean).join(', ')

  return (
    <Paper withBorder p="md" component="article" aria-label={tender.title}>
      <Stack gap={4}>
        <Title order={3} size="h4">
          {tender.title}
        </Title>
        <Text size="sm" c="dimmed">
          {[
            tender.reference,
            tender.method_details || label(`methods.${tender.method}`),
            label(`categories.${tender.category}`),
          ]
            .filter(Boolean)
            .join(' · ')}
        </Text>
        <Text>
          <b>{label(`statuses.${tender.status}`)}</b>
          {tender.closes_on &&
            ` · ${label(tender.opens_on ? 'period' : 'until', {
              from: formatDate(tender.opens_on),
              until,
            })}`}
        </Text>
        {tender.awards.map((award, index) => (
          <Text key={index}>
            {label(award.supplier ? 'awarded' : 'awardedPerson', {
              supplier: award.supplier,
              amount: formatMoney(award.value, tender.currency),
              date: formatDate(award.date),
            })}
          </Text>
        ))}
      </Stack>
    </Paper>
  )
}

/** What the municipality published of its purchases, for anyone to read and search. */
export function PublicProcurementSection({ tenders }: { tenders: PublicTender[] }) {
  const { t } = useTranslation()
  const label = (key: string) => t(`public.contents.procurement.${key}`)
  const years = [...new Set(tenders.map((tender) => String(tender.year)))]
  const [year, setYear] = useState('')
  const table = useLocalTable(
    'public.procurement',
    tenders.filter((tender) => !year || String(tender.year) === year),
    (tender) =>
      [
        tender.title,
        tender.reference,
        tender.method_details,
        label(`methods.${tender.method}`),
        ...tender.awards.map((award) => award.supplier ?? ''),
      ].join(' '),
  )

  return (
    <Stack gap="md" component="section" aria-label={label('title')}>
      <Stack gap={2}>
        <Title order={2}>{label('title')}</Title>
        <Text>{label('intro')}</Text>
      </Stack>
      <Group align="flex-end">
        <TextInput
          type="search"
          label={t('app.search')}
          placeholder={label('searchHint')}
          leftSection={<IconSearch size={16} aria-hidden />}
          miw={260}
          value={table.query}
          onChange={(event) => table.setQuery(event.currentTarget.value)}
        />
        {years.length > 1 && (
          <NativeSelect
            label={t('app.year')}
            value={year}
            data={[{ value: '', label: t('app.all') }, ...years]}
            onChange={(event) => setYear(event.currentTarget.value)}
          />
        )}
      </Group>
      {table.total === 0 && <Text c="dimmed">{t('app.noMatches')}</Text>}
      {table.rows.map((tender) => (
        <Tender key={tender.number} tender={tender} />
      ))}
      <Pager {...table.pager} />
    </Stack>
  )
}
