import { Menu, UnstyledButton } from '@mantine/core'
import { IconHome } from '@tabler/icons-react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router-dom'

import classes from './AppShell.module.css'
import { GROUP_ICONS, isActive, type NavGroup } from './navigation'

/** The groups of the menu on a phone, at hand at the bottom of the screen. */
export function BottomMenu({ groups }: { groups: NavGroup[] }) {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  return (
    <>
      <Link
        to="/"
        className={classes.tab}
        data-active={pathname === '/'}
        aria-current={pathname === '/' ? 'page' : undefined}
      >
        <IconHome size={22} stroke={1.5} aria-hidden />
        {t('nav.home')}
      </Link>
      {groups.map((group) => {
        const GroupIcon = GROUP_ICONS[group.key]
        return (
          <Menu key={group.key} position="top" width="16rem">
            <Menu.Target>
              <UnstyledButton
                className={classes.tab}
                data-active={group.items.some((item) => isActive(pathname, item.to))}
              >
                <GroupIcon size={22} stroke={1.5} aria-hidden />
                {t(`nav.groupsShort.${group.key}`)}
              </UnstyledButton>
            </Menu.Target>
            <Menu.Dropdown>
              <Menu.Label>{t(`nav.groups.${group.key}`)}</Menu.Label>
              {group.items.map((item) => (
                <Menu.Item
                  key={item.to}
                  component={Link}
                  to={item.to}
                  fz="md"
                  leftSection={<item.icon size={22} stroke={1.5} aria-hidden />}
                  aria-current={isActive(pathname, item.to) ? 'page' : undefined}
                >
                  {item.label}
                </Menu.Item>
              ))}
            </Menu.Dropdown>
          </Menu>
        )
      })}
    </>
  )
}
