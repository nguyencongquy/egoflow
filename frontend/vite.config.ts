import { defineConfig } from "vite";

export default defineConfig({
  publicDir: false,
  build: {
    outDir: "../n1_02b/web/workspace",
    emptyOutDir: true,
    cssCodeSplit: false,
    rollupOptions: {
      input: {workspace: "src/workspace.tsx"},
      onwarn(warning, warn) {
        if (warning.code !== "MODULE_LEVEL_DIRECTIVE" || !warning.message.includes('"use client"')) warn(warning);
      },
      output: {
        entryFileNames: "workspace.js",
        assetFileNames: asset => asset.names.includes("style.css") ? "workspace.css" : "[name][extname]",
      },
    },
  },
});
