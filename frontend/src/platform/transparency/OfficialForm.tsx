import { Autocomplete, Button, Group, SimpleGrid, Stack, Textarea, TextInput } from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { DateField } from '../DateField'
import type { Official, ScaleItem } from './types'

const NEW: Official = {
  last_name: '',
  first_name: '',
  level: '',
  post: '',
  category: '',
  duties: '',
  reports_to: '',
  start_date: null,
  end_date: null,
}

/** Somebody of the staff list. It goes to the table, which is saved whole. */
export function OfficialForm(props: {
  official: Official | null
  /** Of the scale in force: what is chosen of them has a salary. */
  posts: ScaleItem[]
  onDone: (official: Official) => void
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const [official, setOfficial] = useState(props.official ?? NEW)
  const label = (key: string) => t(`transparency.fields.${key}`)
  const change = (values: Partial<Official>) => setOfficial({ ...official, ...values })
  const posts = [...new Set(props.posts.map((item) => item.post))]
  const categories = [
    ...new Set(
      props.posts
        .filter((item) => item.category && item.post === official.post)
        .map((item) => item.category),
    ),
  ]

  function submit(event: FormEvent) {
    event.preventDefault()
    // The form may be inside another one.
    event.stopPropagation()
    props.onDone(official)
  }

  return (
    <form onSubmit={submit}>
      <Stack>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput
            label={label('last_name')}
            required
            maxLength={100}
            value={official.last_name}
            onChange={(event) => change({ last_name: event.currentTarget.value })}
          />
          <TextInput
            label={label('first_name')}
            required
            maxLength={100}
            value={official.first_name}
            onChange={(event) => change({ first_name: event.currentTarget.value })}
          />
          <Autocomplete
            label={label('post')}
            required
            maxLength={200}
            data={posts}
            value={official.post}
            onChange={(post) => {
              const only = props.posts.filter((item) => item.post === post)
              change({ post, ...(only.length === 1 ? { category: only[0].category } : {}) })
            }}
          />
          <Autocomplete
            label={label('category')}
            maxLength={100}
            data={categories}
            value={official.category}
            onChange={(category) => change({ category })}
          />
          <TextInput
            label={label('level')}
            maxLength={100}
            value={official.level}
            onChange={(event) => change({ level: event.currentTarget.value })}
          />
          <TextInput
            label={label('reports_to')}
            maxLength={200}
            value={official.reports_to}
            onChange={(event) => change({ reports_to: event.currentTarget.value })}
          />
          <DateField
            label={label('start_date')}
            value={official.start_date ?? ''}
            onChange={(value) => change({ start_date: value || null })}
          />
          <DateField
            label={label('end_date')}
            min={official.start_date}
            value={official.end_date ?? ''}
            onChange={(value) => change({ end_date: value || null })}
          />
        </SimpleGrid>
        <Textarea
          label={label('duties')}
          rows={3}
          maxLength={1000}
          value={official.duties}
          onChange={(event) => change({ duties: event.currentTarget.value })}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={props.onCancel}>
            {t('app.cancel')}
          </Button>
          <Button type="submit">{t('transparency.staff.keepRow')}</Button>
        </Group>
      </Stack>
    </form>
  )
}
