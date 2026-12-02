#!/usr/bin/env python
"""
FETABuilder — interactive wizard.

Run with:

    python builder_app.py

then open http://localhost:5050/ in your browser. Answer the wizard's
questions about your organism, genotypes, and annotation sources, and it
will generate a standalone, runnable FETA instance on disk.

This app has no dependency back on the instance it generates — the
generated app (flask_render.py + templates + static assets) is entirely
self-contained and can be copied/deployed/version-controlled on its own.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sys
import traceback
from dataclasses import asdict

import yaml
from flask import Flask, flash, redirect, render_template, request, send_file, url_for

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from builder import codegen, example_files, introspect, paths, wizard_state
from builder import theme as theme_module
from builder.schema import (
    MAX_RNASEQ_TAGS,
    FetaBuilderConfig,
    Genotype,
    ThemeConfig,
    normalize_file_pattern_template,
    slugify_enrichment_type,
)

app = Flask(__name__, template_folder="builder/templates", static_folder="builder/static")
app.secret_key = "fetabuilder-local-wizard"  # local single-user tool; not security-sensitive
app.jinja_env.filters["slugify_et"] = slugify_enrichment_type

STEP_ORDER = [
    "organism", "genotypes", "ontology", "rnaseq", "analytics", "stats",
    "data_sources", "faq", "look_feel", "review",
]
STEP_LABELS = {
    "organism": "Organism",
    "genotypes": "Genotypes",
    "ontology": "Ontology Sources",
    "rnaseq": "RNA-Seq",
    "analytics": "Other Analytics",
    "stats": "Statistics",
    "data_sources": "Data Sources Page",
    "faq": "FAQ Page",
    "look_feel": "Look & Feel",
    "review": "Review & Generate",
}

# Tracks which steps the user has already visited this session, so the
# step tracker can show completed steps as clickable links. Module-level,
# same rationale as wizard_state's _STATE (local single-user tool).
_VISITED: set[str] = {"organism"}

# Holds the result of the most recent successful generation, so the
# /wizard/done page can display it after the redirect from /wizard/review.
_LAST_RESULT: dict = {}


def _stash_and_redirect(result: codegen.GenerationResult):
    _LAST_RESULT["output_dir"] = result.output_dir
    _LAST_RESULT["files_written"] = result.files_written
    _LAST_RESULT["warnings"] = result.warnings
    _LAST_RESULT["updated_in_place"] = result.updated_in_place
    return redirect(url_for("wizard_done"))


def _steps_context(active: str) -> list[dict]:
    return [
        {"key": k, "label": STEP_LABELS[k], "visited": k in _VISITED}
        for k in STEP_ORDER
    ]


def _render_step(template: str, active: str, **kwargs):
    _VISITED.add(active)
    return render_template(
        template,
        state=wizard_state.get_state(),
        steps=_steps_context(active),
        active_step=active,
        builder_log=wizard_state.get_log(),
        **kwargs,
    )


@app.route("/")
def wizard_root():
    return redirect(url_for("wizard_step", step="organism"))


@app.route("/wizard/reset")
def wizard_reset():
    wizard_state.reset_state()
    _VISITED.clear()
    _VISITED.add("organism")
    flash("Started a new build.", "ok")
    return redirect(url_for("wizard_step", step="organism"))


@app.route("/wizard/<step>", methods=["GET", "POST"])
def wizard_step(step: str):
    if step not in STEP_ORDER:
        return redirect(url_for("wizard_step", step="organism"))

    state = wizard_state.get_state()

    if request.method == "POST":
        action = request.form.get("action", "")
        if action.startswith("goto_"):
            # Step-tracker / "Back" navigation: save this step's work
            # as-is, then move on. No validation, and crucially no
            # generation — a goto out of the Review step must never
            # trigger _post_review's codegen run.
            target = action[len("goto_"):]
            save = _STEP_SAVE_HANDLERS.get(step)
            if save:
                save(state, request.form)
            if target not in STEP_ORDER:
                target = step
            return redirect(url_for("wizard_step", step=target))

        handler = _STEP_POST_HANDLERS.get(step)
        if handler:
            result = handler(state, request.form)
            if result:
                # Handlers return either a redirect target URL (str) to
                # advance to the next step, or a full Response (e.g. the
                # review step's redirect to /wizard/done after generation).
                return redirect(result) if isinstance(result, str) else result

    return _render_step(f"step_{step}.html", step, **_extra_step_context(step, state))


def _theme_from_state(state: dict) -> ThemeConfig:
    """Rebuild a ThemeConfig from the session dict, filling in anything the
    session predates."""
    raw = state.get("theme") or {}
    defaults = ThemeConfig()
    return ThemeConfig(
        preset=raw.get("preset", defaults.preset),
        colors={**defaults.colors, **(raw.get("colors") or {})},
        font_body=raw.get("font_body") or defaults.font_body,
        font_display=raw.get("font_display") or defaults.font_display,
        font_mono=raw.get("font_mono") or defaults.font_mono,
        hero_style=raw.get("hero_style") or defaults.hero_style,
        advanced_overrides=dict(raw.get("advanced_overrides") or {}),
    )


def _extra_step_context(step: str, state: dict) -> dict:
    if step in ("data_sources", "faq"):
        # First visit fills the page with defaults derived from everything
        # configured so far, so the user edits real content instead of
        # facing an empty form. No-op on later visits.
        wizard_state.seed_page_defaults(state, step)
        if step == "data_sources":
            # Genotypes may have changed since the page was seeded.
            wizard_state.sync_genome_rows(state)
        return {}
    if step == "look_feel":
        theme = _theme_from_state(state)
        variables = theme_module.resolve_variables(theme)
        return {
            "theme": theme,
            "variables": variables,
            "warnings_contrast": theme_module.contrast_warnings(variables),
            "presets": theme_module.PRESETS,
            "sans_fonts": theme_module.SANS_FONTS,
            "display_fonts": theme_module.DISPLAY_FONTS,
            "mono_fonts": theme_module.MONO_FONTS,
        }
    if step == "review":
        try:
            config = wizard_state.state_to_config(state)
            errors = config.validate()
        except Exception as e:
            config = None
            errors = [str(e)]
        summary = codegen.build_context(config) if config and not errors else None
        # build_context requires a valid config; fall back to a bare dict
        # summary sourced straight from the config object when invalid so
        # the review page can still render something sensible.
        if summary is None and config is not None:
            summary = {
                "organism": state["organism"],
                "genotypes": [
                    {"id": g.id, "id_prefix": g.id_prefix, "is_reference": g.is_reference}
                    for g in config.genotypes
                ],
                "ontology_sources": [
                    {
                        "key": s.key, "label": s.label, "file_pattern": s.file_pattern,
                        "resolved_category": s.resolved_category,
                    }
                    for s in config.ontology_sources
                ],
                "rnaseq": {"enabled": config.rnaseq.enabled},
                "analytics_modules": {"continuous_score": None, "categorical_strata": None},
                "stats": {
                    "default_correction": config.stats.default_correction,
                    "default_pvalue_cutoff": config.stats.default_pvalue_cutoff,
                },
                "api": {
                    "enabled": config.api.enabled,
                    "rate_limit_enabled": config.api.rate_limit_enabled,
                },
            }
        ds_sections = (state.get("data_sources_page") or {}).get("sections", [])
        faq_sections = (state.get("faq_page") or {}).get("sections", [])
        page_counts = {
            "ds_sections": len(ds_sections),
            "ds_cards": sum(len(sec.get("cards", [])) for sec in ds_sections),
            "faq_sections": len(faq_sections),
            "faq_items": sum(len(sec.get("items", [])) for sec in faq_sections),
        }
        source_files = None
        if config is not None and not errors:
            root = paths.absolute_path(state.get("source_data_dir"))
            report = paths.preflight(config, root)
            source_files = {
                "root": str(root) if root else "",
                "checked": len(report.files),
                "blocking": len(report.blocking),
                "groups": report.groups(),
                "header_warnings": len(report.header_warnings),
            }
        out = (state.get("output_dir") or "").strip()
        return {
            "source_files": source_files,
            "page_counts": page_counts,
            "validation_errors": errors,
            "config_summary": summary,
            # Tells the review page whether Generate creates a new app or
            # updates one already sitting in output_dir.
            "updating_in_place": bool(out) and codegen.is_generated_app(out),
        }
    if step == "rnaseq":
        return {"max_rnaseq_tags": MAX_RNASEQ_TAGS}
    return {}


# ─────────────────────────────────────────────────────────────────────────
# Per-step POST handlers — each mutates `state` in place and optionally
# returns a redirect (e.g. to advance to the next step).
# ─────────────────────────────────────────────────────────────────────────

def _save_organism(state: dict, form) -> None:
    state["organism"].update({
        "display_name": form.get("display_name", "").strip(),
        "common_name": form.get("common_name", "").strip(),
        "app_title": form.get("app_title", "").strip() or "FETA",
        "citation": form.get("citation", "").strip(),
        "logo_path": form.get("logo_path", "").strip(),
    })
    source = paths.absolute_path(form.get("source_data_dir", ""))
    state["source_data_dir"] = str(source) if source else ""
    if source is not None and not source.is_dir():
        wizard_state.append_log(
            "warn", f"The source data folder does not exist (or is not a folder): {source}",
            step="organism", key="organism:source_data_dir")
    else:
        wizard_state.resolve_log("organism:source_data_dir")
    state["output_dir"] = form.get("output_dir", "").strip()
    state["output_app_name"] = form.get("output_app_name", "").strip() or "feta"


def _post_organism(state: dict, form) -> str | None:
    _save_organism(state, form)
    if not state["organism"]["display_name"]:
        flash("Organism display name is required.", "error")
        return None
    if not state["output_dir"]:
        flash("An output directory is required.", "error")
        return None
    if state["source_data_dir"] and not os.path.isdir(state["source_data_dir"]):
        flash(
            f"The source data folder does not exist: {state['source_data_dir']}. "
            "Fix the path, or clear the field to build an empty scaffold.", "error")
        return None
    return url_for("wizard_step", step="genotypes")


def _import_genotypes_txt(state: dict) -> str | None:
    """Parse an uploaded genotypes.txt-style PREFIX/GENOTYPE mapping file
    and replace state["genotypes"] with one auto-populated card per row —
    saves re-typing every genotype/ID-prefix pair by hand when a lab
    already has a MaizeFETA-style mapping file (see MaizeFETA's
    data/genotypes.txt)."""
    upload = request.files.get("genotypes_txt_upload")
    if not upload or not upload.filename:
        wizard_state.append_log("warn", "Import genotypes.txt: no file was selected.", step="genotypes")
        flash("Choose a genotypes.txt file to import first.", "error")
        return None

    raw = upload.read().decode("utf-8", errors="replace")
    delimiter = "\t" if "\t" in raw.splitlines()[0] else ("," if "," in raw.splitlines()[0] else "\t")
    reader = csv.reader(io.StringIO(raw), delimiter=delimiter)
    rows = list(reader)
    if not rows:
        wizard_state.append_log("warn", f"Import genotypes.txt: '{upload.filename}' was empty.", step="genotypes")
        flash(f"'{upload.filename}' is empty.", "error")
        return None

    header = [h.strip().upper() for h in rows[0]]
    data_rows = rows[1:]

    # A "column_map" JSON field, if present, was built by the browser-side
    # column-mapper widget (shown when the header row didn't match PREFIX/
    # GENOTYPE) and tells us exactly which uploaded column is which role —
    # no guessing needed. {"PREFIX": "<actual header text>", "GENOTYPE": "<actual header text>"}
    column_map_raw = form_get_column_map(request.form.get("column_map"))
    prefix_idx = genotype_idx = None
    if column_map_raw:
        header_lookup = {h: i for i, h in enumerate(header)}
        raw_header = [h.strip() for h in rows[0]]
        raw_lookup = {h: i for i, h in enumerate(raw_header)}
        prefix_col = column_map_raw.get("PREFIX", "")
        genotype_col = column_map_raw.get("GENOTYPE", "")
        prefix_idx = raw_lookup.get(prefix_col, header_lookup.get(prefix_col.strip().upper()))
        genotype_idx = raw_lookup.get(genotype_col, header_lookup.get(genotype_col.strip().upper()))

    if prefix_idx is None or genotype_idx is None:
        # No usable mapping supplied — try recognized header names as a
        # convenience, but never guess from column order or content. If we
        # can't tell which column is which, stop and ask, rather than risk
        # silently importing prefix/name backwards.
        try:
            prefix_idx = header.index("PREFIX")
            genotype_idx = header.index("GENOTYPE")
        except ValueError:
            # No usable header names and no column_map supplied — this
            # shouldn't normally happen: the browser-side mapper (see
            # column_mapper.js) intercepts a header mismatch before the form
            # is even submitted and rebuilds the upload with a PREFIX/
            # GENOTYPE header itself. This path is the fallback for a
            # non-JS submission; fail clearly rather than guess.
            wizard_state.append_log(
                "warn",
                f"Import genotypes.txt: headers in '{upload.filename}' don't match [PREFIX, GENOTYPE] "
                f"(found {header!r}) and no column mapping was supplied.",
                step="genotypes",
            )
            flash(
                f"'{upload.filename}' doesn't have PREFIX/GENOTYPE columns (found {header!r}). "
                "Use the column-mapper prompt to tell FETABuilder which column is which, then try again.",
                "error",
            )
            return None

    # An optional "gene_model_pattern" field, built in the same column-mapper
    # dialog, lets a lab describe one file-path pattern for every genotype's
    # gene model file (e.g. "gene_lists/{prefix}_gene_list.txt", relative to
    # the prepared data folder) instead of typing each one by hand on the next page. Same token
    # convention as an OntologySource file_pattern (see
    # schema.resolve_file_pattern_tokens): "{id}"/"{prefix}"/"{id_prefix}"
    # all refer to the short ID-prefix column; "{genome}"/"{genotype}" to
    # the (post-slugify) long genotype id.
    gene_model_pattern = (request.form.get("gene_model_pattern") or "").strip()
    if gene_model_pattern:
        try:
            paths.pattern_name(gene_model_pattern, "id", "prefix")
        except paths.PatternError as e:
            wizard_state.append_log("warn", f"Import genotypes.txt: gene model pattern {e}", step="genotypes")
            flash(f"The gene model file pattern is not valid: {e}", "error")
            return None

    existing_by_id = {g["id"]: g for g in state["genotypes"] if g.get("id")}
    new_genotypes = []
    skipped = 0
    slugged = 0
    for row in data_rows:
        if len(row) <= max(prefix_idx, genotype_idx):
            skipped += 1
            continue
        prefix = row[prefix_idx].strip()
        genotype_id = row[genotype_idx].strip()
        if not prefix or not genotype_id:
            skipped += 1
            continue
        # Genotype.id must be filename/URL-safe ([A-Za-z0-9_.-]+); a "name"
        # column full of descriptive species/strain text (e.g. "Fusarium
        # acutatum NRRL13308") won't pass as-is, so slugify it rather than
        # forwarding a value that will only surface as a validation error
        # several steps later on the Review page.
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", genotype_id):
            genotype_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", genotype_id).strip("_")
            slugged += 1
        prior = existing_by_id.get(genotype_id, {})
        gene_model_file = prior.get("gene_model_file", "")
        if gene_model_pattern:
            gene_model_file = paths.pattern_name(gene_model_pattern, genotype_id, prefix)
        new_genotypes.append({
            "id": genotype_id,
            "id_prefix": prefix,
            "gene_model_file": gene_model_file,
        })

    if not new_genotypes:
        wizard_state.append_log(
            "warn", f"Import genotypes.txt: no valid PREFIX/GENOTYPE rows found in '{upload.filename}'.", step="genotypes"
        )
        flash(f"No valid rows found in '{upload.filename}'.", "error")
        return None

    state["genotypes"] = new_genotypes
    state["reference_genotype_index"] = 0
    msg = f"Imported {len(new_genotypes)} genotype(s) from '{upload.filename}'."
    if gene_model_pattern:
        msg += f" Filled in each genotype's gene model file from the pattern '{gene_model_pattern}'."
    if skipped:
        msg += f" Skipped {skipped} malformed row(s)."
    if slugged:
        msg += f" Reworked {slugged} genotype name(s) into filename-safe IDs — check the ID column below."
    wizard_state.append_log("info", msg, step="genotypes")
    flash(msg, "ok")

    # A pattern is only a string until it is resolved against the data folder,
    # so resolve every imported path now rather than at build time.
    root = paths.absolute_path(state.get("source_data_dir"))
    if gene_model_pattern and root is not None:
        found = paths.check_gene_models(root, [
            Genotype(id=g["id"], id_prefix=g["id_prefix"], gene_model_file=g["gene_model_file"])
            for g in new_genotypes])
        if found.blocking:
            problem = (
                f"{len(found.blocking)} of {len(found.files)} gene model files were not found "
                f"under your data folder {root}. For example: {found.blocking[0].path}. "
                "The pattern is relative to that folder, so check both.")
            wizard_state.append_log("warn", problem, step="genotypes", key="genotypes:import_gene_models")
            flash(problem, "error")
        else:
            wizard_state.resolve_log("genotypes:import_gene_models")
            wizard_state.append_log(
                "info", f"All {len(found.files)} imported gene model files were found under {root}.",
                step="genotypes")
    return None


def _normalize_file_pattern(pattern: str) -> str:
    """Mirror `OntologySource`/`AnalyticsModule` file_pattern token handling
    (see `schema.normalize_file_pattern_template`) for the raw, not-yet-
    validated strings the wizard's dynamic file-check endpoints work with:
    "{genome}" is accepted as an alias for "{genotype}" (the genotype's
    long id) and "{id}" as an alias for "{prefix}" (its short id_prefix)."""
    return normalize_file_pattern_template(pattern or "")


def form_get_column_map(raw: str | None) -> dict | None:
    """Parse the optional column_map JSON form field. Returns None if absent/blank/invalid."""
    if not raw or not raw.strip():
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except (ValueError, TypeError):
        return None


def _save_genotypes(state: dict, form) -> None:
    ids = form.getlist("id")
    prefixes = form.getlist("id_prefix")
    gene_models = form.getlist("gene_model_file")
    rows = [
        {"id": ids[i].strip(), "id_prefix": prefixes[i].strip(),
         "gene_model_file": gene_models[i].strip()}
        for i in range(len(ids))
    ]
    if not rows:
        # A submit that carried no genotype rows at all (e.g. the
        # genotypes.txt upload form) must not wipe what's already there.
        return
    state["genotypes"] = rows
    state["reference_genotype_index"] = int(form.get("reference_genotype_index", 0) or 0)


def _post_genotypes(state: dict, form) -> str | None:
    action = form.get("action", "next")
    if action == "import_genotypes_txt":
        return _import_genotypes_txt(state)
    _save_genotypes(state, form)

    if action == "add_genotype":
        state["genotypes"].append({"id": "", "id_prefix": "", "gene_model_file": ""})
        return None
    if action.startswith("remove_genotype_"):
        idx = int(action.rsplit("_", 1)[1])
        if len(state["genotypes"]) > 1:
            state["genotypes"].pop(idx)
            if state["reference_genotype_index"] >= len(state["genotypes"]):
                state["reference_genotype_index"] = 0
        return None

    filled = [g for g in state["genotypes"] if g["id"]]
    if not filled:
        flash("At least one genotype is required.", "error")
        return None
    for g in filled:
        if not g["id_prefix"]:
            flash(f"Genotype '{g['id']}' needs an ID prefix for auto-detection.", "error")
            return None
    return url_for("wizard_step", step="ontology")


def _save_ontology(state: dict, form) -> None:
    """Capture everything typed on the Ontology step — both cards — before
    any add/remove/navigate action is dispatched, so no submit can drop an
    in-progress edit elsewhere on the page."""
    # Enrichment Types card. Rows are added/removed in the browser now
    # (see addEnrichmentType/removeEnrichmentType in wizard.js), so this
    # list is simply whatever name boxes the page submitted.
    et_names = form.getlist("et_name")
    state["enrichment_types"] = [{"name": n.strip()} for n in et_names]

    keys = form.getlist("key")
    labels = form.getlist("label")
    patterns = form.getlist("file_pattern")
    delimiters = form.getlist("delimiter")
    genotypes_scope = form.getlist("genotypes")
    categories = form.getlist("category")
    notes = form.getlist("notes")
    # One JSON-encoded {role: actual_header} dict per row, written by the
    # column-mapper widget when a source's real headers don't already
    # match GENE_MODEL/LABEL/NAME. Missing/blank/unparsable -> {} (headers
    # already match canonically, or weren't checked yet).
    column_maps_raw = form.getlist("column_map")
    state["ontology_sources"] = [
        {
            "key": keys[i].strip(), "label": labels[i].strip(), "file_pattern": patterns[i].strip(),
            "delimiter": delimiters[i], "genotypes": genotypes_scope[i].strip(),
            "category": categories[i].strip(),
            "notes": notes[i].strip(),
            "column_map": form_get_column_map(column_maps_raw[i] if i < len(column_maps_raw) else "") or {},
        }
        for i in range(len(keys))
    ]


def _post_ontology(state: dict, form) -> str | None:
    action = form.get("action", "next")
    _save_ontology(state, form)

    # Note: the Enrichment Types card has no server actions — rows are
    # added, removed and renamed in the browser (wizard.js) and arrive
    # here as the `et_name` list that _save_ontology just read.

    enrichment_type_keys = [
        slugify_enrichment_type(et["name"]) for et in state["enrichment_types"] if et["name"].strip()
    ]

    if action == "add_source":
        state["ontology_sources"].append({
            "key": "", "label": "", "file_pattern": "", "delimiter": "\t",
            "genotypes": "", "category": "", "notes": "", "column_map": {},
        })
        return None
    if action.startswith("remove_source_"):
        idx = int(action.rsplit("_", 1)[1])
        if len(state["ontology_sources"]) > 1:
            state["ontology_sources"].pop(idx)
        return None

    if not enrichment_type_keys:
        flash("Add at least one Enrichment Type above before continuing.", "error")
        return None

    filled = [s for s in state["ontology_sources"] if s["key"]]
    if not filled:
        flash("At least one ontology source is required.", "error")
        return None
    for s in filled:
        if not s["file_pattern"]:
            flash(f"Ontology source '{s['key']}' needs a file pattern.", "error")
            return None
        if not s["category"]:
            flash(f"Ontology source '{s['key']}' needs an Enrichment Type selected.", "error")
            return None
        if s["category"] not in enrichment_type_keys:
            flash(
                f"Ontology source '{s['key']}' has an Enrichment Type that no longer exists — "
                "pick one from the dropdown.",
                "error",
            )
            return None
    return url_for("wizard_step", step="rnaseq")


def _save_rnaseq(state: dict, form) -> None:
    # studies_file / data_dir are *optional*: blank means "no curated
    # studies yet", which is a supported configuration — the generated app
    # keeps its upload/volcano workflow and greys out the curated button.
    state["rnaseq"].update({
        "enabled": "enabled" in form,
        "studies_file": form.get("studies_file", "").strip(),
        "data_dir": form.get("data_dir", "").strip(),
        "gene_id_column": form.get("gene_id_column", "").strip() or "GENE_MODEL",
        "logfc_column": form.get("logfc_column", "").strip() or "logFC",
        "fdr_column": form.get("fdr_column", "").strip() or "FDR",
        "curated_button_label": (
            form.get("curated_button_label", "").strip() or "Curated Datasets"
        ),
    })

    # Tag facets — added/removed in the browser, so they arrive as a
    # parallel pair of lists. Capped at MAX_RNASEQ_TAGS server-side too,
    # in case a stale page posts more.
    tag_names = form.getlist("tag_name")
    tag_values = form.getlist("tag_values")
    if tag_names:
        tags = []
        for i, name in enumerate(tag_names[:MAX_RNASEQ_TAGS]):
            name = name.strip()
            if not name:
                continue
            raw = tag_values[i] if i < len(tag_values) else ""
            tags.append({"name": name, "values": _split_tag_values(raw)})
        state["rnaseq"]["tags"] = tags

    # Study cards from the "Load Studies" check. Each card posts its
    # filename, the app-facing name, and its tag assignments as JSON.
    filenames = form.getlist("study_filename")
    if filenames:
        display_names = form.getlist("study_display_name")
        tag_blobs = form.getlist("study_tags")
        studies = []
        for i, fn in enumerate(filenames):
            fn = fn.strip()
            if not fn:
                continue
            try:
                assigned = json.loads(tag_blobs[i]) if i < len(tag_blobs) and tag_blobs[i] else {}
            except (ValueError, TypeError):
                assigned = {}
            if not isinstance(assigned, dict):
                assigned = {}
            studies.append({
                "filename": fn,
                "display_name": (display_names[i].strip() if i < len(display_names) else ""),
                "tags": {
                    str(k): [str(v) for v in vals if str(v).strip()]
                    for k, vals in assigned.items()
                    if isinstance(vals, list)
                },
            })
        state["rnaseq"]["studies"] = studies


def _split_tag_values(raw: str) -> list[str]:
    """Parse a tag's value vocabulary from one text field. Accepts comma-
    or semicolon-separated values ("root, crown, spikelet"), de-duplicated
    with original order preserved."""
    parts = [p.strip() for p in re.split(r"[;,]", raw or "")]
    seen, out = set(), []
    for p in parts:
        if p and p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return out


def _post_rnaseq(state: dict, form) -> str | None:
    _save_rnaseq(state, form)
    return url_for("wizard_step", step="analytics")


def _save_analytics(state: dict, form) -> None:
    state["analytics_modules"]["continuous_score"] = {
        "enabled": "continuous_score_enabled" in form,
        "label": form.get("continuous_score_label", "").strip() or "Continuous Score Classification",
        "file_pattern": form.get("continuous_score_file_pattern", "").strip() or "{genotype}_score.tsv",
        "score_column": form.get("continuous_score_score_column", "").strip() or "SCORE",
        "genotypes": form.get("continuous_score_genotypes", ""),
        "column_map": form_get_column_map(form.get("continuous_score_column_map", "")) or {},
    }
    state["analytics_modules"]["categorical_strata"] = {
        "enabled": "categorical_strata_enabled" in form,
        "label": form.get("categorical_strata_label", "").strip() or "Categorical Strata Classification",
        "file_pattern": form.get("categorical_strata_file_pattern", "").strip() or "{genotype}_strata.tsv",
        "genotypes": form.get("categorical_strata_genotypes", ""),
        "column_map": form_get_column_map(form.get("categorical_strata_column_map", "")) or {},
    }


def _post_analytics(state: dict, form) -> str | None:
    _save_analytics(state, form)
    return url_for("wizard_step", step="stats")


def _save_stats(state: dict, form) -> None:
    try:
        cutoff = float(form.get("default_pvalue_cutoff", 0.05))
    except (TypeError, ValueError):
        cutoff = state["stats"].get("default_pvalue_cutoff", 0.05)
    state["stats"].update({
        "allow_benjamini_hochberg": "allow_benjamini_hochberg" in form,
        "allow_bonferroni": "allow_bonferroni" in form,
        "default_correction": form.get("default_correction", "benjamini-hochberg"),
        "default_pvalue_cutoff": cutoff,
    })

    # The REST API / request-limit controls live on this same step.
    api_state = state.setdefault("api", {})

    def _positive_int(field_name, fallback):
        try:
            value = int(form.get(field_name, fallback))
        except (TypeError, ValueError):
            return fallback
        return value if value >= 1 else fallback

    api_state.update({
        "enabled": "api_enabled" in form,
        "rate_limit_enabled": "api_rate_limit_enabled" in form,
        "enrichment_rate_limit": (form.get("api_enrichment_rate_limit") or "").strip() or "10 per minute",
        "background_rate_limit": (form.get("api_background_rate_limit") or "").strip() or "20 per minute",
        "analytics_rate_limit": (form.get("api_analytics_rate_limit") or "").strip() or "20 per minute",
        "job_result_ttl_hours": _positive_int("api_job_result_ttl_hours", api_state.get("job_result_ttl_hours", 24)),
        "max_upload_mb": _positive_int("api_max_upload_mb", api_state.get("max_upload_mb", 32)),
        "max_job_workers": min(_positive_int("api_max_job_workers", api_state.get("max_job_workers", 4)), 64),
    })


def _post_stats(state: dict, form) -> str | None:
    _save_stats(state, form)
    return url_for("wizard_step", step="data_sources")


# ── Data Sources / FAQ page steps ────────────────────────────────────────
#
# These two steps edit nested content (section -> card -> citation, and
# section -> question), which the flat `form.getlist("name")` convention
# used by the other steps can't express. Instead every input carries its
# position in its name — "ds_card.3.1.name" is the second card of the
# fourth section — and `_grouped` reassembles them. Indices only have to
# sort correctly, not be contiguous, so the browser can delete a row
# without renumbering everything after it. As on the Ontology step, rows
# are added and removed in the browser (wizard.js), never by a server
# round-trip, so the page never scrolls back to the top mid-edit.

def _grouped(form, prefix: str, depth: int) -> dict[tuple[int, ...], dict[str, str]]:
    """Collect `prefix.<i>[.<j>...].<field>` inputs into {index tuple: {field: value}},
    ordered by index."""
    pattern = re.compile(
        r"^" + re.escape(prefix) + r"\." + r"\.".join([r"(\d+)"] * depth) + r"\.([a-z_]+)$"
    )
    out: dict[tuple[int, ...], dict[str, str]] = {}
    for name in form.keys():
        m = pattern.match(name)
        if not m:
            continue
        idx = tuple(int(g) for g in m.groups()[:depth])
        out.setdefault(idx, {})[m.group(depth + 1)] = form.get(name, "")
    return dict(sorted(out.items()))


def _save_data_sources(state: dict, form) -> None:
    ds = state.setdefault("data_sources_page", {})
    ds["intro"] = form.get("ds_intro", "").strip()
    ds["show_assembly_table"] = "ds_show_assembly" in form
    ds["assembly_title"] = form.get("ds_assembly_title", "").strip() or "Genome Assemblies"
    ds["assembly_intro"] = form.get("ds_assembly_intro", "").strip()

    # Genotype + prefix come from the Genotypes step and are shown
    # read-only; only the assembly version and reference link are editable.
    ds["genome_rows"] = [
        {
            "genotype": row.get("genotype", "").strip(),
            "id_prefix": row.get("id_prefix", "").strip(),
            "assembly": row.get("assembly", "").strip(),
            "link_label": row.get("link_label", "").strip(),
            "link_url": row.get("link_url", "").strip(),
        }
        for row in _grouped(form, "ds_geno", 1).values()
    ]

    cards_by_section: dict[int, list] = {}
    notes_by_card: dict[tuple[int, int], list] = {}
    for (si, ci, ni), note in _grouped(form, "ds_note", 3).items():
        notes_by_card.setdefault((si, ci), []).append(
            {"text": note.get("text", "").strip(), "doi": note.get("doi", "").strip()}
        )
    for (si, ci), card in _grouped(form, "ds_card", 2).items():
        cards_by_section.setdefault(si, []).append({
            "name": card.get("name", "").strip(),
            "description": card.get("description", "").strip(),
            "applies_to": card.get("applies_to", "").strip(),
            "version": card.get("version", "").strip(),
            "link_label": card.get("link_label", "").strip(),
            "link_url": card.get("link_url", "").strip(),
            "citations": notes_by_card.get((si, ci), []),
        })

    ds["sections"] = [
        {
            "title": sec.get("title", "").strip(),
            "intro": sec.get("intro", "").strip(),
            "cards": cards_by_section.get(si, []),
        }
        for (si,), sec in _grouped(form, "ds_sec", 1).items()
    ]
    state.setdefault("pages_seeded", {})["data_sources"] = True


def _post_data_sources(state: dict, form) -> str | None:
    action = form.get("action", "next")
    if action == "reset_defaults":
        wizard_state.reseed_page(state, "data_sources")
        wizard_state.append_log(
            "info", "Data Sources page reset to the defaults built from your config.",
            step="data_sources",
        )
        return url_for("wizard_step", step="data_sources")
    _save_data_sources(state, form)
    return url_for("wizard_step", step="faq")


def _save_faq(state: dict, form) -> None:
    faq = state.setdefault("faq_page", {})
    faq["intro"] = form.get("faq_intro", "").strip()

    items_by_section: dict[int, list] = {}
    for (si, ii), item in _grouped(form, "faq_item", 2).items():
        items_by_section.setdefault(si, []).append({
            "question": item.get("question", "").strip(),
            "answer": item.get("answer", "").strip(),
            # Checkboxes only submit when ticked, so presence is the value.
            "open_by_default": f"faq_open.{si}.{ii}" in form,
        })

    faq["sections"] = [
        {"title": sec.get("title", "").strip(), "items": items_by_section.get(si, [])}
        for (si,), sec in _grouped(form, "faq_sec", 1).items()
    ]
    state.setdefault("pages_seeded", {})["faq"] = True


def _post_faq(state: dict, form) -> str | None:
    action = form.get("action", "next")
    if action == "reset_defaults":
        wizard_state.reseed_page(state, "faq")
        wizard_state.append_log(
            "info", "FAQ page reset to the defaults built from your config.", step="faq",
        )
        return url_for("wizard_step", step="faq")
    _save_faq(state, form)
    return url_for("wizard_step", step="look_feel")


# ── Look & Feel ──────────────────────────────────────────────────────────
# Colours and fonts only: everything here maps onto a CSS custom property
# that the generated stylesheet already reads, so no layout can break.

def _save_look_feel(state: dict, form) -> None:
    theme = state.setdefault("theme", asdict(ThemeConfig()))
    defaults = ThemeConfig()

    colors = dict(theme.get("colors") or defaults.colors)
    for name in defaults.colors:
        value = (form.get(f"color_{name}", "") or "").strip()
        if value:
            colors[name] = value
    theme["colors"] = colors

    theme["preset"] = (form.get("preset", "") or theme.get("preset") or "feta").strip()
    for key, field_name in (
        ("font_body", "font_body"),
        ("font_display", "font_display"),
        ("font_mono", "font_mono"),
    ):
        # A "Custom…" pick sends its stack in the paired free-text box.
        chosen = (form.get(field_name, "") or "").strip()
        if chosen == "__custom__":
            chosen = (form.get(f"{field_name}_custom", "") or "").strip()
        if chosen:
            theme[key] = chosen
    theme["hero_style"] = (form.get("hero_style", "") or "gradient").strip()

    overrides = {}
    for (i,), row in _grouped(form, "override", 1).items():
        name = (row.get("name", "") or "").strip()
        value = (row.get("value", "") or "").strip()
        if name and value:
            overrides[name if name.startswith("--") else f"--{name}"] = value
    theme["advanced_overrides"] = overrides


def _post_look_feel(state: dict, form) -> str | None:
    action = form.get("action", "next")
    if action.startswith("preset_"):
        preset_key = action[len("preset_"):]
        preset = theme_module.PRESETS.get(preset_key)
        if preset:
            _save_look_feel(state, form)
            theme = state.setdefault("theme", asdict(ThemeConfig()))
            theme["colors"] = dict(preset["colors"])
            theme["preset"] = preset_key
            wizard_state.append_log(
                "info", f"Applied the {preset['label']} palette.", step="look_feel",
            )
        return url_for("wizard_step", step="look_feel")
    if action == "reset_defaults":
        state["theme"] = asdict(ThemeConfig())
        wizard_state.append_log("info", "Look & Feel reset to the FETA defaults.", step="look_feel")
        return url_for("wizard_step", step="look_feel")
    _save_look_feel(state, form)
    if action == "update_preview":
        return url_for("wizard_step", step="look_feel")
    return url_for("wizard_step", step="review")


def _save_review(state: dict, form) -> None:
    state["force_overwrite"] = "force_overwrite" in form
    state["allow_missing_files"] = "allow_missing_files" in form


def _post_review(state: dict, form) -> str | None:
    _save_review(state, form)
    try:
        config = wizard_state.state_to_config(state)
        errors = config.validate()
    except Exception as e:
        flash(f"Could not build config: {e}", "error")
        return None
    if errors:
        flash("Fix the issues below before generating.", "error")
        return None

    if not state["output_dir"].strip():
        msg = (
            "No output directory set — go back to the Organism step and say which folder "
            "to build the app into. (Configs saved by older FETABuilder versions don't "
            "record this path, so it's blank after loading one.)"
        )
        flash(msg, "error")
        wizard_state.append_log("error", msg, step="review")
        return None

    try:
        result = codegen.generate(
            config,
            state["output_dir"],
            source_data_dir=state["source_data_dir"] or None,
            force=state["force_overwrite"],
            allow_missing=state.get("allow_missing_files", False),
        )
    except paths.SourceFilesError as e:
        flash(
            f"{len(e.report.blocking)} source file(s) could not be found or used, so nothing was "
            "generated. The list is on this page; fix the paths, or tick the box to generate anyway.",
            "error")
        wizard_state.append_log("error", str(e), step="review")
        return None
    except FileExistsError:
        flash(
            f"'{state['output_dir']}' already exists and isn't a FETA app this tool built, "
            'so it won\'t be touched unless you check "Overwrite" — which deletes '
            "everything in it first.",
            "error",
        )
        return None
    except ValueError as e:
        flash(str(e), "error")
        wizard_state.append_log("error", f"Generation refused: {e}", step="review")
        return None
    except Exception as e:
        traceback.print_exc()
        wizard_state.append_log("error", f"Generation failed: {e}", step="review")
        flash(f"Generation failed: {e}", "error")
        return None

    for w in result.warnings:
        wizard_state.append_log("warn", w, step="review")
    if result.updated_in_place:
        wizard_state.append_log(
            "info",
            f"Updated the existing app in {result.output_dir} — rewrote "
            f"{len(result.files_written)} file(s); its data/ folder was left as it is.",
            step="review",
        )
    else:
        wizard_state.append_log(
            "info",
            f"Generated {len(result.files_written)} file(s) into {result.output_dir}.",
            step="review",
        )
    _VISITED.add("done")
    return _stash_and_redirect(result)


_STEP_POST_HANDLERS = {
    "organism": _post_organism,
    "genotypes": _post_genotypes,
    "ontology": _post_ontology,
    "rnaseq": _post_rnaseq,
    "analytics": _post_analytics,
    "stats": _post_stats,
    "data_sources": _post_data_sources,
    "faq": _post_faq,
    "look_feel": _post_look_feel,
    "review": _post_review,
}

# Save-only counterparts: capture whatever the user has typed on a step
# without validating it or advancing. Used when the user clicks another
# step in the tracker (or "Back") — the step tracker submits the current
# form with action="goto_<step>" (see gotoStep in wizard.js), so leaving a
# step half-filled keeps the work instead of discarding it. Deliberately
# never validates: navigating away from an incomplete step is normal, and
# the real validation still runs when the user clicks "Next".
_STEP_SAVE_HANDLERS = {
    "organism": _save_organism,
    "genotypes": _save_genotypes,
    "ontology": _save_ontology,
    "rnaseq": _save_rnaseq,
    "analytics": _save_analytics,
    "stats": _save_stats,
    "data_sources": _save_data_sources,
    "faq": _save_faq,
    "look_feel": _save_look_feel,
    "review": _save_review,
}


@app.route("/wizard/look-feel/base.css")
def look_feel_base_css():
    """Serve the generator's own stylesheet to the preview iframes, so what
    the preview shows is the same CSS the generated app will ship."""
    css_path = codegen.GENERATOR_TEMPLATES_DIR / "static" / "css" / "feta_style.css"
    return send_file(css_path, mimetype="text/css")


@app.route("/wizard/look-feel/preview/<page>")
def look_feel_preview(page: str):
    if page not in ("landing", "enrichment", "faq"):
        page = "landing"
    state = wizard_state.get_state()
    theme = _theme_from_state(state)
    variables = theme_module.resolve_variables(theme)
    organism = state.get("organism") or {}

    # The FAQ page's dropdown styles live in that page's own template rather
    # than the shared stylesheet; lift them verbatim so the preview matches.
    page_css = ""
    if page == "faq":
        faq_template = codegen.GENERATOR_TEMPLATES_DIR / "templates" / "faq.html.j2"
        blocks = re.findall(r"<style>(.*?)</style>", faq_template.read_text(encoding="utf-8"), re.S)
        page_css = "\n".join(b for b in blocks if "{{" not in b and "{%" not in b)

    return render_template(
        "preview_frame.html",
        page=page,
        theme_css=theme_module.theme_css(variables),
        page_css=page_css,
        fonts_href=theme_module.google_fonts_href([theme.font_body, theme.font_display, theme.font_mono]),
        app_title=organism.get("app_title") or "FETA",
        organism_name=organism.get("display_name") or "your organism",
        n_genotypes=max(1, len(state.get("genotypes") or [])),
        n_sources=len(state.get("ontology_sources") or []),
    )


@app.route("/wizard/look-feel/theme", methods=["POST"])
def look_feel_theme():
    """Recompute the theme from the live form and hand back the CSS block.

    The Update button posts here instead of reloading: the answer is dropped
    straight into each preview iframe's <style id="theme-vars">, so the
    previews restyle in place. The same call saves the form into the session,
    which is what makes the step survive tab-switching.
    """
    state = wizard_state.get_state()
    # get_state() hands back the live dict, so mutating it is the save.
    _save_look_feel(state, request.form)
    theme = _theme_from_state(state)
    variables = theme_module.resolve_variables(theme)
    return {
        "css": theme_module.theme_css(variables),
        "fonts_href": theme_module.google_fonts_href(
            [theme.font_body, theme.font_display, theme.font_mono]
        ),
        "variables": variables,
        "warnings": theme_module.contrast_warnings(variables),
    }


@app.route("/wizard/done")
def wizard_done():
    if "output_dir" not in _LAST_RESULT:
        return redirect(url_for("wizard_step", step="review"))
    return render_template(
        "step_done.html",
        state=wizard_state.get_state(),
        steps=_steps_context("review"),
        active_step="review",
        builder_log=wizard_state.get_log(),
        output_dir=_LAST_RESULT["output_dir"],
        files_written=_LAST_RESULT["files_written"],
        warnings=_LAST_RESULT["warnings"],
        updated_in_place=_LAST_RESULT.get("updated_in_place", False),
        dev_port=5000,
    )


@app.route("/wizard/download_config")
def wizard_download_config():
    state = wizard_state.get_state()
    config = wizard_state.state_to_config(state)
    buf = io.BytesIO(yaml.dump(config.to_dict(), sort_keys=False).encode("utf-8"))
    return send_file(buf, mimetype="text/yaml", as_attachment=True, download_name="config.yaml")


@app.route("/wizard/upload_config", methods=["POST"])
def wizard_upload_config():
    """Load a previously-generated app's config.yaml (either the copy it
    writes into its own folder, or the one downloaded from the Review
    step) back into the wizard, so every step can be revisited and
    edited. `source_data_dir` / `output_dir` / `force_overwrite` are
    wizard-only fields never stored in config.yaml, so they reset to
    blank here and the user re-enters them on this page."""
    upload = request.files.get("config_yaml_upload")
    if not upload or not upload.filename:
        flash("Choose a config.yaml file first.", "error")
        return redirect(url_for("wizard_step", step="organism"))

    try:
        raw_text = upload.read().decode("utf-8")
    except UnicodeDecodeError:
        flash(f"'{upload.filename}' isn't a valid UTF-8 text file.", "error")
        wizard_state.append_log(
            "error", f"Load existing config: '{upload.filename}' isn't valid UTF-8.", step="organism"
        )
        return redirect(url_for("wizard_step", step="organism"))

    try:
        raw = yaml.safe_load(raw_text)
        if not isinstance(raw, dict):
            raise ValueError(
                "Expected a YAML mapping at the top level, like the config.yaml FETABuilder writes."
            )
        config = FetaBuilderConfig.from_dict(raw)
    except Exception as e:
        flash(f"Couldn't load '{upload.filename}': {e}", "error")
        wizard_state.append_log(
            "error", f"Load existing config: couldn't parse '{upload.filename}': {e}", step="organism"
        )
        return redirect(url_for("wizard_step", step="organism"))

    wizard_state.replace_state(wizard_state.config_to_state(config))
    # Every step now has real data behind it, not just the ones the user
    # has clicked through this session — let the step tracker treat them
    # all as visitable right away.
    _VISITED.update(STEP_ORDER)

    n_genotypes = len(config.genotypes)
    n_sources = len(config.ontology_sources)
    msg = (
        f"Loaded '{upload.filename}' — {n_genotypes} genotype(s), {n_sources} ontology source(s). "
    )
    if config.build.output_dir:
        msg += (
            f"Generating will update the app in {config.build.output_dir} in place: its code and "
            "templates get rewritten, its data/ folder is left alone. Change the output directory "
            "on this page if you'd rather build a fresh copy elsewhere."
        )
    else:
        msg += (
            "This config doesn't record where its app was built (older FETABuilder versions "
            "didn't store that), so enter the output directory and data folder below before "
            "generating."
        )
    flash(msg, "ok")
    wizard_state.append_log("info", msg, step="organism")
    for err in config.validate():
        wizard_state.append_log("warn", f"Loaded config has a validation issue: {err}", step="organism")

    return redirect(url_for("wizard_step", step="organism"))


@app.route("/wizard/example/<kind>")
def wizard_example_file(kind):
    """Download a small, correctly-formatted example file for the given
    file kind (gene_model/ontology_source/analytics_score/
    analytics_strata/rnaseq_studies/rnaseq_de), derived from MaizeFETA's
    own data conventions and parameterized off the current wizard state
    (delimiter, score column, genotype prefix) where relevant."""
    if kind not in example_files.EXAMPLE_KINDS:
        return {"error": f"Unknown example kind '{kind}'."}, 404
    state = wizard_state.get_state()
    filename, content = example_files.build_example_file(kind, state)
    buf = io.BytesIO(content.encode("utf-8"))
    return send_file(buf, mimetype="text/tab-separated-values", as_attachment=True, download_name=filename)


@app.route("/wizard/ontology/sniff", methods=["POST"])
def wizard_ontology_sniff():
    """"Verify files" — check a proposed ontology-source file pattern
    against real files under the configured source_data_dir, for EVERY
    genotype in the source's own configured scope (not just the first
    match), and report a per-genotype pass/fail.

    JSON payload may include `column_map` ({"GENE_MODEL": "...", "LABEL":
    "...", "NAME": "..."}) — built by the column-mapper widget when the
    file's raw headers don't already match FETA's canonical names. Column-
    mapping is only offered for the first genotype missing a role (mirrors
    the single shared `column_map` field each source row has); once
    confirmed there, it's re-applied automatically to every genotype's
    file when the check is re-run.

    `file_pattern` accepts "{genome}"/"{genotype}" (a genotype's long id)
    and "{id}"/"{prefix}" (its short id_prefix) — see
    `schema.resolve_file_pattern_tokens`.
    """
    payload = request.get_json(force=True, silent=True) or {}
    file_pattern = _normalize_file_pattern(payload.get("file_pattern", "").strip())
    delimiter_raw = payload.get("delimiter", "\t")
    delimiter = {"\\t": "\t"}.get(delimiter_raw, delimiter_raw) or "\t"
    column_map = payload.get("column_map") if isinstance(payload.get("column_map"), dict) else None
    genotypes_scope_raw = (payload.get("genotypes") or "").strip()
    state = wizard_state.get_state()
    source_data_dir = state.get("source_data_dir", "").strip()

    if not file_pattern:
        return {"ok": False, "error": "Enter a file pattern first."}
    if not source_data_dir:
        return {"ok": False, "error": "No source data folder configured (set one on the Organism step) — cannot verify real files."}

    prefix_by_id = {g["id"]: g.get("id_prefix", "") for g in state.get("genotypes", []) if g.get("id")}
    all_genotype_ids = list(prefix_by_id.keys())
    if not all_genotype_ids:
        return {"ok": False, "error": "Add at least one genotype first."}

    scope_ids = [g.strip() for g in genotypes_scope_raw.split(",") if g.strip()]
    genotype_ids = scope_ids or all_genotype_ids  # blank scope = every genotype, per OntologySource convention

    per_genotype = []
    any_needs_mapping = False
    missing_roles: list[str] = []
    sample_columns: list[str] = []
    sample_row: list = []
    all_ok = True
    root = paths.absolute_path(source_data_dir)
    for gid in genotype_ids:
        try:
            filename = paths.pattern_name(file_pattern, gid, prefix_by_id.get(gid, ""))
        except paths.PatternError as e:
            all_ok = False
            per_genotype.append({"genotype": gid, "ok": False, "path": "", "error": str(e)})
            continue
        path = str(root / filename)
        if paths.escapes_root(filename):
            all_ok = False
            per_genotype.append({"genotype": gid, "ok": False, "path": path,
                                 "error": "Pattern must be relative to the source data folder."})
            continue
        if not os.path.isfile(path):
            all_ok = False
            per_genotype.append({"genotype": gid, "ok": False, "path": path, "error": "File not found."})
            continue
        report = introspect.sample_tsv(path, delimiter=delimiter, column_map=column_map)
        row_ok = report.ok and not report.missing_required_columns
        if not row_ok:
            all_ok = False
        if report.missing_required_columns:
            any_needs_mapping = True
            missing_roles = report.missing_required_columns
            sample_columns = report.columns
            sample_row = list((report.sample_rows[0] if report.sample_rows else {}).values())
        per_genotype.append({
            "genotype": gid,
            "ok": row_ok,
            "path": path,
            "columns": report.columns,
            "n_rows_sampled": report.n_rows_sampled,
            "semicolon_gene_models_detected": report.semicolon_gene_models_detected,
            "missing_roles": report.missing_required_columns,
            "errors": report.errors,
            "warnings": report.warnings,
        })

    return {
        "ok": all_ok,
        "per_genotype": per_genotype,
        "needs_mapping": any_needs_mapping,
        "missing_roles": missing_roles,
        "columns": sample_columns,
        "sample_row": sample_row,
    }


# Expected headers per file "kind" — used only for the warn-only header
# check below. A missing header never blocks the wizard; the wizard just
# assumes column order is correct when headers don't line up.
_FILE_KIND_HEADERS = {
    "gene_model": ["GENE_MODEL"],
    "ontology_source": ["GENE_MODEL", "LABEL", "NAME"],
    "analytics_score": None,  # resolved dynamically (GENE_MODEL + score_column)
    "analytics_strata": ["GENE_MODEL", "LABEL", "NAME"],
    "rnaseq_studies": None,  # resolved dynamically (Filename, Display Name + one column per tag)
    "logo": None,
}


def _with_typed_separator(typed: str, resolved) -> str | None:
    """`resolved` as text, keeping a trailing separator the user typed so a
    path that is still being typed is not reported as a missing file."""
    if resolved is None:
        return None
    text = str(resolved)
    if typed.rstrip().endswith(("/", os.sep)) and not text.endswith(os.sep):
        text += os.sep
    return text


def _resolve_check_path(kind: str, state: dict, payload: dict) -> str | None:
    """Fully resolved path for a wizard field, via `builder.paths`: the same
    rules the build uses, so a field that checks out here is the file that
    gets copied. A bare `gene_model_file` nests under the genotype's folder;
    one containing a "/" and every ontology/analytics pattern resolve
    straight from the source data folder (no genotype folder is added).
    A gene model file is taken literally; `{placeholders}` are only expanded
    for ontology and analytics patterns and by the genotypes.txt import."""
    typed_path = (payload.get("path") or "").strip()
    root = paths.absolute_path(state.get("source_data_dir"))

    if kind == "logo":
        return _with_typed_separator(typed_path, paths.absolute_path(typed_path))
    if kind == "rnaseq_studies":
        return _with_typed_separator(typed_path, paths.resolve_loose(typed_path, root))

    if root is None:
        return None
    genotype = (payload.get("genotype") or "").strip()
    typed = (payload.get("file_pattern") or "").strip()
    if not genotype or not typed:
        return None
    if kind == "gene_model":
        return _with_typed_separator(typed, paths.resolve_gene_model(root, genotype, typed))

    prefix = ""
    for g in state.get("genotypes", []):
        if g.get("id") == genotype:
            prefix = g.get("id_prefix", "")
            break
    resolved = paths.resolve_pattern_file(root, _normalize_file_pattern(typed), genotype, prefix)
    return _with_typed_separator(typed, resolved)


@app.route("/wizard/check_file", methods=["POST"])
def wizard_check_file():
    """Generic, warn-only existence + header check for any file-path field
    across Genotypes/Ontology/RNA-Seq/Other Analytics. Never blocks the
    wizard — a missing file or header mismatch is logged to the Builder's
    Log and returned to the caller so the field can show an inline note,
    but the user can always continue.

    JSON payload: {kind, genotype?, file_pattern?, score_column?, path?, step?,
    column_map?} where `kind` is one of gene_model/ontology_source/
    analytics_score/analytics_strata/rnaseq_studies/logo. `column_map`, if
    supplied, is a {canonical_role: actual_header_text} dict (built by the
    browser's column-mapper widget on a previous round of this same check)
    — a role satisfied via column_map counts as present even if the file's
    real header text doesn't match the canonical name.
    """
    payload = request.get_json(force=True, silent=True) or {}
    kind = payload.get("kind", "")
    step = payload.get("step", "")
    column_map = payload.get("column_map") if isinstance(payload.get("column_map"), dict) else None
    state = wizard_state.get_state()

    if kind not in _FILE_KIND_HEADERS:
        return {"ok": False, "error": f"Unknown check kind '{kind}'."}, 400

    # One log key per *field*, so this field's warning supersedes its own
    # previous one and disappears entirely once the field checks out —
    # see wizard_state.append_log. `field_id` is the DOM id of the input
    # being checked (sent by checkFileField in wizard.js); fall back to
    # the resolved path so keying still works without it.
    field_id = (payload.get("field_id") or "").strip()

    try:
        path = _resolve_check_path(kind, state, payload)
    except paths.PatternError as e:
        msg = f"Warning: {e}"
        wizard_state.append_log("warn", msg, step=step, key=f"{step}:{kind}:{field_id or 'pattern'}")
        return {"checked": True, "exists": False, "path": "", "columns": [], "sample_row": [],
                "expected_headers": [], "needs_mapping": False, "missing_roles": [], "warning": msg}
    if not path:
        # Nothing to check yet (no source_data_dir / genotype / pattern
        # filled in) — not an error, just nothing to report.
        if field_id:
            wizard_state.resolve_log(f"{step}:{kind}:{field_id}")
        return {"checked": False}

    log_key = f"{step}:{kind}:{field_id or path}"

    if path.rstrip().endswith((os.sep, "/")):
        # A path still ending in a separator is a path mid-typing, not a
        # missing file. Report nothing rather than logging a warning the
        # user is about to fix with their next keystroke.
        wizard_state.resolve_log(log_key)
        return {"checked": False}

    expected_headers = _FILE_KIND_HEADERS[kind]
    effective_column_map = dict(column_map or {})
    if kind == "analytics_score":
        # The canonical role name the mapper widget/UI speaks is always
        # "SCORE" (matching introspect.sample_score_file and _CM_ROLE_INFO)
        # — the user's *configured* score-column name is just the default
        # real header we check for that role, unless column_map already
        # overrides it explicitly.
        score_column = (payload.get("score_column") or "SCORE").strip() or "SCORE"
        expected_headers = ["GENE_MODEL", "SCORE"]
        effective_column_map.setdefault("SCORE", score_column)
    elif kind == "rnaseq_studies":
        # The mapping file's tag columns are whatever tags this instance
        # configured, so the expected header list is built per-check
        # rather than looked up from _FILE_KIND_HEADERS.
        tag_names = [t.get("name", "").strip() for t in state["rnaseq"].get("tags", [])]
        expected_headers = ["Filename", "Display Name"] + [t for t in tag_names if t]

    result = introspect.check_path(path, expected_headers=expected_headers, column_map=effective_column_map)
    response = {
        "checked": True,
        "exists": result.exists,
        "path": result.path,
        "columns": result.columns,
        "sample_row": result.sample_row,
        "expected_headers": expected_headers,
        "needs_mapping": result.needs_mapping,
        "missing_roles": result.missing_roles,
        "warning": result.warning,
    }
    if result.warning:
        wizard_state.append_log("warn", result.warning, step=step, key=log_key)
    else:
        # This field is fine now — clear any warning it logged earlier
        # (e.g. against a half-typed version of the same path) so the log
        # doesn't contradict the "Found." shown next to the field.
        wizard_state.resolve_log(log_key)
    return response


_STUDY_FILE_EXTENSIONS = (".txt", ".tsv", ".csv")


def _rnaseq_source_path(state: dict, value: str) -> str:
    """Resolve a curated-RNA-seq path typed on the RNA-Seq step with
    `paths.resolve_loose`: as typed if it exists (absolute, `~`, or relative
    to the launch directory), else under the source data folder. Always a
    full path, so a message shows exactly where it looked."""
    resolved = paths.resolve_loose((value or "").strip(), paths.absolute_path(state.get("source_data_dir")))
    return str(resolved) if resolved else ""


def _read_studies_mapping(path: str, tag_names: list[str]) -> tuple[list[dict], list[str]]:
    """Parse a curated-studies mapping file into
    [{filename, display_name, tags: {tag: [values]}}].

    Columns are matched case-insensitively so "display name" and
    "Display Name" both work. A tag column may hold several values
    separated by ";" (one study covering two tissues, say). Returns
    (rows, problems) — a missing file is a problem, not an exception,
    because having no mapping file yet is a legitimate state."""
    if not path:
        return [], []
    if not os.path.isfile(path):
        return [], [f"No curated-studies mapping file at {path}"]

    try:
        with open(path, newline="", encoding="utf-8", errors="replace") as fh:
            first = fh.readline()
            delimiter = "\t" if "\t" in first else ("," if "," in first else "\t")
            fh.seek(0)
            reader = csv.DictReader(fh, delimiter=delimiter)
            raw_rows = list(reader)
            headers = [h for h in (reader.fieldnames or []) if h]
    except (OSError, csv.Error) as e:
        return [], [f"Could not read {path}: {e}"]

    lookup = {h.strip().lower(): h for h in headers}
    fn_col = lookup.get("filename") or lookup.get("file") or (headers[0] if headers else None)
    name_col = lookup.get("display name") or lookup.get("display_name") or lookup.get("name")
    if not fn_col:
        return [], [f"{path} has no Filename column."]

    rows = []
    for raw in raw_rows:
        filename = (raw.get(fn_col) or "").strip()
        if not filename:
            continue
        tags = {}
        for tag in tag_names:
            col = lookup.get(tag.strip().lower())
            if not col:
                continue
            values = [v.strip() for v in (raw.get(col) or "").split(";")]
            values = [v for v in values if v]
            if values:
                tags[tag] = values
        rows.append({
            "filename": filename,
            "display_name": (raw.get(name_col) or "").strip() if name_col else "",
            "tags": tags,
        })

    problems = []
    unmatched = [t for t in tag_names if t.strip().lower() not in lookup]
    if unmatched:
        problems.append(
            f"{os.path.basename(path)} has no column(s) for tag(s) "
            f"{', '.join(unmatched)} — assign those on the cards below and "
            "FETABuilder will write them out for you."
        )
    return rows, problems


@app.route("/wizard/rnaseq/load_studies", methods=["POST"])
def wizard_load_studies():
    """Check every curated study the user has, and hand the browser one
    editable card's worth of facts per study.

    Called by the RNA-Seq step's "Load Studies" button. Reads the current
    (unsaved) form values out of the POST body so the user doesn't have
    to save the step first, then for each study: confirms the file parses,
    confirms it carries the configured gene ID / logFC / FDR columns, and
    pulls a real example value from each of those columns. Studies sitting
    in the data folder but absent from the mapping file are included too —
    that's the common case of "I just dropped three new files in there".

    Warn-only, like every other check in the wizard: a study that fails
    is reported on its card and never blocks generation.
    """
    payload = request.get_json(silent=True) or {}
    state = wizard_state.get_state()

    tag_names = [t.strip() for t in (payload.get("tag_names") or []) if t.strip()][:MAX_RNASEQ_TAGS]
    if not tag_names:
        tag_names = [t.get("name", "").strip() for t in state["rnaseq"].get("tags", [])]
        tag_names = [t for t in tag_names if t][:MAX_RNASEQ_TAGS]

    gene_id_column = (payload.get("gene_id_column") or state["rnaseq"]["gene_id_column"]).strip()
    logfc_column = (payload.get("logfc_column") or state["rnaseq"]["logfc_column"]).strip()
    fdr_column = (payload.get("fdr_column") or state["rnaseq"]["fdr_column"]).strip()

    data_dir = _rnaseq_source_path(state, payload.get("data_dir") or state["rnaseq"]["data_dir"])
    studies_file = _rnaseq_source_path(state, payload.get("studies_file") or state["rnaseq"]["studies_file"])

    log_key = "rnaseq:load_studies"
    if not data_dir:
        wizard_state.append_log(
            "warn",
            "Load Studies: no curated data folder given — nothing to check. "
            "That's fine: the generated app will grey out its curated-datasets button.",
            step="rnaseq",
            key=log_key,
        )
        return {
            "ok": False,
            "message": "No curated data folder given. Leave both curated fields blank if you "
                       "have no curated studies yet — the generated app will still do uploads.",
            "studies": [],
            "tags": [],
        }
    if not os.path.isdir(data_dir):
        wizard_state.append_log(
            "warn", f"Load Studies: curated data folder not found at {data_dir}", step="rnaseq", key=log_key
        )
        return {
            "ok": False,
            "message": f"Curated data folder not found: {data_dir}",
            "studies": [],
            "tags": [],
        }

    mapping_rows, problems = _read_studies_mapping(studies_file, tag_names)
    mapped_by_name = {os.path.basename(r["filename"]): r for r in mapping_rows}

    on_disk = sorted(
        f for f in os.listdir(data_dir)
        if f.lower().endswith(_STUDY_FILE_EXTENSIONS) and os.path.isfile(os.path.join(data_dir, f))
    )

    # Anything the user already curated in a previous round wins over the
    # mapping file, so re-clicking Load Studies never discards their edits.
    saved_by_name = {
        os.path.basename(s.get("filename", "")): s
        for s in state["rnaseq"].get("studies", [])
        if s.get("filename")
    }

    ordered = [r["filename"] for r in mapping_rows]
    ordered += [f for f in on_disk if f not in mapped_by_name]

    studies, discovered_values = [], {t: [] for t in tag_names}
    n_ok = 0
    for filename in ordered:
        base = os.path.basename(filename)
        mapped = mapped_by_name.get(base, {})
        saved = saved_by_name.get(base, {})

        tags = dict(mapped.get("tags") or {})
        tags.update({k: list(v) for k, v in (saved.get("tags") or {}).items()})
        tags = {k: v for k, v in tags.items() if k in tag_names and v}
        for tag, values in tags.items():
            for v in values:
                if v not in discovered_values[tag]:
                    discovered_values[tag].append(v)

        card = {
            "filename": base,
            "display_name": (
                saved.get("display_name")
                or mapped.get("display_name")
                or _study_title_from_filename(base)
            ),
            "in_mapping": base in mapped_by_name,
            "on_disk": base in on_disk,
            "tags": tags,
            "columns": [],
            "warnings": [],
            "error": "",
            "ok": False,
        }

        if not card["on_disk"]:
            card["error"] = f"Listed in the mapping file, but no {base} in {data_dir}"
            studies.append(card)
            continue

        report = introspect.sample_de_file(
            os.path.join(data_dir, base),
            gene_id_column=gene_id_column,
            logfc_column=logfc_column,
            fdr_column=fdr_column,
        )
        card["warnings"] = list(report.warnings)
        if report.errors:
            card["error"] = report.errors[0]
            studies.append(card)
            continue

        example = report.sample_rows[0] if report.sample_rows else {}
        card["columns"] = [
            {"role": role, "name": col, "example": _example_value(example.get(col))}
            for role, col in (
                ("Gene ID", gene_id_column),
                ("log fold-change", logfc_column),
                ("FDR / p-value", fdr_column),
            )
        ]
        card["extra_columns"] = max(0, len(report.columns) - 3)
        card["ok"] = True
        n_ok += 1
        studies.append(card)

    # Values seen in the mapping file are folded into each tag's checkbox
    # vocabulary, so a user who already curated studies by hand doesn't
    # have to retype their tissue/condition list.
    merged_tags = []
    for t in state["rnaseq"].get("tags", []):
        name = t.get("name", "").strip()
        if not name or name not in tag_names:
            continue
        values = list(t.get("values") or [])
        for v in discovered_values.get(name, []):
            if v not in values:
                values.append(v)
        merged_tags.append({"name": name, "values": values})
    for name in tag_names:
        if not any(m["name"] == name for m in merged_tags):
            merged_tags.append({"name": name, "values": discovered_values.get(name, [])})

    n_failed = len(studies) - n_ok
    message = f"{n_ok} of {len(studies)} studies loaded cleanly."
    if not studies:
        message = f"No .txt/.tsv/.csv files found in {data_dir}."
    for p in problems:
        message += " " + p

    wizard_state.append_log(
        "warn" if (n_failed or problems) else "info",
        f"Load Studies: {message}",
        step="rnaseq",
        key=log_key,
    )
    return {
        "ok": bool(studies) and not n_failed,
        "message": message,
        "data_dir": data_dir,
        "studies_file": studies_file,
        "studies": studies,
        "tags": merged_tags,
    }


def _example_value(value) -> str:
    """One cell of a sampled study file, as a short display string."""
    if value is None:
        return ""
    text = str(value)
    if isinstance(value, float):
        text = f"{value:.4g}"
    return text if len(text) <= 28 else text[:27] + "…"


def _study_title_from_filename(filename: str) -> str:
    """Mirror of feta_rnaseq.js's formatStudyTitle: strip the extension
    and turn underscores into spaces, so a study the user hasn't named
    yet still arrives with a sensible default app name."""
    return re.sub(r"\.[^.]+$", "", filename).replace("_", " ")


@app.route("/wizard/log")
def wizard_log():
    """Returns the Builder's Log body as an HTML fragment, for AJAX
    refreshes right after a dynamic file check or genotypes.txt import
    without a full page reload."""
    return render_template("_builder_log_entries.html", builder_log=wizard_state.get_log())


def main() -> None:
    port = int(os.environ.get("FETABUILDER_PORT", 5050))
    print(f"FETABuilder wizard running at http://localhost:{port}/")
    app.run(host="127.0.0.1", port=port, debug=True)


if __name__ == "__main__":
    main()
