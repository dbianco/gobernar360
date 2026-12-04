import { MultiSelect, Select, TagsInput, Textarea, TextInput } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import type { Choice } from './types'

/** What a dataset says of itself, as the API takes it. */
export interface Details {
  title: string
  description: string
  source: string
  themes: string[]
  keywords: string[]
  periodicity: string
}

const MAX_THEMES = 3
const MAX_KEYWORDS = 20

/** The fields of a dataset's metadata, for one that is created and one that is corrected. */
export function DetailsFields(props: {
  value: Details
  onChange: (value: Details) => void
  themes: Choice[]
  periodicities: Choice[]
  periodicityFixed?: boolean
}) {
  const { t } = useTranslation()
  const label = (key: string) => t(`openData.details.${key}`)
  const change = (values: Partial<Details>) => props.onChange({ ...props.value, ...values })
  const options = (choices: Choice[]) =>
    choices.map((item) => ({ value: item.key, label: item.name }))

  return (
    <>
      <TextInput
        label={label('title')}
        description={label('titleHint')}
        required
        maxLength={100}
        value={props.value.title}
        onChange={(event) => change({ title: event.currentTarget.value })}
      />
      <Textarea
        label={label('description')}
        description={label('descriptionHint')}
        required
        rows={3}
        maxLength={1500}
        value={props.value.description}
        onChange={(event) => change({ description: event.currentTarget.value })}
      />
      <TextInput
        label={label('source')}
        description={label('sourceHint')}
        maxLength={300}
        value={props.value.source}
        onChange={(event) => change({ source: event.currentTarget.value })}
      />
      <MultiSelect
        label={label('themes')}
        description={label('themesHint')}
        required
        maxValues={MAX_THEMES}
        data={options(props.themes)}
        value={props.value.themes}
        onChange={(themes) => change({ themes })}
      />
      <Select
        label={label('periodicity')}
        description={props.periodicityFixed ? label('periodicityFixed') : undefined}
        required
        allowDeselect={false}
        disabled={props.periodicityFixed}
        data={options(props.periodicities)}
        value={props.value.periodicity}
        onChange={(value) => value && change({ periodicity: value })}
      />
      <TagsInput
        label={label('keywords')}
        description={label('keywordsHint')}
        maxTags={MAX_KEYWORDS}
        value={props.value.keywords}
        onChange={(keywords) => change({ keywords })}
      />
    </>
  )
}
