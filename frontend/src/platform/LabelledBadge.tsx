import { Badge, type BadgeProps } from '@mantine/core'
import { useTranslation } from 'react-i18next'

interface Props<Value extends string> extends Omit<BadgeProps, 'color' | 'children'> {
  value: Value
  /** The color of each value. The label always accompanies it: a color alone says nothing. */
  colors: Record<Value, string>
  /** The text of `value` is `<labels>.<value>` in the locale. */
  labels: string
}

/** A state, a severity or a kind written out, in the color its value has. */
export function LabelledBadge<Value extends string>({ value, colors, labels, ...rest }: Props<Value>) {
  const { t } = useTranslation()
  const text: string = `${labels}.${value}`
  return (
    <Badge variant="light" color={colors[value]} {...rest}>
      {t(text)}
    </Badge>
  )
}
