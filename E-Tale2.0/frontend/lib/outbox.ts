import { ApiError, put, upload } from "./api";
import type { Response } from "./answers";

/** Jawaban yang belum sampai ke server. Disimpan di browser, jadi tetap ada setelah halaman dimuat ulang atau internet putus. */
export type Entry = { seq: number; response?: Response; blob?: Blob };
type Status = "saved" | "saving" | "offline";

const DB = "etale", STORE = "answers";

function open(): Promise<IDBDatabase> {
  return new Promise((done, fail) => {
    const ask = indexedDB.open(DB, 1);
    ask.onupgradeneeded = () => ask.result.createObjectStore(STORE);
    ask.onsuccess = () => done(ask.result);
    ask.onerror = () => fail(ask.error);
  });
}

async function store<T>(mode: IDBTransactionMode, action: (s: IDBObjectStore) => IDBRequest<T>): Promise<T | undefined> {
  try {
    const db = await open();
    return await new Promise<T>((done, fail) => {
      const ask = action(db.transaction(STORE, mode).objectStore(STORE));
      ask.onsuccess = () => { done(ask.result); db.close(); };
      ask.onerror = () => { fail(ask.error); db.close(); };
    });
  } catch { return undefined; } // penyimpanan browser diblokir: tetap dikirim selama halaman terbuka
}

export class Outbox {
  private waiting = new Map<number, Entry>();
  private busy: Promise<void> | null = null;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private pause = 1000;
  private last = 0;
  private stopped = false;

  constructor(private attempt: string, private onStatus: (s: Status) => void, private onRefused: (code: string, place: number) => void) {}

  private key = (place: number) => `${this.attempt}:${place}`;

  /** Ambil sisa kiriman dari kunjungan sebelumnya. */
  async load(): Promise<Map<number, Entry>> {
    const range = IDBKeyRange.bound(`${this.attempt}:`, `${this.attempt};`, false, true);
    const keys = (await store("readonly", (s) => s.getAllKeys(range))) ?? [];
    const values = ((await store("readonly", (s) => s.getAll(range))) ?? []) as Entry[];
    keys.forEach((k, n) => this.waiting.set(Number(String(k).split(":")[1]), values[n]));
    if (this.waiting.size) this.later(0);
    return new Map(this.waiting);
  }

  add(place: number, entry: Omit<Entry, "seq">, delay = 700) {
    this.last = Math.max(Date.now(), this.last + 1); // selalu naik, supaya server mengabaikan kiriman lama
    const full = { ...entry, seq: this.last };
    this.waiting.set(place, full);
    store("readwrite", (s) => s.put(full, this.key(place)));
    this.onStatus("saving");
    this.pause = 1000;
    this.later(delay);
  }

  private later(delay: number) {
    clearTimeout(this.timer);
    if (!this.stopped) this.timer = setTimeout(() => { this.flush(); }, delay);
  }

  /** Kirim semua yang menunggu. true = semuanya sudah sampai. */
  async flush(): Promise<boolean> {
    clearTimeout(this.timer);
    if (this.busy) await this.busy;
    this.busy = this.send();
    await this.busy;
    this.busy = null;
    return this.waiting.size === 0;
  }

  private async send() {
    for (const [place, entry] of [...this.waiting]) {
      const path = `/attempts/${this.attempt}/answers/${place}`;
      try {
        if (entry.blob) await upload(`${path}/recording`, entry.blob, { seq: String(entry.seq) });
        else await put(path, { seq: entry.seq, response: entry.response ?? null });
      } catch (e) {
        const lost = !(e instanceof ApiError) || e.status === 0 || e.status >= 500 || e.status === 401 || e.code === "csrf";
        if (lost) {
          this.onStatus("offline");
          this.later(this.pause);
          this.pause = Math.min(this.pause * 2, 30_000);
          return;
        }
        this.onRefused((e as ApiError).code, place);
      }
      if (this.waiting.get(place)?.seq === entry.seq) { // tidak ada jawaban lebih baru selama mengirim
        this.waiting.delete(place);
        await store("readwrite", (s) => s.delete(this.key(place)));
      }
    }
    if (this.waiting.size) this.later(300); else { this.pause = 1000; this.onStatus("saved"); }
  }

  stop() { this.stopped = true; clearTimeout(this.timer); }
}
