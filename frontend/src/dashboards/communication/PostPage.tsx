import { Alert, Anchor, Button, Group, Loader, Modal, Paper, SimpleGrid, Stack, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { useConfirm } from '../../platform/confirmContext'
import { errorMessage } from '../../platform/errorMessage'
import { Field } from '../../platform/Field'
import { formatDate, formatNumber } from '../../platform/format'
import { AchievementPicker } from './AchievementPicker'
import { BASE_PATH, done, KEY, useAction, usePost } from './api'
import { PostForm } from './PostForm'
import { FIGURES } from './types'

const LIST = `${BASE_PATH}/posts`

/** One post: where and when it went out, its figures and the achievements it tells. */
export function PostPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const post = usePost(id)
  const action = useAction()
  const confirm = useConfirm()
  const [editing, setEditing] = useState(false)
  const canEdit = hasLevel(me, KEY, 'editor')
  const label = (key: string, options = {}) => t(`communication.post.${key}`, options)
  const data = post.data

  async function remove() {
    const sure = await confirm({
      message: label('deleteConfirm'),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (sure && (await action.run(() => done('DELETE', `/posts/${id}`)))) navigate(LIST)
  }

  return (
    <Stack>
      <Anchor component={Link} to={LIST}>
        {label('back')}
      </Anchor>
      {post.isLoading && <Loader aria-label={t('app.loading')} />}
      {post.isError && <Alert color="red">{errorMessage(post.error)}</Alert>}
      {action.error && <Alert color="red">{action.error}</Alert>}
      {data && (
        <>
          <Group justify="space-between" align="flex-start">
            <Title order={3}>{`${data.account_label} · ${formatDate(data.published_on)}`}</Title>
            {canEdit && (
              <Group gap="xs">
                <Button variant="default" onClick={() => setEditing(true)}>
                  {t('app.edit')}
                </Button>
                <Button variant="subtle" color="red" onClick={() => void remove()}>
                  {t('app.delete')}
                </Button>
              </Group>
            )}
          </Group>
          <Paper withBorder p="md">
            <Stack>
              <SimpleGrid cols={{ base: 1, sm: 3 }}>
                <Field label={label('format')}>{t(`communication.formats.${data.format}`)}</Field>
                <Field label={label('url')}>
                  <Anchor href={data.url} target="_blank" rel="noopener noreferrer">
                    {data.url}
                  </Anchor>
                </Field>
                <Field label={label('asOf')}>
                  {data.metrics_as_of ? formatDate(data.metrics_as_of) : ''}
                </Field>
              </SimpleGrid>
              <Field label={label('summary')}>{data.summary}</Field>
              <SimpleGrid cols={{ base: 2, sm: 4 }}>
                {FIGURES.map((name) => (
                  <Field key={name} label={t(`communication.figures.${name}`)}>
                    {data[name] === null ? '' : formatNumber(data[name])}
                  </Field>
                ))}
                <Field label={label('interactions')}>
                  {data.interactions === null ? '' : formatNumber(data.interactions)}
                </Field>
              </SimpleGrid>
            </Stack>
          </Paper>
          <Title order={4}>{label('achievements')}</Title>
          {canEdit ? (
            <AchievementPicker post={data} />
          ) : (
            <Field label={label('tellsCount')}>{String(data.achievement_ids.length)}</Field>
          )}
          <Modal opened={editing} onClose={() => setEditing(false)} title={t('app.edit')} size="lg">
            {editing && <PostForm post={data} onDone={() => setEditing(false)} />}
          </Modal>
        </>
      )}
    </Stack>
  )
}
