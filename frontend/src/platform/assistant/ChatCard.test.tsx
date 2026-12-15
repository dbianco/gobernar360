import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { makeMe } from '../../test/fixtures'
import { renderApp, t } from '../../test/render'
import { mockApi, mockApiError } from '../../test/server'
import { ChatCard } from './ChatCard'
import type { Conversation, ConversationItem, Message } from './types'

const label = (key: string, options = {}) => t(`assistant.chat.${key}`, options)

const message = (id: string, role: Message['role'], text: string, state = 'ready'): Message => ({
  id,
  role,
  text,
  state: state as Message['state'],
  created_at: '2026-12-15T12:00:00Z',
})
const CONVERSATION: Conversation = {
  id: 'c-1',
  title: 'Hola',
  outdated: false,
  messages: [message('m-1', 'user', 'Hola'), message('m-2', 'assistant', 'Hola, ¿qué querés ver?')],
}
const ITEM: ConversationItem = {
  id: 'c-1',
  title: 'Hola',
  created_at: '2026-12-15T12:00:00Z',
  outdated: false,
  messages: 2,
}

/** Pretend the screen is as wide as a desktop's, or as narrow as a phone's. */
function viewport(wide: boolean) {
  vi.spyOn(window, 'matchMedia').mockImplementation(
    (query) =>
      ({
        matches: wide,
        media: query,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      }) as unknown as MediaQueryList,
  )
}

function renderChat({
  items = [ITEM],
  conversation = CONVERSATION,
}: { items?: ConversationItem[]; conversation?: Conversation } = {}) {
  mockApi('get', '/assistant/conversations', items)
  mockApi('get', '/assistant/conversations/c-1', conversation)
  renderApp(<ChatCard />, { me: makeMe({ dashboards: { economic: 'viewer' } }) })
  return userEvent.setup()
}

beforeEach(() => {
  window.localStorage.clear()
  viewport(true)
})
afterEach(() => {
  vi.restoreAllMocks()
  window.localStorage.clear()
})

it('collapses to its header and opens again', async () => {
  const user = renderChat()
  const toggle = await screen.findByRole('button', { name: label('collapse') })
  expect(toggle).toHaveAttribute('aria-expanded', 'true')
  expect(await screen.findByText('Hola, ¿qué querés ver?')).toBeInTheDocument()

  await user.click(toggle)

  const closed = screen.getByRole('button', { name: label('expand') })
  expect(closed).toHaveAttribute('aria-expanded', 'false')
  expect(screen.queryByText('Hola, ¿qué querés ver?')).not.toBeInTheDocument()
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  expect(screen.getByText(label('title'))).toBeInTheDocument()

  await user.click(closed)

  expect(await screen.findByText('Hola, ¿qué querés ver?')).toBeInTheDocument()
})

it('starts closed on a narrow screen and open on a wide one', async () => {
  viewport(false)
  renderChat()

  expect(await screen.findByRole('button', { name: label('expand') })).toHaveAttribute(
    'aria-expanded',
    'false',
  )
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
})

it('remembers what the person chose', async () => {
  const user = renderChat()
  await user.click(await screen.findByRole('button', { name: label('collapse') }))

  expect(window.localStorage.getItem('g360.assistant.chat')).toBe('closed')
})

it('follows what was chosen before, whatever the width', async () => {
  window.localStorage.setItem('g360.assistant.chat', 'open')
  viewport(false)
  renderChat()

  expect(await screen.findByRole('button', { name: label('collapse') })).toBeInTheDocument()
  expect(await screen.findByRole('textbox')).toBeInTheDocument()
})

it('works when the browser keeps nothing', async () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new Error('blocked')
  })
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('blocked')
  })
  const user = renderChat()

  await user.click(await screen.findByRole('button', { name: label('collapse') }))

  expect(screen.getByRole('button', { name: label('expand') })).toBeInTheDocument()
})

it('sends the question, shows it at once, and shows that the answer is being written', async () => {
  let current: Conversation = { ...CONVERSATION, messages: [] }
  mockApi('get', '/assistant/conversations', [{ ...ITEM, messages: 0 }])
  mockApi('get', '/assistant/conversations/c-1', () => current)
  const posts = mockApi('post', '/assistant/conversations/c-1/messages', () => {
    current = {
      ...CONVERSATION,
      messages: [message('m-1', 'user', '¿Cómo vamos?'), message('m-2', 'assistant', '', 'pending')],
    }
    return current
  })
  renderApp(<ChatCard />, { me: makeMe({ dashboards: { economic: 'viewer' } }) })
  const user = userEvent.setup()

  await user.type(await screen.findByRole('textbox'), '¿Cómo vamos?')
  await user.click(screen.getByRole('button', { name: label('send') }))

  expect(await screen.findByText('¿Cómo vamos?')).toBeInTheDocument()
  expect(await screen.findByText(label('typing'))).toBeInTheDocument()
  expect(posts[0].body).toEqual({ text: '¿Cómo vamos?' })
  expect(screen.getByRole('button', { name: label('send') })).toBeDisabled()
  // The page asks again every two seconds until the answer is there.
  current = {
    ...CONVERSATION,
    messages: [message('m-1', 'user', '¿Cómo vamos?'), message('m-2', 'assistant', 'Bien.')],
  }
  expect(await screen.findByText('Bien.', {}, { timeout: 5000 })).toBeInTheDocument()
  expect(screen.queryByText(label('typing'))).not.toBeInTheDocument()
  expect(screen.getByRole('textbox')).toHaveValue('')
}, 10_000)

it('sends with Enter and writes a new line with Shift+Enter', async () => {
  const user = renderChat()
  const posts = mockApi('post', '/assistant/conversations/c-1/messages', CONVERSATION)
  const box = await screen.findByRole('textbox')

  await user.type(box, 'uno{Shift>}{Enter}{/Shift}dos')
  expect(box).toHaveValue('uno\ndos')
  await user.type(box, '{Enter}')

  await waitFor(() => expect(posts).toHaveLength(1))
  expect(posts[0].body).toEqual({ text: 'uno\ndos' })
})

it('does not send an empty question', async () => {
  renderChat()

  expect(await screen.findByRole('button', { name: label('send') })).toBeDisabled()
})

it('starts the conversation with the first question when there is none', async () => {
  mockApi('get', '/assistant/conversations', [])
  mockApi('post', '/assistant/conversations', { id: 'c-1' }, 201)
  mockApi('get', '/assistant/conversations/c-1', { ...CONVERSATION, messages: [] })
  const posts = mockApi('post', '/assistant/conversations/c-1/messages', CONVERSATION)
  renderApp(<ChatCard />, { me: makeMe({ dashboards: { economic: 'viewer' } }) })
  const user = userEvent.setup()

  await user.type(await screen.findByRole('textbox'), 'Hola')
  await user.click(screen.getByRole('button', { name: label('send') }))

  await waitFor(() => expect(posts).toHaveLength(1))
  expect(posts[0].body).toEqual({ text: 'Hola' })
})

it('offers questions to start with, and a suggestion sends its text', async () => {
  mockApi('get', '/assistant/conversations', [{ ...ITEM, messages: 0 }])
  mockApi('get', '/assistant/conversations/c-1', { ...CONVERSATION, messages: [] })
  const posts = mockApi('post', '/assistant/conversations/c-1/messages', CONVERSATION)
  renderApp(<ChatCard />, { me: makeMe({ dashboards: { economic: 'viewer' } }) })
  const user = userEvent.setup()

  await user.click(await screen.findByRole('button', { name: label('suggestions.changes') }))

  await waitFor(() => expect(posts).toHaveLength(1))
  expect(posts[0].body).toEqual({ text: label('suggestions.changes') })
})

it('keeps the question and says why when the limit was reached', async () => {
  const user = renderChat()
  mockApiError('post', '/assistant/conversations/c-1/messages', 429, 'assistant_limit')

  await user.type(await screen.findByRole('textbox'), 'Una más')
  await user.click(screen.getByRole('button', { name: label('send') }))

  expect(await screen.findByText(t('errors.assistant_limit'))).toBeInTheDocument()
  expect(screen.getByRole('textbox')).toHaveValue('Una más')
})

it('says that an answer could not be had', async () => {
  renderChat({
    conversation: {
      ...CONVERSATION,
      messages: [message('m-1', 'user', 'Hola', 'failed'), message('m-2', 'assistant', '', 'failed')],
    },
  })

  expect(await screen.findByText(label('failed'))).toBeInTheDocument()
})

it('replaces the box with a notice when the conversation is of an old report', async () => {
  const user = renderChat({ items: [ITEM], conversation: { ...CONVERSATION, outdated: true } })
  mockApi('post', '/assistant/conversations', { id: 'c-2' }, 201)
  mockApi('get', '/assistant/conversations/c-2', { ...CONVERSATION, id: 'c-2', messages: [] })

  expect(await screen.findByText(label('outdated'))).toBeInTheDocument()
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: label('new') }))

  // A new one, of today's report, has the box again.
  expect(await screen.findByRole('textbox')).toBeInTheDocument()
  expect(screen.queryByText(label('outdated'))).not.toBeInTheDocument()
})

it('starts another conversation on request', async () => {
  const user = renderChat()
  const posts = mockApi('post', '/assistant/conversations', { id: 'c-2' }, 201)
  mockApi('get', '/assistant/conversations/c-2', { ...CONVERSATION, id: 'c-2', messages: [] })

  await user.click(await screen.findByRole('button', { name: label('new') }))

  await waitFor(() => expect(posts).toHaveLength(1))
  expect(await screen.findByRole('button', { name: label('suggestions.summary') })).toBeInTheDocument()
})

it('sends nothing when Enter is pressed on an empty box', async () => {
  const user = renderChat()
  const posts = mockApi('post', '/assistant/conversations/c-1/messages', CONVERSATION)

  await user.type(await screen.findByRole('textbox'), '   {Enter}')

  expect(posts).toHaveLength(0)
})

it('says why a conversation could not be started and sends no question', async () => {
  mockApi('get', '/assistant/conversations', [])
  mockApiError('post', '/assistant/conversations', 409, 'report_not_ready')
  const posts = mockApi('post', '/assistant/conversations/c-1/messages', CONVERSATION)
  renderApp(<ChatCard />, { me: makeMe({ dashboards: { economic: 'viewer' } }) })
  const user = userEvent.setup()

  await user.type(await screen.findByRole('textbox'), 'Hola')
  await user.click(screen.getByRole('button', { name: label('send') }))

  expect(await screen.findByText(t('errors.report_not_ready'))).toBeInTheDocument()
  expect(posts).toHaveLength(0)
  expect(screen.getByRole('textbox')).toHaveValue('Hola')
})
