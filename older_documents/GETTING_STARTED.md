# Building your own FETA app: step by step

This guide takes you from a folder of annotation files to a running FETA web
app for your species. FETABuilder is only the generator. What it produces is a
standalone Flask app that does not need FETABuilder afterwards. For a
description of everything a generated app can do, see `README.md`.

There are two ways to build, and both produce the same app:

- **The wizard** walks you through ten steps in your browser. Use it the first time.
- **The CLI** builds from a YAML file. Use it for repeatable or scripted builds.

---

## Before you start

1. Install Python 3.10 or newer.
2. Install FETABuilder's dependencies:

   ```bash
   cd FETABuilder
   pip install -r requirements.txt
   ```

3. Gather the files below. The wizard can download a correctly formatted
   example of each one (look for the *example* link beside each file field), so
   you never have to guess a format.

| File | Needed for | Required columns |
|---|---|---|
| Gene model list, one per genotype | Enrichment (it is also the statistical background) | `GENE_MODEL` |
| Annotation file, one per source per genotype (GO, KEGG, Pfam, ...) | Enrichment | `GENE_MODEL`, `LABEL`, `NAME` |
| Score file | *Continuous-score* analytics (optional) | `GENE_MODEL` plus a score column (default `SCORE`) |
| Strata file | *Categorical-strata* analytics (optional) | `GENE_MODEL`, `LABEL`, `NAME` |
| Differential-expression file | RNA-seq tab (optional) | gene ID, logFC and FDR columns (names are configurable) |
| Studies file | RNA-seq tab (optional) | `Filename`, `Display Name`, then one column per filter tag |

Rules that apply to every file above:

- Files are tab-delimited unless you set a different delimiter for that source.
- In an annotation file, `GENE_MODEL` can hold several IDs joined by `;` when
  they share a term. A row such as `G000001;G000002;G000003 <tab> GO:0009607 <tab> response to biotic stimulus`
  is valid.
- Gene IDs must begin with the genotype's **ID prefix** (Part 2, step 2).
  FETA uses the prefix to detect which genotype a pasted gene list belongs to.

---

## Part 1: Lay out your data folder

Put everything in one folder (the *source data folder*). A common layout:

```
my_species_data/
  Ref/                       <- one folder per genotype, named by genotype ID
    Ref.tsv                  <- gene model list (default name: <genotype id>.tsv)
    SbRef_go.tsv             <- annotation files
    SbRef_kegg.tsv
  Alt/
    Alt.tsv
    SbAlt_go.tsv
  rnaseq_studies.txt         <- optional, RNA-seq
  rnaseq/                    <- optional, RNA-seq
    drought_study.tsv
```

Two path rules decide where FETABuilder looks. They are the most common source
of "file not found" warnings.

- **Gene model files** with a bare name (no `/`) are looked up inside the
  genotype's own folder: `<data>/<genotype id>/<name>`. A name containing `/`
  is treated as a path shared by several genotypes, relative to the data root.
- **Annotation, score and strata files** are looked up relative to the **data
  root**, not inside a genotype folder. To keep them in per-genotype folders,
  put the folder in the file pattern with a token:

| Token | Becomes | Alias |
|---|---|---|
| `{genotype}` | the genotype's ID, e.g. `Ref` | `{genome}` |
| `{prefix}` | the genotype's ID prefix, e.g. `SbRef` | `{id}` |

So with genotype ID `Ref` and prefix `SbRef`, the pattern `{genotype}/{prefix}_go.tsv`
resolves to `Ref/SbRef_go.tsv`. The pattern `{prefix}_go.tsv` resolves to
`SbRef_go.tsv` at the data root.

Patterns must stay **inside** the data folder. An absolute path, or one that
climbs out with `..`, cannot be placed in the generated app and is rejected.

**Do not repeat the data folder's own name in a pattern.** If your data folder
is `my_data/data/`, a pattern starting with `data/gene_lists/...` is looked up
as `my_data/data/data/gene_lists/...`. Write `gene_lists/...` instead.

### How paths are checked

Every path you give is resolved to a **full absolute path** (`~` expanded,
relative paths taken from the folder you started FETABuilder in), and the same
resolver is used everywhere: the field checks, **Verify files**, the
`genotypes.txt` import, the Review page and the build itself. So a file that
shows as found is the file that gets copied, and a missing one is reported with
the exact full path that was tried, before anything is written.

---

## Part 2: Build with the wizard

Start it:

```bash
python app.py
```

Open the URL it prints (default `http://localhost:5050/`; set
`FETABUILDER_PORT` to change the port). The step tracker along the top shows
all ten steps and lets you jump back to any step you have already visited.

> The wizard keeps your work in memory for one session. If you stop it, the
> progress is lost. Download the `config.yaml` at the end (or load a saved one
> from step 1) so you never have to re-enter anything.

### Step 1: Organism

- **Organism display name** (required), e.g. *Sorghum bicolor*.
- Common name, **app title** (shown in the nav bar and browser tab), an
  optional logo file path, and an optional citation line.
- **Path to your prepared data folder** (optional): the folder from Part 1.
  Fill it in so the wizard can check your real files as you go. It is saved as
  a full absolute path, and the step will not continue if the folder does not
  exist; clear the field to build an empty scaffold instead.
- **Where to generate the app** (required): the output directory.
- **Internal app name**: lowercase letters, digits, `-` or `_`, starting with a letter.

To resume an earlier build, use the *load an existing config* form on this step.

### Step 2: Genotypes

Add one row per genotype, accession or background.

- **Genotype ID** (required): the short name shown in the app.
- **ID prefix** (required): the start of this genotype's gene IDs. No prefix
  may be the start of another genotype's prefix (`Sb` and `SbRef` collide),
  because detection would then be ambiguous. The review step rejects a collision.
- **Gene model file**: defaults to `<genotype id>.tsv`.
- Mark exactly **one** genotype as the reference. With a single genotype it is
  chosen automatically.

If you already have a `genotypes.txt` you can upload it instead of typing rows.
The import dialog can also fill in every genotype's gene model file from one
pattern such as `gene_lists/{prefix}_gene_list.txt`. That path is relative to
your data folder, and the wizard checks all of the files it created as soon as
you import, reporting how many were not found and the first full path it tried.

### Step 3: Ontology sources

This step defines what users can run enrichment against. It has two levels:

1. **Enrichment types** are the groups users see in the app, such as *GO
   Terms*, *Pathways* or *Protein Domains*. Each becomes a checkbox.
2. **Sources** are the annotation files behind a type. Sources that share a
   type are grouped into one dropdown. For each source set:
   - a **key** and **display label**,
   - the **file pattern** (see the token table in Part 1),
   - the **delimiter** (tab by default),
   - which genotypes it **applies to** (blank means all),
   - its **enrichment type**, and optional notes.

Rules the review step enforces here: define at least one enrichment type and
one source, give every source a unique key, and make sure sources grouped under
the same enrichment type all apply to the **same genotypes**, since they share
one checkbox row.

Click **Verify files**. The wizard opens your real file, reports its columns,
and flags a wrong delimiter or missing `GENE_MODEL` / `LABEL` / `NAME` column
now, rather than after generation. If your headers are named differently, map
them to the three required names in the same check; the mapping is saved with
the config.

### Step 4: RNA-seq (optional)

Turn on **Include RNA-Seq Analysis tab** to add the volcano-plot page.

- The name for the curated-data button in your app.
- The **curated studies file** and **curated data folder**.
- The **gene ID**, **log fold-change** and **FDR / p-value** column names that
  your differential-expression files use.
- **Tags**: filter dropdowns for browsing studies (for example tissue or
  condition). A study can carry several values for one tag, joined by `;`.

Users can always upload their own results on the RNA-seq page. This step only
configures the built-in curated studies.

### Step 5: Other analytics (optional)

Two independent modules, each with its own on/off switch:

- **Continuous score**: classify a gene list by a numeric score (for example a
  coding-quality score). Set a label, a file pattern, the score column name and
  the genotypes it applies to.
- **Categorical strata**: compare a gene list across ordered categories (for
  example gene age). Set a label, a file pattern and the genotypes.

A build can include at most one *enabled* module of each kind.

### Step 6: Statistics

- Allow **Benjamini-Hochberg (FDR)** and/or **Bonferroni** correction.
- Choose the **default method** and the **default p-value cutoff**.
- **REST API**: switch the read-only `/api/v1` surface and its `/api` docs page
  on or off. You can also set per-route rate limits, how many hours job results
  are kept, the maximum upload size and the number of concurrent jobs.

### Step 7: Data Sources page

Write the opening paragraph and build the page's cards. Each card takes a
description, the genotypes it applies to, a version or date, and a link. You
can show or hide the genotype and ID-prefix table.

### Step 8: FAQ page

Write the opening paragraph, then add sections and questions with answers.
Tick *open on load* to expand a section by default.

### Step 9: Look and feel

Choose a colour preset and fonts, optionally add individual overrides, and
click **Update preview** to see the landing, enrichment and FAQ pages before
generating.

### Step 10: Review and generate

The review step lists every validation error inline, and **Generate app** stays
disabled until they are fixed.

A **Source files** card shows every file the build will look for, each resolved
against your data folder. If any cannot be found, the card lists them by file
type with their full paths, and generation is refused with nothing written. Fix
the paths, or tick *Generate anyway; I will add the missing files by hand* to
build the app now and add those files later.

Tick *Overwrite output directory* only if the output folder already exists and
you want it replaced.

When generation succeeds, the final page shows the exact commands to run your
app and offers a **download of the `config.yaml`** that produced it. Save it.

If you chose *Generate anyway*, each missing file is also listed as a
warning with its full path. The app is written, but add those files to its
`data/` folder before running it.

---

## Part 3: Build with the CLI instead

```bash
# 1. Write a starter config with every field present and commented
python cli.py init config.yaml

# 2. Edit config.yaml: organism, genotypes, enrichment_types,
#    ontology_sources, and any rnaseq / analytics_modules / stats / api

# 3. Check it without generating anything (exits non-zero if invalid).
#    With --data it also resolves and checks every source file.
python cli.py validate config.yaml --data /path/to/my_species_data

# 4. Generate
python cli.py generate config.yaml \
    --output /path/to/my_species_feta \
    --data   /path/to/my_species_data
```

| Flag | Meaning |
|---|---|
| `--output` | Directory to generate into (required) |
| `--data` | Your source data folder; copied into the app's own `data/` (optional) |
| `--allow-missing` | Generate even if some source files cannot be found; they are listed as warnings |
| `--force` | Replace `--output` if it already exists |
| `--port` | Default dev-server port baked into the app (default 5000) |

With `--data`, every referenced file is resolved and checked first. If any is
missing, `generate` prints all of them with full paths, exits non-zero and
writes nothing, unless you pass `--allow-missing`.

Without `--data` you get an empty, correctly shaped `data/` scaffold, and the
generated `data/README.md` lists the exact files to add per genotype.

---

## Part 4: Run and check your app

```bash
cd /path/to/my_species_feta
pip install -r requirements.txt
python flask_render.py
```

Open `http://127.0.0.1:5000/` (or the port you set). The server listens on
loopback only, with the debugger off. Environment variables change that:
`FLASK_PORT`, `FLASK_HOST` and `FLASK_DEBUG`.

A quick check that the build worked:

1. The landing, Data Sources and FAQ pages load and show your text.
2. On **Enrichment**, pick a background, paste a few gene IDs from your gene
   model file, click **Load Genes** and confirm none are reported missing.
3. Select a source and run enrichment. You should get a results table plus the
   bar, dot and network figures.
4. If enabled, open **RNA-seq**, **Other Analytics** and **/api** to confirm
   each loads.

---

## Part 5: Changing things later

- **Add an RNA-seq study:** copy the file into `data/rnaseq/` and add a row to
  `data/rnaseq_studies.txt`. No regeneration is needed.
- **Change anything else** (genotypes, sources, text, theme): edit your
  `config.yaml` (or reload it in the wizard) and generate again. `--force` and
  the wizard's overwrite option replace the whole output folder, so copy out
  any file you edited by hand directly inside the generated app first.

---

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| The Review page, or `generate`, lists source files that cannot be found | Each entry shows the full path that was tried. Compare it with where the file really is. The usual causes are repeating the data folder's own name in a pattern (`data/data/...`), forgetting `{genotype}/` when files sit in genotype folders, or a misspelled `{placeholder}`. |
| *"... must stay inside the source data folder"* | The pattern is an absolute path or uses `..`. Make it relative to the data folder. |
| `{id}` resolves to something unexpected | `{id}` is an alias for `{prefix}` (the short ID prefix), not for the genotype ID. Use `{genotype}` for the genotype ID. |
| Verify files reports missing columns | Headers must include `GENE_MODEL`, `LABEL`, `NAME`. Map your headers in the check, or rename them. Also confirm the delimiter. |
| Pasted genes are assigned to the wrong genotype | A gene ID does not begin with its genotype's prefix. Overlapping prefixes are rejected at review, so check the IDs themselves. |
| Generation is blocked on the review step | Read the inline validation errors. Typical causes: several genotypes but not exactly one reference, colliding ID prefixes, no enrichment type or source defined, duplicate source keys, sources in one type with different genotype scopes, two enabled modules of one kind, or an invalid internal app name. |
| `python cli.py validate` fails | It prints the same errors the review step would show. Fix them and rerun. |
| Lost wizard progress | Wizard state lives in memory. Download `config.yaml` at the end of each session. |

---

## Notes

- The wizard runs Flask in debug mode and listens on `127.0.0.1` only. That is
  fine for local use. Do not expose its port to a network.
- A generated app has no runtime link back to FETABuilder, so you can move or
  share the output folder on its own.
