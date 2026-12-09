import { useState } from 'react'

/** Copies a text, and says whether the last one was. */
export function useCopy() {
  const [copied, setCopied] = useState(false)

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
    } catch {
      // No clipboard, or no permission: what it copies is on the screen too.
      setCopied(false)
    }
  }

  return { copied, copy }
}
