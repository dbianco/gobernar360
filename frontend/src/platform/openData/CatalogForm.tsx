import {
  Anchor,
  Button,
  Group,
  Paper,
  Select,
  Stack,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client'
import type { useAction } from '../useAction'
import type { Catalog, OpenData } from './types'

/** How the catalogue is presented: its title, who publishes it and under which licence. */
export function CatalogForm({ data, run }: {
  data: OpenData
  run: ReturnType<typeof useAction>['run']
}) {
  const { t } = useTranslation()
  const [catalog, setCatalog] = useState(data.catalog)
  const [saved, setSaved] = useState(false)
  const label = (key: string) => t(`openData.${key}`)
  const change = (values: Partial<Catalog>) => setCatalog((current) => ({ ...current, ...values }))
  const license = data.licenses.find((item) => item.key === catalog.license)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaved(false)
    const done = await run(() =>
      api('/publication/open-data/catalog', { method: 'PUT', body: catalog }),
    )
    setSaved(done !== undefined)
  }

  return (
    <Paper withBorder p="md">
      <form onSubmit={(event) => void submit(event)}>
        <Stack maw={520}>
          <Title order={4}>{label('catalog')}</Title>
          <TextInput
            label={label('title')}
            required
            maxLength={200}
            value={catalog.title}
            onChange={(event) => change({ title: event.currentTarget.value })}
          />
          <Textarea
            label={label('description')}
            required
            rows={3}
            maxLength={1500}
            value={catalog.description}
            onChange={(event) => change({ description: event.currentTarget.value })}
          />
          <TextInput
            label={label('publisherName')}
            required
            maxLength={200}
            value={catalog.publisher_name}
            onChange={(event) => change({ publisher_name: event.currentTarget.value })}
          />
          <TextInput
            type="email"
            label={label('publisherEmail')}
            description={label('publisherEmailHint')}
            required
            maxLength={320}
            value={catalog.publisher_email}
            onChange={(event) => change({ publisher_email: event.currentTarget.value })}
          />
          <Select
            label={label('license')}
            description={label('licenseHint')}
            required
            allowDeselect={false}
            data={data.licenses.map((item) => ({ value: item.key, label: item.name }))}
            value={catalog.license}
            onChange={(value) => value && change({ license: value })}
          />
          {license && (
            <Anchor href={license.url} target="_blank" rel="noreferrer" size="sm">
              {label('readLicense')}
            </Anchor>
          )}
          <Group>
            <Button type="submit">{label('save')}</Button>
            {saved && <Text size="sm">{label('saved')}</Text>}
          </Group>
        </Stack>
      </form>
    </Paper>
  )
}
