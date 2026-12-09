/** Takes the browser to another site. Apart, so that tests can tell where. */
export function leaveFor(url: string): void {
  window.location.assign(url)
}
