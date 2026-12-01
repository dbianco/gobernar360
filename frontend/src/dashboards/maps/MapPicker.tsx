import {
  CheckIcon,
  ColorSwatch,
  Combobox,
  Group,
  Pill,
  Stack,
  Text,
  TextInput,
  useCombobox,
} from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import type { MapBackground, ZoneRef } from '../../platform/geo/types'
import { normalize } from '../../platform/paging'
import { MAX_LAYERS } from './colours'
import type { LayerState, MapSelection } from './types'

interface Choice {
  /** `background:<key>`, `zone:<id>` or `layer:<key>`. */
  value: string
  name: string
  /** Also searched, not shown: a layer's group. */
  extra?: string
  selected: boolean
  disabled?: boolean
}

/** Every word typed, in any order and without minding accents, as searches elsewhere. */
function matches(choice: Choice, words: string[]) {
  const text = normalize(`${choice.name} ${choice.extra ?? ''}`)
  return words.every((word) => text.includes(word))
}

const toggle = (list: string[], item: string) =>
  list.includes(item) ? list.filter((other) => other !== item) : [...list, item]

/**
 * One searchable list of what the map can show: a background (one at a time), zones and
 * layers (several). Chosen zones and layers show as chips that remove them.
 */
export function MapPicker(props: {
  backgrounds: MapBackground[]
  zones: ZoneRef[]
  layers: LayerState[]
  value: MapSelection
  onChange: (value: MapSelection) => void
  /** The colour each chosen layer is drawn with, shown on its chip. */
  colours?: Record<string, string>
}) {
  const { t } = useTranslation()
  const { value, onChange } = props
  const [search, setSearch] = useState('')
  const combobox = useCombobox({ onDropdownClose: () => combobox.resetSelectedOption() })
  const full = value.layers.length >= MAX_LAYERS

  const groups = [
    {
      key: 'backgrounds',
      choices: props.backgrounds.map(
        (background): Choice => ({
          value: `background:${background.key}`,
          name: t(`settings.map.backgrounds.${background.key}.name`),
          selected: value.background === background.key,
        }),
      ),
    },
    {
      key: 'zones',
      choices: props.zones.map(
        (zone): Choice => ({
          value: `zone:${zone.id}`,
          name: zone.name,
          selected: value.zoneIds.includes(zone.id),
        }),
      ),
    },
    {
      key: 'layers',
      choices: props.layers.map((layer): Choice => {
        const selected = value.layers.includes(layer.key)
        return {
          value: `layer:${layer.key}`,
          name: layer.title,
          extra: layer.group,
          selected,
          disabled: full && !selected,
        }
      }),
    },
  ]
  const words = normalize(search).split(/\s+/).filter(Boolean)
  const shown = groups
    .map((group) => ({ ...group, choices: group.choices.filter((c) => matches(c, words)) }))
    .filter((group) => group.choices.length > 0)

  const choose = (choice: string) => {
    const [kind, id] = [choice.slice(0, choice.indexOf(':')), choice.slice(choice.indexOf(':') + 1)]
    if (kind === 'background') {
      onChange({ ...value, background: id })
      combobox.closeDropdown()
    } else if (kind === 'zone') onChange({ ...value, zoneIds: toggle(value.zoneIds, id) })
    else onChange({ ...value, layers: toggle(value.layers, id) })
  }

  const chips = [
    ...props.zones
      .filter((zone) => value.zoneIds.includes(zone.id))
      .map((zone) => ({ key: `zone:${zone.id}`, name: zone.name, colour: undefined })),
    ...props.layers
      .filter((layer) => value.layers.includes(layer.key))
      .map((layer) => ({
        key: `layer:${layer.key}`,
        name: layer.title,
        colour: props.colours?.[layer.key],
      })),
  ]

  return (
    <Stack gap="xs">
      <Combobox store={combobox} onOptionSubmit={choose}>
        <Combobox.Target>
          <TextInput
            label={t('maps.picker.label')}
            placeholder={t('maps.picker.placeholder')}
            value={search}
            onChange={(event) => {
              setSearch(event.currentTarget.value)
              combobox.openDropdown()
              combobox.updateSelectedOptionIndex()
            }}
            onClick={() => combobox.openDropdown()}
            onFocus={() => combobox.openDropdown()}
            onBlur={() => combobox.closeDropdown()}
          />
        </Combobox.Target>
        <Combobox.Dropdown>
          <Combobox.Options mah={360} style={{ overflowY: 'auto' }}>
            {shown.map((group) => (
              <Combobox.Group key={group.key} label={t(`maps.picker.${group.key}`)}>
                {group.choices.map((choice) => (
                  <Combobox.Option
                    key={choice.value}
                    value={choice.value}
                    selected={choice.selected}
                    disabled={choice.disabled}
                    aria-selected={choice.selected}
                  >
                    <Group gap="xs" wrap="nowrap">
                      {choice.selected ? <CheckIcon size={10} /> : <span style={{ width: 10 }} />}
                      <span>{choice.name}</span>
                    </Group>
                  </Combobox.Option>
                ))}
              </Combobox.Group>
            ))}
            {shown.length === 0 && <Combobox.Empty>{t('maps.picker.nothing')}</Combobox.Empty>}
          </Combobox.Options>
          {full && (
            <Combobox.Footer>
              <Text size="xs" c="dimmed">
                {t('maps.picker.layersLimit', { count: MAX_LAYERS })}
              </Text>
            </Combobox.Footer>
          )}
        </Combobox.Dropdown>
      </Combobox>
      {chips.length > 0 && (
        <Pill.Group>
          {chips.map((chip) => (
            <Pill
              key={chip.key}
              withRemoveButton
              onRemove={() => choose(chip.key)}
              removeButtonProps={{
                'aria-label': t('maps.picker.remove', { name: chip.name }),
                // Also for those who use the keyboard or a screen reader.
                'aria-hidden': false,
                tabIndex: 0,
              }}
            >
              <Group gap={4} wrap="nowrap" component="span">
                {chip.colour && <ColorSwatch size={10} color={chip.colour} component="span" />}
                {chip.name}
              </Group>
            </Pill>
          ))}
        </Pill.Group>
      )}
    </Stack>
  )
}
