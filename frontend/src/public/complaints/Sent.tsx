import { Alert, Anchor, Button, Group, Paper, Stack, Text, Title } from '@mantine/core'
import { IconCheck, IconCopy, IconShare } from '@tabler/icons-react'
import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { useCopy } from '../../platform/useCopy'
import { type ComplaintFormInfo, type Submitted, trackingPath, writtenCode } from './api'

/** It was received: the code to follow it, which is told only here. */
export function Sent(props: {
  form: ComplaintFormInfo
  sent: Submitted
  /** Photos that did not arrive. */
  missing: number
  retrying: boolean
  onRetry: () => void
  onAnother: () => void
}) {
  const { t } = useTranslation()
  const { form, sent } = props
  const label = (key: string, options = {}) => t(`public.complaints.${key}`, options)
  const { copied, copy } = useCopy()
  const heading = useRef<HTMLHeadingElement>(null)
  const code = writtenCode(sent.code)
  const path = trackingPath(form.slug, sent.code)
  const link = window.location.origin + path

  // What was on the screen is gone: whoever listens to it has to be told what is there now.
  useEffect(() => {
    window.scrollTo(0, 0)
    heading.current?.focus()
  }, [])

  async function share() {
    // Closing it without choosing anything is not a failure.
    const data = { title: label('shareTitle', { number: sent.number }), text: code, url: link }
    await navigator.share(data).catch(() => undefined)
  }

  return (
    <Stack gap="md">
      <Title order={2} ref={heading} tabIndex={-1} style={{ outline: 'none' }}>
        {label('received', { number: sent.number })}
      </Title>
      <Text>{label('receivedBody', { name: form.name })}</Text>
      <Paper withBorder p="lg" component="section" aria-label={label('code')}>
        <Stack gap="sm" align="center">
          <Text size="sm" c="dimmed">
            {label('code')}
          </Text>
          <Text fz="2rem" fw={700} lts="0.06em" ta="center" data-code={sent.code}>
            {code}
          </Text>
          <Text size="sm" ta="center">
            {label('codeHint')}
          </Text>
          <Group gap="xs" justify="center">
            <Button
              variant="default"
              leftSection={copied ? <IconCheck size={18} aria-hidden /> : <IconCopy size={18} aria-hidden />}
              onClick={() => void copy(`${code}\n${link}`)}
            >
              {label(copied ? 'copied' : 'copy')}
            </Button>
            {'share' in navigator && (
              <Button
                variant="default"
                leftSection={<IconShare size={18} aria-hidden />}
                onClick={() => void share()}
              >
                {label('share')}
              </Button>
            )}
          </Group>
        </Stack>
      </Paper>
      {props.missing > 0 && (
        <Alert color="orange" title={label('photosMissing', { count: props.missing })}>
          <Stack gap="xs" align="flex-start">
            <Text size="sm">{label('photosMissingBody')}</Text>
            <Button size="xs" variant="default" loading={props.retrying} onClick={props.onRetry}>
              {label('retryPhotos')}
            </Button>
          </Stack>
        </Alert>
      )}
      <Group gap="md">
        <Button component={Link} to={path}>
          {label('follow')}
        </Button>
        <Anchor component="button" type="button" onClick={props.onAnother}>
          {label('another')}
        </Anchor>
      </Group>
    </Stack>
  )
}
