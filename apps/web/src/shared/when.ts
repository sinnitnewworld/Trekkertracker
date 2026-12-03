/** A short, unambiguous date and time in the viewer's locale, e.g. "3 Dec, 13:55". */
export function when(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false });
}
