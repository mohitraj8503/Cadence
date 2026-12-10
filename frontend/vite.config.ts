import fs from "node:fs"
import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import { tanstackRouter } from "@tanstack/router-plugin/vite"
import react from "@vitejs/plugin-react-swc"
import { defineConfig } from "vite"

// https://vitejs.dev/config/
export default defineConfig({
  server: {
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        ws: true,
      },
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
    },
  },
  plugins: [
    {
      name: "serve-public-landing-html",
      configureServer(server) {
        server.middlewares.use((req, res, next) => {
          const urlPath = req.url?.split("?")[0]
          if (
            urlPath === "/" ||
            urlPath === "/index.html" ||
            urlPath === "/landing" ||
            urlPath === "/landing/"
          ) {
            const landingFile = path.resolve(
              import.meta.dirname,
              "public/landing.html",
            )
            if (fs.existsSync(landingFile)) {
              res.statusCode = 200
              res.setHeader("Content-Type", "text/html; charset=utf-8")
              res.end(fs.readFileSync(landingFile))
              return
            }
          }
          next()
        })
      },
    },
    tanstackRouter({
      target: "react",
      autoCodeSplitting: true,
    }),
    react(),
    tailwindcss(),
  ],
})
