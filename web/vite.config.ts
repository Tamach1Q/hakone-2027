import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

// GitHub Pages serves the site at https://<user>.github.io/hakone-2027/.
// Override with BASE_PATH=/ for a custom domain or Cloudflare Pages.
export default defineConfig({
  base: process.env.BASE_PATH ?? "/hakone-2027/",
  plugins: [react(), tailwindcss()],
  build: { chunkSizeWarningLimit: 900 },
});
