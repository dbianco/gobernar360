const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

/** Addresses typed in a list separated by commas (or semicolons, spaces, new lines). */
export function parseEmails(text: string): string[] {
  return text
    .split(/[\s,;]+/)
    .map((email) => email.trim())
    .filter(Boolean)
}

export const malformed = (emails: string[]) => emails.filter((email) => !EMAIL.test(email))
