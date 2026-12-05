import { TextInput } from '@mantine/core'
import { useTranslation } from 'react-i18next'

/** Why a line is being corrected: it stays in its history. */
export function ReasonInput(props: { value: string; onChange: (value: string) => void }) {
  const { t } = useTranslation()
  return (
    <TextInput
      label={t('budget.reason.label')}
      description={t('budget.reason.hint')}
      placeholder={t('budget.reason.example')}
      maxLength={300}
      value={props.value}
      onChange={(event) => props.onChange(event.currentTarget.value)}
    />
  )
}
