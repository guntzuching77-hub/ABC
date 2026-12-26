// Browser hanya bicara ke satu alamat; /api diteruskan ke FastAPI sehingga cookie tetap same-origin.
const api = process.env.API_URL || "http://localhost:8000";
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
    ] },
    // Aturan skrip untuk halaman ada di proxy.ts karena kodenya baru di setiap permintaan. Jawaban API tidak pernah menjalankan apa pun.
    { source: "/api/:path*", headers: [{ key: "Content-Security-Policy", value: "default-src 'none'; frame-ancestors 'none'" }] }];
  },
};
