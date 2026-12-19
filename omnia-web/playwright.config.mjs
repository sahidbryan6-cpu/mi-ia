// Pruebas de punta a punta (pruebas-e2e/). Para correrlas sin guardar dependencias en el proyecto:
//   npx -y -p @playwright/test playwright test            (descarga Chromium la primera vez)
//   OMNIA_CANAL=chrome npx -y -p @playwright/test playwright test   (usa el Chrome instalado)
import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./pruebas-e2e",
  timeout: 60000,
  workers: 1,
  reporter: "list",
  use: { baseURL: "http://localhost:8770", channel: process.env.OMNIA_CANAL || undefined, headless: true, locale: "es-MX" },
  webServer: { command: "python servir.py 8770", url: "http://localhost:8770/", reuseExistingServer: true },
});
