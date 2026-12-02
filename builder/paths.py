"""Single source of truth for turning a path the user typed into a real file.

Every place that looks for a source file goes through this module: the
wizard's per-field check, "Verify files", the genotypes.txt import, the
Review page and the build itself. A file reported as found is therefore the
exact file the build copies, and a path that cannot be used is reported
before anything is written, with its full absolute path.

Rules, in one place:
  * The source data folder is expanded (`~`), made absolute against the
    directory FETABuilder was launched from, and `.`/`..` are collapsed.
  * A gene model file with a bare name lives in `<source>/<genotype id>/`;
    one containing a `/` is shared and lives at `<source>/<that path>`.
  * Annotation, score and strata file patterns are resolved against
    `<source>/` directly. No genotype folder is added; put one in the
    pattern with `{genotype}` if you keep files in per-genotype folders.
  * Those patterns must stay inside the source folder: an absolute path or
    one that climbs out with `..` cannot be placed in the generated app.
  * RNA-seq paths and the logo are accepted as typed (absolute, `~`, or
    relative to the launch directory) if they exist, else under `<source>/`.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

from builder import introspect
from builder.schema import resolve_file_pattern_tokens

# ── statuses ────────────────────────────────────────────────────────────
OK = "ok"
MISSING = "missing"          # nothing at that path
FOLDER = "folder"            # a folder where a file is expected
UNREADABLE = "unreadable"    # exists but cannot be opened
OUTSIDE = "outside"          # pattern is absolute or climbs out of the source folder
BAD_PATTERN = "bad_pattern"  # contains an unknown {placeholder}
HEADERS = "headers"          # file found, but expected columns are missing (warning only)

BLOCKING = {MISSING, FOLDER, UNREADABLE, OUTSIDE, BAD_PATTERN}

STATUS_TEXT = {
    MISSING: "not found",
    FOLDER: "is a folder, not a file",
    UNREADABLE: "could not be read",
    OUTSIDE: "is outside the source data folder (patterns must be relative to it)",
    BAD_PATTERN: "has an unknown {placeholder}",
    HEADERS: "is missing expected columns",
}

GENE_MODEL_SHARED_SEP = "/"


class PatternError(ValueError):
    """A file pattern uses a {placeholder} that FETABuilder does not know."""


class SourceFilesError(ValueError):
    """Raised before anything is written when referenced source files cannot be used."""

    def __init__(self, report: "PreflightReport"):
        self.report = report
        super().__init__(report.format())


# ── resolving ───────────────────────────────────────────────────────────
def absolute_path(value) -> Optional[Path]:
    """`value` expanded (`~`), made absolute and normalised, or None if blank."""
    text = str(value if value is not None else "").strip()
    if not text:
        return None
    return Path(os.path.abspath(os.path.expanduser(text)))


def resolve_gene_model(root: Path, genotype_id: str, gene_model_file: str) -> Path:
    """Where a genotype's gene model file lives under the source folder."""
    name = gene_model_file or f"{genotype_id}.tsv"
    if GENE_MODEL_SHARED_SEP in name:
        return root / name
    return root / genotype_id / name


def pattern_name(pattern: str, genotype_id: str, id_prefix: str) -> str:
    """A file pattern with its {placeholders} filled in for one genotype."""
    try:
        return resolve_file_pattern_tokens(pattern, genotype_id, id_prefix)
    except (KeyError, IndexError, ValueError) as e:
        raise PatternError(f"{pattern!r}: unknown placeholder {e}") from e


def resolve_pattern_file(root: Path, pattern: str, genotype_id: str, id_prefix: str) -> Path:
    """Where one genotype's annotation/score/strata file lives under the source folder."""
    return root / pattern_name(pattern, genotype_id, id_prefix)


def resolve_loose(value: str, root: Optional[Path]) -> Optional[Path]:
    """An RNA-seq path: as typed if it exists, else under the source folder.

    Returns the first existing candidate. If neither exists, returns the
    source-folder candidate (or the as-typed path with no source folder) so
    a message can show where it looked.
    """
    typed = absolute_path(value)
    if typed is None:
        return None
    if typed.exists():
        return typed
    if root is not None:
        return root / str(value).strip()
    return typed


def escapes_root(name: str) -> bool:
    if os.path.isabs(name) or name.startswith("~"):
        return True
    norm = os.path.normpath(name)
    return norm == ".." or norm.startswith(".." + os.sep)


def _delimiter(raw) -> str:
    return {"\\t": "\t"}.get(raw, raw) or "\t"


# ── what the build will look for ────────────────────────────────────────
@dataclass
class SourceFile:
    kind: str                 # gene_model | ontology_source | analytics_score | analytics_strata
                              # | rnaseq_data | rnaseq_studies | rnaseq_study | logo
    owner: str                # human label, e.g. "Gene Ontology"
    genotype: str             # genotype id, or "" when not per-genotype
    spec: str                 # what the user typed
    path: Path                # fully resolved, absolute
    expected_headers: tuple = ()
    column_map: dict = field(default_factory=dict)
    delimiter: Optional[str] = None
    is_dir: bool = False
    status: str = OK
    detail: str = ""

    @property
    def blocking(self) -> bool:
        return self.status in BLOCKING


def _flag(sf: SourceFile, status: str, detail: str = "") -> SourceFile:
    sf.status, sf.detail = status, detail
    return sf


def _pattern_file(root: Path, *, kind: str, owner: str, genotype: str, prefix: str,
                  pattern: str, headers: tuple, column_map: dict, delimiter: Optional[str]) -> SourceFile:
    sf = SourceFile(kind=kind, owner=owner, genotype=genotype, spec=pattern, path=root / pattern,
                    expected_headers=headers, column_map=column_map, delimiter=delimiter)
    try:
        name = pattern_name(pattern, genotype, prefix)
    except PatternError as e:
        return _flag(sf, BAD_PATTERN, str(e))
    sf.path = root / name
    if escapes_root(name):
        return _flag(sf, OUTSIDE, f"resolves to {name}")
    return sf


def collect_source_files(config, root: Optional[Path]) -> list[SourceFile]:
    """Every file the build will look for, each with its fully resolved path.

    Files located relative to the source folder are only listed when a
    source folder was given: with none, an empty scaffold is intended.
    """
    out: list[SourceFile] = []
    genotypes = list(config.genotypes)

    if root is not None:
        for g in genotypes:
            sf = SourceFile(kind="gene_model", owner="Gene model list", genotype=g.id,
                            spec=g.resolved_gene_model_file,
                            path=resolve_gene_model(root, g.id, g.gene_model_file),
                            expected_headers=())
            if escapes_root(g.resolved_gene_model_file):
                _flag(sf, OUTSIDE, f"resolves to {g.resolved_gene_model_file}")
            out.append(sf)

        for s in config.ontology_sources:
            for g in genotypes:
                if s.applies_to(g.id):
                    out.append(_pattern_file(
                        root, kind="ontology_source", owner=s.label or s.key, genotype=g.id,
                        prefix=g.id_prefix, pattern=s.file_pattern,
                        headers=("GENE_MODEL", "LABEL", "NAME"),
                        column_map=dict(s.column_map or {}), delimiter=_delimiter(s.delimiter)))

        for m in config.analytics_modules:
            if not m.enabled:
                continue
            if m.kind == "continuous_score":
                headers = ("GENE_MODEL", "SCORE")
                cmap = dict(m.column_map or {})
                cmap.setdefault("SCORE", m.score_column or "SCORE")
            else:
                headers = ("GENE_MODEL", "LABEL", "NAME")
                cmap = dict(m.column_map or {})
            for g in genotypes:
                if m.applies_to(g.id):
                    out.append(_pattern_file(
                        root, kind=f"analytics_{'score' if m.kind == 'continuous_score' else 'strata'}",
                        owner=m.label, genotype=g.id, prefix=g.id_prefix, pattern=m.file_pattern,
                        headers=headers, column_map=cmap, delimiter=None))

    r = config.rnaseq
    if r.enabled:
        data_dir = None
        if r.data_dir.strip():
            data_dir = resolve_loose(r.data_dir, root)
            out.append(SourceFile(kind="rnaseq_data", owner="Curated RNA-seq folder", genotype="",
                                  spec=r.data_dir, path=data_dir, is_dir=True))
        if r.studies_file.strip() and not r.studies:
            out.append(SourceFile(kind="rnaseq_studies", owner="Curated-studies mapping file",
                                  genotype="", spec=r.studies_file,
                                  path=resolve_loose(r.studies_file, root)))
        if data_dir is not None:
            for st in r.studies:
                out.append(SourceFile(kind="rnaseq_study", owner="Curated RNA-seq study", genotype="",
                                      spec=st.filename, path=data_dir / Path(st.filename).name))

    logo = (config.organism.logo_path or "").strip()
    if logo:
        out.append(SourceFile(kind="logo", owner="Logo image", genotype="", spec=logo,
                              path=absolute_path(logo)))
    return out


def check_source_file(sf: SourceFile) -> SourceFile:
    """Fill in `status`/`detail` for one file by looking at the disk."""
    if sf.status != OK:
        return sf
    p = sf.path
    if sf.is_dir:
        if not p.is_dir():
            return _flag(sf, MISSING, "exists but is a file, not a folder" if p.exists() else "")
        return sf
    res = introspect.check_path(
        str(p), expected_headers=list(sf.expected_headers) or None,
        delimiter=sf.delimiter, column_map=sf.column_map or None)
    if not res.exists:
        return _flag(sf, FOLDER if p.is_dir() else MISSING)
    if res.warning and "Could not read" in res.warning:
        return _flag(sf, UNREADABLE, res.warning)
    if res.needs_mapping:
        return _flag(sf, HEADERS, ", ".join(res.missing_roles))
    return sf


# ── report ──────────────────────────────────────────────────────────────
@dataclass
class PreflightReport:
    root: Optional[Path]
    files: list[SourceFile]

    @property
    def blocking(self) -> list[SourceFile]:
        return [f for f in self.files if f.blocking]

    @property
    def header_warnings(self) -> list[SourceFile]:
        return [f for f in self.files if f.status == HEADERS]

    @property
    def ok(self) -> bool:
        return not self.blocking

    def groups(self, examples: int = 3) -> list[dict]:
        """Problems grouped by file type, with a few full paths each."""
        by: dict[tuple, list[SourceFile]] = {}
        total: dict[tuple, int] = {}
        for f in self.files:
            total[(f.kind, f.owner)] = total.get((f.kind, f.owner), 0) + 1
        for f in self.blocking:
            by.setdefault((f.kind, f.owner), []).append(f)
        rows = []
        for key, bad in by.items():
            rows.append({
                "owner": key[1], "kind": key[0], "total": total[key], "bad": len(bad),
                "reason": STATUS_TEXT[bad[0].status] if len({b.status for b in bad}) == 1 else "has problems",
                "examples": [str(b.path) for b in bad[:examples]],
                "more": max(0, len(bad) - examples),
            })
        return rows

    def format(self, examples: int = 3) -> str:
        n_bad, n = len(self.blocking), len(self.files)
        where = f" (source data folder: {self.root})" if self.root else ""
        lines = [f"{n_bad} of {n} source file(s) could not be used{where}:"]
        for g in self.groups(examples):
            lines.append(f"  - {g['owner']}: {g['bad']} of {g['total']} {g['reason']}")
            lines += [f"      {p}" for p in g["examples"]]
            if g["more"]:
                lines.append(f"      ... and {g['more']} more")
        return "\n".join(lines)


def preflight(config, root: Optional[Path]) -> PreflightReport:
    """Resolve and check every source file the build will look for."""
    files = [check_source_file(f) for f in collect_source_files(config, root)]
    return PreflightReport(root=root, files=files)


def check_gene_models(root: Optional[Path], genotypes: Iterable) -> PreflightReport:
    """Check only the gene model files, e.g. right after a genotypes.txt import."""
    files: list[SourceFile] = []
    if root is not None:
        for g in genotypes:
            sf = SourceFile(kind="gene_model", owner="Gene model list", genotype=g.id,
                            spec=g.resolved_gene_model_file,
                            path=resolve_gene_model(root, g.id, g.gene_model_file))
            if escapes_root(g.resolved_gene_model_file):
                _flag(sf, OUTSIDE, f"resolves to {g.resolved_gene_model_file}")
            files.append(check_source_file(sf))
    return PreflightReport(root=root, files=files)
