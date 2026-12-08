import { useQuery } from '@tanstack/react-query'

import { api } from '../../api/client'
import type { Bounds } from '../../platform/geo/geometry'
import type { MapBackground, PointGeometry } from '../../platform/geo/types'

export interface ComplaintFormInfo {
  slug: string
  name: string
  kind: 'municipality' | 'commune'
  /** Whether one can be sent. Those already sent can be followed anyway. */
  is_open: boolean
  notice: string
  types: { id: string; name: string }[]
  /** Of the municipality's zones; null when it has drawn none. */
  bounds: Bounds | null
  background: MapBackground
  max_photos: number
  /** Days what they say of themselves is kept after the complaint ends. */
  contact_days: number
}

export interface Submission {
  type_id: string
  address: string
  description: string
  location: PointGeometry | null
  contact_name: string
  contact_email: string | null
  contact_phone: string
  /** Filled in only by what is not a person. */
  website: string
}

export interface Submitted {
  number: number
  code: string
}

export const STEP_STATES = [
  'received',
  'assigned',
  'in_progress',
  'waiting',
  'resolved',
  'closed',
  'rejected',
  'reopened',
] as const
export type StepState = (typeof STEP_STATES)[number]

export interface Tracked {
  number: number
  type: string
  received_at: string
  state: StepState
  photos: number
  steps: { state: StepState; at: string; message: string }[]
}

const base = (slug: string) => `/public/${encodeURIComponent(slug)}/complaints`
const withCode = (code: string) => ({ 'X-Tracking-Code': code })

export const formPath = (slug: string) => `/p/${slug}/reclamos`

/**
 * The code goes after the #, which browsers do not send: it stays out of the logs of whatever
 * is in the middle.
 */
export const trackingPath = (slug: string, code = '') =>
  `${formPath(slug)}/seguimiento${code && `#${code}`}`

/** K7M4P2QX9R is easier to copy by hand as K7M4P-2QX9R; the API takes it both ways. */
export const writtenCode = (code: string) => `${code.slice(0, 5)}-${code.slice(5)}`

/** Without what it was written with: dashes, spaces, the # of a link. */
export const plainCode = (text: string) => text.toUpperCase().replace(/[^A-Z0-9]/g, '')

export function useComplaintForm(slug: string) {
  return useQuery({
    queryKey: ['public', slug, 'complaints'],
    queryFn: () => api<ComplaintFormInfo>(base(slug)),
    retry: false,
  })
}

/** How the complaint with this code is going. */
export function useTracked(slug: string, code: string) {
  return useQuery({
    queryKey: ['public', slug, 'complaints', 'tracking', code],
    queryFn: () => api<Tracked>(`${base(slug)}/tracking`, { headers: withCode(code) }),
    enabled: code !== '',
    retry: false,
  })
}

export const sendComplaint = (slug: string, body: Submission) =>
  api<Submitted>(base(slug), { method: 'POST', body })

/** With the name CiDi gives of whoever is signed in, which the API puts. */
export const sendVerifiedComplaint = (slug: string, body: Omit<Submission, 'contact_name'>) =>
  api<Submitted>(`/resident/${encodeURIComponent(slug)}/complaints`, { method: 'POST', body })

export const sendPhoto = (slug: string, code: string, file: Blob) =>
  api(`${base(slug)}/tracking/photos`, { method: 'POST', file, headers: withCode(code) })
