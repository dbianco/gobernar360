import { Alert, Select } from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import type { SubjectRef } from '../../platform/subjects/types'
import { useParties } from './api'
import { formatTaxId } from './format'
import { type Party, refOfParty } from './types'

const SEARCH_DELAY = 200

/** Chooses a supplier or a tenderer, searched by the API as its name or its CUIT is typed. */
export function PartySelect(props: { label: string; onChange: (value: SubjectRef | null) => void }) {
  const { t } = useTranslation()
  const [chosen, setChosen] = useState<Party | null>(null)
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
        description={t('procurement.party.searchHint')}
        placeholder={t('procurement.party.placeholder')}
        nothingFoundMessage={found.isFetching ? t('app.loading') : t('app.noMatches')}
        searchable
        clearable
        required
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
