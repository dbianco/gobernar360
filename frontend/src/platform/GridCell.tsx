import { TextInput } from '@mantine/core'
import { useRef, useState } from 'react'

/**
 * One cell of a table where figures are typed. It saves when the person leaves it, and only if
 * the text changed; an empty cell removes the figure.
 */
export function GridCell<T>(props: {
  label: string
  /** What is stored, as the person would type it. */
  stored: string
  /** What was typed as the API wants it: null for an empty cell, undefined when it is wrong. */
  parse: (text: string) => T | null | undefined
  /** For short figures: narrower, and aligned like the totals under them. */
  short?: boolean
  /** Says whether it was saved. */
  onSave: (value: T | null) => Promise<boolean>
}) {
  const { stored } = props
  // null while the cell shows what is stored; text while it holds an unsaved edit.
  const [draft, setDraft] = useState<string | null>(null)
  const [invalid, setInvalid] = useState(false)

  // What the field holds right now, readable after an await.
  const latest = useRef<string | null>(null)

  function edit(text: string | null) {
    latest.current = text
    setDraft(text)
  }

  async function commit() {
    const committed = draft
    if (committed === null) return
    // Typing that continued while the save was running must not be thrown away.
    const settle = (failed: boolean, done: boolean) => {
      if (latest.current !== committed) return
      setInvalid(failed)
      if (done) edit(null)
    }
    if (committed.trim() === stored) return settle(false, true)
    const value = props.parse(committed)
    if (value === undefined) return settle(true, false)
    const saved = await props.onSave(value)
    settle(!saved, saved)
  }

  return (
    <TextInput
      aria-label={props.label}
      aria-invalid={invalid}
      error={invalid}
      size="xs"
      inputMode="decimal"
      miw={props.short ? 56 : 76}
      styles={props.short ? { input: { textAlign: 'right' } } : undefined}
      value={draft ?? stored}
      onChange={(event) => {
        edit(event.currentTarget.value)
        setInvalid(false)
      }}
      onBlur={() => void commit()}
    />
  )
}
