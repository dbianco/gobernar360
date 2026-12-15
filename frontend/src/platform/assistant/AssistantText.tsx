import { List, Stack, Text } from '@mantine/core'
import type { ReactNode } from 'react'

/**
 * The assistant's plain text: paragraphs, and lines that start with "- " as a list. It is
 * text that a model wrote from data people typed, so it is never read as HTML.
 */
export function AssistantText({ text }: { text: string }) {
  const blocks: ReactNode[] = []
  let items: string[] = []
  const closeList = () => {
    if (items.length === 0) return
    const list = items
    blocks.push(
      <List key={`list-${blocks.length}`} size="sm" spacing={4}>
        {list.map((item, index) => (
          <List.Item key={index}>{item}</List.Item>
        ))}
      </List>,
    )
    items = []
  }
  for (const line of text.split('\n')) {
    const bullet = /^\s*[-•]\s+(.*)$/.exec(line)
    if (bullet) {
      items.push(bullet[1])
      continue
    }
    closeList()
    if (line.trim()) blocks.push(<Text key={`p-${blocks.length}`}>{line.trim()}</Text>)
  }
  closeList()
  return <Stack gap="xs">{blocks}</Stack>
}
