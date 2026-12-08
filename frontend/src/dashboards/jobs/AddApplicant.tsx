import { Alert, Button, Group, Modal, Paper, Stack, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage } from '../../platform/errorMessage'
import { SearchInput } from '../../platform/SearchInput'
import { send, useAction, useApplicants } from './api'
import { ApplicantForm } from './ApplicantForm'
import type { Applicant } from './types'

const FOUND = 8

/** Somebody applies to an offer: one of those already loaded, or somebody new. */
export function AddApplicant(props: { offerId: string; applied: Set<string>; onClose: () => void }) {
  const { t } = useTranslation()
  const action = useAction()
  const [q, setQ] = useState('')
  const [creating, setCreating] = useState(false)
  const found = useApplicants({ q, limit: FOUND })
  const label = (key: string, options = {}) => t(`jobs.add.${key}`, options)
  const apply = (applicant: Applicant) =>
    send('POST', `/offers/${props.offerId}/applications`, { applicant_id: applicant.id })
  const people = found.data?.items ?? []

  return (
    <Paper withBorder p="md" component="section" aria-label={label('title')}>
      <Stack>
        {action.error && <Alert color="red">{action.error}</Alert>}
        {found.isError && <Alert color="red">{errorMessage(found.error)}</Alert>}
        <Group justify="space-between" align="flex-end">
          <SearchInput value={q} onChange={setQ} placeholder={label('searchHint')} />
          <Group gap="xs">
            <Button variant="default" onClick={() => setCreating(true)}>
              {label('new')}
            </Button>
            <Button variant="subtle" onClick={props.onClose}>
              {label('close')}
            </Button>
          </Group>
        </Group>
        {found.data && people.length === 0 && (
          <Text c="dimmed">{q ? t('app.noMatches') : label('nobody')}</Text>
        )}
        {people.map((applicant) => (
          <Group key={applicant.id} justify="space-between" wrap="nowrap">
            <div>
              <Text>{applicant.person.full_name}</Text>
              <Text size="sm" c="dimmed" lineClamp={1}>
                {applicant.profile}
              </Text>
            </div>
            {props.applied.has(applicant.id) ? (
              <Text size="sm" c="dimmed">
                {label('already')}
              </Text>
            ) : (
              <Button
                size="compact-sm"
                aria-label={label('applyNamed', { name: applicant.person.full_name })}
                loading={action.pending}
                onClick={() => void action.run(() => apply(applicant))}
              >
                {label('apply')}
              </Button>
            )}
          </Group>
        ))}
        {found.data && found.data.total > people.length && (
          <Text size="sm" c="dimmed">
            {label('more', { count: found.data.total - people.length })}
          </Text>
        )}
      </Stack>
      <Modal opened={creating} onClose={() => setCreating(false)} title={label('new')} size="lg">
        {creating && <ApplicantForm then={apply} onDone={() => setCreating(false)} />}
      </Modal>
    </Paper>
  )
}
