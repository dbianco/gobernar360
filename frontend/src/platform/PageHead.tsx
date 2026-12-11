import { Title } from '@mantine/core'
import type { ReactNode } from 'react'

import classes from './PageHead.module.css'

/**
 * A page's title and, beside it, its sections. Fixed under the header while the page
 * scrolls; the sections wrap under the title when there is no room for both in one line.
 */
export function PageHead(props: { title: string; children?: ReactNode }) {
  return (
    <div className={classes.head} data-page-head>
      <Title order={2} className={classes.title}>
        {props.title}
      </Title>
      {props.children}
    </div>
  )
}
