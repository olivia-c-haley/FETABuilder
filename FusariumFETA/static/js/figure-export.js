// Shared figure-export helpers (PNG / SVG). Exports carry an explicit font stack and a white background
// rect, because a downloaded SVG loses the page's webfonts and its transparent background renders black
// in many viewers.

const EXPORT_FONT_SANS = "'Instrument Sans','Helvetica Neue',Helvetica,Arial,sans-serif";
const EXPORT_FONT_MONO = "'DM Mono','SFMono-Regular',Menlo,Consolas,'Liberation Mono',monospace";

/* Escape text destined for hand-built SVG markup. Term and gene names
   routinely contain "&", which produces a malformed file if written raw. */
function escapeXml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function triggerDownload(href, filename, revoke) {
  const a = document.createElement("a");
  a.href = href;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  if (revoke) setTimeout(() => URL.revokeObjectURL(href), 0);
}

/* Serialize a live on-page <svg> into a standalone, self-describing string.
   Returns { str, W, H }. */
function prepareSVGForExport(svgEl) {
  const clone = svgEl.cloneNode(true);
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("xmlns:xlink", "http://www.w3.org/1999/xlink");
  clone.setAttribute("version", "1.1");

  const box = svgEl.getBoundingClientRect();
  const W = +svgEl.getAttribute("width")  || Math.round(box.width)  || 800;
  const H = +svgEl.getAttribute("height") || Math.round(box.height) || 600;
  clone.setAttribute("width", W);
  clone.setAttribute("height", H);
  if (!clone.getAttribute("viewBox")) clone.setAttribute("viewBox", `0 0 ${W} ${H}`);

  clone.style.fontFamily = EXPORT_FONT_SANS;
  clone.style.cursor = "";
  clone.style.background = "";

  // A <style> rule covers text that inherits its font from the page CSS; the
  // per-element pass below covers text carrying its own font-family.
  const styleEl = document.createElementNS("http://www.w3.org/2000/svg", "style");
  styleEl.textContent =
    `svg{font-family:${EXPORT_FONT_SANS};}` +
    `text{font-family:${EXPORT_FONT_SANS};}` +
    `.gene-label,.mono{font-family:${EXPORT_FONT_MONO};}`;
  clone.insertBefore(styleEl, clone.firstChild);

  const rewrite = v => /DM Mono|monospace/i.test(v) ? EXPORT_FONT_MONO
                     : /Instrument Sans|sans-serif/i.test(v) ? EXPORT_FONT_SANS
                     : null;
  // Walk source and clone together so computed styles can be read off the live
  // element: "currentColor" resolves to the page's text color on screen but to
  // black in a standalone file, and "transparent" is not an SVG 1.1 keyword, so
  // strict renderers paint those invisible hit areas as solid black.
  const srcEls = svgEl.querySelectorAll("*");
  const cloneEls = clone.querySelectorAll("*");
  cloneEls.forEach((el, i) => {
    const attr   = el.getAttribute ? el.getAttribute("font-family") : null;
    const inline = el.style ? el.style.fontFamily : null;
    if (attr)   { const r = rewrite(attr);   if (r) el.setAttribute("font-family", r); }
    if (inline) { const r = rewrite(inline); if (r) el.style.fontFamily = r; }
    if (el.style && el.style.cursor) el.style.cursor = "";

    const source = srcEls[i];
    for (const prop of ["fill", "stroke"]) {
      const val = (el.getAttribute(prop) || "").trim();
      if (!val) continue;
      if (/^transparent$/i.test(val)) el.setAttribute(prop, "none");
      else if (/^currentcolor$/i.test(val)) {
        let resolved = "#000";
        try { resolved = getComputedStyle(source).color || resolved; } catch (e) { /* detached node */ }
        el.setAttribute(prop, resolved);
      }
    }
  });

  const bg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  bg.setAttribute("x", 0); bg.setAttribute("y", 0);
  bg.setAttribute("width", W); bg.setAttribute("height", H);
  bg.setAttribute("fill", "#ffffff");
  clone.insertBefore(bg, styleEl.nextSibling);

  return { str: new XMLSerializer().serializeToString(clone), W, H };
}

/* Download a live <svg> as a standalone .svg file. */
function exportSVGFile(svgEl, filename) {
  const { str } = prepareSVGForExport(svgEl);
  const blob = new Blob([`<?xml version="1.0" encoding="UTF-8"?>\n`, str],
                        { type: "image/svg+xml;charset=utf-8" });
  triggerDownload(URL.createObjectURL(blob), filename, true);
}

/* Download a live <svg> rasterized to PNG at `scale`x its CSS size. */
function exportSVGAsPNG(svgEl, filename, scale) {
  const { str, W, H } = prepareSVGForExport(svgEl);
  const k = scale || 2;
  const blob = new Blob([str], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const img = new Image();
  img.onload = () => {
    const canvas = document.createElement("canvas");
    canvas.width = W * k; canvas.height = H * k;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    URL.revokeObjectURL(url);
    triggerDownload(canvas.toDataURL("image/png"), filename);
  };
  img.onerror = () => {
    URL.revokeObjectURL(url);
    alert("Could not render this figure to PNG.");
  };
  img.src = url;
}
