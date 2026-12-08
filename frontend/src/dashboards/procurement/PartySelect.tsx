import { useTranslation } from 'react-i18next'

import { PartySelect as Select } from '../../platform/parties/PartySelect'
import type { SubjectRef } from '../../platform/subjects/types'
import { useParties } from './api'

/** Chooses a supplier or a tenderer. */
export function PartySelect(props: { label: string; onChange: (value: SubjectRef | null) => void }) {
  const { t } = useTranslation()
  return <Select {...props} hint={t('procurement.party.searchHint')} useParties={useParties} />
}
