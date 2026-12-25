/** What the address says now, as a copy to change.
 *
 * The router draws a new address in the background, so what `useSearchParams` gives can be a moment
 * old. A change that starts from there undoes the newest one. */
export function newestParams(): URLSearchParams {
  return new URLSearchParams(window.location.search);
}
