// js/memoria/reglas.js
// Filtros deterministas. Se aplican ANTES de guardar cualquier recuerdo,
// tanto si lo pidió el usuario como si lo propuso el modelo.

function luhnValido(digitos) {
  let suma = 0;
  let doble = false;
  for (let i = digitos.length - 1; i >= 0; i--) {
    let d = digitos.charCodeAt(i) - 48;
    if (doble) {
      d *= 2;
      if (d > 9) d -= 9;
    }
    suma += d;
    doble = !doble;
  }
  return suma % 10 === 0;
}

function clabeValida(clabe) {
  if (!/^\d{18}$/.test(clabe)) return false;
  const pesos = [3, 7, 1];
  let suma = 0;
  for (let i = 0; i < 17; i++) suma += ((clabe.charCodeAt(i) - 48) * pesos[i % 3]) % 10;
  return (10 - (suma % 10)) % 10 === clabe.charCodeAt(17) - 48;
}

const DETECTORES = [
  {
    tipo: "número de tarjeta",
    probar(texto) {
      for (const m of texto.matchAll(/(?:\d[ -]?){13,19}/g)) {
        const d = m[0].replace(/\D/g, "");
        if (d.length >= 13 && d.length <= 19 && luhnValido(d)) return true;
      }
      return false;
    },
  },
  {
    tipo: "cuenta bancaria (CLABE)",
    probar(texto) {
      for (const m of texto.matchAll(/\b\d{18}\b/g)) if (clabeValida(m[0])) return true;
      return /\bclabe\b[^\d]{0,20}\d{10,18}/i.test(texto);
    },
  },
  {
    tipo: "número de cuenta",
    probar: (t) => /\b(cuenta|n[úu]mero de cuenta|iban|account)\b[^\d]{0,20}\d{8,}/i.test(t),
  },
  {
    tipo: "CURP",
    probar: (t) => /\b[A-Z][AEIOUX][A-Z]{2}\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])[HM][A-Z]{5}[0-9A-Z]\d\b/i.test(t),
  },
  {
    tipo: "RFC",
    probar: (t) => /\b[A-ZÑ&]{3,4}\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])[A-Z0-9]{3}\b/i.test(t),
  },
  {
    tipo: "número de identificación oficial",
    probar: (t) => /\b(ine|ife|clave de elector|pasaporte|passport|licencia de conducir|ssn|seguro social)\b[^\n]{0,30}[A-Z0-9]{6,}/i.test(t),
  },
  {
    tipo: "contraseña o clave secreta",
    probar: (t) => /\b(contrase[ñn]a|password|passcode|nip|pin|token secreto|clave privada|api key)\b\s*(es|:|=)/i.test(t)
      || /\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b/.test(t),
  },
  {
    tipo: "código de verificación",
    probar: (t) => /\b(c[óo]digo (de verificaci[óo]n|de seguridad)|cvv|cvc|otp)\b[^\d]{0,15}\d{3,8}/i.test(t),
  },
];

export function revisarRecuerdo(texto) {
  for (const d of DETECTORES) {
    if (d.probar(texto)) {
      return { permitido: false, motivo: d.tipo, mensaje: `No puedo guardar ${d.tipo} en la memoria.` };
    }
  }
  if (texto.length > 2000) {
    return { permitido: false, motivo: "demasiado largo", mensaje: "Ese recuerdo es demasiado largo; dime la idea en una o dos frases." };
  }
  return { permitido: true };
}

// Redacción para consultas que salen a internet: nunca se envían datos personales.
export function redactarParaConsulta(texto, datosUsuario = []) {
  let salida = texto;
  for (const d of DETECTORES) {
    if (d.probar(salida)) salida = salida.replace(/\d{4,}/g, "[número]");
  }
  for (const dato of datosUsuario) {
    if (dato && dato.length >= 3) {
      const escapado = dato.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      salida = salida.replace(new RegExp(escapado, "gi"), "[dato personal]");
    }
  }
  salida = salida.replace(/[\w.+-]+@[\w-]+\.[\w.]+/g, "[correo]");
  salida = salida.replace(/\+?\d[\d\s-]{8,}\d/g, "[teléfono]");
  return salida;
}
