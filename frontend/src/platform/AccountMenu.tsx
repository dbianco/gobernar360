import { Menu, Text, UnstyledButton } from '@mantine/core'
import { IconLogout, IconUser } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import classes from './AppShell.module.css'
import { useAuth } from './authContext'
import type { NavItem } from './navigation'

/** The user's name: their account, signing out and, on a phone, what the bottom menu lacks. */
export function AccountMenu({ more }: { more: NavItem[] }) {
  const { t } = useTranslation()
  const { me, logout } = useAuth()
  const name = me?.user.full_name ?? ''
  return (
    <Menu position="bottom-end" width="16rem">
      <Menu.Target>
        <UnstyledButton className={classes.account} aria-label={t('account.menu', { name })}>
          <IconUser size={20} stroke={1.5} aria-hidden />
          <Text component="span" truncate maw="16rem" visibleFrom="lg">
            {name}
          </Text>
        </UnstyledButton>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Label>{name}</Menu.Label>
        {more.map((item) => (
          <Menu.Item
            key={item.to}
            component={Link}
            to={item.to}
            fz="md"
            leftSection={<item.icon size={20} stroke={1.5} aria-hidden />}
          >
            {item.label}
          </Menu.Item>
        ))}
        <Menu.Item
          component={Link}
          to="/account"
          fz="md"
          leftSection={<IconUser size={20} stroke={1.5} aria-hidden />}
        >
          {t('account.link')}
        </Menu.Item>
        <Menu.Item
          fz="md"
          leftSection={<IconLogout size={20} stroke={1.5} aria-hidden />}
          onClick={() => void logout()}
        >
          {t('app.logout')}
        </Menu.Item>
      </Menu.Dropdown>
    </Menu>
  )
}
