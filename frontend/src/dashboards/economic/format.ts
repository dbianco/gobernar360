/** 30711111118 -> 30-71111111-8 */
export function formatCuit(cuit: string): string {
  return cuit.length === 11 ? `${cuit.slice(0, 2)}-${cuit.slice(2, 10)}-${cuit.slice(10)}` : cuit
}

/** Where an actor stands on a day: it ends on the day of its end, and may not have started yet. */
export function actorState(
  actor: { started_on: string | null; ended_on: string | null },
  today: string,
): 'active' | 'ended' | 'notStarted' {
  if (actor.ended_on && actor.ended_on <= today) return 'ended'
  if (actor.started_on && actor.started_on > today) return 'notStarted'
  return 'active'
}
