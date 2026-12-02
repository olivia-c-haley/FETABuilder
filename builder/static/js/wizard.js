// ── Keeping your place across a page round-trip ────────────────────────
// Several wizard controls ("+ Add another source", "Remove", ...) submit
// the whole form and re-render the page, which by default drops the
// browser at the top — jarring when the row you were editing is halfway
// down a long step. Before any such submit we stash the scroll offset,
// and restore it on the page that comes back. The stash is stamped with
// a time and only honoured for a few seconds, so it restores the
// immediate reload and never a page you happen to revisit later.
const _SCROLL_KEY = "fetabuilder:scroll:" + window.location.pathname;
const _SCROLL_MAX_AGE_MS = 5000;

function rememberScrollPosition() {
  try {
    sessionStorage.setItem(_SCROLL_KEY, JSON.stringify({ y: window.scrollY, t: Date.now() }));
  } catch (e) {
    // Private-mode / storage-disabled browsers simply don't get the restore.
  }
}

function _restoreScrollPosition() {
  let raw = null;
  try {
    raw = sessionStorage.getItem(_SCROLL_KEY);
    sessionStorage.removeItem(_SCROLL_KEY);
  } catch (e) {
    return;
  }
  if (!raw) return;
  try {
    const saved = JSON.parse(raw);
    if (Date.now() - saved.t < _SCROLL_MAX_AGE_MS) window.scrollTo(0, saved.y || 0);
  } catch (e) {
    // Malformed stash — ignore.
  }
}

// Covers submits the browser initiates itself (clicking a submit button);
// programmatic form.submit() calls don't fire this event, so the helpers
// below call rememberScrollPosition() directly.
document.addEventListener("submit", rememberScrollPosition, true);
document.addEventListener("DOMContentLoaded", () => {
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  _restoreScrollPosition();
});

// ── Step navigation that doesn't throw away the current step ───────────
// The step tracker and the "Back" buttons used to be plain links, so
// clicking one navigated away before anything typed on the current step
// had been POSTed — the step looked "cleared" when you came back, because
// the server never saw the edits. Instead, submit the current step's form
// with action="goto_<step>": builder_app.py saves the fields as-is (no
// validation, no generation) and then redirects to the requested step.
function gotoStep(event, stepKey) {
  const form = document.getElementById("wizard-step-form");
  if (!form) return true; // no form on this page — follow the plain link
  if (event) event.preventDefault();
  const hidden = document.createElement("input");
  hidden.type = "hidden";
  hidden.name = "action";
  hidden.value = "goto_" + stepKey;
  form.appendChild(hidden);
  form.submit();
  return false;
}

// ── Edit Existing App: upload a saved config.yaml to prefill the wizard ──
function submitEditExistingForm(input) {
  if (!input.files || !input.files.length) return;
  const ok = confirm(
    `Load "${input.files[0].name}" into the wizard? This replaces anything already filled in on this page or later steps.`
  );
  if (!ok) {
    input.value = "";
    return;
  }
  input.form.submit();
}

// ── genotypes.txt import: client-side column mapping ──────────────────
// Reads the chosen file's header row in the browser (no round-trip needed
// to find out what the columns are called) and always shows the reusable
// column-mapper widget (column_mapper.js) before submitting — pre-filled
// (and a one-click confirm) when the headers already look like PREFIX/
// GENOTYPE, required when they don't. The confirmed mapping is written to
// the hidden #genotypes_column_map field, and an optional gene-model-file
// pattern (built from the same dialog) to #genotypes_gene_model_pattern,
// so the server (_import_genotypes_txt in builder_app.py) knows exactly
// which column is which — and, if given, how to derive each genotype's
// gene model file path — rather than guessing from header text or position.
const GENOTYPES_TXT_ROLES = [
  { key: "PREFIX", label: "ID prefix", required: true, synonyms: ["PREFIX", "ID_PREFIX", "IDPREFIX"] },
  { key: "GENOTYPE", label: "Genotype / accession name", required: true, synonyms: ["GENOTYPE", "GENOME", "NAME", "SPECIES", "ACCESSION"] },
];

const GENOTYPES_TXT_EXTRA_FIELDS = [
  {
    key: "gene_model_pattern",
    label: "Gene model file pattern (optional)",
    placeholder: "e.g. gene_lists/{prefix}_gene_list.txt",
    hint: "Each genome requires a file containing a list of all the genes in the accession. If every genome's gene model file follows one naming pattern, describe their general path here: use {id} or {prefix} for the short ID prefix (e.g. \"FGRAM000v1\" — usually what filenames are actually keyed by), or {genome} / {genotype} for the long genotype name — FETABuilder will fill in each genotype's own values. The path is relative to the prepared data folder you set on the Organism step, so do not repeat that folder's own name at the start. Leave blank to set gene model files manually on the next page.",
    tokens: [
      { names: ["id", "prefix", "id_prefix"], sourceRole: "PREFIX", slugify: false },
      { names: ["genome", "genotype"], sourceRole: "GENOTYPE", slugify: true },
    ],
  },
];

function _parseDelimitedFirstLines(text, maxLines) {
  const firstLine = text.split(/\r\n|\r|\n/, 1)[0] || "";
  const delimiter = firstLine.includes("\t") ? "\t" : (firstLine.includes(",") ? "," : "\t");
  const lines = text.split(/\r\n|\r|\n/).filter((l) => l.length > 0).slice(0, maxLines || 2);
  return { delimiter, rows: lines.map((l) => l.split(delimiter)) };
}

function _genotypesHeaderLooksMapped(headers) {
  const norm = headers.map((h) => h.trim().toUpperCase());
  return norm.includes("PREFIX") && norm.includes("GENOTYPE");
}

function importGenotypesTxt(btn) {
  const form = btn.closest("form");
  const fileInput = document.getElementById("genotypes_txt_upload");
  const mapField = document.getElementById("genotypes_column_map");
  const patternField = document.getElementById("genotypes_gene_model_pattern");
  const file = fileInput.files && fileInput.files[0];
  if (!file) {
    alert("Choose a genotypes.txt file first.");
    return;
  }

  const reader = new FileReader();
  reader.onload = () => {
    const { rows } = _parseDelimitedFirstLines(String(reader.result), 2);
    const headers = (rows[0] || []).map((h) => h.trim());
    const sampleRow = rows[1] || [];
    const looksMapped = _genotypesHeaderLooksMapped(headers);

    const submitWithMap = (map, extra) => {
      mapField.value = JSON.stringify(map || {});
      if (patternField) patternField.value = ((extra || {}).gene_model_pattern || "").trim();
      const hidden = document.createElement("input");
      hidden.type = "hidden";
      hidden.name = "action";
      hidden.value = "import_genotypes_txt";
      form.appendChild(hidden);
      form.submit();
    };

    openColumnMapper({
      title: "Map genotypes.txt columns",
      description: looksMapped
        ? `'${file.name}' already has PREFIX/GENOTYPE columns — confirm the mapping below (and optionally set a gene-model-file pattern) before importing.`
        : `'${file.name}'s header row doesn't look like PREFIX/GENOTYPE — tell FETABuilder which column is which so it doesn't have to guess.`,
      headers,
      sampleRow,
      roles: GENOTYPES_TXT_ROLES,
      extraFields: GENOTYPES_TXT_EXTRA_FIELDS,
      onConfirm: submitWithMap,
    });
  };
  reader.readAsText(file);
}

// "Verify files" — used on the ontology-sources step: checks a source's
// file_pattern against real data for EVERY genotype in that source's own
// configured scope (via /wizard/ontology/sniff), and renders a per-
// genotype pass/fail report, without leaving the page or submitting the
// whole form.
async function verifyFiles(idx) {
  const row = document.querySelector(`[data-row="${idx}"]`);
  const resultEl = row.querySelector(".sniff-result");
  const filePattern = row.querySelector('[name="file_pattern"]').value;
  const delimiter = row.querySelector('[name="delimiter"]').value;
  const genotypesField = row.querySelector('[name="genotypes"]').value;
  const mapField = row.querySelector('[name="column_map"]');
  let columnMap = {};
  if (mapField && mapField.value) {
    try { columnMap = JSON.parse(mapField.value) || {}; } catch (e) { columnMap = {}; }
  }

  resultEl.className = "sniff-result checking";
  resultEl.innerHTML = '<span class="spinner"></span>Verifying the file pattern and contents.';
  resultEl.style.display = "block";

  try {
    const resp = await fetch("/wizard/ontology/sniff", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ file_pattern: filePattern, delimiter, genotypes: genotypesField, column_map: columnMap }),
    });
    const data = await resp.json();

    if (data.error) {
      resultEl.className = "sniff-result bad";
      resultEl.textContent = data.error;
      return;
    }

    resultEl.className = "sniff-result " + (data.ok ? "ok" : "bad");
    resultEl.innerHTML = "";

    const list = document.createElement("ul");
    list.className = "verify-report";
    (data.per_genotype || []).forEach((row_) => {
      const li = document.createElement("li");
      li.className = row_.ok ? "vr-pass" : "vr-fail";
      const icon = document.createElement("span");
      icon.className = "vr-icon";
      icon.textContent = row_.ok ? "\u2713" : "\u2717";
      const gname = document.createElement("span");
      gname.className = "vr-genotype";
      gname.textContent = row_.genotype;
      const detail = document.createElement("span");
      detail.className = "vr-detail";
      if (row_.ok) {
        detail.textContent = `columns: ${(row_.columns || []).join(", ")} (sampled ${row_.n_rows_sampled} rows)`;
        if (row_.semicolon_gene_models_detected) detail.textContent += " · semicolon-joined GENE_MODEL detected";
      } else if (row_.missing_roles && row_.missing_roles.length) {
        detail.textContent = `missing column(s): ${row_.missing_roles.join(", ")} (found ${(row_.columns || []).join(", ")})`;
      } else {
        detail.textContent = row_.error || (row_.errors && row_.errors.join(" ")) || "Could not validate this file.";
      }
      li.appendChild(icon);
      li.appendChild(gname);
      li.appendChild(detail);
      list.appendChild(li);
    });
    resultEl.appendChild(list);

    if (data.needs_mapping && mapField) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn-ghost btn-mini";
      btn.textContent = "Map columns";
      btn.onclick = () => {
        openColumnMapper({
          title: "Map ontology-source columns",
          description: `This file's headers don't include ${data.missing_roles.join(", ")} — tell FETABuilder which column is which.`,
          headers: data.columns,
          sampleRow: data.sample_row,
          roles: _cmRolesFor(data.missing_roles, columnMap),
          existingMap: columnMap,
          onConfirm: (map) => {
            mapField.value = JSON.stringify(map || {});
            verifyFiles(idx);
          },
        });
      };
      resultEl.appendChild(btn);
    }
  } catch (e) {
    resultEl.className = "sniff-result bad";
    resultEl.textContent = "Request failed: " + e;
  }
}

// Server round-trip helper: submits the enclosing form with a given
// `action` value, same convention as addRepeatRow/removeRepeatRow below.
// Used on blur of a text field that needs the rest of the page (e.g. the
// per-source Enrichment Type dropdowns) to reflect an edit immediately,
// without a dedicated "Save" button.
function submitWithAction(el, action) {
  const form = el.closest("form");
  rememberScrollPosition();
  const hidden = document.createElement("input");
  hidden.type = "hidden";
  hidden.name = "action";
  hidden.value = action;
  form.appendChild(hidden);
  form.submit();
}

// ── Live file-pattern preview (Ontology / Analytics file_pattern) ──────
// Shows how a source's file_pattern resolves for one example genotype
// (the reference genotype, read from the preview element's
// data-example-id / data-example-prefix attributes). Two independent
// token pairs are supported, each aliasing the same underlying value —
// mirrors schema.resolve_file_pattern_tokens so what the user sees here
// matches what codegen.py will actually resolve at generation time:
//   - "{genome}" / "{genotype}" -> the genotype's long/display id
//     (e.g. "Fusarium_graminearum_PH_1").
//   - "{id}" / "{prefix}" -> the genotype's short ID prefix
//     (e.g. "FGRAM000v1") — usually what filenames are actually keyed by.
function _normalizeFilePatternTokens(pattern) {
  return pattern.replace(/\{genome\}/g, "{genotype}").replace(/\{id\}/g, "{prefix}");
}

function _resolveFilePatternPreview(pattern, exampleId, examplePrefix) {
  if (!pattern) return "";
  const normalized = _normalizeFilePatternTokens(pattern);
  const needsGenotype = normalized.includes("{genotype}");
  const needsPrefix = normalized.includes("{prefix}");
  if ((needsGenotype && !exampleId) || (needsPrefix && !examplePrefix)) {
    return "Add a genotype (with an ID prefix) to preview an example filename.";
  }
  return normalized
    .replace(/\{genotype\}/g, exampleId || "")
    .replace(/\{prefix\}/g, examplePrefix || "");
}

function updateFilePatternPreview(idx) {
  const preview = document.getElementById(`ont_pattern_preview_${idx}`);
  if (!preview) return;
  const input = document.querySelector(`[data-row="${idx}"] [name="file_pattern"]`);
  const pattern = (input && input.value) || "";
  const exampleId = preview.dataset.exampleId || "";
  const examplePrefix = preview.dataset.examplePrefix || "";
  const resolved = _resolveFilePatternPreview(pattern, exampleId, examplePrefix);
  if (!resolved) {
    preview.textContent = "";
    return;
  }
  const looksLikeMessage = !exampleId && !examplePrefix && pattern.includes("{");
  preview.innerHTML = looksLikeMessage ? resolved : `Resolves to: <span class="token">${resolved}</span>`;
}

// Run once on page load for every already-filled-in file_pattern field so
// the preview shows up without requiring the user to type first.
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".file-pattern-preview[id^='ont_pattern_preview_']").forEach((el) => {
    const idx = el.id.replace("ont_pattern_preview_", "");
    updateFilePatternPreview(idx);
  });
});

// ── Enrichment Types card (Ontology step) ──────────────────────────────
// Adding, removing and renaming an Enrichment Type used to round-trip to
// the server on every click and every blur, which reloaded the page and
// dropped you back at the top mid-edit. It's all done in the browser now:
// the rows are plain `et_name` inputs that ride along with the next real
// submit, and the per-source "Enrichment Type" dropdowns are rebuilt live
// as you type. Nothing here posts, so nothing scrolls.

// Mirrors builder.schema.slugify_enrichment_type — the dropdown values
// the server will match `OntologySource.category` against.
function _etSlugify(name) {
  const s = (name || "").trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  return s || "type";
}

// uid -> slug as of the last sync, so a source row whose selected type
// gets *renamed* follows the rename instead of silently losing its
// selection (the slug, which is the option value, changes with the name).
let _etLastSlugByUid = {};

function _etRows() {
  return Array.from(document.querySelectorAll("#enrichment-types-list .enrichment-type-row"));
}

function _etSnapshot() {
  return _etRows().map((row) => {
    const input = row.querySelector('input[name="et_name"]');
    const name = ((input && input.value) || "").trim();
    return { uid: row.dataset.etUid, name, slug: name ? _etSlugify(name) : "" };
  });
}

// Called on every keystroke in a type-name box, and after add/remove.
function syncEnrichmentTypeOptions() {
  if (!document.getElementById("enrichment-types-card")) return;
  const rows = _etSnapshot();
  const byUid = {};
  rows.forEach((r) => { byUid[r.uid] = r; });
  const uidByPreviousSlug = {};
  Object.keys(_etLastSlugByUid).forEach((uid) => {
    const slug = _etLastSlugByUid[uid];
    if (slug) uidByPreviousSlug[slug] = uid;
  });

  document.querySelectorAll('select[name="category"]').forEach((sel) => {
    // Which type is this source currently pointing at? Prefer the uid we
    // recorded on the element; fall back to matching the slug it was
    // rendered with (the first sync after a page load).
    let uid = sel.dataset.etUid || uidByPreviousSlug[sel.value] || "";
    if (uid && !byUid[uid]) uid = "";  // that type has been removed

    sel.innerHTML = "";
    const blank = document.createElement("option");
    blank.value = "";
    blank.textContent = "— select —";
    sel.appendChild(blank);
    rows.forEach((r) => {
      if (!r.name) return;  // a not-yet-named row isn't offerable yet
      const opt = document.createElement("option");
      opt.value = r.slug;
      opt.textContent = r.name;
      opt.dataset.etUid = r.uid;
      sel.appendChild(opt);
    });

    const wanted = uid && byUid[uid] ? byUid[uid].slug : "";
    sel.value = wanted;
    sel.dataset.etUid = sel.value ? uid : "";
  });

  _etRows().forEach((row, i) => {
    const badge = row.querySelector(".repeat-index");
    if (badge) badge.textContent = i + 1;
    const removeBtn = row.querySelector(".remove-btn");
    if (removeBtn) removeBtn.style.visibility = rows.length > 1 ? "visible" : "hidden";
  });

  _etLastSlugByUid = {};
  rows.forEach((r) => { _etLastSlugByUid[r.uid] = r.slug; });
}

// Keeps a source row's chosen type tracked by identity, so a later
// rename of that type carries the selection with it.
function rememberCategoryChoice(sel) {
  const opt = sel.selectedOptions && sel.selectedOptions[0];
  sel.dataset.etUid = (opt && opt.dataset.etUid) || "";
}

function _etNewRow(uid) {
  const row = document.createElement("div");
  row.className = "repeat-item enrichment-type-row";
  row.dataset.etUid = uid;

  const badge = document.createElement("span");
  badge.className = "repeat-index";
  row.appendChild(badge);

  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "remove-btn";
  remove.textContent = "Remove";
  remove.onclick = function () { removeEnrichmentType(this); };
  row.appendChild(remove);

  const fieldRow = document.createElement("div");
  fieldRow.className = "field-row";
  const input = document.createElement("input");
  input.type = "text";
  input.name = "et_name";
  input.value = "";
  input.placeholder = "e.g. GO Terms, Pathway, Protein Domains";
  input.oninput = syncEnrichmentTypeOptions;
  fieldRow.appendChild(input);
  row.appendChild(fieldRow);
  return row;
}

function addEnrichmentType() {
  const card = document.getElementById("enrichment-types-card");
  const list = document.getElementById("enrichment-types-list");
  if (!card || !list) return;
  const uid = "et" + (parseInt(card.dataset.nextUid || "0", 10) || 0);
  card.dataset.nextUid = String((parseInt(card.dataset.nextUid || "0", 10) || 0) + 1);
  const row = _etNewRow(uid);
  list.appendChild(row);
  syncEnrichmentTypeOptions();
  const input = row.querySelector('input[name="et_name"]');
  if (input) input.focus();  // no reload, so the caret lands in the new box
}

function removeEnrichmentType(btn) {
  const row = btn.closest(".enrichment-type-row");
  if (!row) return;
  if (_etRows().length > 1) {
    row.remove();
  } else {
    const input = row.querySelector('input[name="et_name"]');
    if (input) input.value = "";
  }
  syncEnrichmentTypeOptions();
}

document.addEventListener("DOMContentLoaded", () => {
  if (!document.getElementById("enrichment-types-card")) return;
  _etLastSlugByUid = {};
  _etSnapshot().forEach((r) => { _etLastSlugByUid[r.uid] = r.slug; });
  syncEnrichmentTypeOptions();
});

function addRepeatRow(btn, kind) {
  const form = btn.closest("form");
  const hidden = document.createElement("input");
  hidden.type = "hidden";
  hidden.name = "action";
  hidden.value = "add_" + kind;
  form.appendChild(hidden);
  form.submit();
}

function removeRepeatRow(btn, kind, idx) {
  const form = btn.closest("form");
  const hidden = document.createElement("input");
  hidden.type = "hidden";
  hidden.name = "action";
  hidden.value = "remove_" + kind + "_" + idx;
  form.appendChild(hidden);
  form.submit();
}

// ── Genotype-scope pill widget ─────────────────────────────────────────
// See templates/_macros.html:genotype_pills(). Blank hidden-field value
// means "applies to every genotype" (matching OntologySource.genotypes==[]
// / AnalyticsModule scope convention) — the hidden value is only populated
// with an explicit id list once at least one pill has been removed.
function _pillsSyncHidden(widget) {
  const hidden = document.getElementById(widget.dataset.hidden);
  const pills = Array.from(widget.querySelectorAll(".pill"));
  const active = pills.filter((p) => p.classList.contains("active")).map((p) => p.dataset.id);
  hidden.value = active.length === pills.length ? "" : active.join(",");
}

function togglePill(pillEl) {
  pillEl.classList.toggle("active");
  pillEl.classList.toggle("inactive");
  _pillsSyncHidden(pillEl.closest(".genotype-pills"));
}

function resetPills(widgetId) {
  const widget = document.getElementById(widgetId);
  widget.querySelectorAll(".pill").forEach((p) => {
    p.classList.add("active");
    p.classList.remove("inactive");
  });
  _pillsSyncHidden(widget);
}

// ── Builder's Log ──────────────────────────────────────────────────────
// Re-fetches the log fragment (see /wizard/log) and swaps it + the count
// badge in place, so a warning raised by checkFileField() below shows up
// immediately without a full page reload.
async function refreshBuilderLog() {
  try {
    const resp = await fetch("/wizard/log");
    const html = await resp.text();
    const body = document.getElementById("builder-log-body");
    if (body) body.innerHTML = html;
    const countEl = document.getElementById("builder-log-count");
    const list = document.querySelectorAll("#builder-log-body .builder-log-entry");
    if (countEl) {
      countEl.textContent = list.length;
      countEl.classList.remove("has-warnings", "has-errors");
      if (document.querySelector("#builder-log-body .builder-log-error")) {
        countEl.classList.add("has-errors");
      } else if (document.querySelector("#builder-log-body .builder-log-warn")) {
        countEl.classList.add("has-warnings");
      }
    }
  } catch (e) {
    // Non-fatal — the log will still be correct on next full page load.
  }
}

// Human-friendly labels/hints for the canonical roles the mapper widget
// might need to resolve, keyed by role name. Shared across ontology and
// analytics file checks (both ultimately need some subset of these).
const _CM_ROLE_INFO = {
  GENE_MODEL: { label: "Gene / model ID", hint: "may be semicolon-joined when a term is shared across genes" },
  LABEL: { label: "Term ID / label", hint: "e.g. a GO ID, Pfam ID, or strata rank" },
  NAME: { label: "Term / category name", hint: "human-readable name for the label" },
  SCORE: { label: "Score", hint: "numeric column" },
};

function _cmRolesFor(missingRoles, existingMap) {
  return (missingRoles || []).map((role) => ({
    key: role,
    label: (_CM_ROLE_INFO[role] || {}).label || role,
    required: true,
    synonyms: [role],
    hint: (_CM_ROLE_INFO[role] || {}).hint || "",
  }));
}

// ── Generic dynamic file-path check ────────────────────────────────────
// A stable identifier for one input on the page: its DOM id when it has
// one, otherwise its field name plus its position among the same-named
// fields (repeated rows — ontology sources, genotypes — reuse one name).
function _fieldKey(el) {
  if (el.id) return el.id;
  const scope = el.form || document;
  const same = Array.from(scope.querySelectorAll('[name="' + el.name + '"]'));
  const i = same.indexOf(el);
  return (el.name || "field") + (i >= 0 ? "_" + i : "");
}


// Wired to `onblur` on any file-path input across Genotypes / Ontology /
// RNA-Seq / Other Analytics. Warn-only: shows an inline note next to the
// field and logs to the Builder's Log, but never blocks the form. When
// `opts.columnMapFieldId` names a hidden <input> holding this field's
// current {role: actual_header} map (JSON), a header mismatch that the
// stored map doesn't already resolve triggers the column-mapper widget
// automatically, and a confirmed mapping is written back into that hidden
// field and the check re-run.
async function checkFileField(el, kind, opts) {
  opts = opts || {};
  const noteId = el.id ? el.id + "-check-note" : null;
  let note = noteId ? document.getElementById(noteId) : el.parentElement.querySelector(".file-check-note");
  if (!note) {
    note = document.createElement("div");
    note.className = "file-check-note";
    if (noteId) note.id = noteId;
    el.insertAdjacentElement("afterend", note);
  }

  const mapField = opts.columnMapFieldId ? document.getElementById(opts.columnMapFieldId) : null;
  let columnMap = {};
  if (mapField && mapField.value) {
    try { columnMap = JSON.parse(mapField.value) || {}; } catch (e) { columnMap = {}; }
  }

  const payload = {
    kind: kind,
    step: opts.step || "",
    // Identifies the field (not the value) so the Builder's Log can
    // supersede this field's earlier warning instead of stacking a new
    // entry per keystroke-and-blur — see wizard_state.append_log.
    field_id: opts.fieldId || _fieldKey(el),
    file_pattern: opts.filePattern !== undefined ? opts.filePattern : el.value,
    genotype: opts.genotype || "",
    score_column: opts.scoreColumn || "",
    // Kinds whose path the user types verbatim (rather than as a
    // {genotype}/{ontology} file pattern resolved server-side).
    path: opts.path || (kind === "logo" || kind === "rnaseq_studies" ? el.value : ""),
    column_map: columnMap,
  };

  try {
    const resp = await fetch("/wizard/check_file", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (!data.checked) {
      // Nothing checkable yet (blank field, or a path still ending in a
      // separator mid-typing). Clear the note and refresh the log — the
      // server just dropped any warning this field had logged earlier.
      note.textContent = "";
      note.className = "file-check-note";
      refreshBuilderLog();
      return;
    }
    if (data.needs_mapping && mapField) {
      note.innerHTML = "";
      note.className = "file-check-note bad";
      const msg = document.createElement("span");
      msg.textContent = (data.warning || "Headers don't match.") + " ";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn-ghost btn-mini";
      btn.textContent = "Map columns";
      btn.onclick = () => {
        openColumnMapper({
          title: "Map " + kind.replace(/_/g, " ") + " columns",
          description: `'${data.path}'s headers don't include ${data.missing_roles.join(", ")} — tell FETABuilder which column is which.`,
          headers: data.columns,
          sampleRow: data.sample_row,
          roles: _cmRolesFor(data.missing_roles, columnMap),
          existingMap: columnMap,
          onConfirm: (map) => {
            mapField.value = JSON.stringify(map || {});
            checkFileField(el, kind, opts);
          },
        });
      };
      note.appendChild(msg);
      note.appendChild(btn);
    } else if (data.warning) {
      note.textContent = data.warning;
      note.className = "file-check-note bad";
    } else {
      note.textContent = data.exists ? "Found." : "";
      note.className = "file-check-note ok";
    }
    refreshBuilderLog();
  } catch (e) {
    // Network hiccups are not worth surfacing inline; the field simply
    // won't show a note until the next successful check.
  }
}

// ── Curated RNA-seq studies (RNA-Seq step) ─────────────────────────────
// Tags are the filter facets of the generated app's study browser: each
// tag row here becomes one dropdown there and one column in the curated-
// studies mapping file. "Load Studies" asks the server to check every
// file in the curated folder and returns one card's worth of facts per
// study; the cards are editable (app name + tag assignments), and their
// current state is mirrored into hidden inputs so a normal step submit
// saves them. Nothing here blocks generation.

let _studyModel = [];   // [{filename, display_name, tags:{tag:[values]}, ...}]

function _rnaseqTagRows() {
  return Array.from(document.querySelectorAll("#rnaseq-tags-list .rnaseq-tag-row"));
}

function _rnaseqTags() {
  return _rnaseqTagRows().map((row) => {
    const name = (row.querySelector('input[name="tag_name"]').value || "").trim();
    const raw = row.querySelector('input[name="tag_values"]').value || "";
    const seen = {};
    const values = [];
    raw.split(/[;,]/).forEach((v) => {
      const t = v.trim();
      if (t && !seen[t.toLowerCase()]) { seen[t.toLowerCase()] = true; values.push(t); }
    });
    return { name: name, values: values };
  }).filter((t) => t.name);
}

function addRnaseqTag() {
  const list = document.getElementById("rnaseq-tags-list");
  if (!list) return;
  const max = parseInt(list.dataset.max || "4", 10) || 4;
  if (_rnaseqTagRows().length >= max) {
    _setLoadStudiesNote("At most " + max + " tags — remove one first.", "warn");
    return;
  }
  const row = document.createElement("div");
  row.className = "repeat-item rnaseq-tag-row";
  row.innerHTML =
    '<div class="field-row"><label>Tag name</label>' +
    '<input type="text" name="tag_name" placeholder="Tissue" oninput="onRnaseqTagRename(this)"></div>' +
    '<div class="field-row grow"><label>Values (comma-separated, optional)</label>' +
    '<input type="text" name="tag_values" placeholder="leaf, root, spikelet" oninput="renderStudyCards()"></div>' +
    '<button type="button" class="remove-btn" onclick="removeRnaseqTag(this)">Remove</button>';
  list.appendChild(row);
  const input = row.querySelector('input[name="tag_name"]');
  if (input) input.focus();   // no reload, so the caret lands in the new box
  renderStudyCards();
}

function removeRnaseqTag(btn) {
  const row = btn.closest(".rnaseq-tag-row");
  if (!row) return;
  const name = (row.querySelector('input[name="tag_name"]').value || "").trim();
  row.remove();
  // Drop that tag's assignments from every study so a removed tag can't
  // be written into the generated mapping file.
  if (name) _studyModel.forEach((s) => { delete s.tags[name]; });
  renderStudyCards();
}

function onRnaseqTagRename(input) {
  // Carry existing per-study assignments over to the new tag name, so
  // fixing a typo in a tag name doesn't silently unassign every study.
  const prev = input.dataset.prevName;
  const next = (input.value || "").trim();
  if (prev && prev !== next) {
    _studyModel.forEach((s) => {
      if (Object.prototype.hasOwnProperty.call(s.tags, prev)) {
        if (next) s.tags[next] = s.tags[prev];
        delete s.tags[prev];
      }
    });
  }
  input.dataset.prevName = next;
  renderStudyCards();
}

function _setLoadStudiesNote(text, level) {
  const note = document.getElementById("load-studies-note");
  if (!note) return;
  note.textContent = text || "";
  note.className = "file-check-note" + (level ? " " + level : "");
}

async function loadStudies() {
  const btn = document.getElementById("load-studies-btn");
  const val = (id) => (document.getElementById(id) || {}).value || "";
  if (btn) { btn.disabled = true; }
  _setLoadStudiesNote("Checking studies…", "");

  const payload = {
    data_dir: val("rnaseq-data-dir"),
    studies_file: val("rnaseq-studies-file"),
    gene_id_column: val("gene_id_column"),
    logfc_column: val("logfc_column"),
    fdr_column: val("fdr_column"),
    tag_names: _rnaseqTags().map((t) => t.name),
  };

  try {
    const resp = await fetch("/wizard/rnaseq/load_studies", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();

    // Fold values found in the mapping file into the tag inputs, so a
    // user who curated studies by hand gets checkboxes without retyping.
    (data.tags || []).forEach((tag) => {
      const row = _rnaseqTagRows().find(
        (r) => (r.querySelector('input[name="tag_name"]').value || "").trim() === tag.name
      );
      if (row && (tag.values || []).length) {
        row.querySelector('input[name="tag_values"]').value = tag.values.join(", ");
      }
    });

    _studyModel = (data.studies || []).map((s) => ({
      filename: s.filename,
      display_name: s.display_name || "",
      tags: s.tags || {},
      columns: s.columns || [],
      warnings: s.warnings || [],
      error: s.error || "",
      ok: !!s.ok,
      in_mapping: !!s.in_mapping,
      on_disk: !!s.on_disk,
      extra_columns: s.extra_columns || 0,
      checked: true,
    }));
    renderStudyCards();
    _setLoadStudiesNote(data.message || "", data.ok ? "ok" : "warn");
    if (typeof refreshBuilderLog === "function") refreshBuilderLog();
  } catch (e) {
    _setLoadStudiesNote("Could not reach the builder to check studies: " + e, "warn");
  } finally {
    if (btn) btn.disabled = false;
  }
}

function _studyCardEl(study, idx, tags) {
  const card = document.createElement("div");
  card.className = "card study-card" + (study.error ? " study-card-error" : "");

  const head = document.createElement("div");
  head.className = "study-card-head";
  const fn = document.createElement("code");
  fn.textContent = study.filename;
  head.appendChild(fn);
  const status = document.createElement("span");
  if (study.error) {
    status.className = "study-status bad";
    status.textContent = "problem";
  } else if (!study.checked) {
    status.className = "study-status";
    status.textContent = "saved — click Load Studies to re-check";
  } else if (study.warnings.length) {
    status.className = "study-status warn";
    status.textContent = "loaded with warnings";
  } else {
    status.className = "study-status ok";
    status.textContent = study.in_mapping ? "loaded" : "loaded (new — not in mapping file)";
  }
  head.appendChild(status);
  card.appendChild(head);

  const nameRow = document.createElement("div");
  nameRow.className = "field-row";
  const nameLabel = document.createElement("label");
  nameLabel.textContent = "Name shown in your app";
  const nameInput = document.createElement("input");
  nameInput.type = "text";
  nameInput.value = study.display_name;
  nameInput.placeholder = study.filename;
  // Model-only update: re-rendering on each keystroke would pull the
  // caret out of this box.
  nameInput.oninput = function () {
    _studyModel[idx].display_name = this.value;
    _syncStudyHiddenFields();
  };
  nameRow.appendChild(nameLabel);
  nameRow.appendChild(nameInput);
  card.appendChild(nameRow);

  if (study.error) {
    const err = document.createElement("div");
    err.className = "study-error";
    err.textContent = study.error;
    card.appendChild(err);
  }
  study.warnings.forEach((w) => {
    const el = document.createElement("div");
    el.className = "study-warning";
    el.textContent = w;
    card.appendChild(el);
  });

  if (study.columns.length) {
    const table = document.createElement("table");
    table.className = "study-columns";
    study.columns.forEach((col) => {
      const tr = document.createElement("tr");
      const role = document.createElement("td");
      role.className = "study-col-role";
      role.textContent = col.role;
      const name = document.createElement("td");
      const code = document.createElement("code");
      code.textContent = col.name;
      name.appendChild(code);
      const ex = document.createElement("td");
      ex.className = "study-col-example";
      ex.textContent = col.example === "" ? "—" : "e.g. " + col.example;
      tr.appendChild(role);
      tr.appendChild(name);
      tr.appendChild(ex);
      table.appendChild(tr);
    });
    card.appendChild(table);
    if (study.extra_columns) {
      const extra = document.createElement("div");
      extra.className = "hint";
      extra.textContent = "+ " + study.extra_columns + " other column(s), ignored by FETA.";
      card.appendChild(extra);
    }
  }

  tags.forEach((tag) => {
    const assigned = study.tags[tag.name] || [];
    // Offer the tag's vocabulary plus anything this study already carries
    // (e.g. from a hand-written mapping file) so nothing is silently lost.
    const vocab = tag.values.slice();
    assigned.forEach((v) => { if (vocab.indexOf(v) === -1) vocab.push(v); });

    const group = document.createElement("div");
    group.className = "study-tag-group";
    const label = document.createElement("div");
    label.className = "study-tag-label";
    label.textContent = tag.name;
    group.appendChild(label);

    if (!vocab.length) {
      const none = document.createElement("span");
      none.className = "hint";
      none.textContent = "no values yet — add some above, or type one here:";
      group.appendChild(none);
    }
    vocab.forEach((value) => {
      const wrap = document.createElement("label");
      wrap.className = "study-tag-check";
      const box = document.createElement("input");
      box.type = "checkbox";
      box.checked = assigned.indexOf(value) !== -1;
      box.onchange = function () {
        const cur = _studyModel[idx].tags[tag.name] || [];
        if (this.checked) {
          if (cur.indexOf(value) === -1) cur.push(value);
        } else {
          const at = cur.indexOf(value);
          if (at !== -1) cur.splice(at, 1);
        }
        _studyModel[idx].tags[tag.name] = cur;
        _syncStudyHiddenFields();
      };
      wrap.appendChild(box);
      wrap.appendChild(document.createTextNode(" " + value));
      group.appendChild(wrap);
    });

    // Free-text escape hatch: adds a value to this tag's vocabulary (so
    // it becomes a checkbox on every card) and ticks it here.
    const adder = document.createElement("input");
    adder.type = "text";
    adder.className = "study-tag-add";
    adder.placeholder = "+ value";
    adder.onkeydown = function (event) {
      if (event.key !== "Enter") return;
      event.preventDefault();
      const value = (this.value || "").trim();
      if (!value) return;
      const row = _rnaseqTagRows().find(
        (r) => (r.querySelector('input[name="tag_name"]').value || "").trim() === tag.name
      );
      if (row) {
        const field = row.querySelector('input[name="tag_values"]');
        const values = field.value ? field.value.split(/[;,]/).map((v) => v.trim()).filter(Boolean) : [];
        if (values.indexOf(value) === -1) values.push(value);
        field.value = values.join(", ");
      }
      const cur = _studyModel[idx].tags[tag.name] || [];
      if (cur.indexOf(value) === -1) cur.push(value);
      _studyModel[idx].tags[tag.name] = cur;
      renderStudyCards();
    };
    group.appendChild(adder);
    card.appendChild(group);
  });

  return card;
}

function _syncStudyHiddenFields() {
  const holder = document.getElementById("study-fields");
  if (!holder) return;
  holder.innerHTML = "";
  const tagNames = _rnaseqTags().map((t) => t.name);
  _studyModel.forEach((study) => {
    const tags = {};
    tagNames.forEach((n) => {
      const values = (study.tags[n] || []).filter(Boolean);
      if (values.length) tags[n] = values;
    });
    [
      ["study_filename", study.filename],
      ["study_display_name", study.display_name || ""],
      ["study_tags", JSON.stringify(tags)],
    ].forEach(([name, value]) => {
      const input = document.createElement("input");
      input.type = "hidden";
      input.name = name;
      input.value = value;
      holder.appendChild(input);
    });
  });
}

function renderStudyCards() {
  const holder = document.getElementById("study-cards");
  if (!holder) return;
  const tags = _rnaseqTags();
  holder.innerHTML = "";
  if (!_studyModel.length) {
    const empty = document.createElement("p");
    empty.className = "hint";
    empty.textContent =
      "No curated studies loaded yet. Point at a curated folder above and click Load Studies — " +
      "or leave it blank if you have none, and your app will offer uploads only.";
    holder.appendChild(empty);
  }
  _studyModel.forEach((study, idx) => holder.appendChild(_studyCardEl(study, idx, tags)));
  _syncStudyHiddenFields();
}

document.addEventListener("DOMContentLoaded", () => {
  const saved = document.getElementById("rnaseq-saved-studies");
  if (!saved) return;   // not on the RNA-Seq step
  _rnaseqTagRows().forEach((row) => {
    const input = row.querySelector('input[name="tag_name"]');
    input.dataset.prevName = (input.value || "").trim();
  });
  try {
    _studyModel = (JSON.parse(saved.textContent || "[]") || []).map((s) => ({
      filename: s.filename,
      display_name: s.display_name || "",
      tags: s.tags || {},
      columns: [],
      warnings: [],
      error: "",
      ok: false,
      in_mapping: true,
      on_disk: true,
      extra_columns: 0,
      checked: false,   // saved from an earlier visit, not re-verified yet
    }));
  } catch (e) {
    _studyModel = [];
  }
  renderStudyCards();
});

/* ══════════════════════════════════════════════════════════════════
   Data Sources / FAQ page steps — repeatable nested rows.

   Field names carry their position ("ds_card.2.0.name" = first card of
   the third section), so adding a row means cloning a <template> and
   substituting fresh indices. Indices only have to sort correctly, so a
   deleted row leaves a gap rather than forcing a renumber. Everything
   happens in the browser: no submit, no reload, no scroll jump.
   ══════════════════════════════════════════════════════════════════ */

function _nextIndex(el, attr) {
  const n = parseInt(el.dataset[attr] || "0", 10) || 0;
  el.dataset[attr] = String(n + 1);
  return n;
}

function _cloneTemplate(id, subs) {
  const tpl = document.getElementById(id);
  if (!tpl) return null;
  let html = tpl.innerHTML;
  Object.keys(subs).forEach((k) => {
    html = html.split(k).join(subs[k]);
  });
  const holder = document.createElement("div");
  holder.innerHTML = html.trim();
  return holder.firstElementChild;
}

/* Read a block's own index back out of the first field name that carries
   it, so nested rows can address the block they're being added to. */
function _indicesFrom(block, selector, count) {
  const input = block.querySelector(selector);
  if (!input) return null;
  const parts = input.getAttribute("name").split(".");
  return parts.slice(1, 1 + count);
}

function _focusFirst(row) {
  const input = row.querySelector("input[type=text], textarea");
  if (input) input.focus();
}

/* ── Data Sources ── */

function addDsSection() {
  const card = document.getElementById("ds-sections-card");
  const list = document.getElementById("ds-sections-list");
  if (!card || !list) return;
  const row = _cloneTemplate("tpl-ds-section", { __S__: _nextIndex(card, "nextIndex") });
  if (!row) return;
  list.appendChild(row);
  _focusFirst(row);
}

function removeDsSection(btn) {
  const block = btn.closest(".ds-section-block");
  if (block) block.remove();
}

function addDsCard(btn) {
  const section = btn.closest(".ds-section-block");
  if (!section) return;
  const idx = _indicesFrom(section, 'input[name^="ds_sec."]', 1);
  if (!idx) return;
  const row = _cloneTemplate("tpl-ds-card", {
    __S__: idx[0],
    __C__: _nextIndex(section, "nextCard"),
  });
  if (!row) return;
  section.querySelector(".ds-cards-list").appendChild(row);
  _focusFirst(row);
}

function removeDsCard(btn) {
  const block = btn.closest(".ds-card-block");
  if (block) block.remove();
}

function addDsNote(btn) {
  const card = btn.closest(".ds-card-block");
  if (!card) return;
  const idx = _indicesFrom(card, 'input[name^="ds_card."]', 2);
  if (!idx) return;
  const row = _cloneTemplate("tpl-ds-note", {
    __S__: idx[0],
    __C__: idx[1],
    __N__: _nextIndex(card, "nextNote"),
  });
  if (!row) return;
  card.querySelector(".notes-list").appendChild(row);
  _focusFirst(row);
}

function removeDsNote(btn) {
  const row = btn.closest(".note-row");
  if (row) row.remove();
}

/* ── FAQ ── */

function addFaqSection() {
  const card = document.getElementById("faq-sections-card");
  const list = document.getElementById("faq-sections-list");
  if (!card || !list) return;
  const row = _cloneTemplate("tpl-faq-section", { __S__: _nextIndex(card, "nextIndex") });
  if (!row) return;
  list.appendChild(row);
  _focusFirst(row);
}

function removeFaqSection(btn) {
  const block = btn.closest(".faq-section-block");
  if (block) block.remove();
}

function addFaqItem(btn) {
  const section = btn.closest(".faq-section-block");
  if (!section) return;
  const idx = _indicesFrom(section, 'input[name^="faq_sec."]', 1);
  if (!idx) return;
  const row = _cloneTemplate("tpl-faq-item", {
    __S__: idx[0],
    __I__: _nextIndex(section, "nextItem"),
  });
  if (!row) return;
  section.querySelector(".faq-items-list").appendChild(row);
  _focusFirst(row);
}

function removeFaqItem(btn) {
  const block = btn.closest(".faq-item-block");
  if (block) block.remove();
}
