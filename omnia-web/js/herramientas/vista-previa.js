// js/herramientas/vista-previa.js
export function mostrarVistaPrevia(contenedor, html) {
  const marco = document.createElement("iframe");
  marco.setAttribute("sandbox", "allow-scripts");
  marco.setAttribute("referrerpolicy", "no-referrer");
  marco.setAttribute("title", "Vista previa aislada");
  marco.style.width = "100%";
  marco.style.minHeight = "420px";
  marco.style.border = "1px solid var(--borde)";
  marco.style.borderRadius = "var(--radio)";
  const politica = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:\">";
  marco.srcdoc = html.includes("<head>") ? html.replace("<head>", `<head>${politica}`) : `${politica}${html}`;
  contenedor.replaceChildren(marco);
  return marco;
}
