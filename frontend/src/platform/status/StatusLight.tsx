import { rem } from '@mantine/core'

import type { StatusColor } from './types'

const SIGNS: Record<StatusColor, { fill: string; ink: string; shape: string; sign: string }> = {
  green: {
    fill: 'var(--mantine-color-green-8)',
    ink: '#fff',
    // A circle with a check.
    shape: 'M1 12a11 11 0 1 0 22 0a11 11 0 1 0 -22 0z',
    sign: 'M7 12.5l3.4 3.4L17 9',
  },
  yellow: {
    fill: 'var(--mantine-color-yellow-5)',
    // Too light for white marks.
    ink: '#212529',
    // A triangle with an exclamation mark.
    shape: 'M12 1.6L23.2 21a1.2 1.2 0 0 1 -1 1.8H1.8a1.2 1.2 0 0 1 -1 -1.8z',
    sign: 'M12 9v5.2M12 18.4v.1',
  },
  red: {
    fill: 'var(--mantine-color-red-8)',
    ink: '#fff',
    // A square with a cross.
    shape: 'M5 1.5h14a3.5 3.5 0 0 1 3.5 3.5v14a3.5 3.5 0 0 1 -3.5 3.5h-14a3.5 3.5 0 0 1 -3.5 -3.5v-14a3.5 3.5 0 0 1 3.5 -3.5z',
    sign: 'M8 8l8 8M16 8l-8 8',
  },
}

/**
 * A month's light. Each state has its own shape and sign besides its color, so it can be
 * told apart without seeing color, and from afar. It grows with the size of the letters.
 */
export function StatusLight(props: { color: StatusColor | null; size: number }) {
  const state = props.color && SIGNS[props.color]
  return (
    <svg
      viewBox="0 0 24 24"
      style={{ width: rem(props.size), height: rem(props.size), display: 'block', flexShrink: 0 }}
      data-status={props.color ?? 'none'}
      aria-hidden
    >
      {state ? (
        <>
          <path d={state.shape} fill={state.fill} />
          <path
            d={state.sign}
            fill="none"
            stroke={state.ink}
            strokeWidth={2.4}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </>
      ) : (
        <circle
          cx={12}
          cy={12}
          r={10.5}
          fill="none"
          stroke="var(--mantine-color-dimmed)"
          strokeWidth={1.5}
          strokeDasharray="3 3"
        />
      )}
    </svg>
  )
}
