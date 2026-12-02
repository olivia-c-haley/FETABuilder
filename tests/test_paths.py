"""A file that passes a check must be the file the build uses.

Run from the FETABuilder folder:  python -m unittest discover -s tests -v
"""
import contextlib
import io
import itertools
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import builder_app  # noqa: E402
import cli  # noqa: E402
from builder import codegen, paths, wizard_state  # noqa: E402
from builder.schema import FetaBuilderConfig, Genotype  # noqa: E402

GO_HEADER = "GENE_MODEL\tLABEL\tNAME\n"


def write(path: Path, text: str = GO_HEADER + "G1\tGO:1\tx\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def make_config(gene_pattern="gene_lists/{prefix}_genes.txt", ont_pattern="annotations/{prefix}_go.tsv",
                extra=None):
    """Two genotypes whose id differs from their prefix, so {id} vs {genotype} matters."""
    d = {
        "organism": {"display_name": "Tox", "app_title": "ToxFETA"},
        "genotypes": [
            {"id": "Alpha_strain", "id_prefix": "ALP", "is_reference": True,
             "gene_model_file": gene_pattern.replace("{prefix}", "ALP")},
            {"id": "Beta_strain", "id_prefix": "BET",
             "gene_model_file": gene_pattern.replace("{prefix}", "BET")},
        ],
        "enrichment_types": [{"name": "GO Terms"}],
        "ontology_sources": [{"key": "go", "label": "Gene Ontology", "category": "go_terms",
                              "file_pattern": ont_pattern}],
    }
    d.update(extra or {})
    return FetaBuilderConfig.from_dict(d)


def populate(root: Path, gene=True, ont=True):
    for pre in ("ALP", "BET"):
        if gene:
            write(root / "gene_lists" / f"{pre}_genes.txt", "TRANSCRIPT\tGENE_MODEL\nt1\tG1\n")
        if ont:
            write(root / "annotations" / f"{pre}_go.tsv")


class TmpCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="feta_paths_")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.src = self.tmp / "src"
        self.src.mkdir()
        self.out = self.tmp / "app"


class ResolverRules(TmpCase):
    def test_blank_is_none(self):
        self.assertIsNone(paths.absolute_path(""))
        self.assertIsNone(paths.absolute_path("   "))
        self.assertIsNone(paths.absolute_path(None))

    def test_relative_becomes_absolute_and_dots_collapse(self):
        got = paths.absolute_path("./a/../b/c")
        self.assertTrue(got.is_absolute())
        self.assertEqual(got, Path(os.getcwd()) / "b" / "c")

    def test_tilde_is_expanded(self):
        got = paths.absolute_path("~/data")
        self.assertEqual(got, Path(os.path.expanduser("~")) / "data")

    def test_gene_model_bare_name_nests_under_genotype(self):
        self.assertEqual(paths.resolve_gene_model(self.src, "G", "x.tsv"), self.src / "G" / "x.tsv")
        self.assertEqual(paths.resolve_gene_model(self.src, "G", ""), self.src / "G" / "G.tsv")

    def test_gene_model_with_slash_is_shared_and_agrees_with_schema(self):
        self.assertEqual(paths.resolve_gene_model(self.src, "G", "lists/x.tsv"), self.src / "lists" / "x.tsv")
        for name in ["x.tsv", "lists/x.tsv", "", "a/b/c.tsv"]:
            g = Genotype(id="G", id_prefix="G", gene_model_file=name)
            shared = paths.resolve_gene_model(self.src, "G", name) != self.src / "G" / g.resolved_gene_model_file
            self.assertEqual(shared, g.gene_model_file_is_shared, name)

    def test_pattern_tokens_and_no_automatic_genotype_folder(self):
        r = paths.resolve_pattern_file
        self.assertEqual(r(self.src, "{prefix}_go.tsv", "Long_id", "SHORT"), self.src / "SHORT_go.tsv")
        self.assertEqual(r(self.src, "{id}_go.tsv", "Long_id", "SHORT"), self.src / "SHORT_go.tsv")
        self.assertEqual(r(self.src, "{genotype}_go.tsv", "Long_id", "SHORT"), self.src / "Long_id_go.tsv")
        self.assertEqual(r(self.src, "{genome}/{id}.tsv", "Long_id", "SHORT"), self.src / "Long_id" / "SHORT.tsv")

    def test_unknown_placeholder_is_a_clear_error(self):
        with self.assertRaises(paths.PatternError):
            paths.resolve_pattern_file(self.src, "{prefx}_go.tsv", "G", "P")

    def test_loose_paths_prefer_as_typed_then_source_folder(self):
        write(self.src / "rnaseq" / "s.tsv")
        self.assertEqual(paths.resolve_loose("rnaseq", self.src), self.src / "rnaseq")
        typed = self.tmp / "elsewhere"
        typed.mkdir()
        self.assertEqual(paths.resolve_loose(str(typed), self.src), typed)
        self.assertEqual(paths.resolve_loose("nope", self.src), self.src / "nope")  # where it looked
        self.assertIsNone(paths.resolve_loose("", self.src))

    def test_escapes_root(self):
        for bad in ["/abs/x.tsv", "../x.tsv", "a/../../x.tsv", "~/x.tsv"]:
            self.assertTrue(paths.escapes_root(bad), bad)
        for ok in ["x.tsv", "a/b/x.tsv", "a/../x.tsv"]:
            self.assertFalse(paths.escapes_root(ok), ok)


class Preflight(TmpCase):
    def test_everything_present_is_ok(self):
        populate(self.src)
        rep = paths.preflight(make_config(), self.src)
        self.assertTrue(rep.ok, rep.format())
        self.assertEqual(len(rep.files), 4)  # 2 gene models + 2 annotation files

    def test_missing_files_are_reported_with_their_full_absolute_path(self):
        populate(self.src, ont=False)
        rep = paths.preflight(make_config(), self.src)
        self.assertEqual({str(f.path) for f in rep.blocking},
                         {str(self.src / "annotations" / "ALP_go.tsv"),
                          str(self.src / "annotations" / "BET_go.tsv")})
        self.assertTrue(all(f.path.is_absolute() for f in rep.files))
        self.assertIn(str(self.src / "annotations" / "ALP_go.tsv"), rep.format())

    def test_the_doubled_data_folder_mistake_is_caught_with_the_real_path(self):
        data = self.tmp / "fusarium_data" / "data"          # the user's source folder
        populate(data)
        cfg = make_config(gene_pattern="data/gene_lists/{prefix}_genes.txt")   # repeats "data/"
        rep = paths.preflight(cfg, data)
        bad = [str(f.path) for f in rep.blocking if f.kind == "gene_model"]
        self.assertEqual(bad, [str(data / "data" / "gene_lists" / "ALP_genes.txt"),
                               str(data / "data" / "gene_lists" / "BET_genes.txt")])
        self.assertTrue(paths.preflight(make_config(), data).ok)                # corrected pattern

    def test_absolute_and_escaping_patterns_are_refused_not_crashed_on(self):
        populate(self.src)
        for pattern in [str(self.src / "annotations" / "{prefix}_go.tsv"), "../x/{prefix}_go.tsv"]:
            rep = paths.preflight(make_config(ont_pattern=pattern), self.src)
            outside = [f for f in rep.blocking if f.status == paths.OUTSIDE]
            self.assertEqual(len(outside), 2, pattern)

    def test_unknown_placeholder_is_blocking(self):
        populate(self.src)
        rep = paths.preflight(make_config(ont_pattern="annotations/{prefx}_go.tsv"), self.src)
        self.assertEqual({f.status for f in rep.blocking}, {paths.BAD_PATTERN})

    def test_missing_columns_warn_but_do_not_block(self):
        populate(self.src)
        write(self.src / "annotations" / "ALP_go.tsv", "gene\tterm\tdesc\nG1\tGO:1\tx\n")
        rep = paths.preflight(make_config(), self.src)
        self.assertTrue(rep.ok)
        self.assertEqual([f.genotype for f in rep.header_warnings], ["Alpha_strain"])

    def test_rnaseq_folder_and_logo(self):
        populate(self.src)
        cfg = make_config(extra={"rnaseq": {"enabled": True, "data_dir": "rnaseq",
                                            "studies_file": "rnaseq_studies.txt"},
                                 "organism": {"display_name": "Tox", "logo_path": str(self.tmp / "logo.png")}})
        rep = paths.preflight(cfg, self.src)
        self.assertEqual({f.kind for f in rep.blocking}, {"rnaseq_data", "rnaseq_studies", "logo"})
        write(self.src / "rnaseq" / "a.tsv")
        write(self.src / "rnaseq_studies.txt")
        (self.tmp / "logo.png").write_bytes(b"x")
        self.assertTrue(paths.preflight(cfg, self.src).ok)

    def test_without_a_source_folder_only_specified_files_are_checked(self):
        cfg = make_config(extra={"organism": {"display_name": "Tox", "logo_path": str(self.tmp / "nope.png")}})
        rep = paths.preflight(cfg, None)
        self.assertEqual([f.kind for f in rep.files], ["logo"])
        self.assertFalse(rep.ok)


class BuildAgreesWithCheck(TmpCase):
    def test_build_refuses_before_writing_anything(self):
        populate(self.src, ont=False)
        with self.assertRaises(paths.SourceFilesError) as cm:
            codegen.generate(make_config(), str(self.out), source_data_dir=str(self.src))
        self.assertFalse(self.out.exists(), "nothing may be written when files are missing")
        self.assertIn(str(self.src / "annotations" / "ALP_go.tsv"), str(cm.exception))
        self.assertEqual(len(cm.exception.report.blocking), 2)

    def test_allow_missing_proceeds_and_names_each_missing_path(self):
        populate(self.src, ont=False)
        res = codegen.generate(make_config(), str(self.out), source_data_dir=str(self.src), allow_missing=True)
        text = "\n".join(res.warnings)
        for pre in ("ALP", "BET"):
            self.assertIn(str(self.src / "annotations" / f"{pre}_go.tsv"), text)

    def test_absolute_pattern_no_longer_crashes_the_build_with_allow_missing(self):
        populate(self.src)
        cfg = make_config(ont_pattern=str(self.src / "annotations" / "{prefix}_go.tsv"))
        res = codegen.generate(cfg, str(self.out), source_data_dir=str(self.src), allow_missing=True)
        self.assertTrue(any("must stay inside the source data folder" in w for w in res.warnings))

    def test_found_by_the_check_means_copied_by_the_build(self):
        # Every combination of present/absent for the three file groups.
        for gene, ont_a, ont_b in itertools.product([True, False], repeat=3):
            with self.subTest(gene=gene, ont_a=ont_a, ont_b=ont_b):
                shutil.rmtree(self.src, ignore_errors=True)
                shutil.rmtree(self.out, ignore_errors=True)
                self.src.mkdir()
                if gene:
                    populate(self.src, ont=False)
                if ont_a:
                    write(self.src / "annotations" / "ALP_go.tsv")
                if ont_b:
                    write(self.src / "annotations" / "BET_go.tsv")
                cfg = make_config()
                rep = paths.preflight(cfg, self.src)
                codegen.generate(cfg, str(self.out), source_data_dir=str(self.src), allow_missing=True)
                for f in rep.files:
                    rel = f.path.relative_to(self.src)
                    copied = (self.out / "data" / rel).is_file()
                    self.assertEqual(copied, not f.blocking, f"{rel}: check said {f.status}, copied={copied}")

    def test_corrected_pattern_copies_the_file_to_the_expected_place(self):
        data = self.tmp / "fusarium_data" / "data"
        populate(data)
        codegen.generate(make_config(), str(self.out), source_data_dir=str(data))
        self.assertTrue((self.out / "data" / "gene_lists" / "ALP_genes.txt").is_file())
        self.assertTrue((self.out / "data" / "annotations" / "BET_go.tsv").is_file())


class WizardUsesTheSameResolver(TmpCase):
    def setUp(self):
        super().setUp()
        wizard_state.reset_state()
        wizard_state.clear_log()
        self.client = builder_app.app.test_client()
        st = wizard_state.get_state()
        st["organism"].update({"display_name": "Tox", "app_title": "ToxFETA"})
        st["source_data_dir"] = str(self.src)
        st["output_dir"] = str(self.out)
        st["genotypes"] = [{"id": "Alpha_strain", "id_prefix": "ALP", "gene_model_file": "gene_lists/ALP_genes.txt"},
                           {"id": "Beta_strain", "id_prefix": "BET", "gene_model_file": "gene_lists/BET_genes.txt"}]
        st["enrichment_types"] = [{"name": "GO Terms"}]
        st["ontology_sources"] = [{"key": "go", "label": "Gene Ontology", "file_pattern": "annotations/{prefix}_go.tsv",
                                   "delimiter": "\t", "genotypes": "", "category": "go_terms", "notes": "",
                                   "column_map": {}}]
        self.state = st

    def check(self, **payload):
        return self.client.post("/wizard/check_file", json=payload).get_json()

    def test_check_reports_the_full_path_and_agrees_with_preflight(self):
        res = self.check(kind="ontology_source", step="ontology", field_id="o0",
                         genotype="Beta_strain", file_pattern="annotations/{prefix}_go.tsv")
        self.assertEqual(res["path"], str(self.src / "annotations" / "BET_go.tsv"))
        self.assertFalse(res["exists"])
        populate(self.src)
        res = self.check(kind="ontology_source", step="ontology", field_id="o0",
                         genotype="Beta_strain", file_pattern="annotations/{prefix}_go.tsv")
        self.assertTrue(res["exists"])
        cfg = wizard_state.state_to_config(self.state)
        self.assertTrue(paths.preflight(cfg, self.src).ok)

    def test_gene_model_check_is_literal_like_the_build(self):
        res = self.check(kind="gene_model", step="genotypes", field_id="g0",
                         genotype="Alpha_strain", file_pattern="data/gene_lists/ALP_genes.txt")
        self.assertEqual(res["path"], str(self.src / "data" / "gene_lists" / "ALP_genes.txt"))
        self.assertIn("File not found at " + res["path"], res["warning"])

    def test_a_path_still_being_typed_is_not_reported(self):
        res = self.check(kind="ontology_source", step="ontology", field_id="o0",
                         genotype="Alpha_strain", file_pattern="annotations/")
        self.assertFalse(res["checked"])

    def test_unknown_placeholder_is_reported_not_a_server_error(self):
        res = self.check(kind="ontology_source", step="ontology", field_id="o0",
                         genotype="Alpha_strain", file_pattern="annotations/{prefx}_go.tsv")
        self.assertTrue(res["checked"])
        self.assertIn("unknown placeholder", res["warning"])

    def test_verify_files_uses_full_paths_and_refuses_escaping_patterns(self):
        res = self.client.post("/wizard/ontology/sniff", json={
            "file_pattern": "annotations/{prefix}_go.tsv", "genotypes": ""}).get_json()
        self.assertEqual({r["path"] for r in res["per_genotype"]},
                         {str(self.src / "annotations" / "ALP_go.tsv"), str(self.src / "annotations" / "BET_go.tsv")})
        res = self.client.post("/wizard/ontology/sniff", json={
            "file_pattern": "../x/{prefix}_go.tsv", "genotypes": ""}).get_json()
        self.assertFalse(res["ok"])
        self.assertTrue(all("relative to the source data folder" in r["error"] for r in res["per_genotype"]))

    def test_organism_step_resolves_and_validates_the_source_folder(self):
        os.chdir(self.tmp)
        try:
            (self.tmp / "data_here").mkdir()
            form = {"display_name": "Tox", "app_title": "T", "output_dir": str(self.out),
                    "source_data_dir": "./data_here", "output_app_name": "feta"}
            r = self.client.post("/wizard/organism", data=form)
            self.assertEqual(self.state["source_data_dir"], str(self.tmp / "data_here"))
            self.assertIn("/wizard/genotypes", r.headers["Location"])

            form["source_data_dir"] = "/fusarium_data_that_does_not_exist"
            r = self.client.post("/wizard/organism", data=form)
            self.assertEqual(r.status_code, 200, "must stay on the step")
            self.assertTrue(any("does not exist" in e["message"] for e in wizard_state.get_log()))
        finally:
            os.chdir(ROOT)

    def test_genotypes_import_checks_the_paths_it_just_created(self):
        gt = "PREFIX\tGENOTYPE\nALP\tAlpha_strain\nBET\tBeta_strain\n"

        def do_import(pattern):
            return self.client.post("/wizard/genotypes", data={
                "action": "import_genotypes_txt", "gene_model_pattern": pattern,
                "genotypes_txt_upload": (io.BytesIO(gt.encode()), "genotypes.txt")})

        do_import("data/gene_lists/{prefix}_genes.txt")                       # repeats the folder name
        msgs = [e["message"] for e in wizard_state.get_log()]
        self.assertTrue(any("2 of 2 gene model files were not found" in m and
                            str(self.src / "data" / "gene_lists" / "ALP_genes.txt") in m for m in msgs), msgs)
        wizard_state.clear_log()
        populate(self.src)
        do_import("gene_lists/{prefix}_genes.txt")
        msgs = [e["message"] for e in wizard_state.get_log()]
        self.assertTrue(any("All 2 imported gene model files were found" in m for m in msgs), msgs)

    def test_review_page_lists_problems_and_gates_generation(self):
        populate(self.src, ont=False)
        page = self.client.get("/wizard/review").get_data(as_text=True)
        self.assertIn(str(self.src / "annotations" / "ALP_go.tsv"), page)
        self.assertIn("can't be used", page)
        self.assertIn('name="allow_missing_files"', page)

        self.client.post("/wizard/review", data={}, follow_redirects=True)
        self.assertFalse(self.out.exists(), "blocked: nothing generated")

        self.client.post("/wizard/review", data={"allow_missing_files": "on"}, follow_redirects=True)
        self.assertTrue((self.out / "flask_render.py").is_file(), "override: generated")

    def test_review_page_says_all_found_when_everything_resolves(self):
        populate(self.src)
        page = self.client.get("/wizard/review").get_data(as_text=True)
        self.assertIn("All 4 source files were resolved", page)
        self.assertNotIn('name="allow_missing_files"', page)


class CommandLine(TmpCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def config_file(self, **kw):
        import yaml
        d = {"organism": {"display_name": "Tox", "app_title": "T"},
             "genotypes": [{"id": "Alpha_strain", "id_prefix": "ALP", "is_reference": True,
                            "gene_model_file": "gene_lists/ALP_genes.txt"}],
             "enrichment_types": [{"name": "GO Terms"}],
             "ontology_sources": [{"key": "go", "label": "GO", "category": "go_terms",
                                   "file_pattern": "annotations/{prefix}_go.tsv"}]}
        d.update(kw)
        p = self.tmp / "config.yaml"
        p.write_text(yaml.safe_dump(d))
        return str(p)

    def test_validate_with_data_reports_full_paths_and_exit_code(self):
        cfg = self.config_file()
        code, out, err = self.run_cli("validate", cfg, "--data", str(self.src))
        self.assertEqual(code, 1)
        self.assertIn(str(self.src / "annotations" / "ALP_go.tsv"), err)
        populate(self.src)
        code, out, err = self.run_cli("validate", cfg, "--data", str(self.src))
        self.assertEqual(code, 0, err)
        self.assertIn("were resolved under", out)

    def test_validate_rejects_a_data_folder_that_does_not_exist(self):
        code, _, err = self.run_cli("validate", self.config_file(), "--data", str(self.tmp / "nope"))
        self.assertEqual(code, 1)
        self.assertIn("does not exist", err)

    def test_generate_stops_before_writing_unless_allowed(self):
        cfg = self.config_file()
        code, _, err = self.run_cli("generate", cfg, "--output", str(self.out), "--data", str(self.src))
        self.assertEqual(code, 1)
        self.assertIn("Nothing was generated", err)
        self.assertFalse(self.out.exists())
        code, out, _ = self.run_cli("generate", cfg, "--output", str(self.out), "--data", str(self.src),
                                    "--allow-missing")
        self.assertEqual(code, 0)
        self.assertTrue((self.out / "flask_render.py").is_file())


if __name__ == "__main__":
    unittest.main()
