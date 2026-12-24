// Browser hanya bicara ke satu alamat; /api diteruskan ke FastAPI sehingga cookie tetap same-origin.
const api = process.env.API_URL || "http://localhost:8000";
// Next.js menyisipkan skrip inline, jadi 'unsafe-inline' masih diperlukan. eval hanya untuk mode pengembangan.
const dev = process.env.NODE_ENV === "development";
const csp = [
  "default-src 'self'", `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com", "font-src 'self' https://fonts.gstatic.com",
  "img-src 'self' data:", "media-src 'self' blob:", "connect-src 'self'", "frame-ancestors 'none'", "base-uri 'self'",
  "form-action 'self'", "object-src 'none'",
].join("; ");

export default {
  poweredByHeader: false,
  // Unggah media lewat /api sampai 200 MB (bawaan Next.js 10 MB dan 30 detik).
  experimental: { proxyClientMaxBodySize: "220mb", proxyTimeout: 300_000 },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/:path*` }];
  },
  async headers() {
    return [{ source: "/:path*", headers: [
      { key: "X-Frame-Options", value: "DENY" },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "no-referrer" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(self), geolocation=()" },
      // Diabaikan browser lewat http; berlaku begitu server memakai HTTPS.
      { key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" },
      { key: "Content-Security-Policy", value: csp },
    ] }];
  },
};
