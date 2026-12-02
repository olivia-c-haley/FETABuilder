"""
FETABuilder configuration schema.

This module defines the data structures FETABuilder collects from a user
(either via the wizard, or a YAML config for the headless CLI) and turns
into a runnable, standalone FETA instance. It also carries the validators
that check a config for internal consistency before code generation runs.

The schema is intentionally organism-agnostic — everything MaizeFETA
hardcodes (its 17 ontology sources, 26 genotypes, NAM prefixes) becomes a
user-supplied list here. A minimal config for a single-genotype species
with one ontology source is valid; a config that mirrors MaizeFETA's full
scope is also valid.

Dataclasses are used (rather than a heavier validation library) so the
schema stays dependency-light and easy to read/serialize to
YAML/JSON for the CLI. `to_dict`/`from_dict` round-trip cleanly through
both.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, fields, asdict
from typing import Optional


# ─────────────────────────────────────────────────────────────────────────
# Enumerated choices (kept as plain strings + validated sets, not real
# Enums, so YAML configs can use plain lowercase strings without needing
# to know Python enum syntax)
# ─────────────────────────────────────────────────────────────────────────

VALID_CORRECTION_METHODS = {"benjamini-hochberg", "bonferroni"}

VALID_ANALYTICS_MODULE_KINDS = {
    # KDE distribution of a continuous per-gene score (query vs. background),
    # Mann-Whitney U + Kolmogorov-Smirnov tests. Modeled on PSAURON.
    "continuous_score",
    # Per-stratum bar chart of query vs. background counts across an
    # ordered/categorical label, per-stratum Fisher's exact test + BH
    # correction, global Chi-squared. Modeled on Phylostratr.
    "categorical_strata",
}

# Route slugs are fixed per module kind (mirrors MaizeFETA's /psauron and
# /phylostratr endpoints) — this keeps the generated Flask routes and the
# reusable feta_analytics.js contract stable across builds. A config may
# include at most one module of each kind.
ANALYTICS_MODULE_ROUTE_SLUGS = {
    "continuous_score": "psauron",
    "categorical_strata": "phylostratr",
}

REQUIRED_ONTOLOGY_COLUMNS = {"GENE_MODEL", "LABEL", "NAME"}


def slugify_enrichment_type(name: str) -> str:
    """Derive an internal key from a user-typed enrichment-type name (e.g.
    "GO Terms" -> "go_terms"). Used for `EnrichmentType.key` and to match a
    saved `OntologySource.category` value against the registry."""
    s = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    return s or "type"


def normalize_file_pattern_template(pattern: str) -> str:
    """Collapse a `file_pattern`'s two alias pairs down to the two
    canonical `str.format()` placeholders `{genotype}` and `{prefix}`:

      - "{genome}" is an alias for "{genotype}" -> the genotype's
        canonical `id` (the long/display value, e.g.
        "Fusarium_graminearum_PH_1").
      - "{id}" is an alias for "{prefix}" -> the genotype's short
        `id_prefix` (e.g. "FGRAM000v1") — this is normally what
        per-genotype annotation filenames are actually keyed by, since
        it's the same prefix used to auto-detect the genotype from a gene
        model ID.

    The result still contains unresolved `{genotype}`/`{prefix}`
    placeholders — it's meant to be embedded in the generated app (which
    resolves them itself at request time via `.format(genotype=...,
    prefix=...)`) or resolved immediately via `resolve_file_pattern_tokens`.
    Collapsing the aliases once here means every downstream consumer only
    ever has to handle two token names, never four.
    """
    return pattern.replace("{genome}", "{genotype}").replace("{id}", "{prefix}")


def resolve_file_pattern_tokens(pattern: str, genotype_id: str, id_prefix: str) -> str:
    """Fully resolve a `file_pattern`'s tokens for one genotype — see
    `normalize_file_pattern_template` for the token semantics.

    Used by `OntologySource.resolve_file_pattern` / `AnalyticsModule.
    resolve_file_pattern`, by codegen.py when copying/renaming files
    during generation, by the generated app itself at request time, and
    by the wizard's live preview + verify-files endpoints — every one of
    these must resolve a pattern identically.
    """
    return normalize_file_pattern_template(pattern).format(genotype=genotype_id, prefix=id_prefix)


# ─────────────────────────────────────────────────────────────────────────
# Config pieces
# ─────────────────────────────────────────────────────────────────────────

@dataclass
class EnrichmentType:
    """One enrichment category offered as a checkbox on the generated app's
    enrichment page (e.g. "GO Terms", "Pathway", "Protein Domains").

    Every `OntologySource` must declare which `EnrichmentType` it belongs
    to via `OntologySource.category` (storing this type's `key`) — this is
    what a user picks per-run, and since only one method's calls can be
    used per enrichment type per run (e.g. exactly one of PANNZER/GOMAP/
    EnTAP's GO calls), the category and its display label are one and the
    same thing: this registry's `name`. There is no separate "category
    display label" to keep in sync — `key` (machine form) and `label`
    (verbatim `name`) are both derived from it.
    """
    name: str

    def validate(self) -> list[str]:
        errors = []
        if not self.name.strip():
            errors.append("Enrichment type name cannot be blank.")
        return errors

    @property
    def key(self) -> str:
        return slugify_enrichment_type(self.name)

    @property
    def label(self) -> str:
        return self.name.strip()


@dataclass
class OntologySource:
    """One functional-annotation source (GO, KEGG, Pfam, custom, ...).

    `key` becomes the internal identifier used in routes/JS/data files
    (lowercase, no spaces — e.g. "go", "pfam", "custom_traits"). `label`
    is the human-readable name shown in the UI and chart legends.

    `file_pattern` is a filename template relative to the source data
    folder itself (not to a genotype's own folder; nest by genotype by
    writing "{genotype}/" into the pattern). It may contain "{id}"/"{prefix}" (both resolve to the
    genotype's short `id_prefix`, e.g. "FGRAM000v1" — normally what
    per-genotype annotation filenames are actually keyed by) and/or
    "{genome}"/"{genotype}" (both resolve to the genotype's long,
    canonical `id`, e.g. "Fusarium_graminearum_PH_1") when the same
    ontology exists per-genotype with a per-genotype filename, e.g.
    "{id}_pfam.tsv"; for a single-genotype species this can just be a
    fixed filename (e.g. "pfam.tsv"). See `resolve_file_pattern_tokens`.

    `delimiter` defaults to tab, matching MaizeFETA's TSV convention, but
    is configurable since FETABuilder should not assume the user's
    annotation pipeline emits TSVs.
    """
    key: str
    label: str
    file_pattern: str
    delimiter: str = "\t"
    # Which genotypes this source is available for. Empty list = all
    # genotypes in the config. Lets a source exist only for the reference
    # genotype (matching MaizeFETA's B73-only sources like scATAC/traits).
    genotypes: list[str] = field(default_factory=list)
    # Which EnrichmentType (by `key`) this source belongs to — required.
    # Sources sharing a category get grouped into one checkbox row on the
    # generated app's enrichment page, with a dropdown to pick which
    # source's calls to use for that run (e.g. MaizeFETA groups gomap/
    # entapgo/pannzergo/goexpanded all under the "GO Terms" enrichment
    # type). The row's own label is always that EnrichmentType's `label`
    # — there is no separate, independently-editable category label. Two
    # sources sharing a category must also share the same `genotypes`
    # scope, since the row's checkbox toggles across all its options at
    # once.
    category: str = ""
    notes: str = ""
    # Maps a canonical column name FETA expects ("GENE_MODEL", "LABEL",
    # "NAME") to the actual header text found in the user's file, for files
    # whose columns aren't already named that way (e.g. "GeneID", "GOTerm",
    # "Description"). Empty dict (the common case) means the file's headers
    # already match the canonical names as-is — no renaming happens.
    # Populated by the wizard's column-mapper widget; codegen.py renames
    # columns per this map when copying the file into the generated app.
    column_map: dict[str, str] = field(default_factory=dict)
    REQUIRED_COLUMN_ROLES = ("GENE_MODEL", "LABEL", "NAME")

    def validate(self, all_genotype_ids: list[str], enrichment_type_keys: Optional[list[str]] = None) -> list[str]:
        errors = []
        if not re.fullmatch(r"[a-z][a-z0-9_]*", self.key):
            errors.append(
                f"Ontology source key '{self.key}' must be lowercase "
                "alphanumeric/underscore, starting with a letter."
            )
        if not self.label.strip():
            errors.append(f"Ontology source '{self.key}' is missing a display label.")
        if not self.file_pattern.strip():
            errors.append(f"Ontology source '{self.key}' is missing a file_pattern.")
        if not self.category.strip():
            errors.append(
                f"Ontology source '{self.key}' must have an Enrichment Type "
                "selected — add one above if the list is empty."
            )
        elif enrichment_type_keys is not None and self.category not in enrichment_type_keys:
            errors.append(
                f"Ontology source '{self.key}' has category '{self.category}', which "
                "doesn't match any configured Enrichment Type."
            )
        for g in self.genotypes:
            if g not in all_genotype_ids:
                errors.append(
                    f"Ontology source '{self.key}' references unknown genotype id '{g}'."
                )
        return errors

    def applies_to(self, genotype_id: str) -> bool:
        return not self.genotypes or genotype_id in self.genotypes

    @property
    def resolved_category(self) -> str:
        return self.category or self.key

    def resolve_file_pattern(self, genotype_id: str, id_prefix: str) -> str:
        """Resolve `file_pattern`'s tokens for one genotype. See
        `resolve_file_pattern_tokens` for the token semantics ({id}/{prefix}
        -> short id_prefix, {genome}/{genotype} -> long genotype id)."""
        return resolve_file_pattern_tokens(self.file_pattern, genotype_id, id_prefix)


@dataclass
class Genotype:
    """One genotype/accession/background the generated app can enrich against.

    `id` is the canonical short name shown in the UI and used internally
    (e.g. "B73", "toyA"). `id_prefix` is the substring at the start of a
    gene model ID that identifies genes belonging to this genotype (used
    for auto-detection from a pasted gene list, mirroring MaizeFETA's
    genotypes.txt PREFIX -> GENOTYPE table).

    `is_reference` marks the single "primary" genotype (MaizeFETA's B73).
    Exactly one genotype in a config must be marked reference; for a
    single-genotype species that genotype is automatically the reference.
    """
    id: str
    id_prefix: str
    is_reference: bool = False
    # Defaults to "{id}.tsv" if left blank. A bare filename (no "/") is
    # resolved relative to this genotype's own data/<id>/ subfolder — the
    # default layout. A value containing "/" is instead resolved relative
    # to the top-level data/ folder, so labs that keep every genotype's
    # gene model list in one shared directory (e.g.
    # "gene_lists/{genome}_gene_lists.txt", already expanded per-genotype
    # by the genotypes.txt import step) don't have to duplicate the file
    # into a per-genotype subfolder.
    gene_model_file: str = ""

    def validate(self) -> list[str]:
        errors = []
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", self.id):
            errors.append(f"Genotype id '{self.id}' contains characters unsafe for filenames/urls.")
        if not self.id_prefix.strip():
            errors.append(f"Genotype '{self.id}' is missing an id_prefix for auto-detection.")
        return errors

    @property
    def resolved_gene_model_file(self) -> str:
        return self.gene_model_file or f"{self.id}.tsv"

    @property
    def gene_model_file_is_shared(self) -> bool:
        """True if `gene_model_file` points into a directory shared across
        genotypes (contains a path separator) rather than a bare filename
        living inside this genotype's own data/<id>/ subfolder."""
        return "/" in self.resolved_gene_model_file


@dataclass
class AnalyticsModule:
    """One "Other Analytics" module (PSAURON-style score or Phylostratr-style strata)."""
    kind: str  # one of VALID_ANALYTICS_MODULE_KINDS
    label: str
    # File pattern relative to the source data folder (not a genotype's own
    # folder), may contain "{genotype}"/"{prefix}". Must have GENE_MODEL + (SCORE for continuous_score) or
    # (LABEL/NAME for categorical_strata) columns.
    file_pattern: str
    score_column: str = "SCORE"       # used when kind == continuous_score
    enabled: bool = True
    # Which genotypes this module is available for, same convention as
    # OntologySource.genotypes: empty list = every genotype in the config.
    # Lets a lab offer e.g. a PSAURON-style score only for genotypes they
    # actually scored, without disabling the whole module.
    genotypes: list[str] = field(default_factory=list)
    # Same convention as OntologySource.column_map: maps a canonical column
    # name ("GENE_MODEL", plus "SCORE" for continuous_score or "LABEL"/
    # "NAME" for categorical_strata) to the actual header text in the
    # user's file. Empty dict = headers already match canonical names.
    column_map: dict[str, str] = field(default_factory=dict)

    def validate(self) -> list[str]:
        errors = []
        if self.kind not in VALID_ANALYTICS_MODULE_KINDS:
            errors.append(
                f"Analytics module kind '{self.kind}' is not one of {sorted(VALID_ANALYTICS_MODULE_KINDS)}."
            )
        if not self.file_pattern.strip():
            errors.append(f"Analytics module '{self.label}' is missing a file_pattern.")
        return errors

    def applies_to(self, genotype_id: str) -> bool:
        return not self.genotypes or genotype_id in self.genotypes

    @property
    def route_slug(self) -> str:
        return ANALYTICS_MODULE_ROUTE_SLUGS.get(self.kind, self.kind)

    def resolve_file_pattern(self, genotype_id: str, id_prefix: str) -> str:
        """See `OntologySource.resolve_file_pattern` — same token semantics."""
        return resolve_file_pattern_tokens(self.file_pattern, genotype_id, id_prefix)


@dataclass
class RnaSeqTag:
    """One filter facet for the curated-study browser.

    Each tag becomes (a) one column in the curated-studies mapping file,
    (b) one dropdown in the generated app's study browser, and (c) one
    group of checkboxes on the study cards in FETABuilder's RNA-Seq step.
    A study may carry more than one value for a tag (e.g. Tissue: root
    *and* crown); multiple values are stored semicolon-separated in the
    mapping file, matching FETA's GENE_MODEL convention.
    """
    name: str                                        # "Tissue" — column header and dropdown label
    values: list[str] = field(default_factory=list)  # known vocabulary, offered as checkboxes

    @property
    def key(self) -> str:
        """Slug used for DOM ids and JSON keys ("Curation Set" -> "curation_set")."""
        return slugify_enrichment_type(self.name)

    def validate(self) -> list[str]:
        errors = []
        if not self.name.strip():
            errors.append("An RNA-seq tag has an empty name.")
        elif not self.key:
            errors.append(f"RNA-seq tag '{self.name}' has no alphanumeric characters to key on.")
        return errors


@dataclass
class RnaSeqStudy:
    """One curated study, as confirmed by the RNA-Seq step's "Load Studies"
    check. `tags` maps a RnaSeqTag.name to the values assigned to this
    study. These records are written back out as the generated app's
    curated-studies mapping file, so the user's edits in the wizard (app
    name, tag assignments) are what the app actually serves."""
    filename: str
    display_name: str = ""
    tags: dict[str, list[str]] = field(default_factory=dict)

    def validate(self) -> list[str]:
        return [] if self.filename.strip() else ["A curated RNA-seq study has an empty filename."]


# The study browser shows one filter dropdown per tag; four is what the
# reference implementation (MaizeFETA) uses and as many as fit the filter
# row without wrapping.
MAX_RNASEQ_TAGS = 4

DEFAULT_RNASEQ_TAGS = ["Genotype", "Curation Set", "Tissue", "Condition"]


@dataclass
class RnaSeqConfig:
    """Pre-loaded RNA-seq curation settings (FETA's "RNA-Seq Analysis" tab).

    Curated studies are optional: with `enabled = True` but no
    `studies_file`/`data_dir`, the generated app still offers the full
    upload → column-map → volcano → send-to-enrichment workflow, and its
    curated-datasets button is rendered greyed out.
    """
    enabled: bool = False
    # Where the curated study files live *now*, on the machine running
    # FETABuilder (absolute, or relative to the wizard's source_data_dir).
    # Leave blank if you have no curated studies yet. Copied into the
    # generated app at APP_DATA_DIR / APP_STUDIES_FILE.
    data_dir: str = ""
    # Curated-studies mapping file: tab-separated, with Filename and
    # Display Name columns plus one column per configured tag.
    studies_file: str = ""
    # Column names in each study's own DE-results file. FETA's volcano plot
    # / column-mapper expects these roles to be assignable; they need not
    # match verbatim in the raw file since the mapper UI lets the user
    # remap columns per upload, but the curated files should already use
    # these names so the auto-mapper doesn't need per-study help.
    gene_id_column: str = "GENE_MODEL"
    logfc_column: str = "logFC"
    fdr_column: str = "FDR"
    # Label on the generated app's curated-datasets mode button, e.g.
    # "Curated Datasets", "Fusarium Expression Atlas".
    curated_button_label: str = "Curated Datasets"
    # Filter facets for the curated-study browser (max MAX_RNASEQ_TAGS).
    tags: list[RnaSeqTag] = field(default_factory=list)
    # Per-study curation confirmed in the wizard; written out as the
    # generated app's mapping file. Empty means "just copy whatever
    # mapping file the user pointed at, unchanged".
    studies: list[RnaSeqStudy] = field(default_factory=list)

    # Paths *inside* the generated app. The user's data_dir/studies_file
    # above are sources on their own machine; generated instances always
    # keep curated RNA-seq data at these fixed, recognizable locations so
    # every FETA instance has the same layout.
    APP_DATA_DIR = "data/rnaseq"
    APP_STUDIES_FILE = "data/rnaseq_studies.txt"

    @property
    def curated_available(self) -> bool:
        """True when the user pointed at both a mapping file and a data
        folder. When False the generated app's curated-datasets button is
        greyed out and only the upload workflow is offered."""
        return bool(self.data_dir.strip() and self.studies_file.strip())

    @property
    def app_data_dir(self) -> str:
        return self.APP_DATA_DIR

    @property
    def app_studies_file(self) -> str:
        return self.APP_STUDIES_FILE

    def tag_names(self) -> list[str]:
        return [t.name.strip() for t in self.tags if t.name.strip()]

    def validate(self) -> list[str]:
        errors = []
        if len(self.tags) > MAX_RNASEQ_TAGS:
            errors.append(
                f"At most {MAX_RNASEQ_TAGS} RNA-seq tags are supported "
                f"(found {len(self.tags)})."
            )
        for t in self.tags:
            errors += t.validate()
        keys = [t.key for t in self.tags if t.key]
        if len(keys) != len(set(keys)):
            errors.append(f"RNA-seq tag names must be distinct ({sorted(keys)}).")
        for s in self.studies:
            errors += s.validate()
        if self.enabled and not self.curated_button_label.strip():
            errors.append("curated_button_label is empty — give the curated-datasets button a name.")
        return errors

    @classmethod
    def from_dict(cls, d: dict) -> "RnaSeqConfig":
        """Build from a plain dict (YAML config / wizard state), tolerating
        configs written before tags and per-study curation existed."""
        d = dict(d or {})
        tags = [
            RnaSeqTag(
                name=str(t.get("name", "")),
                values=[str(v) for v in (t.get("values") or [])],
            )
            for t in (d.pop("tags", None) or [])
        ]
        studies = [
            RnaSeqStudy(
                filename=str(s.get("filename", "")),
                display_name=str(s.get("display_name", "")),
                tags={
                    str(k): [str(v) for v in (vals or [])]
                    for k, vals in (s.get("tags") or {}).items()
                },
            )
            for s in (d.pop("studies", None) or [])
        ]
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in d.items() if k in known}
        return cls(tags=tags, studies=studies, **kwargs)


# ─────────────────────────────────────────────────────────────────────────
# Data Sources / FAQ page content
#
# These describe the *prose* of the two static pages in the generated app,
# so a user can document where their annotations came from and answer their
# own lab's questions without editing HTML. FETABuilder seeds both with
# sensible defaults derived from the rest of the config (see
# builder/page_defaults.py); everything here is then editable in the wizard.
#
# Deliberately no file paths: these pages are for the app's *visitors*, who
# have no access to the server's data/ folder and no use for its layout.
# ─────────────────────────────────────────────────────────────────────────

@dataclass
class Citation:
    """A reference for a data source — free text plus an optional DOI, which
    renders as a "DOI" link. The wizard calls these "notes"."""
    text: str = ""
    doi: str = ""

    def doi_url(self) -> str:
        """Accepts a bare DOI, a doi: prefix, or a full URL."""
        d = self.doi.strip()
        if not d:
            return ""
        if d.startswith(("http://", "https://")):
            return d
        return "https://doi.org/" + d.removeprefix("doi:").strip().lstrip("/")


@dataclass
class GenomeRow:
    """One row of the Genome Assemblies table. Genotype and prefix are
    filled in from the Genotypes step; assembly version and the link are
    the user's to add (e.g. the assembly's page on a genome database)."""
    genotype: str = ""
    id_prefix: str = ""
    assembly: str = ""
    link_label: str = ""
    link_url: str = ""


@dataclass
class DataCard:
    """One annotation source, as it appears to a visitor: what it is, who
    made it, how to cite it. `applies_to` is prose (e.g. "All genotypes"),
    not a filename."""
    name: str = ""
    description: str = ""
    applies_to: str = ""
    version: str = ""
    link_label: str = ""
    link_url: str = ""
    citations: list[Citation] = field(default_factory=list)


@dataclass
class DataSourceSection:
    title: str = ""
    intro: str = ""
    cards: list[DataCard] = field(default_factory=list)


@dataclass
class DataSourcesPage:
    intro: str = ""
    show_assembly_table: bool = True
    assembly_title: str = "Genome Assemblies"
    assembly_intro: str = ""
    genome_rows: list[GenomeRow] = field(default_factory=list)
    sections: list[DataSourceSection] = field(default_factory=list)


@dataclass
class FaqItem:
    """One collapsible question. `answer` may contain simple inline HTML
    (<strong>, <em>, <code>, <a>); blank lines become paragraphs."""
    question: str = ""
    answer: str = ""
    open_by_default: bool = False


@dataclass
class FaqSection:
    title: str = ""
    items: list[FaqItem] = field(default_factory=list)


@dataclass
class FaqPage:
    intro: str = ""
    sections: list[FaqSection] = field(default_factory=list)


@dataclass
class BuildPaths:
    """Where this app was last generated, and where its source data came from.

    These are machine-specific paths, not part of the app's science, but
    recording them is what lets you load a config.yaml back into the builder,
    change something, and regenerate the same app folder without having to
    remember and retype both paths. If you hand a config to a colleague on
    another machine, they'll need to point these at their own folders.
    """
    output_dir: str = ""
    source_data_dir: str = ""


@dataclass
class ThemeConfig:
    """Look & Feel: the palette, typography and hero backdrop shared by
    every page of the generated app.

    Only the colours a person actually picks live here. Everything derived
    from them — darker/lighter/pale variants, the shadow tint, the hero
    gradient — is computed at generation time by `builder.theme`, so a
    single primary colour restyles the nav, buttons, badges and links
    together instead of drifting apart. `advanced_overrides` is the escape
    hatch: any CSS custom property named there wins over the derived value.
    """
    preset: str = "feta"
    colors: dict = field(default_factory=lambda: {
        "primary": "#407F3D",
        "accent": "#e8b84b",
        "secondary": "#4a9ab0",
        "background": "#f4f2eb",
        "surface": "#f0ead8",
        "text": "#1c1c14",
        "border": "#d4cebc",
        "highlight": "#c9784a",
        "warning": "#d47800",
    })
    font_body: str = "'Instrument Sans', sans-serif"
    font_display: str = "'DM Serif Display', serif"
    font_mono: str = "'DM Mono', monospace"
    hero_style: str = "gradient"  # gradient | solid_primary | flat
    advanced_overrides: dict = field(default_factory=dict)

    def validate(self) -> list[str]:
        from .theme import is_hex_color

        errors = []
        for name, value in self.colors.items():
            if not is_hex_color(value):
                errors.append(f"theme colour '{name}' is '{value}', which isn't a hex colour like #3f7f3d.")
        if self.hero_style not in {"gradient", "solid_primary", "flat"}:
            errors.append(f"theme.hero_style '{self.hero_style}' is not gradient, solid_primary or flat.")
        return errors


@dataclass
class StatsConfig:
    """Default statistical settings, all user-overridable at query time in the generated app's UI."""
    default_correction: str = "benjamini-hochberg"
    default_pvalue_cutoff: float = 0.05
    allow_bonferroni: bool = True
    allow_benjamini_hochberg: bool = True

    def validate(self) -> list[str]:
        errors = []
        if self.default_correction not in VALID_CORRECTION_METHODS:
            errors.append(
                f"default_correction '{self.default_correction}' is not one of {sorted(VALID_CORRECTION_METHODS)}."
            )
        if not (0 < self.default_pvalue_cutoff <= 1):
            errors.append("default_pvalue_cutoff must be in (0, 1].")
        if not self.allow_bonferroni and not self.allow_benjamini_hochberg:
            errors.append("At least one correction method must be enabled.")
        return errors


@dataclass
class ApiConfig:
    """The generated app's REST API surface and request-safety limits.

    `enabled` controls the whole /api/v1 surface plus the /api documentation
    page and its nav entry. `rate_limit_enabled` is separate because it adds
    a flask-limiter dependency to the generated app; turning it off drops
    both the import and the decorators. The remaining fields are ceilings
    that apply whether or not the API is on — they bound what a single
    request, or an abandoned job, can cost the server.
    """
    enabled: bool = True
    rate_limit_enabled: bool = True
    # Per-IP limits, in flask-limiter's string syntax.
    enrichment_rate_limit: str = "10 per minute"
    background_rate_limit: str = "20 per minute"
    analytics_rate_limit: str = "20 per minute"
    # How long a completed/failed job stays fetchable from GET /api/v1/jobs/<id>.
    job_result_ttl_hours: int = 24
    # How long an abandoned job may sit in the in-memory job table before the
    # opportunistic sweep frees it.
    job_ttl_hours: int = 2
    # Request-body ceiling (413 beyond this) and concurrent-job cap.
    max_upload_mb: int = 32
    max_job_workers: int = 4

    def validate(self) -> list[str]:
        errors = []
        if self.job_result_ttl_hours < 1:
            errors.append("api.job_result_ttl_hours must be at least 1.")
        if self.job_ttl_hours < 1:
            errors.append("api.job_ttl_hours must be at least 1.")
        if self.max_upload_mb < 1:
            errors.append("api.max_upload_mb must be at least 1.")
        if not (1 <= self.max_job_workers <= 64):
            errors.append("api.max_job_workers must be between 1 and 64.")
        if self.rate_limit_enabled:
            for name in ("enrichment_rate_limit", "background_rate_limit", "analytics_rate_limit"):
                value = getattr(self, name)
                if not str(value).strip():
                    errors.append(f"api.{name} must not be empty when rate limiting is enabled.")
        return errors


@dataclass
class OrganismConfig:
    """Top-level organism/branding metadata."""
    display_name: str            # e.g. "Sorghum bicolor", "Zea mays"
    common_name: str = ""        # e.g. "sorghum"
    app_title: str = "FETA"      # shown in <title> / nav brand
    citation: str = ""
    logo_path: Optional[str] = None  # optional user-supplied logo, copied into static/images/

    def validate(self) -> list[str]:
        errors = []
        if not self.display_name.strip():
            errors.append("organism.display_name is required.")
        return errors


@dataclass
class FetaBuilderConfig:
    """The full FETABuilder config — everything needed to generate an app."""
    organism: OrganismConfig
    genotypes: list[Genotype]
    ontology_sources: list[OntologySource]
    # The controlled list of enrichment categories offered on the
    # generated app's enrichment page (e.g. "GO Terms", "Pathway",
    # "Protein Domains"). Every OntologySource.category must reference one
    # of these by key. Required — at least one must be defined.
    enrichment_types: list[EnrichmentType] = field(default_factory=list)
    rnaseq: RnaSeqConfig = field(default_factory=RnaSeqConfig)
    stats: StatsConfig = field(default_factory=StatsConfig)
    # REST API surface and request-safety limits. Absent in configs written
    # before the API existed — those load with the defaults (API on).
    api: ApiConfig = field(default_factory=ApiConfig)
    # Editable prose for the generated app's two static pages. Empty means
    # "not customised yet" — codegen fills in defaults derived from the rest
    # of this config, so a config written by hand or by an older version
    # still produces complete pages.
    data_sources_page: DataSourcesPage = field(default_factory=DataSourcesPage)
    faq_page: FaqPage = field(default_factory=FaqPage)
    theme: ThemeConfig = field(default_factory=ThemeConfig)
    analytics_modules: list[AnalyticsModule] = field(default_factory=list)
    # Root data directory in the generated app (relative to its own root).
    data_dir: str = "data"
    # Package/display metadata for the generated app's own README.
    output_app_name: str = "feta"
    # Where this app was generated and where its data came from. Not part
    # of the app's behaviour — see BuildPaths — but written into
    # config.yaml so re-loading it can regenerate the same folder.
    build: BuildPaths = field(default_factory=BuildPaths)

    # ── validation ──────────────────────────────────────────────────────
    def validate(self) -> list[str]:
        errors: list[str] = []
        errors += self.organism.validate()
        errors += self.api.validate()

        if not self.genotypes:
            errors.append("At least one genotype must be defined.")
        genotype_ids = [g.id for g in self.genotypes]
        if len(genotype_ids) != len(set(genotype_ids)):
            errors.append("Genotype ids must be unique.")
        for g in self.genotypes:
            errors += g.validate()

        ref_flags = [g.is_reference for g in self.genotypes]
        n_ref = sum(1 for f in ref_flags if f)
        if len(self.genotypes) == 1 and n_ref == 0:
            # single-genotype species: auto-reference, not an error
            pass
        elif n_ref != 1:
            errors.append(
                f"Exactly one genotype must be marked is_reference (found {n_ref})."
            )

        # prefix collision check — auto-detection breaks if one prefix is a
        # substring of another and both could match the same gene ID
        prefixes = [(g.id, g.id_prefix) for g in self.genotypes if g.id_prefix]
        for i, (gid_a, pfx_a) in enumerate(prefixes):
            for gid_b, pfx_b in prefixes[i + 1:]:
                if pfx_a.startswith(pfx_b) or pfx_b.startswith(pfx_a):
                    errors.append(
                        f"Genotype id_prefix collision: '{gid_a}'='{pfx_a}' and "
                        f"'{gid_b}'='{pfx_b}' — one prefix is a substring of the "
                        "other, so genotype auto-detection will be ambiguous."
                    )

        if not self.enrichment_types:
            errors.append("At least one Enrichment Type must be defined.")
        et_keys = [et.key for et in self.enrichment_types]
        if len(et_keys) != len(set(et_keys)):
            errors.append(
                "Enrichment Type names must be distinct enough to produce unique keys "
                f"({sorted(et_keys)})."
            )
        for et in self.enrichment_types:
            errors += et.validate()

        if not self.ontology_sources:
            errors.append("At least one ontology source must be defined.")
        source_keys = [s.key for s in self.ontology_sources]
        if len(source_keys) != len(set(source_keys)):
            errors.append("Ontology source keys must be unique.")
        for s in self.ontology_sources:
            errors += s.validate(genotype_ids, et_keys if self.enrichment_types else None)

        # sources sharing a category must share the same genotype scope,
        # since one checkbox toggles the whole row
        by_category: dict[str, list[OntologySource]] = {}
        for s in self.ontology_sources:
            by_category.setdefault(s.resolved_category, []).append(s)
        for cat, members in by_category.items():
            if len(members) > 1:
                scopes = {tuple(sorted(m.genotypes)) for m in members}
                if len(scopes) > 1:
                    errors.append(
                        f"Ontology sources grouped under category '{cat}' "
                        f"({[m.key for m in members]}) must all share the same "
                        "genotypes scope, since they share one UI checkbox row."
                    )

        errors += self.rnaseq.validate()
        errors += self.stats.validate()
        errors += self.theme.validate()

        module_kinds = [m.kind for m in self.analytics_modules if m.enabled]
        if len(module_kinds) != len(set(module_kinds)):
            errors.append("At most one enabled analytics module per kind is supported.")
        for m in self.analytics_modules:
            errors += m.validate()

        if not re.fullmatch(r"[a-z][a-z0-9_-]*", self.output_app_name):
            errors.append(
                "output_app_name must be lowercase alphanumeric/dash/underscore, "
                "starting with a letter."
            )

        return errors

    def is_valid(self) -> bool:
        return len(self.validate()) == 0

    def reference_genotype(self) -> Genotype:
        if len(self.genotypes) == 1:
            return self.genotypes[0]
        for g in self.genotypes:
            if g.is_reference:
                return g
        raise ValueError("No reference genotype set and multiple genotypes exist.")

    def non_reference_genotypes(self) -> list[Genotype]:
        ref = self.reference_genotype()
        return [g for g in self.genotypes if g.id != ref.id]

    # ── (de)serialization ───────────────────────────────────────────────
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "FetaBuilderConfig":
        d = dict(d)
        organism = OrganismConfig(**d["organism"])
        genotypes = [Genotype(**g) for g in d.get("genotypes", [])]
        # Older configs stored a separate, independently-typed
        # "category_label" per source; that field no longer exists on
        # OntologySource (the category's label now always comes from the
        # matching EnrichmentType) — drop it silently if present so old
        # YAML files still load.
        raw_sources = []
        for s in d.get("ontology_sources", []):
            s = dict(s)
            s.pop("category_label", None)
            raw_sources.append(s)
        ontology_sources = [OntologySource(**s) for s in raw_sources]
        enrichment_types = [EnrichmentType(**et) for et in d.get("enrichment_types", [])]
        rnaseq = RnaSeqConfig.from_dict(d.get("rnaseq") or {})
        stats = StatsConfig(**d.get("stats", {})) if d.get("stats") else StatsConfig()
        # Unknown keys are dropped rather than raising, so a config written
        # by a newer FETABuilder still loads in an older one.
        api_raw = d.get("api") or {}
        api = ApiConfig(**{k: v for k, v in api_raw.items()
                           if k in ApiConfig.__dataclass_fields__})
        analytics_modules = [AnalyticsModule(**m) for m in d.get("analytics_modules", [])]
        theme_raw = dict(d.get("theme") or {})
        default_theme = ThemeConfig()
        theme = ThemeConfig(
            preset=theme_raw.get("preset", default_theme.preset),
            colors={**default_theme.colors, **(theme_raw.get("colors") or {})},
            font_body=theme_raw.get("font_body", default_theme.font_body),
            font_display=theme_raw.get("font_display", default_theme.font_display),
            font_mono=theme_raw.get("font_mono", default_theme.font_mono),
            hero_style=theme_raw.get("hero_style", default_theme.hero_style),
            advanced_overrides=dict(theme_raw.get("advanced_overrides") or {}),
        )
        ds_raw = d.get("data_sources_page") or {}
        data_sources_page = DataSourcesPage(
            intro=ds_raw.get("intro", ""),
            show_assembly_table=bool(ds_raw.get("show_assembly_table", True)),
            assembly_title=ds_raw.get("assembly_title", "Genome Assemblies"),
            assembly_intro=ds_raw.get("assembly_intro", ""),
            genome_rows=[GenomeRow(**r) for r in ds_raw.get("genome_rows", [])],
            sections=[
                DataSourceSection(
                    title=sec.get("title", ""),
                    intro=sec.get("intro", ""),
                    cards=[
                        DataCard(
                            **{k: v for k, v in card.items() if k != "citations"},
                            citations=[Citation(**c) for c in card.get("citations", [])],
                        )
                        for card in sec.get("cards", [])
                    ],
                )
                for sec in ds_raw.get("sections", [])
            ],
        )
        faq_raw = d.get("faq_page") or {}
        faq_page = FaqPage(
            intro=faq_raw.get("intro", ""),
            sections=[
                FaqSection(
                    title=sec.get("title", ""),
                    items=[FaqItem(**it) for it in sec.get("items", [])],
                )
                for sec in faq_raw.get("sections", [])
            ],
        )
        return cls(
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
            data_dir=d.get("data_dir", "data"),
            output_app_name=d.get("output_app_name", "feta"),
            # Absent in configs written before build paths were recorded —
            # those simply load with both paths blank, as before.
            build=BuildPaths(
                output_dir=str((d.get("build") or {}).get("output_dir", "") or ""),
                source_data_dir=str((d.get("build") or {}).get("source_data_dir", "") or ""),
            ),
        )
