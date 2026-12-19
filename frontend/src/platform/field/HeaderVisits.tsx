import { Group, Stack, Text } from '@mantine/core'
import { IconMapPin } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'

import { HeaderIcon } from '../HeaderIcon'
import { SubjectLabel } from '../subjects/SubjectLabel'
import { useVisits } from './api'

const SHOWN = 5

/** Beside the bell: what the member was given to visit, with the next ones on hover. */
export function HeaderVisits() {
  const { t } = useTranslation()
  const { data } = useVisits()
  const open = (data ?? []).filter((visit) => visit.state === 'open')
  const more = open.length - SHOWN

  return (
    <HeaderIcon
      icon={IconMapPin}
      to="/visits"
      title={t('field.title')}
      label={t('field.headerLabel', { count: open.length })}
      count={open.length}
      color="blue"
    >
      {open.length === 0 && <Text size="sm">{t('field.empty')}</Text>}
      {open.slice(0, SHOWN).map((visit) => (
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
        <Group>
          <Text size="xs" c="dimmed">
            {t('notices.more', { count: more })}
          </Text>
        </Group>
      )}
    </HeaderIcon>
  )
}
