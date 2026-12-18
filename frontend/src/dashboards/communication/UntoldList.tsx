import { Alert, Badge, Button, Group, Modal, Stack, Table, Text, Textarea } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { formatDate } from '../../platform/format'
import { HelpTh } from '../../platform/HelpTh'
import { send, useAction } from './api'
import { LinkToPost } from './LinkToPost'
import type { Achievement } from './types'

function Source({ achievement }: { achievement: Achievement }) {
  const { t } = useTranslation()
  return (
    <Badge variant="light" tt="none">
      {achievement.dashboard_key
        ? t(`${achievement.dashboard_key}.title`)
        : t('communication.achievements.manual')}
    </Badge>
  )
}

function Dismiss(props: { achievement: Achievement; onClose: () => void }) {
  const { t } = useTranslation()
  const action = useAction()
  const [reason, setReason] = useState('')

  async function submit() {
    const { source_kind, ref } = props.achievement
    const done = await action.run(() =>
      send('POST', '/achievements/dismiss', { source_kind, ref, reason: reason.trim() || null }),
    )
    if (done) props.onClose()
  }

  return (
    <Stack>
      {action.error && <Alert color="red">{action.error}</Alert>}
      <Text size="sm">{props.achievement.title}</Text>
      <Textarea
        label={t('communication.achievements.reason')}
        description={t('communication.achievements.reasonHint')}
        rows={3}
        maxLength={300}
        value={reason}
        onChange={(event) => setReason(event.currentTarget.value)}
      />
      <Group justify="flex-end">
        <Button variant="default" onClick={props.onClose}>
          {t('app.cancel')}
        </Button>
        <Button loading={action.pending} onClick={() => void submit()}>
          {t('communication.achievements.dismiss')}
        </Button>
      </Group>
    </Stack>
  )
}

/** What the management did and nobody told yet, and what was set aside. */
export function UntoldList(props: { achievements: Achievement[]; canEdit: boolean }) {
  const { t } = useTranslation()
  const action = useAction()
  const [linking, setLinking] = useState<Achievement | null>(null)
  const [dismissing, setDismissing] = useState<Achievement | null>(null)
  const label = (key: string, options = {}) => t(`communication.achievements.${key}`, options)
  const help = (key: string) => t(`communication.help.achievements.${key}`)
  const rows = props.achievements.filter((item) => item.state !== 'told')

  return (
    <Stack gap="xs" component="section" aria-label={label('pending')}>
      {action.error && <Alert color="red">{action.error}</Alert>}
      {rows.length === 0 && <Text c="dimmed">{label('nothingPending')}</Text>}
      {rows.length > 0 && (
        <Table.ScrollContainer minWidth={640}>
          <Table aria-label={label('pending')}>
            <Table.Thead>
              <Table.Tr>
                <HelpTh help={help('title')}>{label('title')}</HelpTh>
                <HelpTh help={help('source')}>{label('source')}</HelpTh>
                <HelpTh help={help('date')}>{label('date')}</HelpTh>
                <HelpTh help={help('state')}>{label('state')}</HelpTh>
                {props.canEdit && <Table.Th />}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((item) => (
                <Table.Tr key={`${item.source_kind}:${item.ref}`}>
                  <Table.Td>{item.title}</Table.Td>
                  <Table.Td>
                    <Source achievement={item} />
                  </Table.Td>
                  <Table.Td>{formatDate(item.occurred_on)}</Table.Td>
                  <Table.Td>
                    {item.state === 'dismissed'
                      ? label('dismissedState', { reason: item.dismissed_reason ?? '—' })
                      : label('untoldState')}
                  </Table.Td>
                  {props.canEdit && (
                    <Table.Td ta="right">
                      <Group gap="xs" justify="flex-end" wrap="nowrap">
                        {item.state === 'untold' ? (
                          <>
                            <Button size="compact-sm" onClick={() => setLinking(item)}>
                              {label('link')}
                            </Button>
                            <Button
                              size="compact-sm"
                              variant="default"
                              onClick={() => setDismissing(item)}
                            >
                              {label('dismiss')}
                            </Button>
                          </>
                        ) : (
                          <Button
                            size="compact-sm"
                            variant="default"
                            onClick={() =>
                              void action.run(() => send('POST', `/achievements/${item.id}/restore`))
                            }
                          >
                            {label('restore')}
                          </Button>
                        )}
                      </Group>
                    </Table.Td>
                  )}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      <Modal opened={linking !== null} onClose={() => setLinking(null)} title={label('link')} size="lg">
        {linking && <LinkToPost achievement={linking} onClose={() => setLinking(null)} />}
      </Modal>
      <Modal
        opened={dismissing !== null}
        onClose={() => setDismissing(null)}
        title={label('dismiss')}
      >
        {dismissing && <Dismiss achievement={dismissing} onClose={() => setDismissing(null)} />}
      </Modal>
    </Stack>
  )
}
