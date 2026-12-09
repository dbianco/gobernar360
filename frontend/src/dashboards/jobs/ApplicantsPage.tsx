import { Alert, Anchor, Button, Group, Loader, Modal, Stack, Table, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { errorMessage } from '../../platform/errorMessage'
import { formatDni } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { Pager } from '../../platform/Pager'
import { fitPage, usePaging } from '../../platform/paging'
import { SearchInput } from '../../platform/SearchInput'
import { currentYear } from '../../platform/years'
import { BASE_PATH, csv, useApplicants } from './api'
import { ApplicantForm } from './ApplicantForm'

/** Who is looking for a job. Only those who load them see this. */
export function ApplicantsPage() {
  const { t } = useTranslation()
  const [q, setQ] = useState('')
  const [creating, setCreating] = useState(false)
  const paging = usePaging('jobs.applicants')
  const applicants = useApplicants({ q, limit: paging.limit, offset: paging.offset })
  fitPage(paging, applicants)
  const label = (key: string, options = {}) => t(`jobs.applicants.${key}`, options)
  const help = (key: string) => t(`jobs.help.applicants.${key}`)

  return (
    <Stack>
      <Group justify="space-between" align="flex-end">
        <Group align="flex-end">
          <SearchInput
            value={q}
            onChange={(value) => {
              setQ(value)
              paging.restart()
            }}
            placeholder={label('searchHint')}
          />
          <Anchor href={csv('applications', currentYear())}>
            {label('download', { year: currentYear() })}
          </Anchor>
        </Group>
        <Button onClick={() => setCreating(true)}>{label('create')}</Button>
      </Group>
      {applicants.isLoading && <Loader aria-label={t('app.loading')} />}
      {applicants.isError && <Alert color="red">{errorMessage(applicants.error)}</Alert>}
      {applicants.data?.total === 0 && (
        <Text c="dimmed">{q ? t('app.noMatches') : label('empty')}</Text>
      )}
      {applicants.data && applicants.data.items.length > 0 && (
        <Table.ScrollContainer minWidth={760}>
          <Table highlightOnHover aria-label={label('tableLabel')}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={help('fullName')}>{t('people.fullName')}</HelpTh>
                <HelpTh help={help('dni')}>{t('people.dni')}</HelpTh>
                <HelpTh help={help('phone')}>{t('people.phone')}</HelpTh>
                <HelpTh help={help('profile')}>{label('profile')}</HelpTh>
                <HelpTh help={help('applications')} ta="right">
                  {label('applications')}
                </HelpTh>
                <HelpTh help={help('hired')} ta="right">
                  {label('hired')}
                </HelpTh>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {applicants.data.items.map(({ id, person, profile, applications }) => (
                <Table.Tr key={id}>
                  <Table.Td>
                    <Anchor component={Link} to={`${BASE_PATH}/applicants/${id}`}>
                      {person.full_name}
                    </Anchor>
                  </Table.Td>
                  <Table.Td>{formatDni(person.dni)}</Table.Td>
                  <Table.Td>{person.phone || t('app.none')}</Table.Td>
                  <Table.Td>{profile || t('app.none')}</Table.Td>
                  <Table.Td ta="right">{applications.total}</Table.Td>
                  <Table.Td ta="right">{applications.hired}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {applicants.data && <Pager {...paging.pager(applicants.data.total)} />}
      <Modal opened={creating} onClose={() => setCreating(false)} title={label('create')} size="lg">
        {creating && <ApplicantForm onDone={() => setCreating(false)} />}
      </Modal>
    </Stack>
  )
}
