import { Alert, List } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import type { NamedText } from './types'

/** Why a table was not saved and, when it is because of some texts, which. */
export function SaveProblem(props: { error: string | null; named: NamedText[] }) {
  const { t } = useTranslation()
  if (!props.error) return null
  return (
    <Alert color="red" title={props.named.length > 0 ? props.error : undefined}>
      {props.named.length === 0 ? (
        props.error
      ) : (
        <List size="sm">
          {props.named.map(({ row, field }) => (
            <List.Item key={`${row}/${field}`}>
              {row === 0
                ? t(`transparency.fields.${field}`)
                : t('transparency.rowField', { row, field: t(`transparency.fields.${field}`) })}
            </List.Item>
          ))}
        </List>
      )}
    </Alert>
  )
}
