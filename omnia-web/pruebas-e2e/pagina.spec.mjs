// pruebas-e2e/pagina.spec.mjs — se ejecuta con un navegador automatizado en la CI gratuita.
import { test, expect } from "@playwright/test";

test("carga, bienvenida y modo sin conexión", async ({ page, context }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Bienvenido a ÓMNIA" })).toBeVisible();
  await page.getByRole("button", { name: "Empezar" }).click();
  await expect(page.getByRole("navigation", { name: "Secciones" })).toBeVisible();
  await page.waitForFunction(() => navigator.serviceWorker?.controller !== null);
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByRole("navigation", { name: "Secciones" })).toBeVisible();
});

test("la CSP bloquea scripts en línea", async ({ page }) => {
  await page.goto("/");
  const bloqueado = await page.evaluate(() => new Promise((resolver) => {
    document.addEventListener("securitypolicyviolation", () => resolver(true), { once: true });
    const s = document.createElement("script");
    s.textContent = "window.__inyectado = true";
    document.body.append(s);
    setTimeout(() => resolver(!window.__inyectado), 500);
  }));
  expect(bloqueado).toBe(true);
});

test("sin desbordes en 360 px", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto("/");
  const desborda = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
  expect(desborda).toBe(false);
});

test("el estudio exporta una animación con la duración exacta (Paso 23)", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Empezar" }).click();
  await page.locator('.navegacion button[data-seccion="estudio"]').click();
  await page.getByLabel("Duración sin video (segundos, para animar solo el título)").fill("1.5");
  await page.getByLabel("Título (opcional)").fill("Prueba");
  const descarga = page.waitForEvent("download");
  await page.getByRole("button", { name: "Exportar MP4" }).click();
  expect((await descarga).suggestedFilename()).toBe("omnia-video.mp4");
  await expect(page.locator("#estudio-video-salida")).toContainText("45 cuadros a 30 cps = 1.500 s");
  await expect(page.locator("#estudio-video-salida")).toContainText("✓");
});

test("los datos de la versión 1 de la base de datos se migran sin pérdida (Paso 32)", async ({ page }) => {
  // Se crea la base con el esquema exacto de la versión 1 (N-2) antes de que la página la abra.
  await page.goto("/iconos/icono-192.png");
  await page.evaluate(() => new Promise((ok, mal) => {
    const p = indexedDB.open("omnia", 1);
    p.onupgradeneeded = () => {
      const bd = p.result;
      const memoria = bd.createObjectStore("memoria", { keyPath: "id" });
      memoria.createIndex("ruta", "ruta");
      memoria.createIndex("actualizado", "actualizado");
      bd.createObjectStore("ajustes", { keyPath: "clave" });
      bd.createObjectStore("tokens_cifrados", { keyPath: "servicio" });
    };
    p.onsuccess = () => {
      const bd = p.result;
      const tx = bd.transaction(["memoria", "ajustes"], "readwrite");
      const ahora = new Date().toISOString();
      tx.objectStore("memoria").put({ id: "v1-recuerdo", ruta: "/perfil", texto: "Mi color favorito es el verde esmeralda", etiqueta: "dicho", creado: ahora, actualizado: ahora, reloj: { viejo: 1 }, borrado: false });
      tx.objectStore("ajustes").put({ clave: "dispositivo", valor: "viejo" });
      tx.oncomplete = () => { bd.close(); ok(); };
      tx.onerror = () => mal(tx.error);
    };
    p.onerror = () => mal(p.error);
  }));

  await page.goto("/");
  await expect(page.locator("#estado-global")).toContainText("Lista", { timeout: 60000 });
  const bd = await page.evaluate(() => new Promise((ok) => {
    const p = indexedDB.open("omnia");
    p.onsuccess = () => {
      const r = p.result;
      const tx = r.transaction("memoria");
      const g = tx.objectStore("memoria").get("v1-recuerdo");
      g.onsuccess = () => ok({ version: r.version, almacenes: [...r.objectStoreNames].sort(), recuerdo: g.result?.texto });
    };
  }));
  expect(bd.version).toBe(3);
  expect(bd.almacenes).toEqual(expect.arrayContaining(["memoria", "ajustes", "conocimiento_afirmaciones", "diario", "conversaciones"]));
  expect(bd.recuerdo).toBe("Mi color favorito es el verde esmeralda");

  // Y la IA lo sigue recordando.
  const bienvenida = page.getByRole("button", { name: "Empezar" });
  if (await bienvenida.isVisible()) await bienvenida.click();
  await page.locator("#texto").fill("¿Qué sabes de mí?");
  await page.locator("#formulario-chat").evaluate((f) => f.requestSubmit());
  await expect(page.locator("#mensajes")).toContainText("verde esmeralda", { timeout: 30000 });
});

test("la interfaz se puede usar en inglés (segundo idioma)", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("omnia.idioma", "en"));
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.getByRole("button", { name: "Settings" })).toBeVisible();
  await expect(page.locator("#texto")).toHaveAttribute("placeholder", "Type here…");
  await expect(page.locator("#aviso-idioma")).toContainText("answers are in Spanish");
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.locator("#estado-global")).toContainText("Ready", { timeout: 60000 });
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.locator("#ajuste-idioma")).toHaveValue("en");
  await expect(page.getByRole("heading", { name: "Model version" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Go back to the previous model version" })).toBeDisabled();
});
