// The paper pack's "Print" button. A separate file, because the content security policy forbids inline scripts.
document.querySelectorAll('[data-print]').forEach((b) => b.addEventListener('click', () => window.print()));
