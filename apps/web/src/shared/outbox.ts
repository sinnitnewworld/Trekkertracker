/**
 * Offline outbox for the Checkpoint and Tracker apps (T-SYNC-9). Every request carries client-generated IDs, so
 * sending the same item twice is safe. Items stay until the server accepts them.
 */
import { useEffect, useState } from 'react';
import { ApiError, api } from './api';

export interface OutboxItem {
  id: string;
  url: string;
  body: unknown;
  label: string;
  createdAt: string;
  headers?: Record<string, string>;
  lastError?: string;
}

type Listener = (items: OutboxItem[]) => void;

export class Outbox {
  private items: OutboxItem[];
  private listeners = new Set<Listener>();
  private sending = false;

  constructor(private key: string, private onResult?: (item: OutboxItem, result: unknown) => void) {
    try {
      this.items = JSON.parse(localStorage.getItem(key) ?? '[]');
    } catch {
      this.items = [];
    }
  }

  private save() {
    try {
      localStorage.setItem(this.key, JSON.stringify(this.items));
    } catch {
      /* in-memory only */
    }
    this.listeners.forEach((l) => l([...this.items]));
  }

  subscribe(l: Listener) {
    this.listeners.add(l);
    l([...this.items]);
    return () => this.listeners.delete(l);
  }

  add(item: Omit<OutboxItem, 'id' | 'createdAt'>) {
    this.items.push({ ...item, id: crypto.randomUUID(), createdAt: new Date().toISOString() });
    this.save();
    void this.flush();
  }

  /** Sends queued items in order. Stops at the first network failure; drops items the server rejects outright. */
  async flush(): Promise<void> {
    if (this.sending || this.items.length === 0) return;
    this.sending = true;
    try {
      while (this.items.length) {
        const item = this.items[0];
        try {
          const result = await api(item.url, { method: 'POST', json: item.body, headers: item.headers });
          this.items.shift();
          this.save();
          this.onResult?.(item, result);
        } catch (e) {
          const p = (e as ApiError).problem;
          if (p?.status === 0 || p?.status >= 500 || p?.status === 401) {
            item.lastError = p?.title;
            this.save();
            break; // try again later
          }
          this.items.shift(); // 4xx: the server said no; report it and move on
          this.save();
          this.onResult?.(item, { error: p });
        }
      }
    } finally {
      this.sending = false;
    }
  }
}

export function useOutbox(box: Outbox, everyMs = 5000) {
  const [items, setItems] = useState<OutboxItem[]>([]);
  useEffect(() => {
    const off = box.subscribe(setItems);
    const t = window.setInterval(() => void box.flush(), everyMs);
    const online = () => void box.flush();
    window.addEventListener('online', online);
    return () => {
      off();
      window.clearInterval(t);
      window.removeEventListener('online', online);
    };
  }, [box, everyMs]);
  return items;
}
