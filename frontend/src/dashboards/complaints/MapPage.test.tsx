import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'

import { t } from '../../test/render'
import { mockApi } from '../../test/server'
import { MapPage } from './MapPage'
import { LAMP, LIGHTS } from './testData'
import { BASE, renderComplaints } from './testRender'

const list = (key: string) => t(`complaints.list.${key}`)

it('shows the open complaints, and those of the filters chosen', async () => {
  const requests = mockApi('get', `${BASE}/geo/complaints/features`, {
    restricted: false,
    total: 0,
    features: [],
    clusters: [],
    truncated: false,
  })
  renderComplaints(<MapPage />, { route: '/d/complaints/map' })
  const user = userEvent.setup()
  await screen.findByRole('region', { name: t('geo.map.labels.complaints.complaints') })
  await waitFor(() => expect(requests.at(-1)?.url.searchParams.get('state')).toBe('open'))

  await screen.findByRole('option', { name: LAMP.name })
  await screen.findByRole('option', { name: LIGHTS.name })
  await user.selectOptions(screen.getByLabelText(list('state')), '')
  await user.selectOptions(screen.getByLabelText(list('type')), LAMP.id)
  await user.selectOptions(screen.getByLabelText(list('area')), LIGHTS.id)
  await user.selectOptions(screen.getByLabelText(list('origin')), 'web')
  await user.type(screen.getByPlaceholderText(list('searchHint')), 'Moreno')

  await waitFor(() => {
    const asked = requests.at(-1)!.url.searchParams
    expect(asked.get('state')).toBeNull()
    expect(asked.get('type_id')).toBe(LAMP.id)
    expect(asked.get('area_id')).toBe(LIGHTS.id)
    expect(asked.get('origin')).toBe('web')
    expect(asked.get('q')).toBe('Moreno')
  })
})
