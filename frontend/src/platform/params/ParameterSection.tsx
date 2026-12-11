import { Stack, Text, Title } from '@mantine/core'
import type { ReactNode } from 'react'

/**
 * A block of a parameters page: what it is, what it is for, and its controls. The line
 * under the title is what turns a bare list into something a person can understand.
 */
export function ParameterSection(props: {
  title: string
  /** What the parameter is used for, in a sentence or two. */
  description: string
  children: ReactNode
}) {
  return (
    <Stack gap="xs" component="section" aria-label={props.title}>
      <Title order={4}>{props.title}</Title>
      <Text size="sm" c="dimmed">
        {props.description}
      </Text>
      {props.children}
    </Stack>
  )
}
