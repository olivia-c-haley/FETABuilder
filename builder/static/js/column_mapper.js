// ── Reusable column-mapper widget ───────────────────────────────────────
// Shown whenever an uploaded/checked file's header row doesn't already
// match the column names FETA expects (e.g. a genomes.txt with "GENOME"
// instead of "GENOTYPE", or an ontology TSV with "GeneID"/"GOTerm" instead
// of GENE_MODEL/LABEL). Rather than guessing a column's role from position
// or content, this asks the user once and remembers the mapping.
//
// Usage:
//   openColumnMapper({
//     title: "Map genomes.txt columns",
//     description: "...",
//     headers: ["GENOME", "PREFIX"],       // actual header row found
//     sampleRow: ["Fusarium graminearum PH 1", "FGRAM000v1"],  // optional, first data row
//     roles: [
//       {key: "PREFIX", label: "ID prefix", required: true, synonyms: ["PREFIX", "ID_PREFIX"]},
//       {key: "GENOTYPE", label: "Genotype / accession name", required: true, synonyms: ["GENOTYPE", "GENOME", "NAME", "SPECIES"]},
//     ],
//     existingMap: {},                      // optional prefill, role key -> header text
//     extraFields: [                        // optional free-text fields shown below the role table,
//       {                                    // e.g. a per-row file-path pattern built from mapped columns
//         key: "gene_model_pattern",
//         label: "Gene model file pattern (optional)",
//         placeholder: "e.g. data/gene_lists/{prefix}_gene_lists.txt",
//         hint: "Leave blank to set each gene model file by hand later.",
//         defaultValue: "",
//         tokens: [                          // each token substitutes a mapped role's sample value
//           {names: ["id", "prefix", "id_prefix"], sourceRole: "PREFIX", slugify: false},
//           {names: ["genome", "genotype"], sourceRole: "GENOTYPE", slugify: true},
//         ],
//       },
//     ],
//     onConfirm: function(map, extra) { ... },  // map = {PREFIX: "PREFIX", GENOTYPE: "GENOME"}, extra = {gene_model_pattern: "..."}
//   });

function _cmNormalize(s) {
  return (s || "").toString().toLowerCase().replace(/[^a-z0-9]/g, "");
}

// Mirrors the server-side genotype-id slugify in builder_app.py
// (_import_genotypes_txt) so previews match what actually gets imported.
function _cmSlugify(s) {
  return String(s || "").replace(/[^A-Za-z0-9_.-]+/g, "_").replace(/^_+|_+$/g, "");
}

function _cmGuessMapping(headers, roles) {
  const used = new Set();
  const map = {};
  for (const role of roles) {
    const candidates = [role.key, ...(role.synonyms || [])].map(_cmNormalize);
    let best = null;
    // Pass 1: exact normalized match.
    for (const h of headers) {
      if (used.has(h)) continue;
      if (candidates.includes(_cmNormalize(h))) { best = h; break; }
    }
    // Pass 2: substring containment either direction.
    if (!best) {
      for (const h of headers) {
        if (used.has(h)) continue;
        const nh = _cmNormalize(h);
        if (candidates.some((c) => c && (nh.includes(c) || c.includes(nh)))) { best = h; break; }
      }
    }
    if (best) {
      map[role.key] = best;
      used.add(best);
    }
  }
  return map;
}

let _cmState = null;

function openColumnMapper(opts) {
  const roles = opts.roles || [];
  const headers = opts.headers || [];
  const sampleRow = opts.sampleRow || [];
  const extraFields = opts.extraFields || [];
  const initialMap = Object.assign({}, _cmGuessMapping(headers, roles), opts.existingMap || {});
  const initialExtra = {};
  extraFields.forEach((f) => { initialExtra[f.key] = f.defaultValue || ""; });

  _cmState = { opts, roles, headers, sampleRow, extraFields, map: initialMap, extra: initialExtra };

  let overlay = document.getElementById("column-mapper-overlay");
  if (!overlay) {
    overlay = document.createElement("div");
    overlay.id = "column-mapper-overlay";
    overlay.className = "column-mapper-overlay";
    document.body.appendChild(overlay);
  }
  overlay.innerHTML = _cmRenderModal();
  overlay.classList.add("visible");
  _cmWireSelects();
  _cmValidate();
}

// Given an extraField spec and the current role mapping/sample row, resolve
// each {token} in `text` to the sampled value for whichever role that token
// stands in for (slugified if the token spec says so — matching how
// _import_genotypes_txt turns a descriptive GENOTYPE value into a
// filename-safe genotype id). Returns null for any token it can't resolve.
function _cmResolveToken(tokenName, field) {
  const { roles, headers, sampleRow, map } = _cmState;
  for (const tok of field.tokens || []) {
    if (!tok.names.includes(tokenName.toLowerCase())) continue;
    const header = map[tok.sourceRole];
    if (!header) return null;
    const colIdx = headers.indexOf(header);
    const raw = colIdx >= 0 ? sampleRow[colIdx] : undefined;
    if (raw === undefined) return null;
    return tok.slugify ? _cmSlugify(raw) : String(raw);
  }
  return null;
}

function _cmExtraFieldPreview(field) {
  const text = (_cmState.extra[field.key] || "").trim();
  if (!text) return "";
  const resolved = text.replace(/\{([a-zA-Z_]+)\}/g, (m, tokenName) => {
    const val = _cmResolveToken(tokenName, field);
    return val === null ? m : val;
  });
  const hasUnresolved = /\{[a-zA-Z_]+\}/.test(
    text.replace(/\{([a-zA-Z_]+)\}/g, (m, tokenName) => (_cmResolveToken(tokenName, field) === null ? m : ""))
  );
  if (resolved === text) return "";
  return hasUnresolved
    ? `Preview (map the role that token comes from to resolve it fully): ${resolved}`
    : `Preview for this row: ${resolved}`;
}

function _cmRenderExtraFields() {
  const { extraFields } = _cmState;
  if (!extraFields.length) return "";
  return extraFields
    .map((field) => {
      const preview = _cmExtraFieldPreview(field);
      return `
      <div class="column-mapper-row column-mapper-extra-row">
        <div class="column-mapper-role">
          ${_cmEscape(field.label)}
          ${field.hint ? `<div class="column-mapper-hint">${_cmEscape(field.hint)}</div>` : ""}
        </div>
        <div>
          <input type="text" class="column-mapper-extra-input" data-extra-key="${_cmEscape(field.key)}"
                 value="${_cmEscape(_cmState.extra[field.key] || "")}"
                 placeholder="${_cmEscape(field.placeholder || "")}">
          <div class="column-mapper-extra-preview" id="column-mapper-extra-preview-${_cmEscape(field.key)}">${_cmEscape(preview)}</div>
        </div>
      </div>`;
    })
    .join("");
}

function _cmRenderModal() {
  const { opts, roles, headers, sampleRow } = _cmState;
  const headerOptions = (selectedValue) => {
    let html = `<option value="">— select column —</option>`;
    headers.forEach((h, i) => {
      const sel = h === selectedValue ? "selected" : "";
      const preview = sampleRow[i] !== undefined ? ` (e.g. "${_cmEscape(String(sampleRow[i]).slice(0, 24))}")` : "";
      html += `<option value="${_cmEscape(h)}" ${sel}>${_cmEscape(h)}${preview}</option>`;
    });
    return html;
  };
  const rows = roles
    .map((role) => {
      const current = _cmState.map[role.key] || "";
      return `
      <div class="column-mapper-row">
        <div class="column-mapper-role">
          ${_cmEscape(role.label)}${role.required ? ' <span class="column-mapper-required">*</span>' : ""}
          ${role.hint ? `<div class="column-mapper-hint">${_cmEscape(role.hint)}</div>` : ""}
        </div>
        <select class="column-mapper-select" data-role="${_cmEscape(role.key)}">${headerOptions(current)}</select>
      </div>`;
    })
    .join("");

  return `
    <div class="column-mapper-modal" role="dialog" aria-modal="true">
      <h3>${_cmEscape(opts.title || "Map columns")}</h3>
      ${opts.description ? `<p class="column-mapper-desc">${_cmEscape(opts.description)}</p>` : ""}
      <p class="column-mapper-found">Found columns: <code>${headers.map(_cmEscape).join(", ")}</code></p>
      <div class="column-mapper-table">${rows}</div>
      ${_cmState.extraFields.length ? `<div class="column-mapper-table column-mapper-extras">${_cmRenderExtraFields()}</div>` : ""}
      <div class="column-mapper-error" id="column-mapper-error"></div>
      <div class="column-mapper-actions">
        <button type="button" class="btn btn-secondary" onclick="closeColumnMapper()">Cancel</button>
        <button type="button" class="btn btn-primary" id="column-mapper-confirm" onclick="_cmConfirm()">Use this mapping</button>
      </div>
    </div>`;
}

function _cmWireSelects() {
  document.querySelectorAll(".column-mapper-select").forEach((sel) => {
    sel.addEventListener("change", () => {
      _cmState.map[sel.dataset.role] = sel.value;
      _cmValidate();
      _cmRefreshExtraPreviews();
    });
  });
  document.querySelectorAll(".column-mapper-extra-input").forEach((inp) => {
    inp.addEventListener("input", () => {
      _cmState.extra[inp.dataset.extraKey] = inp.value;
      _cmRefreshExtraPreviews();
    });
  });
}

function _cmRefreshExtraPreviews() {
  (_cmState.extraFields || []).forEach((field) => {
    const el = document.getElementById(`column-mapper-extra-preview-${field.key}`);
    if (el) el.textContent = _cmExtraFieldPreview(field);
  });
}

function _cmValidate() {
  const { roles, map } = _cmState;
  const errEl = document.getElementById("column-mapper-error");
  const confirmBtn = document.getElementById("column-mapper-confirm");
  const missing = roles.filter((r) => r.required && !map[r.key]);
  const chosen = roles.map((r) => map[r.key]).filter(Boolean);
  const dupes = chosen.filter((h, i) => chosen.indexOf(h) !== i);

  let msg = "";
  if (missing.length) {
    msg = `Please choose a column for: ${missing.map((r) => r.label).join(", ")}.`;
  } else if (dupes.length) {
    msg = `The same column can't be mapped to two different roles (${[...new Set(dupes)].join(", ")}).`;
  }
  errEl.textContent = msg;
  confirmBtn.disabled = Boolean(msg);
}

function _cmConfirm() {
  const { opts, roles, map, extraFields, extra } = _cmState;
  const missing = roles.filter((r) => r.required && !map[r.key]);
  if (missing.length) return;
  const clean = {};
  roles.forEach((r) => { if (map[r.key]) clean[r.key] = map[r.key]; });
  const cleanExtra = {};
  (extraFields || []).forEach((f) => { cleanExtra[f.key] = (extra[f.key] || "").trim(); });
  closeColumnMapper();
  if (typeof opts.onConfirm === "function") opts.onConfirm(clean, cleanExtra);
}

function closeColumnMapper() {
  const overlay = document.getElementById("column-mapper-overlay");
  if (overlay) overlay.classList.remove("visible");
  const { opts } = _cmState || {};
  _cmState = null;
  if (opts && typeof opts.onCancel === "function") opts.onCancel();
}

function _cmEscape(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
