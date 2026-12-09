import { useQueryClient } from '@tanstack/react-query'

import { api } from '../../api/client'
import { useAction } from '../useAction'
import { useSettingsScope } from './scope'
import type { MunicipalitySettings } from './types'

const CHOICES = ['cidi_enabled', 'cidi_staff_enabled', 'cidi_residents_enabled'] as const
export type CidiChoice = (typeof CHOICES)[number]

/** Changes one of the things a municipality chooses about CiDi, which the API takes together. */
export function useSaveCidi(settings: MunicipalitySettings) {
  const queryClient = useQueryClient()
  const { base, settingsKey } = useSettingsScope()
  // Whoever turns it off may have signed in with it.
  const action = useAction(['me'])
  const change = (choice: CidiChoice, enabled: boolean) =>
    action.run(async () => {
      const chosen = Object.fromEntries(CHOICES.map((key) => [key, settings[key]]))
      const saved = await api<MunicipalitySettings>(`${base}/settings/cidi`, {
        method: 'PUT',
        body: { ...chosen, [choice]: enabled },
      })
      queryClient.setQueryData(settingsKey, saved)
    })
  return { action, change }
}
