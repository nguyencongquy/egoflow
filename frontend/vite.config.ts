import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv } from "vite";

const local = (file: string) => fileURLToPath(new URL(file, import.meta.url));

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, local("."), "EGOFLOW_");
  const proxy = { "/api": env.EGOFLOW_API_URL || "http://127.0.0.1:8080" };
  return {
    appType: "mpa",
    server: { host: "127.0.0.1", proxy },
    preview: { host: "127.0.0.1", proxy },
    build: {
      rollupOptions: {
        input: { home: local("index.html"), studio: local("studio.html"), dashboard: local("dashboard.html") },
        onwarn(warning, warn) {
          if (warning.code !== "MODULE_LEVEL_DIRECTIVE" || !warning.message.includes('"use client"')) warn(warning);
        },
      },
    },
  };
});
