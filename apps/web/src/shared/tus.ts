/** Resumable upload (tus core protocol 1.0) so long drone videos survive a dropped Wi-Fi connection. */
const CHUNK = 4 * 1024 * 1024;

function meta(m: Record<string, string>): string {
  return Object.entries(m).map(([k, v]) => `${k} ${btoa(unescape(encodeURIComponent(v)))}`).join(',');
}

export async function tusUpload(createUrl: string, file: File, metadata: Record<string, string>,
  onProgress: (sent: number, total: number) => void): Promise<string> {
  const head = { 'Tus-Resumable': '1.0.0' };
  const resumeKey = `tt.tus.${createUrl}.${file.name}.${file.size}.${file.lastModified}`;
  let location: string | null = null;
  try { location = localStorage.getItem(resumeKey); } catch { /* private window */ }
  let offset = 0;
  if (location) {
    const h = await fetch(location, { method: 'HEAD', headers: head, credentials: 'same-origin' });
    if (h.ok) offset = Number(h.headers.get('Upload-Offset') ?? 0);
    else location = null;
  }
  if (!location) {
    const r = await fetch(createUrl, {
      method: 'POST', credentials: 'same-origin',
      headers: { ...head, 'Upload-Length': String(file.size), 'Upload-Metadata': meta({ ...metadata, filename: file.name }) },
    });
    if (r.status !== 201) {
      const body = await r.json().catch(() => ({}));
      throw new Error(body.title ?? `Upload refused (${r.status})`);
    }
    location = r.headers.get('Location')!;
    try { localStorage.setItem(resumeKey, location); } catch { /* ignore */ }
  }
  let tries = 0;
  while (offset < file.size) {
    onProgress(offset, file.size);
    try {
      const r = await fetch(location, {
        method: 'PATCH', credentials: 'same-origin', body: file.slice(offset, offset + CHUNK),
        headers: { ...head, 'Upload-Offset': String(offset), 'Content-Type': 'application/offset+octet-stream' },
      });
      if (r.status === 409) {
        const h = await fetch(location, { method: 'HEAD', headers: head, credentials: 'same-origin' });
        offset = Number(h.headers.get('Upload-Offset') ?? offset);
        continue;
      }
      if (!r.ok) throw new Error(`Upload failed (${r.status})`);
      offset = Number(r.headers.get('Upload-Offset'));
      tries = 0;
    } catch (e) {
      if (++tries > 8) throw e;
      await new Promise((res) => setTimeout(res, Math.min(30000, 1000 * 2 ** tries)));
    }
  }
  onProgress(file.size, file.size);
  try { localStorage.removeItem(resumeKey); } catch { /* ignore */ }
  return location.split('/').pop()!;
}
