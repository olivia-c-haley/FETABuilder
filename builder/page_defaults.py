"""
Default prose for the generated app's Data Sources and FAQ pages.

Both pages start out complete: FETABuilder derives a full set of sections,
data cards and Q&A entries from the rest of the config, and the wizard's
"Data Sources" and "FAQ" steps then let the user edit, extend or delete any
of it. A config that has never visited those steps (hand-written YAML, an
older config, the CLI) still generates full pages, because `codegen` falls
back to these same defaults.

House rule for everything in here: this text is read by *visitors* to the
generated app, who cannot see the server's disk. Never mention a filename,
a file pattern or a data/ path — describe what a source is and where it
came from, not where the bytes live.
"""
from __future__ import annotations

from .schema import (
    Citation,
    DataCard,
    DataSourceSection,
    DataSourcesPage,
    FaqItem,
    FaqPage,
    FaqSection,
    FetaBuilderConfig,
    GenomeRow,
    slugify_enrichment_type,
)

# Short blurbs for annotation sources whose name is a well-known resource,
# so a common setup gets a real description instead of a placeholder. Keyed
# by a lowercase substring of the source's key or label; first match wins.
_KNOWN_SOURCE_BLURBS: list[tuple[str, str]] = [
    ("gomap", "Gene Ontology Meta Annotator for Plants. Combines sequence homology, "
              "domain-based inference and literature mining to produce high-coverage GO "
              "annotations for plant genomes."),
    ("entap", "GO terms assigned by EnTAP (Eukaryotic Non-Model Transcriptome Annotation "
              "Pipeline), which transfers annotations from reference protein databases by "
              "sequence similarity."),
    ("pannzer", "GO terms assigned by PANNZER (Protein ANNotation with Z-score EnRichment), "
                "which infers function using weighted k-nearest-neighbour scoring over "
                "sequence-similarity hits."),
    ("interpro", "Protein family, domain and functional-site assignments from InterProScan, "
                 "which searches a member database consortium (Pfam, PANTHER, PROSITE and "
                 "others) in one pass."),
    ("pfam", "Protein families and domains from Pfam, defined by curated hidden Markov "
             "models built from multiple sequence alignments."),
    ("kegg", "Metabolic and signalling pathway membership from the KEGG PATHWAY database."),
    ("reactome", "Curated pathway and reaction membership from Reactome."),
    ("cyc", "Metabolic pathway assignments from a Pathway Tools / MetaCyc-style pathway "
            "genome database."),
    ("go", "Gene Ontology terms describing molecular function, biological process and "
           "cellular component."),
    ("ec", "Enzyme Commission numbers assigning genes to enzymatic reaction classes."),
    ("localization", "Predicted subcellular localization of each protein product."),
    ("localisation", "Predicted subcellular localization of each protein product."),
    ("family", "Gene family membership, grouping genes by shared ancestry or shared domain "
               "architecture."),
    ("gwas", "Trait associations reported by genome-wide association studies."),
]


def _blurb_for(key: str, label: str) -> str:
    hay = f"{key} {label}".lower()
    for needle, text in _KNOWN_SOURCE_BLURBS:
        if needle in hay:
            return text
    return ""


def _applies_to(scope: list[str], all_genotypes: list[str]) -> str:
    """Prose for a card's scope tag. One-genotype instances get no tag at
    all (there's nothing to distinguish), which is why this can return ""."""
    if len(all_genotypes) <= 1:
        return ""
    if not scope or set(scope) == set(all_genotypes):
        return "All genotypes"
    if len(scope) == 1:
        return f"{scope[0]} only"
    return ", ".join(scope)


# ─────────────────────────────────────────────────────────────────────────
# Data Sources
# ─────────────────────────────────────────────────────────────────────────

def default_data_sources_page(config: FetaBuilderConfig) -> DataSourcesPage:
    """Build the whole Data Sources page from the config: an assembly table
    seeded from the Genotypes step, one section per enrichment type, one
    card per annotation source, plus sections for Other Analytics and
    RNA-Seq when those are switched on."""
    genotype_ids = [g.id for g in config.genotypes]
    app = config.organism.app_title or "FETA"

    page = DataSourcesPage(
        intro=(
            "Every annotation below was generated against a specific genome assembly "
            "version and is a static snapshot — it is not refreshed automatically. If the "
            "underlying tool or database has been updated since, a live query against that "
            "resource may give different results."
        ),
        show_assembly_table=True,
        assembly_title="Genome Assemblies",
        assembly_intro=(
            f"{app} covers {len(genotype_ids)} "
            f"{'genotype' if len(genotype_ids) == 1 else 'genotypes'} of "
            f"{config.organism.display_name or 'this organism'}."
            + (
                " Gene model ID prefixes are used to detect automatically which genotype a "
                "submitted gene list belongs to."
                if len(genotype_ids) > 1
                else ""
            )
        ),
        genome_rows=[
            GenomeRow(genotype=g.id, id_prefix=g.id_prefix, assembly="", link_label="", link_url="")
            for g in config.genotypes
        ],
        sections=[],
    )

    # One section per enrichment type, in the order the user defined them,
    # holding the sources that declared that category.
    by_category: dict[str, list] = {}
    for s in config.ontology_sources:
        by_category.setdefault(slugify_enrichment_type(s.category or ""), []).append(s)

    for et in config.enrichment_types:
        sources = by_category.pop(et.key, [])
        if not sources:
            continue
        page.sections.append(
            DataSourceSection(
                title=et.label,
                intro="",
                cards=[
                    DataCard(
                        name=s.label or s.key,
                        description=_blurb_for(s.key, s.label) or s.notes or "",
                        applies_to=_applies_to(s.genotypes, genotype_ids),
                        version="",
                        link_label="",
                        link_url="",
                        citations=[],
                    )
                    for s in sources
                ],
            )
        )
    # Sources whose category doesn't match any enrichment type would fail
    # validation, but if one slips through it still deserves a section
    # rather than silently vanishing from the page.
    for leftover, sources in by_category.items():
        page.sections.append(
            DataSourceSection(
                title=sources[0].category or leftover or "Other",
                intro="",
                cards=[
                    DataCard(
                        name=s.label or s.key,
                        description=_blurb_for(s.key, s.label) or s.notes or "",
                        applies_to=_applies_to(s.genotypes, genotype_ids),
                    )
                    for s in sources
                ],
            )
        )

    analytics = [m for m in config.analytics_modules if m.enabled]
    if analytics:
        cards = []
        for m in analytics:
            if m.kind == "continuous_score":
                desc = (
                    "A per-gene continuous score. The app compares your gene list's score "
                    "distribution against the background with a Mann-Whitney U test and a "
                    "Kolmogorov-Smirnov test, and plots both distributions."
                )
            else:
                desc = (
                    "A per-gene categorical assignment. The app tests each category for "
                    "over- and under-representation with Fisher's Exact Test, plus a global "
                    "chi-squared test across all categories."
                )
            cards.append(
                DataCard(
                    name=m.label,
                    description=desc,
                    applies_to=_applies_to(m.genotypes, genotype_ids),
                )
            )
        page.sections.append(
            DataSourceSection(title="Other Analytics", intro="", cards=cards)
        )

    if config.rnaseq.enabled:
        cards = [
            DataCard(
                name="Your own results",
                description=(
                    "Upload a differential-expression table from edgeR, DESeq2 or a similar "
                    "tool, map its columns, and draw a volcano plot. Nothing is stored "
                    "server-side — the file is read for the duration of your session only."
                ),
            )
        ]
        if config.rnaseq.studies:
            cards.append(
                DataCard(
                    name=config.rnaseq.curated_button_label or "Curated Datasets",
                    description=(
                        f"{len(config.rnaseq.studies)} pre-loaded differential-expression "
                        "studies supplied with this instance, filterable by "
                        + (", ".join(t.name for t in config.rnaseq.tags) or "study")
                        + ". Genes passing your chosen thresholds can be sent straight to "
                        "the enrichment page."
                    ),
                )
            )
        page.sections.append(
            DataSourceSection(title="RNA-Seq Datasets", intro="", cards=cards)
        )

    return page


# ─────────────────────────────────────────────────────────────────────────
# FAQ
# ─────────────────────────────────────────────────────────────────────────

def default_faq_page(config: FetaBuilderConfig) -> FaqPage:
    """Build the default FAQ from the config — the same questions the
    reference maize instance answers, with this instance's organism,
    genotypes, statistics defaults and enabled features filled in."""
    app = config.organism.app_title or "FETA"
    organism = config.organism.display_name or "this organism"
    genotype_ids = [g.id for g in config.genotypes]
    ref = next((g.id for g in config.genotypes if g.is_reference), genotype_ids[0] if genotype_ids else "")
    multi = len(genotype_ids) > 1
    type_labels = [et.label for et in config.enrichment_types]
    types_prose = ", ".join(type_labels[:-1]) + (" and " + type_labels[-1] if len(type_labels) > 1 else "")
    correction = (
        "Benjamini-Hochberg FDR"
        if config.stats.default_correction.startswith("benjamini")
        else "Bonferroni"
    )

    general = FaqSection(
        title="General",
        items=[
            FaqItem(
                question=f"What is {app}?",
                answer=(
                    f"<p>{app} is a functional enrichment tool for <em>{organism}</em>. Give it a "
                    "list of gene models and it tests whether any annotation category "
                    f"({types_prose or 'GO terms, pathways, protein domains'}) is statistically "
                    "over- or under-represented in that list relative to a background gene "
                    "set.</p>"
                ),
                open_by_default=True,
            ),
            FaqItem(
                question="How do I cite this tool?",
                answer=(
                    f"<p>{config.organism.citation}</p>"
                    if config.organism.citation
                    else "<p>Please cite this instance by its URL, and cite the individual "
                         "annotation resources you used — each one's reference is listed on "
                         "the Data Sources page.</p>"
                ),
            ),
        ],
    )
    if multi:
        general.items.insert(
            1,
            FaqItem(
                question="Which genotypes are supported?",
                answer=(
                    "<p>" + ", ".join(genotype_ids) + f", with <strong>{ref}</strong> as the "
                    "reference. The genotype is detected automatically from the gene model ID "
                    "prefix in your list.</p>"
                ),
            ),
        )

    setup = FaqSection(
        title="Input & Setup",
        items=[
            FaqItem(
                question="What format should my gene list be in?",
                answer=(
                    "<p>One gene model ID per line, pasted into the box or uploaded as a plain "
                    "text file. IDs should match the naming convention used by this instance's "
                    "annotations"
                    + (
                        f" (e.g. the <code>{config.genotypes[0].id_prefix}</code> prefix for "
                        f"{config.genotypes[0].id})."
                        if config.genotypes and config.genotypes[0].id_prefix
                        else "."
                    )
                    + "</p>"
                ),
            ),
            FaqItem(
                question="What is the background gene set?",
                answer=(
                    "<p>By default, every gene in the genotype's annotation set. Enrichment is "
                    "always relative to that background, so a term is 'enriched' only in "
                    "comparison to how often it occurs genome-wide.</p>"
                ),
            ),
            FaqItem(
                question="Some of my genes weren't recognised. Why?",
                answer=(
                    "<p>An ID is dropped if it isn't present in the chosen genotype's annotation "
                    "set — usually a different genotype's prefix, a transcript-level suffix, or "
                    "a gene model retired in the assembly version used here. The count of "
                    "matched and unmatched IDs is reported with your results.</p>"
                ),
            ),
        ],
    )

    statistics = FaqSection(
        title="Statistics",
        items=[
            FaqItem(
                question="Which test is used?",
                answer=(
                    "<p>Fisher's Exact Test on a 2&times;2 contingency table: genes in your list "
                    "with and without the term, against background genes with and without the "
                    "term. Both tails are reported, so you can look at over- and "
                    "under-representation.</p>"
                ),
            ),
            FaqItem(
                question="How is multiple testing handled?",
                answer=(
                    f"<p>{correction} correction is applied by default, at a cutoff of "
                    f"{config.stats.default_pvalue_cutoff}."
                    + (
                        " You can switch between Benjamini-Hochberg and Bonferroni on the "
                        "enrichment page."
                        if config.stats.allow_bonferroni and config.stats.allow_benjamini_hochberg
                        else ""
                    )
                    + "</p>"
                ),
            ),
            FaqItem(
                question="What do over- and under-enrichment mean?",
                answer=(
                    "<p>Over-enriched terms occur in your gene list more often than the "
                    "background rate would predict; under-enriched terms occur less often. "
                    "Every chart has a toggle between the two.</p>"
                ),
            ),
        ],
    )

    sections = [general, setup, statistics]

    if config.rnaseq.enabled:
        rna_items = [
            FaqItem(
                question="Can I use my own differential expression results?",
                answer=(
                    "<p>Yes. Upload an edgeR, DESeq2 or similar output table on the RNA-Seq "
                    "page and tell it which columns hold the gene ID, log fold-change and "
                    "significance value.</p>"
                ),
            ),
            FaqItem(
                question="Can I send differentially expressed genes straight to enrichment?",
                answer=(
                    "<p>Yes. After drawing a volcano plot, use the extract panel to send "
                    "up-regulated, down-regulated or all significant genes to the enrichment "
                    "page in one click.</p>"
                ),
            ),
        ]
        if config.rnaseq.studies:
            rna_items.insert(
                0,
                FaqItem(
                    question="What curated studies are available?",
                    answer=(
                        f"<p>{len(config.rnaseq.studies)} pre-loaded studies, browsable under "
                        f"<strong>{config.rnaseq.curated_button_label or 'Curated Datasets'}</strong> "
                        "on the RNA-Seq page. See the Data Sources page for where they came "
                        "from.</p>"
                    ),
                ),
            )
        sections.append(FaqSection(title="RNA-Seq Analysis", items=rna_items))

    sections.append(
        FaqSection(
            title="Results & Downloads",
            items=[
                FaqItem(
                    question="What can I download?",
                    answer=(
                        "<p>Every results table downloads as TSV, and every chart as PNG or "
                        "SVG — the SVG is vector, so it can be edited in Illustrator or "
                        "Inkscape for a figure.</p>"
                    ),
                ),
                FaqItem(
                    question="What do the charts show?",
                    answer=(
                        "<p>A bar chart of the most significant terms, a dot plot showing fold "
                        "enrichment against significance with point size for gene count, and a "
                        "term-gene network linking each enriched term to the genes from your "
                        "list that carry it.</p>"
                    ),
                ),
                FaqItem(
                    question="Where do the annotations come from?",
                    answer=(
                        '<p>See the <a href="/data-sources">Data Sources</a> page for every '
                        "annotation set in this instance, what it covers and how to cite "
                        "it.</p>"
                    ),
                ),
            ],
        )
    )

    return FaqPage(
        intro="",
        sections=sections,
    )