import { Alert, Select } from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import type { UseQueryResult } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../errorMessage'
import type { SubjectRef } from '../subjects/types'
import { formatTaxId, type Party, refOfParty } from './types'

const SEARCH_DELAY = 200

/** Chooses one, searched by the API as its name or its CUIT is typed. */
export function PartySelect(props: {
  label: string
  /** Where they are added. */
  hint: string
  /** The hook that asks for those a text finds. */
  useParties: (q: string) => UseQueryResult<Party[]>
  /** Who it is now, when there is somebody. */
  initial?: Party
  /** Default: yes. */
  required?: boolean
  onChange: (value: SubjectRef | null) => void
}) {
  const { t } = useTranslation()
  const { useParties } = props
  const [chosen, setChosen] = useState<Party | null>(props.initial ?? null)
  const [typed, setTyped] = useState('')
  const [q] = useDebouncedValue(typed, SEARCH_DELAY)
  const text = (party: Party) =>
    [party.name, party.tax_id && formatTaxId(party.tax_id)].filter(Boolean).join(' · ')
  // The box shows what is chosen, which is not a search.
  const found = useParties(chosen && q === text(chosen) ? '' : q)
  const options = found.data ?? []
  // What is chosen stays an option when the search no longer finds it.
  const offered =
    chosen && !options.some((party) => party.ref === chosen.ref) ? [chosen, ...options] : options

  function choose(ref: string | null) {
    const next = offered.find((party) => party.ref === ref) ?? null
    setChosen(next)
    props.onChange(refOfParty(next))
  }

  return (
    <>
      {found.error && <Alert color="red">{errorMessage(found.error)}</Alert>}
      <Select
        label={props.label}
        description={props.hint}
        placeholder={t('parties.placeholder')}
        nothingFoundMessage={found.isFetching ? t('app.loading') : t('app.noMatches')}
        searchable
        clearable
        required={props.required ?? true}
        data={offered.map((party) => ({ value: party.ref!, label: text(party) }))}
        // The API already searched.
        filter={({ options: all }) => all}
        value={chosen?.ref ?? null}
        onChange={choose}
        onSearchChange={setTyped}
      />
    </>
  )
}
