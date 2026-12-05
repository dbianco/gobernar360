import { useState } from 'react'

import { useFundsKind, useProjectKind } from '../../platform/subjects/api'
import { refOf, type SubjectRef } from '../../platform/subjects/types'
import { currentYear } from '../../platform/years'
import type { Category, Tender } from './types'

/** What a purchase says of itself, whatever its method: shared by its two forms. */
export interface ProcessValues {
  title: string
  reference: string
  description: string
  year: number
  category: Category
  currency: string
  method_details: string
  method_rationale: string
  rationale: string
  internal_notes: string
}

export function processValues(tender?: Tender): ProcessValues {
  return {
    title: tender?.title ?? '',
    reference: tender?.reference ?? '',
    description: tender?.description ?? '',
    year: tender?.year ?? currentYear(),
    category: tender?.category ?? 'goods',
    currency: tender?.currency ?? 'ARS',
    method_details: tender?.method_details ?? '',
    method_rationale: tender?.method_rationale ?? '',
    rationale: tender?.rationale ?? '',
    internal_notes: tender?.internal_notes ?? '',
  }
}

export type SetValue = <K extends keyof ProcessValues>(field: K, value: ProcessValues[K]) => void

/**
 * The links of a purchase as a form keeps them. Only what whoever is signed in may choose is
 * sent: what they cannot see stays as it is.
 */
export function useLinks(tender?: Tender) {
  const funds = useFundsKind()
  const projects = useProjectKind()
  const linked = {
    budget_line: refOf(tender?.budget_line) ? tender!.budget_line : null,
    project: refOf(tender?.project) ? tender!.project : null,
  }
  const [chosen, setChosen] = useState({
    budget_line: refOf(linked.budget_line),
    project: refOf(linked.project),
  })
  const set = (role: keyof typeof chosen) => (value: SubjectRef | null) =>
    setChosen((current) => ({ ...current, [role]: value }))
  return {
    kinds: { budget_line: funds, project: projects },
    linked,
    set,
    body: {
      ...(funds && { budget_line: chosen.budget_line }),
      ...(projects && { project: chosen.project }),
    },
  }
}
