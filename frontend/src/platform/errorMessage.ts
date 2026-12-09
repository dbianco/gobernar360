import { ApiError } from '../api/client'
import i18n from '../i18n'

/** Text to show a person for an error the API names, in an answer or kept in a record. */
export const codeMessage = (code: string): string =>
  i18n.t([`errors.${code}`, 'errors.generic'])

/** Text to show a person for a failed request. */
export const errorMessage = (error: unknown): string =>
  codeMessage(error instanceof ApiError ? error.code : 'generic')
