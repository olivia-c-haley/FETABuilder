"""
In-progress wizard state management.

FETABuilder's wizard is a local, single-user tool (one plant geneticist,
one browser tab, `python app.py` on their own machine) — there is no
multi-tenant concern here, so the in-progress config lives in a single
module-level dict rather than behind Flask sessions/cookies. This also
means the in-progress config survives a page refresh and isn't subject to
cookie size limits, which matters once a config has a dozen ontology
sources.

The state dict mirrors `FetaBuilderConfig`'s shape closely enough that
`state_to_config()` / `config_to_state()` are near-trivial, plus a few
wizard-only fields (`source_data_dir`, `output_dir`, `force_overwrite`)
that never appear in the saved config.
"""
from __future__ import annotations

import datetime as _dt
import itertools
from dataclasses import asdict
from typing import Any

from .schema import (
    DEFAULT_RNASEQ_TAGS,
    AnalyticsModule,
    ApiConfig,
    BuildPaths,
    Citation,
    DataCard,
    DataSourceSection,
    DataSourcesPage,
    EnrichmentType,
    FaqItem,
    FaqPage,
    FaqSection,
    GenomeRow,
    ThemeConfig,
    FetaBuilderConfig,
    Genotype,
    OntologySource,
    OrganismConfig,
    RnaSeqConfig,
    RnaSeqStudy,
    RnaSeqTag,
    StatsConfig,
)

ANALYTICS_MODULE_DEFAULTS = {
    "continuous_score": {
        "enabled": False,
        "label": "Continuous Score Classification",
        "file_pattern": "{genotype}_score.tsv",
        "score_column": "SCORE",
        "genotypes": "",  # comma-separated; blank = every configured genotype
        "column_map": {},  # {"GENE_MODEL": "<actual header>", "SCORE": "<actual header>"}
    },
    "categorical_strata": {
        "enabled": False,
        "label": "Categorical Strata Classification",
        "file_pattern": "{genotype}_strata.tsv",
        "genotypes": "",
        "column_map": {},  # {"GENE_MODEL": "...", "LABEL": "...", "NAME": "..."}
    },
}


def default_state() -> dict[str, Any]:
    return {
        "organism": {
            "display_name": "",
            "common_name": "",
            "app_title": "FETA",
            "citation": "",
            "logo_path": "",
        },
        "source_data_dir": "",
        "genotypes": [
            {
                "id": "",
                "id_prefix": "",
                "gene_model_file": "",
            }
        ],
        "reference_genotype_index": 0,
        # Controlled list of enrichment categories (e.g. "GO Terms",
        # "Pathway") offered as checkboxes on the generated app's
        # enrichment page. Every ontology source below must pick one via
        # its "category" field (stored as the EnrichmentType's key).
        "enrichment_types": [],
        "ontology_sources": [
            {
                "key": "",
                "label": "",
                "file_pattern": "",
                "delimiter": "\t",
                "genotypes": "",
                "category": "",
                "notes": "",
                "column_map": {},  # {"GENE_MODEL": "<actual header>", "LABEL": "...", "NAME": "..."}
            }
        ],
        "rnaseq": {
            "enabled": False,
            # Blank = "no curated studies yet". The generated app still
            # gets the full upload/volcano workflow; its curated-datasets
            # button is greyed out. See RnaSeqConfig.curated_available.
            "data_dir": "",
            "studies_file": "",
            "gene_id_column": "GENE_MODEL",
            "logfc_column": "logFC",
            "fdr_column": "FDR",
            "curated_button_label": "Curated Datasets",
            # Up to MAX_RNASEQ_TAGS filter facets: [{"name", "values"}]
            "tags": [{"name": n, "values": []} for n in DEFAULT_RNASEQ_TAGS],
            # Per-study curation from the "Load Studies" check:
            # [{"filename", "display_name", "tags": {tag_name: [values]}}]
            "studies": [],
        },
        "analytics_modules": {k: dict(v) for k, v in ANALYTICS_MODULE_DEFAULTS.items()},
        "stats": {
            "default_correction": "benjamini-hochberg",
            "default_pvalue_cutoff": 0.05,
            "allow_bonferroni": True,
            "allow_benjamini_hochberg": True,
        },
        # REST API surface and request-safety ceilings — edited on the same
        # wizard step as the statistics defaults. Mirrors ApiConfig.
        "api": {
            "enabled": True,
            "rate_limit_enabled": True,
            "enrichment_rate_limit": "10 per minute",
            "background_rate_limit": "20 per minute",
            "analytics_rate_limit": "20 per minute",
            "job_result_ttl_hours": 24,
            "job_ttl_hours": 2,
            "max_upload_mb": 32,
            "max_job_workers": 4,
        },
        # Editable content for the generated app's two static pages. Both
        # start empty and are filled with config-derived defaults the first
        # time the user opens their step (see seed_page_defaults) — seeding
        # on first visit rather than up front means the defaults can quote
        # the organism, genotypes and features the user has by then set up.
        "data_sources_page": {
            "intro": "",
            "show_assembly_table": True,
            "assembly_title": "Genome Assemblies",
            "assembly_intro": "",
            "genome_rows": [],
            "sections": [],
        },
        "faq_page": {"intro": "", "sections": []},
        # Which page steps have been seeded, so deleting every section
        # doesn't cause the defaults to reappear on the next visit.
        "pages_seeded": {"data_sources": False, "faq": False},
        # Look & Feel. Mirrors ThemeConfig; the derived shades are computed
        # at render/generation time rather than stored, so changing the
        # primary colour restyles everything that follows from it.
        "theme": asdict(ThemeConfig()),
        "data_dir": "data",
        "output_app_name": "feta",
        "output_dir": "",
        "force_overwrite": False,
        "allow_missing_files": False,
    }


# Single global in-progress config — see module docstring.
_STATE: dict[str, Any] = default_state()

# Builder's Log — a running list of warnings/errors/info notes raised while
# the user works through the wizard (dynamic file checks, genotypes.txt
# imports, generation results, ...). Same single-user-global rationale as
# `_STATE`: this is a local tool, one browser tab, so a module-level list
# is simpler than session storage and it's exactly what should persist
# across every wizard step (the whole point of the panel).
_LOG: list[dict[str, Any]] = []

_log_id_counter = itertools.count(1)


def append_log(level: str, message: str, step: str = "", key: str | None = None) -> dict[str, Any]:
    """Record one Builder's Log entry. `level` is 'error' | 'warn' | 'info'.

    `key` identifies the *field* (not the message) an entry belongs to —
    e.g. "organism:logo:logo_path". Entries carrying a key are
    self-superseding: a new entry with the same key replaces the old one,
    and `resolve_log(key)` drops it once that field checks out. Without
    this, a warning raised against a half-typed path (blurring
    "fusarium_data/static/images/" on the way to
    "fusarium_data/static/images/logo.png") would sit in the log forever,
    contradicting the "Found." the finished path reports right next to
    the field. Keyless entries (imports, generation results) are plain
    history and always accumulate.
    """
    entry = {
        "id": next(_log_id_counter),
        "level": level,
        "message": message,
        "step": step,
        "key": key,
        "time": _dt.datetime.now().strftime("%H:%M:%S"),
    }
    if key:
        resolve_log(key)
    _LOG.append(entry)
    return entry


def resolve_log(key: str) -> int:
    """Drop every log entry recorded under `key` (see `append_log`).
    Returns how many were removed. Called when a field that previously
    warned now passes its check, so the log reflects the current state of
    the build rather than every intermediate keystroke."""
    if not key:
        return 0
    before = len(_LOG)
    remaining = [e for e in _LOG if e.get("key") != key]
    _LOG[:] = remaining
    return before - len(_LOG)


def get_log() -> list[dict[str, Any]]:
    return _LOG


def clear_log() -> None:
    _LOG.clear()


def get_state() -> dict[str, Any]:
    return _STATE


def reset_state() -> dict[str, Any]:
    global _STATE
    _STATE = default_state()
    clear_log()
    return _STATE


def replace_state(new_state: dict[str, Any]) -> dict[str, Any]:
    global _STATE
    _STATE = new_state
    return _STATE


def _parse_genotype_scope(raw: str) -> list[str]:
    return [g.strip() for g in raw.split(",") if g.strip()]


def state_to_config(state: dict[str, Any]) -> FetaBuilderConfig:
    """Build a `FetaBuilderConfig` from wizard state, skipping blank rows
    (a user who never filled in the last "add another" row shouldn't get a
    validation error about a source with an empty key)."""
    organism = OrganismConfig(
        display_name=state["organism"].get("display_name", ""),
        common_name=state["organism"].get("common_name", ""),
        app_title=state["organism"].get("app_title", "FETA") or "FETA",
        citation=state["organism"].get("citation", ""),
        logo_path=state["organism"].get("logo_path") or None,
    )

    genotype_rows = [g for g in state.get("genotypes", []) if g.get("id", "").strip()]
    ref_idx = state.get("reference_genotype_index", 0)
    genotypes = []
    for i, g in enumerate(genotype_rows):
        genotypes.append(
            Genotype(
                id=g["id"].strip(),
                id_prefix=g.get("id_prefix", "").strip(),
                is_reference=(len(genotype_rows) == 1) or (i == ref_idx),
                gene_model_file=g.get("gene_model_file", "").strip(),
            )
        )

    ontology_sources = []
    for s in state.get("ontology_sources", []):
        if not s.get("key", "").strip():
            continue
        ontology_sources.append(
            OntologySource(
                key=s["key"].strip(),
                label=s.get("label", "").strip() or s["key"].strip(),
                file_pattern=s.get("file_pattern", "").strip(),
                delimiter=s.get("delimiter", "\t") or "\t",
                genotypes=_parse_genotype_scope(s.get("genotypes", "")),
                category=s.get("category", "").strip(),
                notes=s.get("notes", "").strip(),
                column_map=dict(s.get("column_map") or {}),
            )
        )

    rnaseq_state = state.get("rnaseq", {})
    rnaseq = RnaSeqConfig(
        enabled=bool(rnaseq_state.get("enabled", False)),
        data_dir=rnaseq_state.get("data_dir", ""),
        studies_file=rnaseq_state.get("studies_file", ""),
        gene_id_column=rnaseq_state.get("gene_id_column", "GENE_MODEL"),
        logfc_column=rnaseq_state.get("logfc_column", "logFC"),
        fdr_column=rnaseq_state.get("fdr_column", "FDR"),
        curated_button_label=(
            rnaseq_state.get("curated_button_label", "").strip() or "Curated Datasets"
        ),
        tags=[
            RnaSeqTag(name=t.get("name", "").strip(), values=list(t.get("values") or []))
            for t in rnaseq_state.get("tags", [])
            if t.get("name", "").strip()
        ],
        studies=[
            RnaSeqStudy(
                filename=s.get("filename", "").strip(),
                display_name=s.get("display_name", "").strip(),
                tags={k: list(v or []) for k, v in (s.get("tags") or {}).items()},
            )
            for s in rnaseq_state.get("studies", [])
            if s.get("filename", "").strip()
        ],
    )

    analytics_modules = []
    for kind, m in state.get("analytics_modules", {}).items():
        if m.get("enabled"):
            analytics_modules.append(
                AnalyticsModule(
                    kind=kind,
                    label=m.get("label", "").strip() or kind,
                    file_pattern=m.get("file_pattern", "").strip(),
                    score_column=m.get("score_column", "SCORE") or "SCORE",
                    enabled=True,
                    genotypes=_parse_genotype_scope(m.get("genotypes", "")),
                    column_map=dict(m.get("column_map") or {}),
                )
            )

    # A session started before the API step existed has no "api" key — fall
    # back to ApiConfig's own defaults rather than KeyError-ing.
    api_state = state.get("api") or {}
    api = ApiConfig(**{k: v for k, v in api_state.items()
                       if k in ApiConfig.__dataclass_fields__})

    stats_state = state.get("stats", {})
    stats = StatsConfig(
        default_correction=stats_state.get("default_correction", "benjamini-hochberg"),
        default_pvalue_cutoff=float(stats_state.get("default_pvalue_cutoff", 0.05)),
        allow_bonferroni=bool(stats_state.get("allow_bonferroni", True)),
        allow_benjamini_hochberg=bool(stats_state.get("allow_benjamini_hochberg", True)),
    )

    enrichment_types = [
        EnrichmentType(name=et.get("name", "").strip())
        for et in state.get("enrichment_types", [])
        if et.get("name", "").strip()
    ]

    ds_state = state.get("data_sources_page") or {}
    data_sources_page = DataSourcesPage(
        intro=ds_state.get("intro", ""),
        show_assembly_table=bool(ds_state.get("show_assembly_table", True)),
        assembly_title=ds_state.get("assembly_title", "") or "Genome Assemblies",
        assembly_intro=ds_state.get("assembly_intro", ""),
        genome_rows=[
            GenomeRow(
                genotype=r.get("genotype", ""),
                id_prefix=r.get("id_prefix", ""),
                assembly=r.get("assembly", ""),
                link_label=r.get("link_label", ""),
                link_url=r.get("link_url", ""),
            )
            for r in ds_state.get("genome_rows", [])
        ],
        sections=[
            DataSourceSection(
                title=sec.get("title", "").strip(),
                intro=sec.get("intro", ""),
                cards=[
                    DataCard(
                        name=c.get("name", "").strip(),
                        description=c.get("description", ""),
                        applies_to=c.get("applies_to", "").strip(),
                        version=c.get("version", "").strip(),
                        link_label=c.get("link_label", "").strip(),
                        link_url=c.get("link_url", "").strip(),
                        citations=[
                            Citation(text=n.get("text", "").strip(), doi=n.get("doi", "").strip())
                            for n in c.get("citations", [])
                            if n.get("text", "").strip() or n.get("doi", "").strip()
                        ],
                    )
                    for c in sec.get("cards", [])
                    if c.get("name", "").strip() or c.get("description", "").strip()
                ],
            )
            for sec in ds_state.get("sections", [])
            if sec.get("title", "").strip() or sec.get("cards")
        ],
    )

    theme_state = state.get("theme") or {}
    default_theme = ThemeConfig()
    theme = ThemeConfig(
        preset=theme_state.get("preset", default_theme.preset),
        colors={**default_theme.colors, **(theme_state.get("colors") or {})},
        font_body=theme_state.get("font_body") or default_theme.font_body,
        font_display=theme_state.get("font_display") or default_theme.font_display,
        font_mono=theme_state.get("font_mono") or default_theme.font_mono,
        hero_style=theme_state.get("hero_style") or default_theme.hero_style,
        advanced_overrides={
            k: v for k, v in (theme_state.get("advanced_overrides") or {}).items() if str(v).strip()
        },
    )

    faq_state = state.get("faq_page") or {}
    faq_page = FaqPage(
        intro=faq_state.get("intro", ""),
        sections=[
            FaqSection(
                title=sec.get("title", "").strip(),
                items=[
                    FaqItem(
                        question=it.get("question", "").strip(),
                        answer=it.get("answer", ""),
                        open_by_default=bool(it.get("open_by_default", False)),
                    )
                    for it in sec.get("items", [])
                    if it.get("question", "").strip()
                ],
            )
            for sec in faq_state.get("sections", [])
            if sec.get("title", "").strip() or sec.get("items")
        ],
    )

    return FetaBuilderConfig(
        organism=organism,
        genotypes=genotypes,
        ontology_sources=ontology_sources,
        enrichment_types=enrichment_types,
        rnaseq=rnaseq,
        stats=stats,
        api=api,
        analytics_modules=analytics_modules,
        data_sources_page=data_sources_page,
        faq_page=faq_page,
        theme=theme,
        data_dir=state.get("data_dir", "data") or "data",
        output_app_name=state.get("output_app_name", "feta") or "feta",
        build=BuildPaths(
            output_dir=(state.get("output_dir") or "").strip(),
            source_data_dir=(state.get("source_data_dir") or "").strip(),
        ),
    )


def config_to_state(config: FetaBuilderConfig, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Inverse of `state_to_config` — used when loading an existing YAML
    config into the wizard for review/editing."""
    state = default_state()
    state["organism"] = {
        "display_name": config.organism.display_name,
        "common_name": config.organism.common_name,
        "app_title": config.organism.app_title,
        "citation": config.organism.citation,
        "logo_path": config.organism.logo_path or "",
    }
    state["genotypes"] = [
        {
            "id": g.id,
            "id_prefix": g.id_prefix,
            "gene_model_file": g.gene_model_file,
        }
        for g in config.genotypes
    ] or default_state()["genotypes"]
    ref_idx = 0
    for i, g in enumerate(config.genotypes):
        if g.is_reference:
            ref_idx = i
            break
    state["reference_genotype_index"] = ref_idx
    state["enrichment_types"] = [
        {"name": et.name} for et in config.enrichment_types
    ]
    state["ontology_sources"] = [
        {
            "key": s.key,
            "label": s.label,
            "file_pattern": s.file_pattern,
            "delimiter": s.delimiter,
            "genotypes": ", ".join(s.genotypes),
            "category": s.category,
            "notes": s.notes,
            "column_map": dict(s.column_map),
        }
        for s in config.ontology_sources
    ] or default_state()["ontology_sources"]
    state["rnaseq"] = {
        "enabled": config.rnaseq.enabled,
        "data_dir": config.rnaseq.data_dir,
        "studies_file": config.rnaseq.studies_file,
        "gene_id_column": config.rnaseq.gene_id_column,
        "logfc_column": config.rnaseq.logfc_column,
        "fdr_column": config.rnaseq.fdr_column,
        "curated_button_label": config.rnaseq.curated_button_label,
        "tags": [{"name": t.name, "values": list(t.values)} for t in config.rnaseq.tags]
        or [{"name": n, "values": []} for n in DEFAULT_RNASEQ_TAGS],
        "studies": [
            {
                "filename": s.filename,
                "display_name": s.display_name,
                "tags": {k: list(v) for k, v in s.tags.items()},
            }
            for s in config.rnaseq.studies
        ],
    }
    modules_by_kind = {m.kind: m for m in config.analytics_modules}
    for kind, defaults in ANALYTICS_MODULE_DEFAULTS.items():
        m = modules_by_kind.get(kind)
        if m:
            state["analytics_modules"][kind] = {
                "enabled": True,
                "label": m.label,
                "file_pattern": m.file_pattern,
                "score_column": m.score_column,
                "genotypes": ", ".join(m.genotypes),
                "column_map": dict(m.column_map),
            }
        else:
            state["analytics_modules"][kind] = dict(defaults)
    state["api"] = {
        "enabled": config.api.enabled,
        "rate_limit_enabled": config.api.rate_limit_enabled,
        "enrichment_rate_limit": config.api.enrichment_rate_limit,
        "background_rate_limit": config.api.background_rate_limit,
        "analytics_rate_limit": config.api.analytics_rate_limit,
        "job_result_ttl_hours": config.api.job_result_ttl_hours,
        "job_ttl_hours": config.api.job_ttl_hours,
        "max_upload_mb": config.api.max_upload_mb,
        "max_job_workers": config.api.max_job_workers,
    }
    state["stats"] = {
        "default_correction": config.stats.default_correction,
        "default_pvalue_cutoff": config.stats.default_pvalue_cutoff,
        "allow_bonferroni": config.stats.allow_bonferroni,
        "allow_benjamini_hochberg": config.stats.allow_benjamini_hochberg,
    }
    state["data_sources_page"] = {
        "intro": config.data_sources_page.intro,
        "show_assembly_table": config.data_sources_page.show_assembly_table,
        "assembly_title": config.data_sources_page.assembly_title,
        "assembly_intro": config.data_sources_page.assembly_intro,
        "genome_rows": [asdict(r) for r in config.data_sources_page.genome_rows],
        "sections": [
            {
                "title": sec.title,
                "intro": sec.intro,
                "cards": [asdict(c) for c in sec.cards],
            }
            for sec in config.data_sources_page.sections
        ],
    }
    state["faq_page"] = {
        "intro": config.faq_page.intro,
        "sections": [
            {"title": sec.title, "items": [asdict(i) for i in sec.items]}
            for sec in config.faq_page.sections
        ],
    }
    # A loaded config that already carries page content counts as seeded —
    # don't overwrite the user's edited prose with fresh defaults.
    state["theme"] = asdict(config.theme)
    state["pages_seeded"] = {
        "data_sources": bool(config.data_sources_page.sections),
        "faq": bool(config.faq_page.sections),
    }
    state["data_dir"] = config.data_dir
    state["output_app_name"] = config.output_app_name
    # Paths the config remembers from its last build, so "load, edit,
    # regenerate" updates the same app folder instead of asking the user
    # to retype both paths. Blank for configs written before these were
    # recorded, and overridable via `extra`.
    if config.build.output_dir:
        state["output_dir"] = config.build.output_dir
    if config.build.source_data_dir:
        state["source_data_dir"] = config.build.source_data_dir
    if extra:
        state.update(extra)
    return state


def seed_page_defaults(state: dict[str, Any], page: str) -> bool:
    """Fill the Data Sources or FAQ page with defaults derived from the rest
    of the config, unless the user has already been there.

    Called when the user first opens one of those two steps. Seeding is
    deferred to that moment (rather than done in `default_state`) so the
    generated prose can quote the organism name, genotypes, enrichment
    types and enabled features that by then exist. Returns True if
    anything was written.
    """
    from .page_defaults import default_data_sources_page, default_faq_page

    seeded = state.setdefault("pages_seeded", {"data_sources": False, "faq": False})
    if seeded.get(page):
        return False

    config = state_to_config(state)
    if page == "data_sources":
        built = default_data_sources_page(config)
        state["data_sources_page"] = {
            "intro": built.intro,
            "show_assembly_table": built.show_assembly_table,
            "assembly_title": built.assembly_title,
            "assembly_intro": built.assembly_intro,
            "genome_rows": [asdict(r) for r in built.genome_rows],
            "sections": [
                {"title": s.title, "intro": s.intro, "cards": [asdict(c) for c in s.cards]}
                for s in built.sections
            ],
        }
    elif page == "faq":
        built = default_faq_page(config)
        state["faq_page"] = {
            "intro": built.intro,
            "sections": [
                {"title": s.title, "items": [asdict(i) for i in s.items]}
                for s in built.sections
            ],
        }
    else:
        return False

    seeded[page] = True
    return True


def reseed_page(state: dict[str, Any], page: str) -> None:
    """Throw away the user's edits to one page and regenerate its defaults —
    backs the "Reset to defaults" button on both page steps."""
    state.setdefault("pages_seeded", {})[page] = False
    seed_page_defaults(state, page)


def sync_genome_rows(state: dict[str, Any]) -> None:
    """Keep the Data Sources assembly table in step with the Genotypes step.

    A genotype added (or renamed, or dropped) after the page was seeded
    would otherwise leave the table stale. Rows are matched by genotype ID,
    so anything the user typed into the assembly/link columns survives.
    """
    ds = state.setdefault("data_sources_page", {})
    existing = {r.get("genotype", ""): r for r in ds.get("genome_rows", [])}
    rows = []
    for g in state.get("genotypes", []):
        gid = (g.get("id") or "").strip()
        if not gid:
            continue
        prev = existing.get(gid, {})
        rows.append({
            "genotype": gid,
            "id_prefix": (g.get("id_prefix") or "").strip(),
            "assembly": prev.get("assembly", ""),
            "link_label": prev.get("link_label", ""),
            "link_url": prev.get("link_url", ""),
        })
    ds["genome_rows"] = rows
