import { Stack, Tabs, Text } from '@mantine/core'
import { type ReactNode, useState } from 'react'

export interface ParameterTab {
  value: string
  label: string
  /** How many things it holds, written beside its name. */
  count?: number
  content: ReactNode
}

/**
 * The sections of a parameters page as tabs. A tab is built when first opened and then
 * only hidden, so what is half typed in it is kept.
 */
export function ParameterTabs(props: { tabs: ParameterTab[]; defaultValue?: string }) {
  const [active, setActive] = useState(props.defaultValue ?? props.tabs[0]?.value ?? '')
  const [opened, setOpened] = useState(() => new Set([active]))

  const choose = (value: string | null) => {
    if (value === null) return
    setActive(value)
    setOpened((previous) => new Set(previous).add(value))
  }

  return (
    <Tabs value={active} onChange={choose} keepMounted>
      <Tabs.List mb="md">
        {props.tabs.map((tab) => (
          <Tabs.Tab key={tab.value} value={tab.value}>
            {tab.label}
            {tab.count !== undefined && (
              <>
                {' '}
                <Text span c="dimmed">
                  {tab.count}
                </Text>
              </>
            )}
          </Tabs.Tab>
        ))}
      </Tabs.List>
      {props.tabs.map((tab) => (
        <Tabs.Panel key={tab.value} value={tab.value}>
          <Stack gap="xl">{opened.has(tab.value) ? tab.content : null}</Stack>
        </Tabs.Panel>
      ))}
    </Tabs>
  )
}
