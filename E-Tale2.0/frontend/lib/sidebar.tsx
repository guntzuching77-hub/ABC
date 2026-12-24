"use client";
import { useState, useSyncExternalStore } from "react";
import { useI18n } from "./i18n";

const SMALL = 68, MIN = 180, FULL = 236, MAX = 360;
const KEY = "etale-menu";

type Size = { width: number; wide: number };
const DEFAULT: Size = { width: FULL, wide: FULL };
let size: Size | null = null;
const listeners = new Set<() => void>();

/** Ukuran terakhir disimpan di browser ini, jadi tetap sama saat pindah halaman atau dimuat ulang. */
function read(): Size {
  if (size) return size;
  try {
    const [width, wide] = (localStorage.getItem(KEY) ?? "").split(",").map(Number);
    if (wide >= MIN && wide <= MAX && (width === SMALL || width === wide)) return (size = { width, wide });
  } catch { /* penyimpanan browser diblokir: pakai ukuran biasa */ }
  return (size = DEFAULT);
}

function resize(to: number) {
  const before = read();
  // Di bawah setengah jalan, menu langsung mengecil menjadi ikon saja.
  const width = to < (SMALL + MIN) / 2 ? SMALL : Math.round(Math.min(MAX, Math.max(MIN, to)));
  size = { width, wide: width === SMALL ? before.wide : width };
  try { localStorage.setItem(KEY, `${size.width},${size.wide}`); } catch { /* lihat read() */ }
  listeners.forEach((l) => l());
}

const subscribe = (l: () => void) => { listeners.add(l); return () => { listeners.delete(l); }; };

export function useSidebar() {
  const { width, wide } = useSyncExternalStore(subscribe, read, () => DEFAULT);
  return { width, wide, small: width === SMALL };
}

/** Tepi kanan menu: tarik untuk mengubah lebar, klik dua kali untuk ukuran biasa, tombol untuk mengecilkan. */
export function SidebarEdge({ onDrag }: { onDrag: (dragging: boolean) => void }) {
  const { t } = useI18n();
  const { width, wide, small } = useSidebar();
  const [grab, setGrab] = useState<number | null>(null);
  const stop = () => { setGrab(null); onDrag(false); };
  const label = t(small ? "menuBig" : "menuSmall");
  return (
    <div className="edge">
      <div className="grip" role="separator" tabIndex={0} aria-orientation="vertical" aria-label={t("menuWidth")}
        aria-valuemin={SMALL} aria-valuemax={MAX} aria-valuenow={width}
        onPointerDown={(e) => {
          if (e.button) return;
          e.preventDefault();
          e.currentTarget.setPointerCapture(e.pointerId);
          setGrab(e.clientX - width); onDrag(true);
        }}
        onPointerMove={(e) => { if (grab !== null) resize(e.clientX - grab); }}
        onPointerUp={stop} onPointerCancel={stop} onDoubleClick={() => resize(FULL)}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft") resize(width <= MIN ? SMALL : Math.max(MIN, width - 20));
          else if (e.key === "ArrowRight") resize(small ? MIN : width + 20);
          else return;
          e.preventDefault();
        }} />
      <button type="button" className="fold" title={label} aria-label={label} aria-expanded={!small}
        onClick={() => resize(small ? wide : SMALL)}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"
          strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={small ? "M9 5l7 7-7 7" : "M15 5l-7 7 7 7"} /></svg>
      </button>
    </div>
  );
}
