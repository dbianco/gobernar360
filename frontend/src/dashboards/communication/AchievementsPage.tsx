import { Alert, Button, Group, Loader, Modal, Stack, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { errorMessage } from '../../platform/errorMessage'
import { currentYear } from '../../platform/years'
import { YearSelect } from '../../platform/YearSelect'
import { KEY, useAchievements, useSummary } from './api'
import { ManualAchievement } from './ManualAchievement'
import { Timeline } from './Timeline'
import { UntoldList } from './UntoldList'

/** What the management achieved in a year, month by month, and what is still to be told. */
export function AchievementsPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const [year, setYear] = useState(currentYear)
  const [registering, setRegistering] = useState(false)
  const achievements = useAchievements(year)
  const summary = useSummary(year)
  const canEdit = hasLevel(me, KEY, 'editor')
  const label = (key: string) => t(`communication.achievements.${key}`)

  return (
    <Stack gap="lg">
      <Group justify="space-between" align="flex-end">
        <YearSelect value={year} onChange={setYear} />
        {canEdit && <Button onClick={() => setRegistering(true)}>{label('register')}</Button>}
      </Group>
      {achievements.isLoading && <Loader aria-label={t('app.loading')} />}
      {achievements.isError && <Alert color="red">{errorMessage(achievements.error)}</Alert>}
      {achievements.data && (
        <>
          <Timeline achievements={achievements.data} posts={summary.data?.monthly ?? []} />
          <Title order={3}>{label('pending')}</Title>
          <Text size="sm" c="dimmed">
            {label('pendingHint')}
          </Text>
          <UntoldList achievements={achievements.data} canEdit={canEdit} />
        </>
      )}
      <Modal opened={registering} onClose={() => setRegistering(false)} title={label('registerTitle')}>
        {registering && <ManualAchievement onClose={() => setRegistering(false)} />}
      </Modal>
    </Stack>
  )
}
