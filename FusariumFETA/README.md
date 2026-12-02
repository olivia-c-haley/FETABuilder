# FusariumFETA

A standalone functional enrichment app for **Fusarium**, generated on 2026-12-02 20:29 UTC with [FETABuilder](https://github.com/olivia-c-haley/FETABuilder), modeled on [MaizeFETA](https://github.com/olivia-c-haley/MaizeFETA).

## Run it

```bash
pip install -r requirements.txt
python flask_render.py
```

Then open http://localhost:5000/ in your browser.

## Data

See `data/README.md` for the exact file layout this instance expects — populate it with your own annotation files before running enrichment queries.

## Genotypes configured

- `Fusarium_acutatum_NRRL13308` — prefix `FACUT000v1`
- `Fusarium_avenaceum_NRRL54939` — prefix `FAVEN000v1`
- `Fusarium_avenaceum_WV21P1A` — prefix `FAVEN005v1`
- `Fusarium_coffeatum_FIESC_28` — prefix `FCOFF000v1`
- `Fusarium_culmorum_Class2_1B` — prefix `FCULM004v1`
- `Fusarium_duplospermum_NRRL62584` — prefix `FDUPL000v1`
- `Fusarium_flagelliforme_FIESC12` — prefix `FFLAG000v1`
- `Fusarium_fujikuroi_IMI58289` — prefix `FFUJI000v1`
- `Fusarium_graminearum_PH_1` (reference) — prefix `FGRAM000v1`
- `Fusarium_mangiferae_MRC7560` — prefix `FMANG001v1`
- `Fusarium_musae_F31` — prefix `FMUSA000v1`
- `Fusarium_odoratissimum_Indo_1` — prefix `FODOR000v1`
- `Fusarium_oxysporum_4287` — prefix `FOXYS000v1`
- `Fusarium_oxysporum_Fo47` — prefix `FOXYS002v1`
- `Fusarium_poae_DAOMC252244` — prefix `FPOAE002v1`
- `Fusarium_poae_NRRL26941` — prefix `FPOAE001v1`
- `Fusarium_proliferatum_ET1` — prefix `FPROL024v1`
- `Fusarium_pseudograminearum_Class2_1C` — prefix `FPGRA003v1`
- `Fusarium_pseudograminearum_NRRL62612` — prefix `FPGRA000v1`
- `Fusarium_redolens_MPI_CAGE_AT_0023` — prefix `FREDO001v1`
- `Fusarium_sporotrichioides_NRRL3299` — prefix `FSPOR000v1`
- `Fusarium_sporotrichioides_S17_16` — prefix `FSPOR001v1`
- `Fusarium_subglutinans_FV62720` — prefix `FSUBG008v1`
- `Fusarium_subglutinans_NRRL66333` — prefix `FSUBG000v1`
- `Fusarium_tjaetaba_NRRL66243` — prefix `FTJAE000v1`
- `Fusarium_vanettenii_77_13_4` — prefix `FVANE000v1`
- `Fusarium_vanettenii_Fs6.1` — prefix `FVANE001v1`
- `Fusarium_venenatum_A3_5` — prefix `FVENE001v1`
- `Fusarium_venenatum_MPI_CAGE_CH_0201` — prefix `FVENE003v1`
- `Fusarium_verticillioides_7600` — prefix `FVERT000v1`
- `Fusarium_verticillioides_ITEM10027` — prefix `FVERT006v1`

## This app is standalone

This is generated, ordinary Flask/pandas/SciPy code with no dependency back on FETABuilder. Edit `flask_render.py` / `templates/` / `static/` directly if you need to change routes or presentation by hand — just know that re-running FETABuilder from an updated config will overwrite those files.
