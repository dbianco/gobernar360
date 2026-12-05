import { Alert, Anchor, Badge, Button, Code, Group, Loader, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { type ReactNode, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { downloadUrl } from '../../api/client'
import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { SubjectCommitments } from '../../platform/commitments/SubjectCommitments'
import { useConfirm } from '../../platform/confirmContext'
import { errorMessage } from '../../platform/errorMessage'
import { formatDate, formatMoney } from '../../platform/format'
import { SubjectLabel } from '../../platform/subjects/SubjectLabel'
import { AwardsPanel } from './AwardsPanel'
import { BASE, BASE_PATH, KEY, send, useAction, useTender } from './api'
import { StateBadge } from './Badges'
import { closingText } from './format'
import { HistoryPanel } from './HistoryPanel'
import { MoveForm } from './MoveForm'
import { OffersPanel } from './OffersPanel'
import { TenderForm } from './TenderForm'
import type { Tender } from './types'

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      {/* A link to another record is not only text. */}
      <Text component="div" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
        {children}
      </Text>
    </div>
  )
}

function Data({ tender }: { tender: Tender }) {
  const { t } = useTranslation()
  const label = (key: string) => t(`procurement.form.${key}`)
  const method = t(`procurement.methods.${tender.method}`)
  return (
    <Paper withBorder p="md">
      <Stack>
        <SimpleGrid cols={{ base: 1, xs: 2, md: 3 }}>
          <Field label={label('method')}>
            {method}
            {tender.method_details && tender.method_details !== method && (
              <Text size="sm" c="dimmed">
                {tender.method_details}
              </Text>
            )}
          </Field>
          <Field label={label('category')}>{t(`procurement.categories.${tender.category}`)}</Field>
          <Field label={label('value')}>{formatMoney(tender.value, tender.currency, 2)}</Field>
          <Field label={label('opensOn')}>{formatDate(tender.opens_on)}</Field>
          <Field label={label('closesOn')}>
            {tender.closes_on ? closingText(tender) : t('app.none')}
          </Field>
          {tender.budget_line && (
            <Field label={label('budget_line')}>
              <SubjectLabel subject={tender.budget_line} />
            </Field>
          )}
          {tender.project && (
            <Field label={label('project')}>
              <SubjectLabel subject={tender.project} />
            </Field>
          )}
        </SimpleGrid>
        {tender.description && <Field label={label('description')}>{tender.description}</Field>}
        {tender.rationale && <Field label={label('rationale')}>{tender.rationale}</Field>}
        {tender.method_rationale && (
          <Field label={label('methodRationale')}>{tender.method_rationale}</Field>
        )}
        {tender.internal_notes && (
          <Field label={label('internalNotes')}>{tender.internal_notes}</Field>
        )}
      </Stack>
    </Paper>
  )
}

/** Everything about one purchase, from the need to the last payment. */
export function TenderPage() {
  const { t } = useTranslation()
  const { id = '' } = useParams()
  const { me } = useAuth()
  const navigate = useNavigate()
  const tender = useTender(id)
  const action = useAction()
  const confirm = useConfirm()
  const [open, setOpen] = useState<'edit' | 'move' | null>(null)
  const canEdit = hasLevel(me, KEY, 'editor')
  const listPath = `${BASE_PATH}/tenders`
  const data = tender.data
  const label = (key: string, options = {}) => t(`procurement.detail.${key}`, options)
  const close = () => setOpen(null)

  async function remove(shown: Tender) {
    const sure = await confirm({
      message: label('deleteConfirm', { title: shown.title }),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (sure && (await action.run(() => send('DELETE', `/tenders/${shown.id}`)))) {
      void navigate(listPath)
    }
  }

  return (
    <Stack>
      <Anchor component={Link} to={listPath}>
        {label('back')}
      </Anchor>
      {tender.isLoading && <Loader aria-label={t('app.loading')} />}
      {tender.isError && <Alert color="red">{errorMessage(tender.error)}</Alert>}
      {action.error && <Alert color="red">{action.error}</Alert>}
      {data && (
        <>
          <Group justify="space-between" align="flex-start">
            <Stack gap={4}>
              <Title order={3}>{data.title}</Title>
              <Group gap="xs">
                <StateBadge of="tender" status={data.status} />
                <Text size="sm" c="dimmed">
                  {label('since', { date: formatDate(data.status_since) })}
                </Text>
                <Badge variant="outline" color="gray" style={{ textTransform: 'none' }}>
                  {[label('number', { number: data.number }), data.reference, data.year]
                    .filter(Boolean)
                    .join(' · ')}
                </Badge>
                {data.receiving && (
                  <Badge variant="outline" color="cyan" style={{ textTransform: 'none' }}>
                    {label('receiving', { until: closingText(data) })}
                  </Badge>
                )}
              </Group>
            </Stack>
            {canEdit && (
              <Group gap="xs">
                {data.moves.length > 0 && (
                  <Button onClick={() => setOpen('move')}>{t('procurement.moves.title')}</Button>
                )}
                {data.status !== 'withdrawn' && (
                  <Button variant="default" onClick={() => setOpen('edit')}>
                    {t('app.edit')}
                  </Button>
                )}
                {data.status === 'planning' && (
                  <Button variant="subtle" color="red" onClick={() => void remove(data)}>
                    {t('app.delete')}
                  </Button>
                )}
              </Group>
            )}
          </Group>
          <Data tender={data} />
          <OffersPanel tender={data} canEdit={canEdit} />
          <AwardsPanel tender={data} canEdit={canEdit} />
          <SubjectCommitments subject={{ dashboard_key: KEY, kind: 'tender', ref: data.id }} />
          <HistoryPanel tender={data} canEdit={canEdit} />
          <Stack gap={4} component="section" aria-label={label('openData')}>
            <Title order={4}>{label('openData')}</Title>
            <Text size="sm" c="dimmed">
              {label('openDataHint')}
            </Text>
            <Group gap="sm">
              <Code>{data.ocid}</Code>
              <Anchor href={downloadUrl(`${BASE}/tenders/${data.id}/release.json`)}>
                {label('downloadRelease')}
              </Anchor>
            </Group>
          </Stack>
          {open === 'edit' && <TenderForm tender={data} onDone={close} />}
          {open === 'move' && <MoveForm tender={data} onDone={close} />}
        </>
      )}
    </Stack>
  )
}
