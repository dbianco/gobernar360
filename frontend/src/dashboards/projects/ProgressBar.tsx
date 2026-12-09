import { Group, Progress, Text } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { formatPercent } from '../../platform/format'

/** How much has been done, as a bar and in words; or that nothing measures it. */
export function ProgressBar(props: { value: number | null; large?: boolean }) {
  const { t } = useTranslation()
  if (props.value === null) return <Text c="dimmed">{t('projects.plan.unmeasured')}</Text>
  return (
    <Group gap="sm" wrap="nowrap">
      {/* The number says it: the bar is only to compare. */}
      <Progress value={props.value} size={props.large ? 'xl' : 'lg'} flex={1} aria-hidden />
      <Text fw={600} fz={props.large ? 'h2' : undefined} miw="3.25rem" ta="right">
        {formatPercent(props.value)}
      </Text>
    </Group>
  )
}
