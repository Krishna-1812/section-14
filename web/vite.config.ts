import { cpSync, writeFileSync } from "node:fs";
import react from "@vitejs/plugin-react";
import { defineConfig, Plugin } from "vite";

/** The website preview for GitHub Pages: `npm run pages` writes it to ../docs. The real app is `npm run build`. */
const SITE = "https://krishna-1812.github.io/section-14/";
const about = "A preview with made-up clients. An agent checks Gmail every hour, reads each client's papers and drafts the Section 14 set in Hindi.";
const pages: Plugin = {
  name: "pages",
  transformIndexHtml: (html) => html.replace("</title>", `</title>
    <meta name="description" content="${about}" />
    <meta property="og:type" content="website" />
    <meta property="og:url" content="${SITE}" />
    <meta property="og:title" content="Section 14 Desk" />
    <meta property="og:description" content="${about}" />
    <meta property="og:image" content="${SITE}preview/share.png" />
    <meta name="twitter:card" content="summary_large_image" />`),
  closeBundle() {
    cpSync("preview/files", "../docs/preview", { recursive: true });
    cpSync("preview/share.png", "../docs/preview/share.png");
    writeFileSync("../docs/.nojekyll", "");
    writeFileSync("../docs/404.html", `<!doctype html><meta charset="utf-8"><title>Section 14 Desk</title><script>location.replace(location.hostname.endsWith("github.io") ? "/" + location.pathname.split("/")[1] + "/" : "/")</script>`);
  },
};

export default defineConfig(({ mode }) => ({
  plugins: [react(), ...(mode === "pages" ? [pages] : [])],
  base: mode === "pages" ? "./" : "/",
  build: { assetsInlineLimit: 0, target: "es2022", ...(mode === "pages" ? { outDir: "../docs", emptyOutDir: true } : {}) },
  server: { proxy: { "/api": "http://localhost:8000", "/auth": "http://localhost:8000" } },
}));
