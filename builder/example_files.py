"""Downloadable example files for each file-path field in the wizard.

Column conventions (GENE_MODEL/LABEL/NAME, tab-delimited, semicolon-joined
gene lists on a shared term) are taken directly from MaizeFETA's own
`data/` files — see e.g. `data/B73/entap_go_v5.tsv`, `data/B73/psauron_v5.tsv`,
`data/rnaseq_studies.txt`. Content is parameterized off the current wizard
state (delimiter, score column name, RNA-seq column names, a genotype
prefix) so the example matches what the user has already configured.
"""
from __future__ import annotations

from typing import Any

# One entry per file "kind" the wizard's dynamic file-check endpoint knows
# about (see builder_app.py:_FILE_KIND_HEADERS), plus rnaseq_de which has
# no wizard field of its own but is still a file type users need a
# template for once RNA-seq curation is enabled.
EXAMPLE_KINDS = [
    "gene_model",
    "ontology_source",
    "analytics_score",
    "analytics_strata",
    "rnaseq_studies",
    "rnaseq_de",
]


def _sample_ids(prefix: str, n: int = 5, width: int = 6) -> list[str]:
    prefix = prefix or "GENE"
    return [f"{prefix}{str(i).zfill(width)}" for i in range(1, n + 1)]


def build_example_file(kind: str, state: dict[str, Any]) -> tuple[str, str]:
    """Returns (filename, file_content) for the given kind, using the
    wizard's current in-progress config where relevant (delimiter, score
    column, genotype prefix) so the example matches the user's own setup.
    """
    genotypes = state.get("genotypes") or []
    ref_idx = state.get("reference_genotype_index", 0)
    ref = genotypes[ref_idx] if genotypes and ref_idx < len(genotypes) else {}
    prefix = (ref.get("id_prefix") or "GENE").strip() or "GENE"
    ids = _sample_ids(prefix)

    if kind == "gene_model":
        lines = ["GENE_MODEL"] + ids
        return ("example_gene_model.tsv", "\n".join(lines) + "\n")

    if kind == "ontology_source":
        sources = state.get("ontology_sources") or [{}]
        delim = sources[0].get("delimiter", "\t") or "\t"
        header = delim.join(["GENE_MODEL", "LABEL", "NAME"])
        rows = [
            header,
            delim.join([f"{ids[0]};{ids[1]};{ids[2]}", "GO:0009607", "response to biotic stimulus"]),
            delim.join([ids[3], "GO:0015979", "photosynthesis"]),
        ]
        return ("example_ontology_source.tsv", "\n".join(rows) + "\n")

    if kind == "analytics_score":
        modules = state.get("analytics_modules", {})
        score_col = (modules.get("continuous_score", {}) or {}).get("score_column", "SCORE") or "SCORE"
        header = "\t".join(["GENE_MODEL", score_col])
        rows = [header] + [f"{gid}\t{0.5 + 0.08 * i:.4f}" for i, gid in enumerate(ids)]
        return ("example_analytics_score.tsv", "\n".join(rows) + "\n")

    if kind == "analytics_strata":
        header = "\t".join(["GENE_MODEL", "LABEL", "NAME"])
        rows = [
            header,
            f"{ids[0]};{ids[1]}\t1\tCore genome",
            f"{ids[2]}\t2\tSpecies-specific",
            f"{ids[3]};{ids[4]}\t3\tGenus-specific",
        ]
        return ("example_analytics_strata.tsv", "\n".join(rows) + "\n")

    if kind == "rnaseq_studies":
        # One column per configured tag, in the user's own tag order — the
        # generated app builds its filter dropdowns from exactly these.
        # A tag can hold several values for one study, semicolon-joined.
        tag_names = [t.get("name", "").strip() for t in state.get("rnaseq", {}).get("tags", [])]
        tag_names = [t for t in tag_names if t]
        genotype_id = ref.get("id", "GENOTYPE")
        placeholders = {
            "genotype": genotype_id,
            "curation set": "Abiotic Stress",
            "tissue": "Leaf;Root",
            "condition": "Drought vs Control",
        }
        header = "\t".join(["Filename", "Display Name"] + tag_names)
        row = "\t".join(
            [f"{genotype_id.lower()}_drought_study.tsv", "Drought stress response"]
            + [placeholders.get(t.lower(), f"{t} value") for t in tag_names]
        )
        return ("example_rnaseq_studies.tsv", header + "\n" + row + "\n")

    if kind == "rnaseq_de":
        rnaseq = state.get("rnaseq", {})
        gene_col = rnaseq.get("gene_id_column", "GENE_MODEL") or "GENE_MODEL"
        lfc_col = rnaseq.get("logfc_column", "logFC") or "logFC"
        fdr_col = rnaseq.get("fdr_column", "FDR") or "FDR"
        header = "\t".join([gene_col, lfc_col, fdr_col])
        rows = [header] + [
            f"{ids[0]}\t1.79\t0.018",
            f"{ids[1]}\t-2.31\t0.004",
            f"{ids[2]}\t0.42\t0.610",
        ]
        return ("example_rnaseq_de.tsv", "\n".join(rows) + "\n")

    raise ValueError(f"Unknown example file kind: {kind!r}")