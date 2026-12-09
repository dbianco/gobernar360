import { Alert, Anchor, Button, Group, Stack, Text, TextInput, Timeline, Title } from '@mantine/core'
import {
  IconCheck,
  IconClockPause,
  IconInbox,
  IconRefresh,
  IconTool,
  IconUserCheck,
  IconX,
} from '@tabler/icons-react'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'

import { ApiError } from '../../api/client'
import { errorMessage } from '../../platform/errorMessage'
import { formatTimestampDate } from '../../platform/format'
import {
  formPath,
  plainCode,
  type StepState,
  type Tracked,
  trackingPath,
  useComplaintForm,
  useTracked,
  writtenCode,
} from './api'
import { Frame } from '../Frame'

const ICONS: Record<StepState, typeof IconCheck> = {
  received: IconInbox,
  assigned: IconUserCheck,
  in_progress: IconTool,
  waiting: IconClockPause,
  resolved: IconCheck,
  closed: IconCheck,
  rejected: IconX,
  reopened: IconRefresh,
}

function Progress({ tracked }: { tracked: Tracked }) {
  const { t } = useTranslation()
  const label = (key: string, options = {}) => t(`public.complaints.${key}`, options)
  return (
    <Stack gap="md" component="section" aria-label={label('progress')}>
      <div>
        <Title order={2}>{label('number', { number: tracked.number })}</Title>
        <Text c="dimmed">
          {label('sentOn', { type: tracked.type, date: formatTimestampDate(tracked.received_at) })}
        </Text>
        {tracked.photos > 0 && (
          <Text size="sm" c="dimmed">
            {label('photosReceived', { count: tracked.photos })}
          </Text>
        )}
      </div>
      <Alert color="blue" title={label(`states.${tracked.state}`)}>
        {label(`stateHelp.${tracked.state}`)}
      </Alert>
      <Timeline active={tracked.steps.length - 1} bulletSize={28} lineWidth={2}>
        {tracked.steps.map((step) => {
          const Icon = ICONS[step.state]
          return (
            <Timeline.Item
              key={step.at + step.state}
              bullet={<Icon size={16} aria-hidden />}
              title={label(`states.${step.state}`)}
            >
              <Text size="sm" c="dimmed">
                {formatTimestampDate(step.at)}
              </Text>
              {step.message && (
                <Text mt={4} style={{ whiteSpace: 'pre-wrap' }}>
                  {step.message}
                </Text>
              )}
            </Timeline.Item>
          )
        })}
      </Timeline>
    </Stack>
  )
}

function CodeForm(props: { code: string; looking: boolean; onLook: (code: string) => void }) {
  const { t } = useTranslation()
  const [typed, setTyped] = useState(() => (props.code ? writtenCode(props.code) : ''))

  function look(event: FormEvent) {
    event.preventDefault()
    props.onLook(plainCode(typed))
  }

  return (
    <form onSubmit={look}>
      <Group align="flex-end" gap="xs">
        <TextInput
          flex={1}
          miw={200}
          label={t('public.complaints.code')}
          description={t('public.complaints.codeExample')}
          required
          withAsterisk={false}
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          maxLength={20}
          value={typed}
          onChange={(event) => setTyped(event.currentTarget.value)}
        />
        <Button type="submit" loading={props.looking}>
          {t('public.complaints.look')}
        </Button>
      </Group>
    </form>
  )
}

/** How a complaint is going, for whoever has its code. */
export default function TrackingPage() {
  const { t } = useTranslation()
  const { slug = '' } = useParams()
  const { hash } = useLocation()
  const navigate = useNavigate()
  const code = plainCode(hash)
  const form = useComplaintForm(slug)
  const tracked = useTracked(slug, code)
  const label = (key: string) => t(`public.complaints.${key}`)
  const unknown = tracked.error instanceof ApiError && tracked.error.status === 404

  return (
    <Frame form={form} title={label('trackingTitle')}>
      {(info) => (
        <>
          <CodeForm
            // Another link opened in the same window is another code.
            key={code}
            code={code}
            looking={tracked.isFetching}
            onLook={(next) => {
              if (next === code) void tracked.refetch()
              else navigate(trackingPath(slug, next), { replace: true })
            }}
          />
          {tracked.isError && (
            <Alert color="red">{unknown ? label('unknownCode') : errorMessage(tracked.error)}</Alert>
          )}
          {tracked.data && <Progress tracked={tracked.data} />}
          {info.is_open && (
            <Anchor component={Link} to={formPath(slug)}>
              {label('report')}
            </Anchor>
          )}
        </>
      )}
    </Frame>
  )
}
