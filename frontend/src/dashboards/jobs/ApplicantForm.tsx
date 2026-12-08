import { Textarea } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { RegistryPersonForm } from '../../platform/people/RegistryPersonForm'
import { BASE_PATH, get, send, useAction } from './api'
import type { Applicant, Lookup } from './types'

/** Add somebody who is looking for a job, or edit what is known of them. */
export function ApplicantForm(props: {
  applicant?: Applicant
  /** What else is done with whoever was just added, before closing. */
  then?: (created: Applicant) => Promise<unknown>
  onDone: () => void
}) {
  const { t } = useTranslation()
  const action = useAction()
  const editing = props.applicant
  const [profile, setProfile] = useState(editing?.profile ?? '')

  return (
    <RegistryPersonForm
      person={editing?.person}
      lookup={(document) => get<Lookup>('/applicants/lookup', document)}
      existingPath={(id) => `${BASE_PATH}/applicants/${id}`}
      save={async (person) => {
        const body = { person, profile }
        if (editing) return send('PATCH', `/applicants/${editing.id}`, body)
        const created = await send<Applicant>('POST', '/applicants', body)
        await props.then?.(created)
        return created
      }}
      action={action}
      onDone={props.onDone}
    >
      <Textarea
        label={t('jobs.applicants.profile')}
        description={t('jobs.applicants.profileHint')}
        rows={3}
        maxLength={5000}
        value={profile}
        onChange={(event) => setProfile(event.currentTarget.value)}
      />
    </RegistryPersonForm>
  )
}
