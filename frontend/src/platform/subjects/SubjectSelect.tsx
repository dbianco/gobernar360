import { Alert, Select } from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../errorMessage'
import { useSubjectSearch } from './api'
import { refOf, type Subject, type SubjectKind, type SubjectRef } from './types'

const SEARCH_DELAY = 200

/** Chooses one subject of a kind, searched by the API as its name is typed. */
export function SubjectSelect(props: {
  kind: SubjectKind
  /** What was linked when the form opened. */
  initial: Subject | null
  label: string
  description?: string
  required?: boolean
  onChange: (value: SubjectRef | null) => void
}) {
  const { t } = useTranslation()
  const { kind } = props
  const [chosen, setChosen] = useState<Subject | null>(props.initial)
  const [typed, setTyped] = useState('')
  const [q] = useDebouncedValue(typed, SEARCH_DELAY)
  // The box shows the name of what is chosen, which is not a search.
  const found = useSubjectSearch(kind, q === chosen?.label ? '' : q)

  function choose(ref: string | null) {
    const next = found.data?.find((option) => option.ref === ref) ?? null
    setChosen(next)
    props.onChange(refOf(next))
  }

  // What is chosen stays an option when the search no longer finds it.
  const options = (found.data ?? []).filter((option) => option.kind === kind.kind)
  const offered =
    chosen && !options.some((option) => option.ref === chosen.ref) ? [chosen, ...options] : options

  return (
    <>
      {found.error && <Alert color="red">{errorMessage(found.error)}</Alert>}
      <Select
        label={props.label}
        description={props.description}
        placeholder={t('subjects.searchHint')}
        nothingFoundMessage={found.isFetching ? t('app.loading') : t('app.noMatches')}
        searchable
        clearable
        required={props.required}
        withAsterisk={false}
        data={offered.map((option) => ({
          value: option.ref!,
          label: option.color
            ? t('subjects.withState', {
                label: option.label,
                state: t(`status.states.${option.color}`),
              })
            : option.label!,
        }))}
        // The API already searched.
        filter={({ options: all }) => all}
        value={chosen?.ref ?? null}
        onChange={choose}
        onSearchChange={setTyped}
      />
    </>
  )
}
