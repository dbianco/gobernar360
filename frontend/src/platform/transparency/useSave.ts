import { useState } from 'react'

import { ApiError } from '../../api/client'
import { useAction } from '../useAction'
import type { NamedText } from './types'

/**
 * Saves a table. When some of its texts name a person, `named` says which: the message alone
 * would not be enough to find them.
 */
export function useSave() {
  const action = useAction(['transparency', 'publication'])
  const [named, setNamed] = useState<NamedText[]>([])

  async function save(change: () => Promise<unknown>): Promise<boolean> {
    setNamed([])
    const done = await action.run(async () => {
      try {
        await change()
        return true
      } catch (error) {
        if (error instanceof ApiError && error.code === 'table_names_someone') {
          setNamed((error.details ?? []) as unknown as NamedText[])
        }
        throw error
      }
    })
    return done === true
  }

  return { ...action, save, named }
}
