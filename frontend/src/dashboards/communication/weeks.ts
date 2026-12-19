const DAY = 86_400_000

/** Every Monday from the first to the last one given, so that a week without posts shows. */
export function weeksBetween(first: string, last: string): string[] {
  const weeks: string[] = []
  for (let time = Date.parse(first); time <= Date.parse(last); time += 7 * DAY) {
    weeks.push(new Date(time).toISOString().slice(0, 10))
  }
  return weeks
}
