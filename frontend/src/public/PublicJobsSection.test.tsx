import { screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'

import { renderApp, t } from '../test/render'
import { PublicJobsSection } from './PublicJobsSection'

const OFFER = {
  title: 'Ayudante de panadería',
  employer: 'Panadería La Espiga',
  description: 'De martes a domingo.',
  requirements: 'Madrugar.',
  openings: 2,
  closes_on: '2999-12-20',
}
const label = (key: string, options = {}) => t(`public.contents.jobs.${key}`, options)

it('says what is offered, until when and how to apply', () => {
  const jobs = {
    how_to_apply: 'En la Municipalidad.',
    offers: [
      OFFER,
      {
        title: 'Costurera',
        employer: null,
        description: '',
        requirements: '',
        openings: 1,
        closes_on: null,
      },
    ],
  }
  renderApp(<PublicJobsSection jobs={jobs} />, { me: null })
  expect(screen.getByText('En la Municipalidad.')).toBeInTheDocument()
  const baker = within(screen.getByRole('article', { name: OFFER.title }))
  expect(baker.getByText('Panadería La Espiga')).toBeInTheDocument()
  expect(baker.getByText('2 puestos · Hasta el 20/12/2999')).toBeInTheDocument()
  expect(baker.getByText('De martes a domingo.')).toBeInTheDocument()
  const sewer = within(screen.getByRole('article', { name: 'Costurera' }))
  expect(sewer.getByText(label('person'))).toBeInTheDocument()
  expect(sewer.getByText(`1 puesto · ${label('noDate')}`)).toBeInTheDocument()
  expect(sewer.queryByText(label('requirements'))).toBeNull()
})

it('leaves out what closed since the copy was made, and itself when nothing is left', () => {
  const late = { ...OFFER, closes_on: '2020-01-01' }
  renderApp(<PublicJobsSection jobs={{ how_to_apply: '', offers: [late, OFFER] }} />, { me: null })
  expect(screen.getAllByRole('article')).toHaveLength(1)
  expect(screen.queryByText(label('howToApply'))).toBeNull()
})

it('is not there when nothing is open', () => {
  renderApp(
    <PublicJobsSection
      jobs={{ how_to_apply: 'Vení.', offers: [{ ...OFFER, closes_on: '2020-01-01' }] }}
    />,
    { me: null },
  )
  expect(screen.queryByRole('region', { name: label('title') })).toBeNull()
})
