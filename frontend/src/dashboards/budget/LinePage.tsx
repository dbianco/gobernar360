import { Alert, Anchor, Badge, Button, Group, Loader, Modal, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { hasLevel } from '../../platform/access'
import { useAuth } from '../../platform/authContext'
import { SubjectCommitments } from '../../platform/commitments/SubjectCommitments'
import { useConfirm } from '../../platform/confirmContext'
import { errorMessage } from '../../platform/errorMessage'
import { formatMoney, formatRatio } from '../../platform/format'
import { StatCard } from '../../platform/StatCard'
import { BASE_PATH, KEY, send, useAction, useClassifications, useLine } from './api'
import { AmountsModal } from './AmountsModal'
import { HistoryPanel } from './HistoryPanel'
import { LineForm } from './LineForm'
import { ModificationsPanel } from './ModificationsPanel'
import { MonthsPanel } from './MonthsPanel'
import type { LineDetail } from './types'

/** Everything about one line: what it has, how it is classified and what it moved. */
export function LinePage() {
  const { t } = useTranslation()
  const { id = '' } = useParams()
  const { me } = useAuth()
  const navigate = useNavigate()
  const line = useLine(id)
  const classifications = useClassifications()
  const action = useAction()
  const confirm = useConfirm()
  const [editing, setEditing] = useState(false)
  const [correcting, setCorrecting] = useState(false)
  const canEdit = hasLevel(me, KEY, 'editor')
  const data = line.data
  const label = (key: string, options = {}) => t(`budget.line.${key}`, options)
  const listPath = `${BASE_PATH}/lines${data ? `?year=${data.year}` : ''}`

  async function remove(shown: LineDetail) {
    const sure = await confirm({
      message: label('deleteConfirm', { name: shown.name }),
      confirmLabel: t('app.delete'),
      danger: true,
    })
    if (sure && (await action.run(() => send('DELETE', `/lines/${shown.id}`)))) navigate(listPath)
  }

  const money = (value: string | null) => formatMoney(value, data?.currency, 2)
  const isExpense = data?.kind === 'expense'

  return (
    <Stack>
      <Anchor component={Link} to={listPath}>
        {label('back')}
      </Anchor>
      {line.isLoading && <Loader aria-label={t('app.loading')} />}
      {line.isError && <Alert color="red">{errorMessage(line.error)}</Alert>}
      {action.error && <Alert color="red">{action.error}</Alert>}
      {data && (
        <>
          <Group justify="space-between" align="flex-start">
            <Stack gap={4}>
              <Title order={3}>{`${data.code} · ${data.name}`}</Title>
              <Group gap="xs">
                <Badge variant="outline" color="gray">
                  {label('of', { year: data.year })}
                </Badge>
                <Badge variant="outline" color="gray">
                  {t(`budget.kind.${data.kind}`)}
                </Badge>
              </Group>
            </Stack>
            {canEdit && (
              <Group gap="xs">
                <Button variant="default" onClick={() => setEditing(true)}>
                  {t('app.edit')}
                </Button>
                <Button variant="subtle" color="red" onClick={() => void remove(data)}>
                  {t('app.delete')}
                </Button>
              </Group>
            )}
          </Group>
          {data.categories.length > 0 && (
            <Paper withBorder p="md">
              <SimpleGrid cols={{ base: 1, xs: 2, md: 3 }}>
                {data.categories.map((entry) => (
                  <div key={entry.id}>
                    <Text size="xs" c="dimmed">
                      {classifications.data?.find(({ id }) => id === entry.classification_id)?.name}
                    </Text>
                    <Text>{`${entry.code} ${entry.name}`.trim()}</Text>
                  </div>
                ))}
              </SimpleGrid>
            </Paper>
          )}
          <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }}>
            <StatCard
              label={label(isExpense ? 'approved' : 'estimatedYear')}
              value={money(data.figures.approved)}
            />
            <StatCard label={t('budget.figures.current')} value={money(data.figures.current)} />
            <StatCard
              label={t(`budget.phases.${isExpense ? 'committed' : 'collected'}`)}
              value={money(data.figures.executed)}
              hint={formatRatio(data.figures.executed_ratio)}
            />
            <StatCard
              label={t(`budget.summary.${isExpense ? 'available' : 'pending'}`)}
              value={money(data.figures.available)}
            />
          </SimpleGrid>
          <MonthsPanel line={data} onCorrect={canEdit ? () => setCorrecting(true) : undefined} />
          <ModificationsPanel line={data} canEdit={canEdit} />
          {/* Only expenses are something others point at. */}
          {isExpense && (
            <SubjectCommitments subject={{ dashboard_key: KEY, kind: 'line', ref: data.id }} />
          )}
          <HistoryPanel line={data} />
          <AmountsModal
            lineId={correcting ? data.id : null}
            onClose={() => setCorrecting(false)}
          />
          <Modal
            opened={editing}
            onClose={() => setEditing(false)}
            title={t('budget.lineForm.editTitle')}
            size="lg"
          >
            {editing && (
              <LineForm
                budget={{ id: data.budget_id, currency: data.currency }}
                line={data}
                onSaved={() => setEditing(false)}
                onCancel={() => setEditing(false)}
              />
            )}
          </Modal>
        </>
      )}
    </Stack>
  )
}
