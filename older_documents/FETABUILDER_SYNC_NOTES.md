# FETABuilder ← FETA template sync

Working checklist for bringing `generator_templates/` up to the feature level of
the live FETA app (`~/Desktop/GitHub/FETA`, `flask_render.py` 1301 lines).

The builder's generator templates are a **refactored** snapshot of an older FETA:
FETA keeps CSS and JS inline in each monolithic HTML page, while the generator
splits them into `static/css/feta_style.css` and `static/js/feta_{charts,rnaseq,analytics}.js`
shared across the generated pages. Nothing below is a verbatim copy — every ported
feature is re-expressed against the builder's config-driven structures
(`GENOTYPES`, `ONTOLOGY_SOURCES`, `ONTOLOGY_FORM_FIELDS`, `analytics_modules`,
`rnaseq.enabled`) instead of FETA's hard-coded B73/NAM maize specifics.

## Source of truth

| FETA file | Lines | Role |
|---|---|---|
| `flask_render.py` | 1301 | enrichment stats, background upload, analytics, `/api/v1` |
| `templates/enrichment.html` | 3153 | background-mode UI, FES/OR table + charts, prefill receiver |
| `templates/rnaseq.html` | 2173 | volcano, staged subset, background forwarding |
| `templates/analytics.html` | 1768 | PSAURON / phylostratr, prefill receiver |
| `templates/api.html` | 526 | REST API documentation page |

## Feature delta

### 1. Fold enrichment score + odds ratio — *always on*

| FETA source | Target |
|---|---|
| `flask_render.py` 235–247 `_finite_ratio_or_sentinel` | `generator_templates/flask_render.py.j2` |
| `flask_render.py` 249–303 `calculate_enrichment` | same |
| `enrichment.html` 1531–1532, 1703–1744, 1790–1800 | `static/js/feta_charts.js` |
| `enrichment.html` 1882–1950 (bar), 2015–2110 (dot) | same |
| `enrichment.html` 2984–2990 (TSV export) | same |
| `enrichment.html` 1472 (General Notes glossary) | same |

Details:
- `fold_enrichment` = observed proportion ÷ expected proportion, via the sentinel
  helper so a zero denominator serialises as the **string** `"Infinity"` (frontend
  renders `∞`) or `"N/A"`, never a bare `Infinity`/`NaN` token that breaks `JSON.parse`.
- `odds_ratio` is scipy's `fisher_exact` odds ratio (currently discarded as `_` in
  the generator template), routed through `isnan`/`isinf` to the same sentinels.
- Terms where `observed == expected` now return `None` and are dropped **before**
  multiple-testing correction, so they do not consume a hypothesis-test slot.
- Generator-only differences to preserve: `run_enrichment` keeps its `delimiter`
  argument and the `str(row["GENE_MODEL"])` coercion; `calculate_enrichment` must
  keep working when a source has no `NAME` column.
- Frontend: two new columns, default sort FES-descending, sentinel-aware
  `formatStat` + comparator, FES on the bar and dot-plot x-axes with `∞` clamped
  to 1.15× the maximum finite value.

### 2. Custom background upload — *always on*

| FETA source | Target |
|---|---|
| `flask_render.py` 472–536 `_process_background_upload`, `/upload_background` | `flask_render.py.j2` |
| `flask_render.py` 538–549 `_ApiInputError` | same |
| `flask_render.py` 551–570 `_resolve_background` | same |
| `flask_render.py` 775–858 `/validate_genes` (background_id branch) | same |
| `flask_render.py` 904–973 `run_enrichment_job` (background_id branch) | same |
| `enrichment.html` 913–976 (Step 1 markup) | `templates/enrichment.html.j2` |
| `enrichment.html` 1168–1313 (mode + stage/verify JS) | same |
| `enrichment.html` 1385–1395 (`background_id` on submit) | same |

Details:
- In-memory `uploaded_backgrounds` dict keyed by a UUID; uploaded IDs are
  intersected with the genotype's own gene-model file before being accepted.
- FETA resolves the gene-model file as `{ANNOTATIONS_DIR}/{genotype}.tsv`; the
  generator must use `GENOTYPES[genotype]["gene_model_file"]`, which already
  handles shared vs per-genotype gene lists.
- UI: the builder's enrichment page has no Step 1 background chooser at all. The
  port **adds** upload mode alongside the builder's existing behaviour (genotype
  auto-detection at submit with an optional override dropdown) rather than
  replacing it, so single-genotype configs stay a one-click flow.
- Ontology gating by background genotype (FETA's `applyGenomeOntologyGating`,
  hard-coded `NON_B73_ONTOLOGY_KEYS`) becomes a generated
  `ONTOLOGY_GENOTYPES` map emitted from each source's `genotypes` list.
- `static/example_background.txt` is referenced by FETA's Step 1; the generator
  must synthesise one per instance from the reference genotype's gene list.

### 3. RNA-seq automatic background detection — *gated on `rnaseq.enabled`*

| FETA source | Target |
|---|---|
| `rnaseq.html` 1647–1726 staged subset + 10 % warning | `static/js/feta_rnaseq.js` |
| `rnaseq.html` 1728–1775 `sendStagedGenesTo` | same |
| `rnaseq.html` 666–678 background-detected badge markup | `templates/rnaseq.html.j2` |
| `enrichment.html` 3083–3123 prefill receiver | `templates/enrichment.html.j2` |
| `analytics.html` 1700–1730 prefill receiver | `templates/analytics.html.j2` |

Details:
- Current generator behaviour: clicking Up/Down/All navigates immediately and
  forwards only `feta_prefill_genes`. The background badge markup and
  `detectGenomeFromGenes` are already present and stay.
- New behaviour: clicking a subset button *stages* it, prints
  "N of M background genes selected (x %)" and escalates to a warning above
  10 %; a separate **Send to Enrichment** button performs the navigation.
  **Send to Other Analytics** appears only when analytics modules are configured.
- The volcano's full gene universe (post metric-filter) is forwarded as
  `feta_prefill_background` and staged on the destination page through
  `/upload_background` — that is the "automatic background detection". It falls
  back to whole-genome-by-`feta_prefill_genotype` if the upload fails validation.

### 4. XSS hardening — *always on*

| FETA source | Target |
|---|---|
| `static/js/security-utils.js` | new `generator_templates/static/js/security-utils.js` |
| `enrichment.html` 1426, 3065, 3075 (escaped innerHTML) | `feta_charts.js`, `feta_rnaseq.js` |

User-controlled strings currently reaching `innerHTML` unescaped in the
generator: not-found gene lists (`feta_charts.js` 88), job error text
(`enrichment.html.j2` 240), polling/network error messages, RNA-seq study
titles and column-mapper headers. `codegen._write_static_assets` must copy the
new file and `base.html.j2` must load it before the page bundles.

### 5. REST API + rate limiting — *new `api_enabled` config flag, default on*

| FETA source | Target |
|---|---|
| `flask_render.py` 37 limiter, 47–86 `_api_error` + CORS | `flask_render.py.j2` |
| `flask_render.py` 173–198 TTL job-result store | same |
| `flask_render.py` 999–1300 `/api/v1/*` routes | same |
| `templates/api.html` (526) | new `templates/api.html.j2` |

Details:
- Routes to port: `GET /api/v1/`, `GET /api/v1/jobs/<id>`, `POST /api/v1/enrichment`,
  `POST /api/v1/backgrounds`, plus templated GET routes for whichever analytics
  modules the config enables (FETA's `/api/v1/psauron`, `/api/v1/phylostratr`).
- Errors are RFC 9457 problem documents; CORS is scoped to `/api/*` only.
- `flask-limiter` is imported by FETA but **missing from its `requirements.txt`** —
  the generated `requirements.txt` must pin it.
- The docs page is maize/MaizeGDB-specific in FETA and must be re-templated
  against the instance's organism, genotypes, and ontology keys.

## Deliberately not ported

- The Atlassian feedback-collector `<script>` and `.feedback-form` footer link
  (`enrichment.html` 3127–3150) — MaizeGDB-specific issue-collector integration.
- MaizeGDB branding assets (`mgdb_kernels.png`, `maizegdb_icon.png`) and the
  `https://claude.maizegdb.org/api/docs` convention link.
- FETA's flat `data/annotations/{genotype}_{ontology}.tsv` layout — the builder's
  per-genotype `data/<genotype>/` layout with configurable file patterns is more
  general and stays.
- `templates/index.html` / `nonb73.html` — superseded in the builder by the single
  config-driven `enrichment.html.j2`.

## As built

All five feature groups are ported. Files changed:

| File | Change |
|---|---|
| `generator_templates/flask_render.py.j2` | FES + odds ratio + sentinels, `observed == expected` skip, background upload + `_resolve_background`, `background_id` through validate/enrichment/analytics, analytics routes refactored into `_compute_<slug>` helpers, `/api/v1` surface, bounded job pool, `MAX_CONTENT_LENGTH`, job TTL sweep, logging, p-value validation, loopback-only `app.run` |
| `generator_templates/templates/enrichment.html.j2` | Step 1 background chooser (upload / whole genome), `stageBackgroundFile`, `ONTOLOGY_GENOTYPES` gating, `background_id` on submit, shared `submitEnrichment()` poller, background-aware prefill receiver |
| `generator_templates/templates/rnaseq.html.j2` | proportion status line, Send to Enrichment, Send to Other Analytics |
| `generator_templates/templates/analytics.html.j2` | prefill receiver that stages the forwarded universe as a background |
| `generator_templates/templates/api.html.j2` | **new** — organism-parameterised API documentation page |
| `generator_templates/templates/base.html.j2` | loads `security-utils.js`; API nav entry |
| `generator_templates/static/js/feta_charts.js` | `formatStat`/`sortableNum`, FES + Odds Ratio columns, FES-descending default sort, FES on both chart axes, FES/OR in tooltips and TSV export, glossary entries, `background_id` on Load Genes, escaped innerHTML |
| `generator_templates/static/js/feta_rnaseq.js` | staged subsets, 10% warning, `sendStagedGenesTo()` forwarding genes + genotype + gene universe, escaped innerHTML |
| `generator_templates/static/js/feta_analytics.js` | forwards `window.ANALYTICS_BACKGROUND_ID`, escaped innerHTML |
| `generator_templates/static/js/security-utils.js` | **new** — `escapeHtml()` |
| `generator_templates/static/css/feta_style.css` | drop-zone text, `.info-msg` status variants, example-download link, step hints, staged-subset styles |
| `builder/schema.py` | **new** `ApiConfig` + validation + tolerant `from_dict` |
| `builder/codegen.py` | `api` in the render context, `api.html` in `PAGE_TEMPLATES`, copies `security-utils.js`, new `_write_example_background()`, conditional `flask-limiter` pin |
| `builder/wizard_state.py`, `builder_app.py`, `builder/templates/step_stats.html`, `builder/templates/step_review.html` | API controls on the Statistics step, state defaults and conversion, review-table row |
| `cli.py` | documented `api:` block in the starter config |

Verification: `examples/toyplant/smoke_test_report.md`.

### Scope notes

Two FETA behaviours were ported beyond the original plan because they are
inseparable from the API work: the bounded job pool / request ceilings / job
TTL sweep, and the development-server defaults. The generator previously
emitted `app.run(host="0.0.0.0", debug=True)`, which exposes the Werkzeug
interactive console — a remote Python shell — on every interface; generated
apps now bind loopback with the debugger off unless `FLASK_HOST` /
`FLASK_DEBUG` opt in.

### Known remaining differences from FETA

- **`feta_analytics.js` route names — not a bug (corrected).** An earlier
  version of this note listed the bundle's literal `/psauron` and `/phylostratr`
  calls as a defect, on the assumption that `route_slug` was configurable per
  module. It is not: `AnalyticsModule.route_slug` is a read-only property keyed on
  the module kind (`schema.ANALYTICS_MODULE_ROUTE_SLUGS`: `continuous_score` →
  `psauron`, `categorical_strata` → `phylostratr`), and a config holds at most one
  enabled module per kind. The literals therefore always match the backend.
- **Comment style.** FETA's source comments were condensed to function-level
  explanation only; the generator templates keep their own commenting. Comment
  density is not a capacity difference, so this was left alone deliberately.

---

# Round 2 — parity with the current FETA

Second sync, closing the two gaps left above and porting the seven changes FETA
gained after the first round. Audit: `parity_audit.md`.

## Feature delta

### 6. Figure export — shared module

| FETA source | Target |
|---|---|
| `static/js/figure-export.js` | **new** `generator_templates/static/js/figure-export.js` |
| `enrichment.html` download handlers | `static/js/feta_charts.js` |
| `rnaseq.html` download handlers | `static/js/feta_rnaseq.js` |

A downloaded SVG loses the page's webfonts and its transparent background, and
an `<img>`-rasterised SVG fetches no webfonts at all. `prepareSVGForExport()`
works on a clone and supplies an explicit font stack
(`'Instrument Sans','Helvetica Neue',Helvetica,Arial,sans-serif`), a white
background rect, namespace declarations and concrete dimensions. It also
rewrites `transparent` to `none` and resolves `currentColor` against the live
element, so neither can reach a downloaded file from any figure.
`codegen._write_static_assets` copies it; `base.html.j2` loads it ahead of the
page bundles, so all generated pages get it.

### 7. RNA-seq volcano — three defects

| Defect | Cause |
|---|---|
| Thick black bars across the plot in exported SVGs | Threshold-line hit areas drawn with `fill="transparent"`, which is not an SVG 1.1 colour keyword; strict renderers fall back to black. Now `fill="none"` + `pointer-events="all"`. |
| Axis parts black in exported files | d3 leaves domain/ticks/labels on `currentColor`. A `styleAxis()` helper pins every colour. |
| Axes sometimes absent | `clientWidth - 40 \|\| 700` yields **−40** when the panel is hidden, because `0 - 40` is truthy. Now clamped to a 420 px floor. |

### 8. Results table — column order and provenance

Columns are now ID, Name, FES, Odds Ratio, Adj. p-value, Type, Hits, Expected
Hits, Gene Ratio, Expected Ratio, Genes, matching FETA; the unadjusted p-value
is gone from the table, the TSV and the glossary. Gene Ratio sorts on the real
`observed` field (it previously sorted on a `gene_ratio` key that no row
carried, so the header did nothing), and its denominator is now the server's
`query_size` — genes actually found in the background — rather than the pasted
line count. `calculate_enrichment` gained `query_size` and `background_size`.

### 9. Bar-chart colour gradient and colour-bar exports — *closes round-1 gap 2*

Bars use continuous −log₁₀(adj. p) ramps on separate over/under scales, with an
inline gradient legend. Because that legend is HTML sitting outside the
`<canvas>`, both exporters redraw it: `downloadBarPNG` paints the gradient bars
into the bitmap at the canvas's device-pixel ratio, and `downloadBarSVG` emits
`<linearGradient>` defs. The bar SVG also stopped using `font-family="serif"`,
stopped labelling its x axis −log₁₀(adj. p-value) while plotting FES, and now
escapes term names (an `&` previously produced a malformed file).

### 10. Resizable ID and Name columns

Drag handles whose width lives in `--id-col-w` / `--name-col-w` custom
properties on the `<table>`, so a dragged width survives the `tbody` re-render
that sorting performs. 70–900 px, double-click to fit, and a self-clearing flag
so the click that ends a drag does not also sort. The Name column's positional
`tbody td:nth-child(2)` styling was converted to class-based `.name-cell` /
`.id-cell`, since the new checkbox column shifts every positional index.

### 11. Checkbox visualization selection — *closes round-1 gap 1*

`MAX_VIZ_SELECT` / `vizSelections` with a per-row checkbox column, a selection
status bar with a counter, **Deselect all**, cap enforcement that reverts the
over-cap box and disables the rest, and `redrawFigureFromSelection()` for bar,
dot and cnet. Each figure keeps its full `_sortedAll` pool, so Redraw reaches
terms outside the initial top-N.

## Files changed in round 2

| File | Change |
|---|---|
| `generator_templates/static/js/figure-export.js` | **new** — shared export helpers |
| `generator_templates/static/js/feta_charts.js` | column order + TSV + glossary, `query_size` denominator, bar gradient + legend, `downloadBarPNG`/`downloadBarSVG` colour bars, `attachColumnResize`, viz selection + deselect-all + redraw |
| `generator_templates/static/js/feta_rnaseq.js` | three volcano defects, export delegation |
| `generator_templates/static/css/feta_style.css` | gradient legend, resizer, class-based name/ID columns, checkbox column and selection bar |
| `generator_templates/flask_render.py.j2` | `query_size` / `background_size` on result rows |
| `generator_templates/templates/base.html.j2` | loads `figure-export.js` |
| `builder/codegen.py` | copies `figure-export.js` |

Verification: `examples/toyplant/smoke_test_report.md` — 65 checks across four
jsdom suites run against the generated bundles, plus generation, import, route
and Jinja checks.

## Status

- [x] 1. FES + odds ratio (backend)
- [x] 1b. FES + odds ratio (frontend)
- [x] 2. Custom background upload (backend)
- [x] 2b. Background-mode UI
- [x] 3. RNA-seq automatic background detection
- [x] 4. XSS hardening
- [x] 5. REST API + rate limiting
- [x] 6. Builder config/codegen wiring
- [x] 7. Regenerate + smoke-test toyplant

### Round 2

- [x] 6. Shared figure-export module
- [x] 7. RNA-seq volcano defects
- [x] 8. Results-table column order and Gene Ratio provenance
- [x] 9. Bar-chart colour gradient + colour-bar exports
- [x] 10. Resizable ID/Name columns
- [x] 11. Checkbox visualization selection + deselect-all
- [x] 12. Regenerate + smoke-test toyplant

### Round 3 — source-file path resolution

Problem: a path pattern could pass the wizard and still fail at build time
(`.../data/data/gene_lists/..._gene_list.txt` not found), because the wizard,
Review step and build each resolved paths differently and only some of them
looked at the disk.

- [x] 13. `builder/paths.py`: one resolver for gene models, ontology/analytics
      patterns, logo and RNA-seq files; used by the wizard, CLI and build.
- [x] 14. Preflight: every referenced file is resolved to a full absolute path
      and checked (missing, folder, unreadable, outside the data folder,
      malformed pattern block; header mismatches stay warnings).
- [x] 15. Review step "Source files" card; `generate` and `cli.py generate`
      refuse to write anything while files are missing, unless
      "Generate anyway" / `--allow-missing`.
- [x] 16. `cli.py validate --data PATH` runs the same preflight.
- [x] 17. genotypes.txt import checks every imported gene-model path; Organism
      step checks the source folder exists and stores its absolute path.
- [x] 18. Absolute/escaping file patterns no longer crash the build
      (`SameFileError`); they are skipped with a warning.
- [x] 19. Hints corrected: patterns resolve from the data folder (not each
      genotype folder); gene-model placeholder is
      `gene_lists/{prefix}_gene_list.txt`.

Verification: `tests/test_paths.py`, 34 tests (`python -m unittest discover -s
tests`), including a check that the wizard's file check and the build agree
across eight present/absent combinations.
