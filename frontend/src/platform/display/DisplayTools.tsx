import {
  Group,
  Menu,
  Text,
  Tooltip,
  UnstyledButton,
  useComputedColorScheme,
  useMantineColorScheme,
} from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import classes from './DisplayTools.module.css'
import { LampIcon } from './LampIcon'
import { applyTextSize, readTextSize, TEXT_SIZES, type TextSize } from './textSize'

const TIP = { withArrow: true, events: { hover: true, focus: true, touch: false } } as const

function TextSizeMenu() {
  const { t } = useTranslation()
  const [size, setSize] = useState(readTextSize)
  const choose = (next: TextSize) => {
    applyTextSize(next)
    setSize(next)
  }
  return (
    // It stays open, so that sizes can be compared.
    <Menu position="bottom-end" closeOnItemClick={false} width="15rem">
      <Menu.Target>
        <UnstyledButton className={classes.letters} aria-label={t('display.textSize')}>
          {/* One span per pair: each has its own size. */}
          <span aria-hidden>Aa</span>
          <span aria-hidden>Bb</span>
          <span aria-hidden>Cc</span>
        </UnstyledButton>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Label>{t('display.textSize')}</Menu.Label>
        <Menu.RadioGroup value={size} onChange={(value) => choose(value as TextSize)}>
          {(Object.keys(TEXT_SIZES) as TextSize[]).map((option) => (
            <Menu.RadioItem
              key={option}
              value={option}
              fz="md"
              rightSection={
                <Text component="span" fw={600} fz={`${TEXT_SIZES[option]}rem`} aria-hidden>
                  AaBbCc
                </Text>
              }
            >
              {t(`display.sizes.${option}`)}
            </Menu.RadioItem>
          ))}
        </Menu.RadioGroup>
      </Menu.Dropdown>
    </Menu>
  )
}

function ThemeButton() {
  const { t } = useTranslation()
  const { setColorScheme } = useMantineColorScheme()
  const scheme = useComputedColorScheme('light', { getInitialValueInEffect: false })
  const other = scheme === 'dark' ? 'light' : 'dark'
  const label = t(`display.${other}Theme`)
  return (
    <Tooltip label={label} {...TIP}>
      <UnstyledButton
        className={classes.tool}
        aria-label={label}
        onClick={() => setColorScheme(other)}
      >
        <LampIcon lit={scheme === 'light'} />
      </UnstyledButton>
    </Tooltip>
  )
}

/** How the screen looks: the size of the letters and the theme. Each browser keeps its own. */
export function DisplayTools() {
  return (
    <Group gap="xs" wrap="nowrap">
      <TextSizeMenu />
      <ThemeButton />
    </Group>
  )
}
