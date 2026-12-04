import { useEffect, useRef, useState } from 'react';
import { Button } from '@trekker-tracker/ui';
import { t } from './i18n';

interface Detector { detect(src: CanvasImageSource): Promise<{ rawValue: string }[]> }
declare global { interface Window { BarcodeDetector?: new (o: { formats: string[] }) => Detector } }

export const canScan = () => typeof window !== 'undefined' && !!window.BarcodeDetector && !!navigator.mediaDevices;

/** Camera QR reader using the browser's built-in BarcodeDetector. Typing the code always works as a fallback. */
export function Scanner({ onCode, onClose }: { onCode: (code: string) => void; onClose: () => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stream: MediaStream | null = null;
    let timer = 0;
    let stopped = false;
    (async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
        if (stopped) return;
        video.current!.srcObject = stream;
        await video.current!.play();
        const detector = new window.BarcodeDetector!({ formats: ['qr_code'] });
        const tick = async () => {
          if (stopped) return;
          const found = await detector.detect(video.current!).catch(() => []);
          if (found[0]?.rawValue) onCode(found[0].rawValue);
          else timer = window.setTimeout(tick, 250);
        };
        void tick();
      } catch {
        setError(t("Can't open the camera. Allow camera access, or type the code."));
      }
    })();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [onCode]);

  return (
    <div className="stack">
      {error ? <p className="notice is-error">{error}</p> : <div className="scanner"><video ref={video} muted playsInline /></div>}
      <Button onClick={onClose} block>{t('Stop scanning')}</Button>
    </div>
  );
}
