import {
  ActionIcon,
  Alert,
  Badge,
  Button,
  Group,
  Loader,
  Paper,
  Stack,
  Text,
  Textarea,
  Title,
} from '@mantine/core'
import { useMediaQuery } from '@mantine/hooks'
import { IconChevronDown, IconChevronUp, IconSend } from '@tabler/icons-react'
import { type KeyboardEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'

import {
  useConversation,
  useConversations,
  useCreateConversation,
  useSendMessage,
} from './api'
import { AssistantText } from './AssistantText'
import type { Message } from './types'

const STORAGE_KEY = 'g360.assistant.chat'
const SUGGESTIONS = ['indicators', 'changes', 'summary'] as const

/** What the person chose last time, or null: the page works without storage. */
function remembered(): boolean | null {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY)
    return value === null ? null : value === 'open'
  } catch {
    return null
  }
}

function remember(open: boolean) {
  try {
    window.localStorage.setItem(STORAGE_KEY, open ? 'open' : 'closed')
  } catch {
    // Not remembered, and nothing else depends on it.
  }
}

function Bubble({ message }: { message: Message }) {
  const { t } = useTranslation()
  const mine = message.role === 'user'
  return (
    <Group justify={mine ? 'flex-end' : 'flex-start'} wrap="nowrap">
      <Paper
        p="sm"
        radius="md"
        maw="85%"
        bg={mine ? 'var(--mantine-primary-color-light)' : 'var(--mantine-color-default)'}
        withBorder={!mine}
      >
        {message.state === 'pending' && (
          <Group gap="xs">
            <Loader size="xs" />
            <Text size="sm" c="dimmed">
              {t('assistant.chat.typing')}
            </Text>
          </Group>
        )}
        {message.state === 'failed' && (
          <Text size="sm" c="red">
            {mine ? message.text : t('assistant.chat.failed')}
          </Text>
        )}
        {message.state === 'ready' &&
          (mine ? <Text style={{ whiteSpace: 'pre-wrap' }}>{message.text}</Text> : (
            <AssistantText text={message.text} />
          ))}
      </Paper>
    </Group>
  )
}

/**
 * Questions about the day's report. It can be folded away: open by default where there is
 * room, and what the person chose is kept for next time.
 */
export function ChatCard() {
  const { t } = useTranslation()
  const wide = useMediaQuery('(min-width: 48em)', true, { getInitialValueInEffect: false })
  const [choice, setChoice] = useState<boolean | null>(remembered)
  const open = choice ?? wide
  const [text, setText] = useState('')
  // A conversation the person started or switched to; otherwise their newest one.
  const [picked, setPicked] = useState<string | null>(null)
  const conversations = useConversations()
  const newest = conversations.data?.find((item) => !item.outdated)?.id ?? null
  const id = picked ?? newest
  const conversation = useConversation(id)
  const creating = useCreateConversation()
  const sending = useSendMessage()

  const messages = conversation.data?.messages ?? []
  const waiting = messages.at(-1)?.state === 'pending'
  const outdated = conversation.data?.outdated === true
  const error = sending.error ?? creating.error

  function toggle() {
    remember(!open)
    setChoice(!open)
  }

  async function begin() {
    const started = await creating.create()
    if (started) setPicked(started.id)
    return started?.id
  }

  async function ask(question: string) {
    const asked = question.trim()
    if (!asked || waiting || sending.pending) return
    const target = id ?? (await begin())
    if (!target) return
    const result = await sending.send(target, asked)
    // A refused question stays in the box to be sent again or changed.
    if (result) {
      setPicked(target)
      setText('')
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    void ask(text)
  }

  return (
    <Paper withBorder p="lg" radius="md">
      <Stack gap="md">
        <Group justify="space-between" wrap="nowrap">
          <Group gap="xs">
            <Title order={3} size="h4">
              {t('assistant.chat.title')}
            </Title>
            {messages.length > 0 && (
              <Badge variant="light" aria-label={t('assistant.chat.count', { count: messages.length })}>
                {messages.length}
              </Badge>
            )}
          </Group>
          <ActionIcon
            variant="subtle"
            color="gray"
            aria-expanded={open}
            aria-label={t(open ? 'assistant.chat.collapse' : 'assistant.chat.expand')}
            onClick={toggle}
          >
            {open ? <IconChevronUp size={18} /> : <IconChevronDown size={18} />}
          </ActionIcon>
        </Group>

        {open && (
          <>
            {conversations.isPending && <Loader size="sm" />}
            {messages.length === 0 && !outdated && !conversations.isPending && (
              <Stack gap="xs" align="flex-start">
                <Text size="sm" c="dimmed">
                  {t('assistant.chat.suggestionsTitle')}
                </Text>
                <Group gap="xs">
                  {SUGGESTIONS.map((key) => (
                    <Button
                      key={key}
                      size="xs"
                      variant="light"
                      onClick={() => void ask(t(`assistant.chat.suggestions.${key}`))}
                    >
                      {t(`assistant.chat.suggestions.${key}`)}
                    </Button>
                  ))}
                </Group>
              </Stack>
            )}
            <Stack gap="sm" aria-live="polite">
              {messages.map((message) => (
                <Bubble key={message.id} message={message} />
              ))}
            </Stack>
            {error && <Alert color="red">{error}</Alert>}
            {outdated ? (
              <Alert color="yellow">
                <Group justify="space-between" wrap="wrap">
                  <Text size="sm">{t('assistant.chat.outdated')}</Text>
                  <Button size="xs" loading={creating.pending} onClick={() => void begin()}>
                    {t('assistant.chat.new')}
                  </Button>
                </Group>
              </Alert>
            ) : (
              <Stack gap="xs">
                <Textarea
                  aria-label={t('assistant.chat.input')}
                  placeholder={t('assistant.chat.placeholder')}
                  rows={3}
                  resize="vertical"
                  maxLength={2000}
                  value={text}
                  onChange={(event) => setText(event.currentTarget.value)}
                  onKeyDown={onKeyDown}
                />
                <Group justify="space-between">
                  {messages.length > 0 ? (
                    <Button
                      size="xs"
                      variant="subtle"
                      loading={creating.pending}
                      onClick={() => void begin()}
                    >
                      {t('assistant.chat.new')}
                    </Button>
                  ) : (
                    <span />
                  )}
                  <Button
                    leftSection={<IconSend size={16} />}
                    disabled={!text.trim() || waiting}
                    loading={sending.pending}
                    onClick={() => void ask(text)}
                  >
                    {t('assistant.chat.send')}
                  </Button>
                </Group>
              </Stack>
            )}
          </>
        )}
      </Stack>
    </Paper>
  )
}
