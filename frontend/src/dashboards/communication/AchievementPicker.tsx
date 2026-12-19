import { Alert, Button, Checkbox, Group, Loader, Stack, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { formatDate } from '../../platform/format'
import { send, useAchievements, useAction } from './api'
import type { Achievement, Post } from './types'

const keyOf = (achievement: Achievement) => `${achievement.source_kind}:${achievement.ref}`

function Choices({ post, achievements }: { post: Post; achievements: Achievement[] }) {
  const { t } = useTranslation()
  const action = useAction()
  // A dismissed one cannot be told until it is restored.
  const offered = achievements.filter((achievement) => achievement.state !== 'dismissed')
  const linked = offered.filter((achievement) => achievement.posts.some((ref) => ref.id === post.id))
  const [chosen, setChosen] = useState(() => new Set(linked.map(keyOf)))
  const [saved, setSaved] = useState(false)

  const toggle = (key: string, on: boolean) => {
    setChosen((current) => {
      const next = new Set(current)
      if (on) next.add(key)
      else next.delete(key)
      return next
    })
    setSaved(false)
  }

  async function save() {
    const result = await action.run(() =>
      send('PUT', `/posts/${post.id}/achievements`, {
        achievements: offered
          .filter((achievement) => chosen.has(keyOf(achievement)))
          .map(({ source_kind, ref }) => ({ source_kind, ref })),
      }),
    )
    if (result) setSaved(true)
  }

  return (
    <Stack gap="xs">
      {action.error && <Alert color="red">{action.error}</Alert>}
      {saved && <Alert color="green">{t('communication.picker.saved')}</Alert>}
      {offered.length === 0 && <Text c="dimmed">{t('communication.picker.none')}</Text>}
      {offered.map((achievement) => (
        <Checkbox
          key={keyOf(achievement)}
          checked={chosen.has(keyOf(achievement))}
          onChange={(event) => toggle(keyOf(achievement), event.currentTarget.checked)}
          label={`${achievement.title} · ${formatDate(achievement.occurred_on)}`}
          description={
            achievement.state === 'told' && !chosen.has(keyOf(achievement))
              ? t('communication.picker.toldElsewhere')
              : undefined
          }
        />
      ))}
      {offered.length > 0 && (
        <Group justify="flex-end">
          <Button onClick={() => void save()} loading={action.pending}>
            {t('communication.picker.save')}
          </Button>
        </Group>
      )}
    </Stack>
  )
}

/** The achievements of the year of a post, to say which of them it tells. */
export function AchievementPicker({ post }: { post: Post }) {
  const { t } = useTranslation()
  const achievements = useAchievements(Number(post.published_on.slice(0, 4)))
  return (
    <Stack gap="xs" component="section" aria-label={t('communication.picker.title')}>
      {achievements.isLoading && <Loader aria-label={t('app.loading')} />}
      {achievements.isError && <Alert color="red">{errorMessage(achievements.error)}</Alert>}
      {achievements.data && <Choices post={post} achievements={achievements.data} />}
    </Stack>
  )
}
