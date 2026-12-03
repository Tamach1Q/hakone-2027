import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

// Cloudflare Workers serves the site at the domain root.
// Set BASE_PATH (e.g. /hakone-2027/) only when hosting under a sub-path.
export default defineConfig({
  base: process.env.BASE_PATH ?? "/",
  plugins: [react(), tailwindcss()],
  build: { chunkSizeWarningLimit: 900 },
});
