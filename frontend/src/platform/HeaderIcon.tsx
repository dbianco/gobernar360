import { ActionIcon, Anchor, HoverCard, Indicator, Stack, Text } from '@mantine/core'
import type { Icon } from '@tabler/icons-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

/** An icon with a count that shows a preview on hover and opens its list on click. */
export function HeaderIcon(props: {
  icon: Icon
  to: string
  /** Says the count too: it is what a screen reader gets of it. */
  label: string
  title: string
  count: number
  color: string
  children: ReactNode
}) {
  const { t } = useTranslation()
  return (
    <HoverCard width={360} position="bottom-end" shadow="md" openDelay={150} withinPortal>
      <HoverCard.Target>
        <Indicator
          label={props.count > 99 ? '99+' : props.count}
          disabled={props.count === 0}
          color={props.color}
          size={16}
          offset={4}
        >
          <ActionIcon
            component={Link}
            to={props.to}
            variant="default"
            bd="none"
            radius="xl"
            size="2.75rem"
            aria-label={props.label}
          >
            <props.icon size={22} stroke={1.5} aria-hidden />
          </ActionIcon>
        </Indicator>
      </HoverCard.Target>
      <HoverCard.Dropdown>
        <Stack gap="xs">
          <Text fw={600} size="sm">
            {props.title}
          </Text>
          {props.children}
          <Anchor component={Link} to={props.to} size="sm">
            {t('notices.seeAll')}
          </Anchor>
        </Stack>
      </HoverCard.Dropdown>
    </HoverCard>
  )
}
