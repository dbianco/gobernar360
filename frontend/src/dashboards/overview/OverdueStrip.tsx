import { Text } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { PATH, useNotifications } from '../../platform/commitments/api'
import { formatDate } from '../../platform/format'
import { StatusLight } from '../../platform/status/StatusLight'
import classes from './AreaTile.module.css'

/** What the member owes and is late, before anything else. Nothing when nothing is. */
export function OverdueStrip() {
  const { t } = useTranslation()
  const { data } = useNotifications()
  const overdue = (data?.mine ?? []).filter((row) => row.state === 'overdue')
  const oldest = [...overdue].sort((a, b) => a.due_date.localeCompare(b.due_date)).at(0)
  if (!oldest) return null

  const others = overdue.length - 1
  return (
    <section className={classes.strip} aria-label={t('overview.overdue.title')}>
      <StatusLight color="red" size={32} />
      <div>
        <Text fw={500}>{oldest.description}</Text>
        <Text>
          {t('overview.overdue.since', { date: formatDate(oldest.due_date) })}
          {others > 0 && ` ${t('overview.overdue.more', { count: others })}`}
        </Text>
      </div>
      <Link to={others > 0 ? PATH : `${PATH}/${oldest.id}`} className={classes.stripLink}>
        {t(others > 0 ? 'overview.overdue.openAll' : 'overview.overdue.open')}
      </Link>
    </section>
  )
}
