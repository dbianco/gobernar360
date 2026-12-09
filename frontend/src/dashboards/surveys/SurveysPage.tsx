import { Alert, Button, Group, Loader, NativeSelect, Stack, Text } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { errorMessage } from '../../platform/errorMessage'
import { Pager } from '../../platform/Pager'
import { fitPage, usePaging } from '../../platform/paging'
import { SearchInput } from '../../platform/SearchInput'
import { BASE_PATH, KEY, useSurveys } from './api'
import { SurveysTable } from './SurveysTable'
import { STATES } from './types'

/** Every survey, the newest first. */
export function SurveysPage() {
  const { t } = useTranslation()
  const { me } = useAuth()
  const [filters, setFilters] = useState({ q: '', state: '' })
  const paging = usePaging('surveys.surveys')
  const surveys = useSurveys({ ...filters, limit: paging.limit, offset: paging.offset })
  fitPage(paging, surveys)
  const label = (key: string) => t(`surveys.list.${key}`)
  const change = (changes: Partial<typeof filters>) => {
    setFilters((current) => ({ ...current, ...changes }))
    // A different search starts again from its first page.
    paging.restart()
  }

  return (
    <Stack>
      <Group justify="space-between" align="flex-end">
        <Group align="flex-end">
          <SearchInput
            value={filters.q}
            onChange={(q) => change({ q })}
            placeholder={label('searchHint')}
          />
          <NativeSelect
            label={label('state')}
            value={filters.state}
            onChange={(event) => change({ state: event.currentTarget.value })}
            data={[
              { value: '', label: label('allStates') },
              ...STATES.map((state) => ({ value: state, label: t(`surveys.states.${state}`) })),
            ]}
          />
        </Group>
        {hasLevel(me, KEY, 'editor') && (
          <Button component={Link} to={`${BASE_PATH}/surveys/new`}>
            {label('create')}
          </Button>
        )}
      </Group>
      {surveys.isLoading && <Loader aria-label={t('app.loading')} />}
      {surveys.isError && <Alert color="red">{errorMessage(surveys.error)}</Alert>}
      {surveys.data?.total === 0 && (
        <Text c="dimmed">{label(filters.q || filters.state ? 'noMatches' : 'empty')}</Text>
      )}
      {surveys.data && surveys.data.items.length > 0 && (
        <SurveysTable surveys={surveys.data.items} label={label('tableLabel')} />
      )}
      {surveys.data && <Pager {...paging.pager(surveys.data.total)} />}
    </Stack>
  )
}
