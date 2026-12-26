import { NextRequest, NextResponse } from "next/server";

/** Hanya skrip dengan kode acak milik permintaan ini yang boleh jalan, jadi skrip yang disusupkan lewat teks tidak dijalankan browser. */
export function proxy(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const dev = process.env.NODE_ENV === "development"; // eval hanya untuk mode pengembangan
  const csp = [
    "default-src 'self'", `script-src 'self' 'nonce-${nonce}'${dev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com", "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data:", "media-src 'self' blob:", "connect-src 'self'", "frame-ancestors 'none'", "base-uri 'self'",
    "form-action 'self'", "object-src 'none'",
  ].join("; ");
  const headers = new Headers(request.headers);
  headers.set("Content-Security-Policy", csp); // dibaca Next.js untuk menandai skripnya sendiri
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

// /api tidak lewat sini supaya unggahan besar tidak ditampung dulu.
export const config = { matcher: ["/((?!api/|_next/static|_next/image|favicon.ico).*)"] };
