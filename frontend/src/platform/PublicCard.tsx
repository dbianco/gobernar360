import { Center, Group, Paper, Stack } from '@mantine/core'
import type { ReactNode } from 'react'

import { DisplayTools } from './display/DisplayTools'

/** The centred card of the pages people see before signing in. */
export function PublicCard({ children }: { children: ReactNode }) {
  return (
    <Stack mih="100vh" p="md" gap={0}>
      <Group justify="flex-end">
        <DisplayTools />
      </Group>
      <Center flex={1}>
        <Paper p="xl" w="100%" maw={440}>
          {children}
        </Paper>
      </Center>
    </Stack>
  )
}
