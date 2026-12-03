/** Registers the offline shell (works on HTTPS or localhost only; elsewhere the screens still work online). */
export function registerShell() {
  if ('serviceWorker' in navigator && window.isSecureContext) {
    window.addEventListener('load', () => void navigator.serviceWorker.register('/sw.js').catch(() => undefined));
  }
}
