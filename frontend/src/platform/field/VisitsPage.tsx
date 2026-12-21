import { Alert, Badge, Group, Loader, Modal, Stack, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useConfirm } from '../confirmContext'
import { errorMessage } from '../errorMessage'
import { Pager } from '../Pager'
import { useLocalTable } from '../paging'
import { dropVisit, orderVisits, useFieldAction, useVisits } from './api'
import { InspectionForm } from './InspectionForm'
import type { Visit } from './types'
import { VisitCard } from './VisitCard'

/** The day's list: what the signed-in member was given to visit, in the order they chose. */
export function VisitsList() {
  const { t } = useTranslation()
  const visits = useVisits()
  const action = useFieldAction()
  const confirm = useConfirm()
  const [inspecting, setInspecting] = useState<Visit | null>(null)

  const open = (visits.data ?? []).filter((visit) => visit.state === 'open')
  const done = (visits.data ?? []).filter((visit) => visit.state === 'done')
  // Each list has its own pages; the order is the whole list's, not the page's.
  const nobody = () => ''
  const openPage = useLocalTable('field.open', open, nobody)
  const donePage = useLocalTable('field.done', done, nobody)

  if (visits.isPending) return <Loader />
  if (visits.isError) return <Alert color="red">{errorMessage(visits.error)}</Alert>

  const move = (visit: Visit, by: -1 | 1) => {
    const ids = open.map((one) => one.id)
    const at = ids.indexOf(visit.id)
    ;[ids[at], ids[at + by]] = [ids[at + by], ids[at]]
    void action.run(() => orderVisits(ids))
  }
  const drop = async (visit: Visit) => {
    const accepted = await confirm({
      title: t('field.dropTitle'),
      message: t('field.dropMessage'),
      confirmLabel: t('field.dropConfirm'),
      danger: true,
    })
    if (accepted) void action.run(() => dropVisit(visit.id))
  }

  return (
    <Stack gap="md">
      {action.error && (
        <Alert color="red" withCloseButton onClose={action.clearError}>
          {action.error}
        </Alert>
      )}
      {open.length === 0 && <Text c="dimmed">{t('field.empty')}</Text>}
      {open.length > 0 && (
        <Group gap="xs">
          <Title order={3}>{t('field.openTitle')}</Title>
          <Badge variant="light" aria-hidden>
            {open.length}
          </Badge>
        </Group>
      )}
      {openPage.rows.map((visit) => {
        const index = open.indexOf(visit)
        return (
          <VisitCard
            key={visit.id}
            visit={visit}
            number={index + 1}
            onUp={index > 0 ? () => move(visit, -1) : undefined}
            onDown={index < open.length - 1 ? () => move(visit, 1) : undefined}
            // Of a record they may no longer know there is nothing to say.
            onInspect={visit.subject.access === 'visible' ? () => setInspecting(visit) : undefined}
            onDrop={() => drop(visit)}
          />
        )
      })}
      <Pager {...openPage.pager} />
      {done.length > 0 && (
        <Stack gap="xs">
          <Group gap="xs">
            <Title order={3}>{t('field.doneTitle')}</Title>
            <Badge variant="light" color="gray" aria-hidden>
              {done.length}
            </Badge>
          </Group>
          {donePage.rows.map((visit) => (
            <VisitCard key={visit.id} visit={visit} />
          ))}
          <Pager {...donePage.pager} />
        </Stack>
      )}
      <Modal
        opened={inspecting !== null}
        onClose={() => setInspecting(null)}
        title={t('field.form.title')}
      >
        {inspecting && (
          <InspectionForm
            subject={{
              dashboard_key: inspecting.subject.dashboard_key!,
              kind: inspecting.subject.kind,
              ref: inspecting.subject.ref!,
            }}
            visitId={inspecting.id}
            onDone={() => setInspecting(null)}
          />
        )}
      </Modal>
    </Stack>
  )
}
