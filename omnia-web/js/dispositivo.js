// js/dispositivo.js
export async function detectarDispositivo() {
  const info = {
    webgpu: false,
    tallaRecomendada: "diminuto",
    memoriaDispositivoGb: navigator.deviceMemory ?? null,
    nucleos: navigator.hardwareConcurrency ?? 2,
    movil: /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent),
    almacenamiento: null,
    persistente: false,
    conexion: navigator.connection?.effectiveType ?? null,
    ahorroDatos: navigator.connection?.saveData ?? false,
    limites: null,
  };

  if (navigator.storage?.estimate) {
    const { usage, quota } = await navigator.storage.estimate();
    info.almacenamiento = { usadoMb: Math.round(usage / 1e6), cuotaMb: Math.round(quota / 1e6) };
  }
  if (navigator.storage?.persisted) {
    info.persistente = await navigator.storage.persisted();
  }

  if (navigator.gpu) {
    try {
      const adaptador = await navigator.gpu.requestAdapter({ powerPreference: "high-performance" });
      if (adaptador) {
        info.webgpu = true;
        info.limites = {
          maxBufferSize: adaptador.limits.maxBufferSize,
          maxStorageBufferBindingSize: adaptador.limits.maxStorageBufferBindingSize,
          maxComputeWorkgroupSizeX: adaptador.limits.maxComputeWorkgroupSizeX,
        };
        const enlaceMb = adaptador.limits.maxStorageBufferBindingSize / 1e6;
        const memoria = info.memoriaDispositivoGb ?? 4;
        if (!info.movil && memoria >= 8 && enlaceMb >= 1000) info.tallaRecomendada = "mediano";
        else if (memoria >= 4 && enlaceMb >= 256) info.tallaRecomendada = "pequeno";
        else info.tallaRecomendada = "diminuto";
      }
    } catch {
      info.webgpu = false;
    }
  }
  return info;
}

export async function pedirAlmacenamientoPersistente() {
  if (!navigator.storage?.persist) return false;
  if (await navigator.storage.persisted()) return true;
  return navigator.storage.persist();
}
