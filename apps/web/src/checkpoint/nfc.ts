/** NFC wristband tags (R4, F-CHK-6). Web NFC works only in Chrome on Android, over HTTPS; elsewhere the button
 *  is hidden and guides type or scan the printed code. A tag gives its first text record (the wristband code we
 *  wrote to it), or else its serial number. */
interface NdefRecord { recordType: string; data?: DataView; encoding?: string }
interface NdefEvent extends Event { serialNumber: string; message: { records: NdefRecord[] } }
interface NdefReaderLike extends EventTarget { scan(o?: { signal?: AbortSignal }): Promise<void> }

export const canTap = () => typeof window !== 'undefined' && 'NDEFReader' in window && window.isSecureContext;

export function readTag(signal: AbortSignal): Promise<string> {
  const Reader = (window as unknown as { NDEFReader: new () => NdefReaderLike }).NDEFReader;
  const r = new Reader();
  return new Promise((resolve, reject) => {
    r.addEventListener('reading', (ev) => {
      const e = ev as NdefEvent;
      const text = e.message.records.find((x) => x.recordType === 'text' && x.data);
      const code = text ? new TextDecoder(text.encoding || 'utf-8').decode(text.data).trim() : e.serialNumber.replace(/:/g, '').toUpperCase();
      if (code) resolve(code); else reject(new Error('empty'));
    }, { once: true });
    r.addEventListener('readingerror', () => reject(new Error('unreadable')), { once: true });
    r.scan({ signal }).catch(reject);
  });
}
