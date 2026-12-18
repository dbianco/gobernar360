import { Alert, Anchor, Button, Group, Loader, Stack, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { formatDate } from '../../platform/format'
import { SearchInput } from '../../platform/SearchInput'
import { get, send, useAction, usePosts } from './api'
import { PostForm } from './PostForm'
import type { Achievement, Post } from './types'

/** Pick the post that tells an achievement, or load it right here. */
export function LinkToPost(props: { achievement: Achievement; onClose: () => void }) {
  const { t } = useTranslation()
  const action = useAction()
  const [q, setQ] = useState('')
  const [creating, setCreating] = useState(false)
  const posts = usePosts({ q, limit: 10, offset: 0 })
  const label = (key: string) => t(`communication.achievements.${key}`)

  async function link(post: Post) {
    const { source_kind, ref } = props.achievement
    const done = await action.run(async () => {
      // The link replaces the post's whole list, so what it already tells is sent again.
      const year = Number(post.published_on.slice(0, 4))
      const known = await get<Achievement[]>('/achievements', { year })
      const kept = known
        .filter((item) => item.posts.some((ref) => ref.id === post.id))
        .map((item) => ({ source_kind: item.source_kind, ref: item.ref }))
      return send('PUT', `/posts/${post.id}/achievements`, {
        achievements: [...kept, { source_kind, ref }],
      })
    })
    if (done) props.onClose()
  }

  if (creating) {
    return <PostForm onDone={(saved) => (saved ? void link(saved) : setCreating(false))} />
  }
  return (
    <Stack>
      <Text fw={600}>{props.achievement.title}</Text>
      {action.error && <Alert color="red">{action.error}</Alert>}
      <SearchInput value={q} onChange={setQ} placeholder={label('searchPost')} />
      {posts.isLoading && <Loader aria-label={t('app.loading')} />}
      {posts.isError && <Alert color="red">{errorMessage(posts.error)}</Alert>}
      {posts.data?.items.length === 0 && <Text c="dimmed">{label('noPosts')}</Text>}
      {posts.data?.items.map((post) => (
        <Group key={post.id} justify="space-between" wrap="nowrap">
          <Text size="sm">
            {`${formatDate(post.published_on)} · ${post.account_label} · ${post.summary || post.url}`}
          </Text>
          <Button
            size="compact-sm"
            loading={action.pending}
            aria-label={t('communication.achievements.linkTo', { post: post.summary || post.url })}
            onClick={() => void link(post)}
          >
            {label('choose')}
          </Button>
        </Group>
      ))}
      <Anchor component="button" type="button" onClick={() => setCreating(true)}>
        {label('createPost')}
      </Anchor>
    </Stack>
  )
}
