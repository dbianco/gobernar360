import { Alert, Anchor, Button, Group, Loader, Modal, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { useConfirm } from '../../platform/confirmContext'
import { errorMessage } from '../../platform/errorMessage'
import { Field } from '../../platform/Field'
import { formatDate, formatDni } from '../../platform/format'
import { BASE_PATH, done, useAction, useApplicant, useApplicationsOf } from './api'
import { ApplicantForm } from './ApplicantForm'
import { ApplicationsTable } from './ApplicationsTable'

const LIST = `${BASE_PATH}/applicants`

/** Somebody who is looking for a job, and what they applied to. */
export function ApplicantPage() {
  const { t } = useTranslation()
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const applicant = useApplicant(id)
  const applications = useApplicationsOf('applicants', id)
  const action = useAction()
  const confirm = useConfirm()
  const [editing, setEditing] = useState(false)
  const label = (key: string, options = {}) => t(`jobs.applicant.${key}`, options)
  const data = applicant.data

  async function remove(name: string) {
    const sure = await confirm({
      message: label('deleteConfirm', { name }),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (sure && (await action.run(() => done('DELETE', `/applicants/${id}`)))) navigate(LIST)
  }

  return (
    <Stack>
      <Anchor component={Link} to={LIST}>
        {label('back')}
      </Anchor>
      {applicant.isLoading && <Loader aria-label={t('app.loading')} />}
      {applicant.isError && <Alert color="red">{errorMessage(applicant.error)}</Alert>}
      {action.error && <Alert color="red">{action.error}</Alert>}
      {data && (
        <>
          <Group justify="space-between" align="flex-start">
            <Title order={3}>{data.person.full_name}</Title>
            <Group gap="xs">
              <Button variant="default" onClick={() => setEditing(true)}>
                {t('app.edit')}
              </Button>
              <Button
                variant="subtle"
                color="red"
                onClick={() => void remove(data.person.full_name)}
              >
                {t('app.delete')}
              </Button>
            </Group>
          </Group>
          <Paper withBorder p="md">
            <Stack>
              <SimpleGrid cols={{ base: 1, xs: 2, md: 3 }}>
                <Field label={t('people.dni')}>{formatDni(data.person.dni)}</Field>
                <Field label={t('people.birthDate')}>{formatDate(data.person.birth_date)}</Field>
                <Field label={t('people.phone')}>{data.person.phone}</Field>
                <Field label={t('people.email')}>{data.person.email}</Field>
                <Field label={t('people.address')}>{data.person.address}</Field>
                <Field label={t('people.neighborhood')}>{data.person.neighborhood}</Field>
              </SimpleGrid>
              <Field label={t('jobs.applicants.profile')}>{data.profile}</Field>
            </Stack>
          </Paper>
          <Stack gap="sm" component="section" aria-label={label('applications')}>
            <Title order={4}>{label('applications')}</Title>
            {applications.isError && <Alert color="red">{errorMessage(applications.error)}</Alert>}
            {applications.data?.length === 0 && <Text c="dimmed">{label('none')}</Text>}
            {applications.data && applications.data.length > 0 && (
              <ApplicationsTable rows={applications.data} of="applicant" />
            )}
          </Stack>
          <Modal opened={editing} onClose={() => setEditing(false)} title={label('editTitle')} size="lg">
            {editing && <ApplicantForm applicant={data} onDone={() => setEditing(false)} />}
          </Modal>
        </>
      )}
    </Stack>
  )
}
