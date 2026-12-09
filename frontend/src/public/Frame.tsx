import { Alert, Anchor, Container, Group, Loader, Stack, Text, Title } from '@mantine/core'
import type { UseQueryResult } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { ApiError } from '../api/client'
import { DisplayTools } from '../platform/display/DisplayTools'
import { errorMessage } from '../platform/errorMessage'

/** The pages where residents do something: one column, made for a phone first. */
export function Frame<T extends { slug: string; name: string }>(props: {
  form: UseQueryResult<T>
  title: string
  /** What to say when it is not there; otherwise, that the page does not exist. */
  notFound?: { title: string; body: string }
  children: (form: T) => ReactNode
}) {
  const { t } = useTranslation()
  const { form } = props
  const notFound = form.error instanceof ApiError && form.error.status === 404
  return (
    <Container size="xs" py="md" component="main">
      <Group justify="flex-end">
        <DisplayTools />
      </Group>
      {form.isLoading && <Loader aria-label={t('app.loading')} />}
      {notFound && (
        <Stack gap="xs">
          <Title order={1}>{props.notFound?.title ?? t('public.notFoundTitle')}</Title>
          <Text c="dimmed">{props.notFound?.body ?? t('public.notFoundBody')}</Text>
        </Stack>
      )}
      {form.isError && !notFound && <Alert color="red">{errorMessage(form.error)}</Alert>}
      {form.data && (
        <Stack gap="lg">
          <Stack gap={4} component="header">
            <Anchor component={Link} to={`/p/${form.data.slug}`} size="sm">
              {t('public.catalog.back', { name: form.data.name })}
            </Anchor>
            <Title order={1}>{props.title}</Title>
          </Stack>
          {props.children(form.data)}
          <Text size="xs" c="dimmed" component="footer">
            {t('public.poweredBy')}
          </Text>
        </Stack>
      )}
    </Container>
  )
}
