import { expect, it, vi } from 'vitest'

import { leaveFor } from './leaveFor'

it('takes the whole page to the address', () => {
  const assign = vi.fn()
  vi.stubGlobal('location', { ...window.location, assign })
  leaveFor('https://cidi.test/')
  expect(assign).toHaveBeenCalledWith('https://cidi.test/')
  vi.unstubAllGlobals()
})
