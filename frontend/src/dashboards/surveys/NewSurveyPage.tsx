import { Anchor, Stack, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'

import { BASE_PATH } from './api'
import { SurveyForm } from './SurveyForm'

export function NewSurveyPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  return (
    <Stack>
      <Anchor component={Link} to={`${BASE_PATH}/surveys`} size="sm">
        {t('surveys.detail.back')}
      </Anchor>
      <Title order={3}>{t('surveys.list.create')}</Title>
      <SurveyForm
        onSaved={(survey) => navigate(`${BASE_PATH}/surveys/${survey.id}`, { replace: true })}
      />
    </Stack>
  )
}
