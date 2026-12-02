#!/usr/bin/env python
"""
FETABuilder headless CLI — generate a standalone FETA instance from a YAML
config without going through the wizard. Useful for scripted, reproducible
builds (CI, a lab's build-from-scratch Makefile target, or just rerunning a
build after tweaking one config value).

Usage:

    python cli.py init config.yaml
        Write a starter config.yaml with every field present and commented,
        for you to fill in by hand.

    python cli.py validate config.yaml [--data /path/to/data]
        Check a config for internal consistency without generating
        anything. With --data, also resolve every source file to its full
        path and check it exists. Exits non-zero if anything is wrong.

    python cli.py generate config.yaml --output /path/to/app [--data /path/to/data] [--force] [--allow-missing]
        Generate a standalone FETA app from config.yaml into --output.
        --data, if given, is copied into the generated app's data/
        (same convention as the wizard's "source data folder"). Every file
        the config refers to is resolved and checked first; if any cannot
        be found, nothing is written unless --allow-missing is given.
        --force overwrites --output if it already exists.

Every command that touches a config also accepts `--data` for sampling real
example gene IDs at generation time; it is optional everywhere else.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from builder import paths
from builder.codegen import generate
from builder.schema import (
    AnalyticsModule,
    FetaBuilderConfig,
    Genotype,
    OntologySource,
    OrganismConfig,
)

STARTER_CONFIG_TEMPLATE = """\
# FETABuilder config — see the FETABuilder README for the full field
# reference. Fields left commented out use their default value.

organism:
  display_name: "Your Species name"       # required, e.g. "Sorghum bicolor"
  common_name: ""                          # e.g. "sorghum"
  app_title: "FETA"                        # shown in nav bar / browser tab
  citation: ""                             # optional citation banner text
  logo_path: null                          # optional path to a logo image

genotypes:
  # One entry per genotype/accession/background. Exactly one needs
  # is_reference: true. id_prefix is the substring FETABuilder uses to
  # auto-detect this genotype from a pasted gene ID.
  - id: "REF"
    id_prefix: "REF"
    is_reference: true
    gene_model_file: "REF.tsv"             # defaults to "<id>.tsv" if blank

enrichment_types:
  # One entry per checkbox on the generated app's enrichment page (e.g.
  # "GO Terms", "Pathways", "Protein Domains"). Every ontology source below
  # must set its "category" to one of these names' slugified key.
  - name: "GO Terms"

ontology_sources:
  # One entry per functional-annotation source (GO, KEGG, Pfam, custom...).
  # file_pattern is relative to the source data folder itself (the --data
  # folder), NOT to a genotype's own folder; to nest by genotype, write the
  # folder into the pattern, e.g. "{genotype}/{prefix}_go.tsv". Placeholders:
  # {genotype} (long genotype id; alias {genome}) and {prefix} (short
  # id_prefix; alias {id}). Every file needs at least GENE_MODEL, LABEL, NAME.
  - key: "go"
    label: "Gene Ontology"
    file_pattern: "{genotype}_go.tsv"
    delimiter: "\\t"
    genotypes: []                          # empty = applies to all genotypes
    category: "go_terms"                   # must match an enrichment_types entry's slugified key
    notes: ""

rnaseq:
  enabled: false
  data_dir: "data/rnaseq"
  studies_file: "data/rnaseq_studies.txt"
  gene_id_column: "GENE_MODEL"
  logfc_column: "logFC"
  fdr_column: "FDR"

analytics_modules: []
  # Uncomment to add PSAURON-style / Phylostratr-style tabs:
  # - kind: "continuous_score"
  #   label: "PSAURON Classification"
  #   file_pattern: "{genotype}_score.tsv"
  #   score_column: "SCORE"
  #   enabled: true
  # - kind: "categorical_strata"
  #   label: "Phylostratr Classification"
  #   file_pattern: "{genotype}_strata.tsv"
  #   enabled: true

stats:
  default_correction: "benjamini-hochberg"  # or "bonferroni"
  default_pvalue_cutoff: 0.05
  allow_bonferroni: true
  allow_benjamini_hochberg: true

api:
  # The generated app's read-only /api/v1 surface and its /api docs page.
  enabled: true
  # Per-IP rate limiting on the compute-heavy routes. Adds flask-limiter to
  # the generated app's requirements; set false to drop both.
  rate_limit_enabled: true
  enrichment_rate_limit: "10 per minute"
  background_rate_limit: "20 per minute"
  analytics_rate_limit: "20 per minute"
  # How long GET /api/v1/jobs/<id> can still return a finished job.
  job_result_ttl_hours: 24
  # How long an abandoned job may sit in the in-memory job table.
  job_ttl_hours: 2
  # Request-body ceiling (413 beyond this) and concurrent-job cap. These
  # apply whether or not the API itself is enabled.
  max_upload_mb: 32
  max_job_workers: 4

data_dir: "data"
output_app_name: "feta"
"""


def load_config(path: str) -> FetaBuilderConfig:
    with open(path) as f:
        raw = yaml.safe_load(f)
    if not raw:
        raise ValueError(f"{path} is empty or not valid YAML.")
    return FetaBuilderConfig.from_dict(raw)


def cmd_init(args: argparse.Namespace) -> int:
    out = Path(args.config)
    if out.exists() and not args.force:
        print(f"{out} already exists. Pass --force to overwrite.", file=sys.stderr)
        return 1
    out.write_text(STARTER_CONFIG_TEMPLATE)
    print(f"Wrote a starter config to {out}. Fill in your organism/genotype/ontology details, then run:")
    print(f"  python cli.py validate {out}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    try:
        config = load_config(args.config)
    except Exception as e:
        print(f"Could not load {args.config}: {e}", file=sys.stderr)
        return 1
    errors = config.validate()
    if errors:
        print(f"{args.config} is NOT valid:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print(f"{args.config} is valid: "
          f"{len(config.genotypes)} genotype(s), {len(config.ontology_sources)} ontology source(s).")

    if args.data:
        root = paths.absolute_path(args.data)
        if not root.is_dir():
            print(f"The data folder does not exist: {root}", file=sys.stderr)
            return 1
        report = paths.preflight(config, root)
        if report.blocking:
            print(report.format(), file=sys.stderr)
            return 1
        print(f"All {len(report.files)} source files were resolved under {root} and found.")
        if report.header_warnings:
            print(f"  note: {len(report.header_warnings)} file(s) lack some expected column names.")
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    try:
        config = load_config(args.config)
    except Exception as e:
        print(f"Could not load {args.config}: {e}", file=sys.stderr)
        return 1

    errors = config.validate()
    if errors:
        print(f"{args.config} is not valid — fix these before generating:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    try:
        result = generate(
            config,
            args.output,
            source_data_dir=args.data,
            force=args.force,
            dev_port=args.port,
            allow_missing=args.allow_missing,
        )
    except paths.SourceFilesError as e:
        print(f"Nothing was generated. {e}", file=sys.stderr)
        print("Fix the paths (they are relative to --data), or pass --allow-missing to "
              "generate anyway and add those files by hand.", file=sys.stderr)
        return 1
    except FileExistsError:
        print(f"{args.output} already exists. Pass --force to overwrite it.", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Generation failed: {e}", file=sys.stderr)
        return 1

    print(f"Generated {len(result.files_written)} files into {result.output_dir}")
    for w in result.warnings:
        print(f"  warning: {w}")
    print()
    print("Run it with:")
    print(f"  cd {result.output_dir}")
    print("  pip install -r requirements.txt")
    print("  python flask_render.py")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description="FETABuilder headless CLI — generate a standalone FETA instance from a YAML config.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Write a starter config.yaml")
    p_init.add_argument("config", help="Path to write the starter config to")
    p_init.add_argument("--force", action="store_true", help="Overwrite if it already exists")
    p_init.set_defaults(func=cmd_init)

    p_validate = sub.add_parser("validate", help="Check a config for internal consistency")
    p_validate.add_argument("config", help="Path to the YAML config to validate")
    p_validate.add_argument("--data", default=None, help="Also resolve and check every source file under this data folder")
    p_validate.set_defaults(func=cmd_validate)

    p_generate = sub.add_parser("generate", help="Generate a standalone FETA app from a config")
    p_generate.add_argument("config", help="Path to the YAML config")
    p_generate.add_argument("--output", required=True, help="Directory to generate the app into")
    p_generate.add_argument("--data", default=None, help="Path to a prepared data/ folder to copy in (optional)")
    p_generate.add_argument("--force", action="store_true", help="Overwrite --output if it already exists")
    p_generate.add_argument("--port", type=int, default=5000, help="Default dev-server port baked into the generated app (default: 5000)")
    p_generate.add_argument("--allow-missing", action="store_true", help="Generate even if some source files cannot be found (they are reported as warnings)")
    p_generate.set_defaults(func=cmd_generate)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
