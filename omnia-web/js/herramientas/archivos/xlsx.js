// js/herramientas/archivos/xlsx.js
import { escribirZip } from "./zip.js";

function escaparXml(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

export function columna(n) {
  let s = "";
  n++;
  while (n > 0) {
    const r = (n - 1) % 26;
    s = String.fromCharCode(65 + r) + s;
    n = Math.floor((n - 1) / 26);
  }
  return s;
}

function celda(ref, valor) {
  if (valor === null || valor === undefined || valor === "") return "";
  if (typeof valor === "object" && valor.formula) {
    return `<c r="${ref}"><f>${escaparXml(valor.formula.replace(/^=/, ""))}</f></c>`;
  }
  if (typeof valor === "number" && Number.isFinite(valor)) return `<c r="${ref}"><v>${valor}</v></c>`;
  if (typeof valor === "boolean") return `<c r="${ref}" t="b"><v>${valor ? 1 : 0}</v></c>`;
  return `<c r="${ref}" t="inlineStr"><is><t xml:space="preserve">${escaparXml(valor)}</t></is></c>`;
}

function hojaXml(filas, { encabezadoFijo = true } = {}) {
  const cuerpo = filas.map((fila, i) => {
    const celdas = fila.map((v, j) => celda(`${columna(j)}${i + 1}`, v)).join("");
    return `<row r="${i + 1}">${celdas}</row>`;
  }).join("");
  const panel = encabezadoFijo
    ? "<sheetViews><sheetView workbookViewId=\"0\"><pane ySplit=\"1\" topLeftCell=\"A2\" activePane=\"bottomLeft\" state=\"frozen\"/></sheetView></sheetViews>"
    : "";
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">${panel}<sheetData>${cuerpo}</sheetData></worksheet>`;
}

export function crearXlsx(hojas) {
  const nombres = Object.keys(hojas);
  const archivos = {
    "[Content_Types].xml": `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
${nombres.map((_, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join("\n")}
</Types>`,
    "_rels/.rels": `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>`,
    "xl/workbook.xml": `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets>${nombres.map((n, i) => `<sheet name="${escaparXml(n.slice(0, 31))}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join("")}</sheets>
<calcPr fullCalcOnLoad="1"/>
</workbook>`,
    "xl/_rels/workbook.xml.rels": `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
${nombres.map((_, i) => `<Relationship Id="rId${i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`).join("\n")}
</Relationships>`,
  };
  nombres.forEach((n, i) => {
    archivos[`xl/worksheets/sheet${i + 1}.xml`] = hojaXml(hojas[n]);
  });
  return escribirZip(archivos);
}

// Ejemplo: presupuesto con total por fórmula.
export function ejemploPresupuesto() {
  return crearXlsx({
    Presupuesto: [
      ["Concepto", "Monto"],
      ["Transporte", 600],
      ["Comida", 1200],
      ["Internet", 350],
      ["Total", { formula: "=SUM(B2:B4)" }],
    ],
  });
}
