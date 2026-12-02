"""
Small file-sniffing helpers used by both the wizard and the CLI to
validate a user's annotation/background files against FETABuilder's
schema *before* generating an app around them. FETA's core assumption is
that every ontology TSV has at least GENE_MODEL, LABEL, NAME columns
(GENE_MODEL may be semicolon-delimited); this module checks that
assumption against a small sample rather than the whole file, so
validation stays fast even on large genome-wide annotation tables.
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from .schema import REQUIRED_ONTOLOGY_COLUMNS


@dataclass
class SampleReport:
    path: str
    exists: bool
    delimiter_used: str = "\t"
    columns: list[str] = field(default_factory=list)
    n_rows_sampled: int = 0
    missing_required_columns: list[str] = field(default_factory=list)
    semicolon_gene_models_detected: bool = False
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    sample_rows: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.exists and not self.errors and not self.missing_required_columns


def _sniff_delimiter(path: str, default: str = "\t") -> str:
    """Guess the field delimiter from the first non-empty line."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            first_line = fh.readline()
        try:
            dialect = csv.Sniffer().sniff(first_line, delimiters="\t,;|")
            return dialect.delimiter
        except csv.Error:
            return default
    except (FileNotFoundError, OSError):
        return default


def _resolve_role_column(role: str, columns: list[str], column_map: dict[str, str] | None) -> str | None:
    """Return the actual column name in `columns` that satisfies `role`,
    either because `role` is present verbatim or because `column_map`
    (canonical role -> actual header text) points it at one that is."""
    if role in columns:
        return role
    mapped = (column_map or {}).get(role)
    return mapped if mapped in columns else None


def sample_tsv(
    path: str,
    delimiter: str | None = None,
    n_rows: int = 25,
    column_map: dict[str, str] | None = None,
) -> SampleReport:
    """Read a small sample of an annotation TSV and check it against FETA's
    required-column contract (GENE_MODEL, LABEL, NAME).

    `column_map`, if supplied, maps a canonical role name to the file's
    actual header text (e.g. {"GENE_MODEL": "GeneID"}) — built by the
    column-mapper widget when the raw headers don't already match. A role
    satisfied via column_map is treated the same as a directly-matching
    header for validation purposes.

    Does not raise on a missing file / bad format — all problems come back
    as `errors`/`warnings` on the returned SampleReport so the wizard can
    surface them inline next to the offending form field, and the CLI can
    print them and exit non-zero.
    """
    report = SampleReport(path=path, exists=os.path.isfile(path))
    if not report.exists:
        report.errors.append(f"File not found: {path}")
        return report

    delim = delimiter or _sniff_delimiter(path)
    report.delimiter_used = delim

    try:
        df = pd.read_csv(path, sep=delim, nrows=n_rows, dtype=str, keep_default_na=False)
    except Exception as e:
        report.errors.append(f"Could not parse '{path}' with delimiter {delim!r}: {e}")
        return report

    report.columns = list(df.columns)
    report.n_rows_sampled = len(df)
    # Populate sample_rows off the raw, as-found columns regardless of
    # whether they match the required GENE_MODEL/LABEL/NAME names — the
    # column-mapper widget needs a preview row keyed by the *actual*
    # header text so a user can tell "Column1" apart from "Column2".
    report.sample_rows = df.head(5).to_dict(orient="records")

    resolved = {role: _resolve_role_column(role, report.columns, column_map) for role in REQUIRED_ONTOLOGY_COLUMNS}
    missing = [role for role, col in resolved.items() if col is None]
    report.missing_required_columns = missing
    if missing:
        report.errors.append(
            f"Missing required column(s) {missing} in {path}. "
            f"Found columns: {report.columns}."
        )
        return report

    gene_model_col, label_col, name_col = resolved["GENE_MODEL"], resolved["LABEL"], resolved["NAME"]
    if report.n_rows_sampled == 0:
        report.warnings.append(f"{path} has a header but no data rows in the sample.")
    else:
        if df[gene_model_col].astype(str).str.contains(";").any():
            report.semicolon_gene_models_detected = True

        for col in (label_col, name_col):
            if df[col].isna().all() or (df[col].astype(str).str.strip() == "").all():
                report.warnings.append(f"Column '{col}' is empty in the sampled rows of {path}.")

    return report


def sample_score_file(
    path: str,
    score_column: str = "SCORE",
    delimiter: str | None = None,
    n_rows: int = 25,
    column_map: dict[str, str] | None = None,
) -> SampleReport:
    """Validate a continuous-score analytics file (PSAURON-style): needs
    GENE_MODEL + the configured score column, numeric. `column_map` maps
    canonical role ("GENE_MODEL"/"SCORE") to actual header text, same
    convention as `sample_tsv`."""
    report = SampleReport(path=path, exists=os.path.isfile(path))
    if not report.exists:
        report.errors.append(f"File not found: {path}")
        return report

    delim = delimiter or _sniff_delimiter(path)
    report.delimiter_used = delim
    try:
        df = pd.read_csv(path, sep=delim, nrows=n_rows)
    except Exception as e:
        report.errors.append(f"Could not parse '{path}' with delimiter {delim!r}: {e}")
        return report

    report.columns = list(df.columns)
    report.n_rows_sampled = len(df)
    report.sample_rows = df.head(5).to_dict(orient="records")

    # SCORE's canonical name is whatever the user configured as their score
    # column (score_column, e.g. "SCORE" or "psauron_score") — check it
    # directly first, then fall back to column_map["SCORE"] if supplied.
    score_col_resolved = score_column if score_column in report.columns else (column_map or {}).get("SCORE")
    if score_col_resolved not in report.columns:
        score_col_resolved = None
    resolved = {
        "GENE_MODEL": _resolve_role_column("GENE_MODEL", report.columns, column_map),
        "SCORE": score_col_resolved,
    }
    missing = [role for role, col in resolved.items() if col is None]
    report.missing_required_columns = missing
    if missing:
        report.errors.append(f"Missing required column(s) {missing} in {path}. Found: {report.columns}.")
        return report

    score_col = resolved["SCORE"]
    if report.n_rows_sampled and not pd.api.types.is_numeric_dtype(df[score_col]):
        try:
            pd.to_numeric(df[score_col])
        except Exception:
            report.errors.append(f"Score column '{score_col}' in {path} is not numeric.")

    return report


def sample_de_file(
    path: str,
    gene_id_column: str = "GENE_MODEL",
    logfc_column: str = "logFC",
    fdr_column: str = "FDR",
    delimiter: str | None = None,
    n_rows: int = 5,
) -> SampleReport:
    """Validate one curated differential-expression study file (an EdgeR /
    DESeq2-style table) against the column names configured for this
    instance's curated studies.

    Powers the RNA-Seq step's "Load Studies" check, so it answers two
    questions per file: does it parse at all, and does it carry the gene
    ID / log fold-change / significance columns the generated app will
    look for. `sample_rows` gives the caller a real example value per
    column to show on the study card, which is usually how a user spots
    that they pointed at a counts matrix instead of a DE table.
    """
    report = SampleReport(path=path, exists=os.path.isfile(path))
    if not report.exists:
        report.errors.append(f"File not found: {path}")
        return report

    delim = delimiter or _sniff_delimiter(path)
    report.delimiter_used = delim
    try:
        df = pd.read_csv(path, sep=delim, nrows=n_rows)
    except Exception as e:
        report.errors.append(f"Could not parse with delimiter {delim!r}: {e}")
        return report

    report.columns = [str(c) for c in df.columns]
    report.n_rows_sampled = len(df)
    report.sample_rows = df.head(3).to_dict(orient="records")

    expected = {
        "gene_id": gene_id_column,
        "logfc": logfc_column,
        "fdr": fdr_column,
    }
    missing = [col for col in expected.values() if col and col not in report.columns]
    report.missing_required_columns = missing
    if missing:
        report.errors.append(
            f"Missing column(s) {', '.join(missing)} — this file has: "
            f"{', '.join(report.columns[:12])}"
            + (" …" if len(report.columns) > 12 else "")
        )
        return report

    if not report.n_rows_sampled:
        report.warnings.append("File has a header but no data rows.")
        return report

    for role, col in expected.items():
        if role == "gene_id" or not col:
            continue
        try:
            pd.to_numeric(df[col])
        except Exception:
            report.warnings.append(f"Column '{col}' is not numeric — the volcano plot needs numbers.")

    return report


def sample_strata_file(
    path: str,
    delimiter: str | None = None,
    n_rows: int = 25,
    column_map: dict[str, str] | None = None,
) -> SampleReport:
    """Validate a categorical-strata analytics file (Phylostratr-style):
    needs GENE_MODEL, LABEL (numeric-coercible ordinal), NAME."""
    report = sample_tsv(path, delimiter=delimiter, n_rows=n_rows, column_map=column_map)
    if not report.ok:
        return report
    return report


@dataclass
class FileCheckResult:
    """Result of a lightweight, warn-only check on one file-path field.

    Unlike `sample_tsv`/`sample_score_file` (which treat a missing required
    column as a hard error, since those feed the actual enrichment math),
    this check is purely advisory: it never blocks the wizard from
    proceeding. A missing file or a header mismatch each produce a single
    human-readable warning string; if headers don't match, FETABuilder
    just assumes the column order the user described is correct.
    """
    path: str
    exists: bool
    columns: list[str] = field(default_factory=list)
    sample_row: list[str] = field(default_factory=list)
    warning: Optional[str] = None
    # True when the file exists, has a header, but one or more of the
    # `expected_headers` roles isn't satisfied even after applying a
    # supplied `column_map` — signals the caller that the column-mapper
    # widget should be offered rather than just a warning string.
    needs_mapping: bool = False
    missing_roles: list[str] = field(default_factory=list)


def check_path(
    path: str,
    expected_headers: Optional[list[str]] = None,
    delimiter: Optional[str] = None,
    column_map: Optional[dict[str, str]] = None,
) -> FileCheckResult:
    """Warn-only existence + header check for any file-path field in the
    wizard (gene model files, background lists, ontology/analytics source
    files, RNA-seq studies files, a logo path, ...).

    - Missing file -> warning "Warning: File not found at <path>".
    - File exists but (for a tabular file) doesn't have all of
      `expected_headers` -> warning "Warning: File missing headers
      [HEADER, HEADER, ...]." — this is informational only; FETABuilder
      assumes the existing column order is correct and does not block on it.
    """
    if not path:
        return FileCheckResult(path=path, exists=False, warning=None)

    if not os.path.isfile(path):
        if os.path.isdir(path):
            # A folder is almost always a half-typed path, not a mistake
            # worth a bare "not found" — say what's actually missing.
            return FileCheckResult(
                path=path,
                exists=False,
                warning=f"Warning: {path} is a folder, not a file — add the filename to the end of the path.",
            )
        return FileCheckResult(path=path, exists=False, warning=f"Warning: File not found at {path}")

    result = FileCheckResult(path=path, exists=True)
    if not expected_headers:
        return result

    try:
        delim = delimiter or _sniff_delimiter(path)
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            header_line = fh.readline().rstrip("\n").rstrip("\r")
            sample_line = fh.readline().rstrip("\n").rstrip("\r")
        columns = [c.strip() for c in header_line.split(delim)]
        result.columns = columns
        if sample_line:
            result.sample_row = [c.strip() for c in sample_line.split(delim)]

        column_map = column_map or {}
        # A role is satisfied either because the canonical name is already
        # present as-is, or because column_map explicitly points it at one
        # of the file's real columns.
        missing = [
            role for role in expected_headers
            if role not in columns and column_map.get(role) not in columns
        ]
        if missing:
            result.missing_roles = missing
            result.needs_mapping = True
            result.warning = (
                f"Warning: File missing headers [{', '.join(missing)}] and no column mapping resolves them."
            )
    except OSError as e:
        result.warning = f"Warning: Could not read {path}: {e}"
    return result


def sample_genotypes_table(path: str, delimiter: str = "\t") -> SampleReport:
    """Validate a genotypes.txt-style PREFIX -> GENOTYPE mapping table."""
    report = SampleReport(path=path, exists=os.path.isfile(path))
    if not report.exists:
        report.errors.append(f"File not found: {path}")
        return report
    try:
        df = pd.read_csv(path, sep=delimiter, dtype=str)
    except Exception as e:
        report.errors.append(f"Could not parse '{path}': {e}")
        return report
    report.columns = list(df.columns)
    report.n_rows_sampled = len(df)
    report.sample_rows = df.head(10).to_dict(orient="records")
    missing = [c for c in ("PREFIX", "GENOTYPE") if c not in df.columns]
    report.missing_required_columns = missing
    if missing:
        report.errors.append(f"Missing required column(s) {missing} in {path}. Found: {report.columns}.")
    return report
