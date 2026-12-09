import { NativeSelect } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { selectableYears } from './years'


/** Chooses the year being looked at: next year down to ten years ago. */
export function YearSelect(props: { value: number; onChange: (year: number) => void }) {
  const { t } = useTranslation()
  const years = selectableYears().map(String)

  return (
    <NativeSelect
      label={t('app.year')}
      value={String(props.value)}
      onChange={(event) => props.onChange(Number(event.currentTarget.value))}
      data={years}
    />
  )
}
