/** A desk lamp, lit in the light theme and off in the dark one. */
export function LampIcon({ lit }: { lit: boolean }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={24}
      height={24}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
      data-lit={lit}
    >
      <path d="M9 21h6M12 21v-9" />
      <path d="M5 12h14l-4-8H9z" fill={lit ? 'currentColor' : 'none'} fillOpacity={0.22} />
      {lit && <path d="M4.5 15.2 3 17.4M8 15.4l-.6 1.9M16 15.4l.6 1.9M19.5 15.2l1.5 2.2" />}
    </svg>
  )
}
