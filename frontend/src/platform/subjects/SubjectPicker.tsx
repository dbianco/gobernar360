import { Alert, Group, NativeSelect, Stack } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { dashboardLabelKey } from '../../dashboards/registry'
import { errorMessage } from '../errorMessage'
import { useSubjectKinds } from './api'
import { SubjectSelect } from './SubjectSelect'
import { MONTH, refOf, type Subject, type SubjectKind, type SubjectRef } from './types'

const kindValue = (kind: SubjectKind) => `${kind.dashboard_key}/${kind.kind}`

/**
 * Chooses what to link to: first the kind (a month of a dashboard, a project...), then
 * which one. It knows no dashboard: kinds and their records come from the API.
 */
export function SubjectPicker(props: {
  /** What was linked when the form opened. */
  initial?: Subject | null
  onChange: (value: SubjectRef | null) => void
}) {
  const { t } = useTranslation()
  const kinds = useSubjectKinds()
  const [initial, setInitial] = useState(refOf(props.initial) ? props.initial! : null)
  const [kind, setKind] = useState<SubjectKind | null>(
    initial && { dashboard_key: initial.dashboard_key!, kind: initial.kind },
  )

  function chooseKind(value: string) {
    setKind(kinds.data?.find((option) => kindValue(option) === value) ?? null)
    setInitial(null)
    props.onChange(null)
  }

  const dashboardName = (key: string) => {
    const labelKey = dashboardLabelKey(key)
    return labelKey ? t(labelKey) : key
  }

  return (
    <Stack gap="xs">
      {kinds.error && <Alert color="red">{errorMessage(kinds.error)}</Alert>}
      <Group grow align="flex-start" preventGrowOverflow={false}>
        <NativeSelect
          label={t('subjects.about')}
          value={kind ? kindValue(kind) : ''}
          onChange={(event) => chooseKind(event.currentTarget.value)}
          data={[
            { value: '', label: t('subjects.none') },
            ...(kinds.data ?? []).map((option) => ({
              value: kindValue(option),
              label: t('subjects.kindOf', {
                dashboard: dashboardName(option.dashboard_key),
                kind: t([
                  `subjects.kinds.${option.dashboard_key}.${option.kind}`,
                  `subjects.kinds.${option.kind === MONTH ? 'month' : 'record'}`,
                ]),
              }),
            })),
          ]}
        />
        {kind && (
          <SubjectSelect
            // Another kind starts with nothing chosen.
            key={kindValue(kind)}
            kind={kind}
            initial={initial}
            label={t('subjects.which')}
            required
            onChange={props.onChange}
          />
        )}
      </Group>
    </Stack>
  )
}
