import { UnstyledButton } from '@mantine/core'
import { IconChevronDown } from '@tabler/icons-react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router-dom'

import classes from './AppShell.module.css'
import { GROUP_ICONS, type GroupKey, isActive, type NavGroup, type NavItem } from './navigation'

function MenuLink({ item }: { item: NavItem }) {
  const { pathname } = useLocation()
  return (
    <li>
      <Link
        to={item.to}
        className={classes.link}
        aria-current={isActive(pathname, item.to) ? 'page' : undefined}
      >
        <item.icon size={22} stroke={1.5} aria-hidden />
        {item.label}
      </Link>
    </li>
  )
}

function Group(props: { group: NavGroup; open: boolean; onToggle: () => void }) {
  const { t } = useTranslation()
  const id = useId()
  const GroupIcon = GROUP_ICONS[props.group.key]
  return (
    <li>
      <UnstyledButton
        className={`${classes.link} ${classes.group}`}
        aria-expanded={props.open}
        aria-controls={id}
        onClick={props.onToggle}
      >
        <GroupIcon size={22} stroke={1.5} aria-hidden />
        {t(`nav.groups.${props.group.key}`)}
        <IconChevronDown size={18} stroke={1.5} className={classes.chevron} aria-hidden />
      </UnstyledButton>
      <ul id={id} className={`${classes.list} ${classes.inner}`} hidden={!props.open}>
        {props.group.items.map((item) => (
          <MenuLink key={item.to} item={item} />
        ))}
      </ul>
    </li>
  )
}

/**
 * The menu at the side: one group open at a time, the one of the page to begin with. A group
 * of which the member sees a single thing is that thing.
 */
export function SideMenu(props: { first: NavItem[]; groups: NavGroup[]; last: NavItem[] }) {
  const { pathname } = useLocation()
  const current =
    props.groups.find((group) => group.items.some((item) => isActive(pathname, item.to)))?.key ??
    null
  // What was opened or closed by hand holds until the page changes of group.
  const [choice, setChoice] = useState<{ at: GroupKey | null; open: GroupKey | null }>({
    at: current,
    open: current,
  })
  const open = choice.at === current ? choice.open : current

  return (
    <>
      <ul className={classes.list}>
        {props.first.map((item) => (
          <MenuLink key={item.to} item={item} />
        ))}
        {props.groups.map((group) =>
          group.items.length === 1 ? (
            <MenuLink key={group.key} item={group.items[0]} />
          ) : (
            <Group
              key={group.key}
              group={group}
              open={open === group.key}
              onToggle={() =>
                setChoice({ at: current, open: open === group.key ? null : group.key })
              }
            />
          ),
        )}
      </ul>
      <ul className={`${classes.list} ${classes.end}`}>
        {props.last.map((item) => (
          <MenuLink key={item.to} item={item} />
        ))}
      </ul>
    </>
  )
}
