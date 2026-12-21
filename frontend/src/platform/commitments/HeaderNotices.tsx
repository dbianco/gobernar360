import { Anchor, Group, Stack, Text } from '@mantine/core'
import { IconBell, IconChecklist } from '@tabler/icons-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { formatDate } from '../format'
import { useVisits } from '../field/api'
import { HeaderIcon } from '../HeaderIcon'
import { SubjectLabel } from '../subjects/SubjectLabel'
import { NOTIFICATIONS_PATH, PATH, useNotifications } from './api'
import { newsText } from './news'
import { StateBadge } from './StateBadge'
import type { Visit } from '../field/types'
import type { NotificationRow } from './types'

const SHOWN = 5

function Preview(props: { rows: NotificationRow[]; line: (row: NotificationRow) => ReactNode }) {
  const { t } = useTranslation()
  const more = props.rows.length - SHOWN
  return (
    <>
      {props.rows.slice(0, SHOWN).map((row) => (
        <Stack key={row.id} gap={0}>
          <Anchor component={Link} to={`${PATH}/${row.id}`} size="sm" lineClamp={1}>
            {row.description}
          </Anchor>
          {props.line(row)}
        </Stack>
      ))}
      {more > 0 && (
        <Text size="xs" c="dimmed">
          {t('notices.more', { count: more })}
        </Text>
      )}
    </>
  )
}

function VisitsPreview(props: { visits: Visit[] }) {
  const { t } = useTranslation()
  const more = props.visits.length - SHOWN
  return (
    <>
      {props.visits.slice(0, SHOWN).map((visit) => (
        <Stack key={visit.id} gap={0}>
          <SubjectLabel subject={visit.subject} />
          {visit.note && (
            <Text size="xs" c="dimmed" lineClamp={1}>
              {visit.note}
            </Text>
          )}
        </Stack>
      ))}
      {more > 0 && (
        <Text size="xs" c="dimmed">
          {t('notices.more', { count: more })}
        </Text>
      )}
    </>
  )
}

/** Beside the user's name: what they owe and the visits they were given, and what changed in what they follow. */
export function HeaderNotices() {
  const { t } = useTranslation()
  const { data } = useNotifications()
  const visits = (useVisits().data ?? []).filter((visit) => visit.state === 'open')
  const mine = data?.mine ?? []
  const overdue = mine.filter((row) => row.state === 'overdue').length
  const counts = { count: mine.length + visits.length, commitments: mine.length, visits: visits.length }
  const total = counts.count
  const news = [...mine, ...(data?.others ?? [])].filter((row) => row.news.length > 0)
  const label = (key: string, options = {}) => t(`notices.${key}`, options)

  return (
    <Group gap="xs" wrap="nowrap">
      <HeaderIcon
        icon={IconChecklist}
        to={PATH}
        title={label('sections.pending')}
        label={
          overdue > 0
            ? label('pendingOverdueLabel', { ...counts, overdue })
            : label('pendingLabel', counts)
        }
        count={total}
        color={overdue > 0 ? 'red' : 'blue'}
      >
        {total === 0 && <Text size="sm">{label('empty.pending')}</Text>}
        {mine.length > 0 && (
          <>
            <Text size="xs" fw={600} c="dimmed">
              {label('sections.mine')}
            </Text>
            <Preview
              rows={mine}
              line={(row) => (
                <Group gap="xs">
                  <StateBadge state={row.state} />
                  <Text size="xs" c="dimmed">
                    {formatDate(row.due_date)}
                  </Text>
                </Group>
              )}
            />
          </>
        )}
        {visits.length > 0 && (
          <>
            <Text size="xs" fw={600} c="dimmed">
              {label('sections.visits')}
            </Text>
            <VisitsPreview visits={visits} />
          </>
        )}
      </HeaderIcon>
      <HeaderIcon
        icon={IconBell}
        to={NOTIFICATIONS_PATH}
        title={label('title')}
        label={label('newsLabel', { count: news.length })}
        count={news.length}
        color="red"
      >
        {news.length === 0 && <Text size="sm">{label('noNews')}</Text>}
        <Preview
          rows={news}
          line={(row) => (
            <Text size="xs" c="dimmed">
              {row.news.map((one) => newsText(t, one)).join(' · ')}
            </Text>
          )}
        />
      </HeaderIcon>
    </Group>
  )
}
