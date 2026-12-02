# Data layout for FusariumFETA

This directory is read by `flask_render.py` at runtime. Every ontology
TSV file needs `GENE_MODEL`, `LABEL`, and `NAME` columns at minimum
(`GENE_MODEL` may be semicolon-delimited when a term is shared across
multiple genes).

## Shared gene model files
The genotypes below point their gene model file at a path shared across genotypes (it contains `/`) instead of living inside their own `data/<id>/` subfolder — resolved relative to this `data/` root:
- `Fusarium_acutatum_NRRL13308` -> `data/gene_lists/FACUT000v1_gene_list.txt`
- `Fusarium_avenaceum_NRRL54939` -> `data/gene_lists/FAVEN000v1_gene_list.txt`
- `Fusarium_avenaceum_WV21P1A` -> `data/gene_lists/FAVEN005v1_gene_list.txt`
- `Fusarium_coffeatum_FIESC_28` -> `data/gene_lists/FCOFF000v1_gene_list.txt`
- `Fusarium_culmorum_Class2_1B` -> `data/gene_lists/FCULM004v1_gene_list.txt`
- `Fusarium_duplospermum_NRRL62584` -> `data/gene_lists/FDUPL000v1_gene_list.txt`
- `Fusarium_flagelliforme_FIESC12` -> `data/gene_lists/FFLAG000v1_gene_list.txt`
- `Fusarium_fujikuroi_IMI58289` -> `data/gene_lists/FFUJI000v1_gene_list.txt`
- `Fusarium_graminearum_PH_1` -> `data/gene_lists/FGRAM000v1_gene_list.txt`
- `Fusarium_mangiferae_MRC7560` -> `data/gene_lists/FMANG001v1_gene_list.txt`
- `Fusarium_musae_F31` -> `data/gene_lists/FMUSA000v1_gene_list.txt`
- `Fusarium_odoratissimum_Indo_1` -> `data/gene_lists/FODOR000v1_gene_list.txt`
- `Fusarium_oxysporum_4287` -> `data/gene_lists/FOXYS000v1_gene_list.txt`
- `Fusarium_oxysporum_Fo47` -> `data/gene_lists/FOXYS002v1_gene_list.txt`
- `Fusarium_poae_DAOMC252244` -> `data/gene_lists/FPOAE002v1_gene_list.txt`
- `Fusarium_poae_NRRL26941` -> `data/gene_lists/FPOAE001v1_gene_list.txt`
- `Fusarium_proliferatum_ET1` -> `data/gene_lists/FPROL024v1_gene_list.txt`
- `Fusarium_pseudograminearum_Class2_1C` -> `data/gene_lists/FPGRA003v1_gene_list.txt`
- `Fusarium_pseudograminearum_NRRL62612` -> `data/gene_lists/FPGRA000v1_gene_list.txt`
- `Fusarium_redolens_MPI_CAGE_AT_0023` -> `data/gene_lists/FREDO001v1_gene_list.txt`
- `Fusarium_sporotrichioides_NRRL3299` -> `data/gene_lists/FSPOR000v1_gene_list.txt`
- `Fusarium_sporotrichioides_S17_16` -> `data/gene_lists/FSPOR001v1_gene_list.txt`
- `Fusarium_subglutinans_FV62720` -> `data/gene_lists/FSUBG008v1_gene_list.txt`
- `Fusarium_subglutinans_NRRL66333` -> `data/gene_lists/FSUBG000v1_gene_list.txt`
- `Fusarium_tjaetaba_NRRL66243` -> `data/gene_lists/FTJAE000v1_gene_list.txt`
- `Fusarium_vanettenii_77_13_4` -> `data/gene_lists/FVANE000v1_gene_list.txt`
- `Fusarium_vanettenii_Fs6.1` -> `data/gene_lists/FVANE001v1_gene_list.txt`
- `Fusarium_venenatum_A3_5` -> `data/gene_lists/FVENE001v1_gene_list.txt`
- `Fusarium_venenatum_MPI_CAGE_CH_0201` -> `data/gene_lists/FVENE003v1_gene_list.txt`
- `Fusarium_verticillioides_7600` -> `data/gene_lists/FVERT000v1_gene_list.txt`
- `Fusarium_verticillioides_ITEM10027` -> `data/gene_lists/FVERT006v1_gene_list.txt`

## data/Fusarium_acutatum_NRRL13308/  (non-reference genotype)
- gene model file: `gene_lists/FACUT000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FACUT000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FACUT000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FACUT000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FACUT000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FACUT000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_avenaceum_NRRL54939/  (non-reference genotype)
- gene model file: `gene_lists/FAVEN000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FAVEN000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FAVEN000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FAVEN000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FAVEN000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FAVEN000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_avenaceum_WV21P1A/  (non-reference genotype)
- gene model file: `gene_lists/FAVEN005v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FAVEN005v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FAVEN005v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FAVEN005v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FAVEN005v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FAVEN005v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_coffeatum_FIESC_28/  (non-reference genotype)
- gene model file: `gene_lists/FCOFF000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FCOFF000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FCOFF000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FCOFF000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FCOFF000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FCOFF000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_culmorum_Class2_1B/  (non-reference genotype)
- gene model file: `gene_lists/FCULM004v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FCULM004v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FCULM004v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FCULM004v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FCULM004v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FCULM004v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_duplospermum_NRRL62584/  (non-reference genotype)
- gene model file: `gene_lists/FDUPL000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FDUPL000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FDUPL000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FDUPL000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FDUPL000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FDUPL000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_flagelliforme_FIESC12/  (non-reference genotype)
- gene model file: `gene_lists/FFLAG000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FFLAG000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FFLAG000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FFLAG000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FFLAG000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FFLAG000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_fujikuroi_IMI58289/  (non-reference genotype)
- gene model file: `gene_lists/FFUJI000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FFUJI000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FFUJI000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FFUJI000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FFUJI000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FFUJI000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_graminearum_PH_1/  (reference genotype)
- gene model file: `gene_lists/FGRAM000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FGRAM000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FGRAM000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FGRAM000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FGRAM000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FGRAM000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_mangiferae_MRC7560/  (non-reference genotype)
- gene model file: `gene_lists/FMANG001v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FMANG001v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FMANG001v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FMANG001v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FMANG001v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FMANG001v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_musae_F31/  (non-reference genotype)
- gene model file: `gene_lists/FMUSA000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FMUSA000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FMUSA000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FMUSA000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FMUSA000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FMUSA000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_odoratissimum_Indo_1/  (non-reference genotype)
- gene model file: `gene_lists/FODOR000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FODOR000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FODOR000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FODOR000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FODOR000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FODOR000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_oxysporum_4287/  (non-reference genotype)
- gene model file: `gene_lists/FOXYS000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FOXYS000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FOXYS000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FOXYS000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FOXYS000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FOXYS000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_oxysporum_Fo47/  (non-reference genotype)
- gene model file: `gene_lists/FOXYS002v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FOXYS002v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FOXYS002v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FOXYS002v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FOXYS002v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FOXYS002v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_poae_DAOMC252244/  (non-reference genotype)
- gene model file: `gene_lists/FPOAE002v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FPOAE002v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FPOAE002v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FPOAE002v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FPOAE002v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FPOAE002v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_poae_NRRL26941/  (non-reference genotype)
- gene model file: `gene_lists/FPOAE001v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FPOAE001v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FPOAE001v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FPOAE001v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FPOAE001v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FPOAE001v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_proliferatum_ET1/  (non-reference genotype)
- gene model file: `gene_lists/FPROL024v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FPROL024v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FPROL024v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FPROL024v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FPROL024v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FPROL024v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_pseudograminearum_Class2_1C/  (non-reference genotype)
- gene model file: `gene_lists/FPGRA003v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FPGRA003v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FPGRA003v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FPGRA003v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FPGRA003v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FPGRA003v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_pseudograminearum_NRRL62612/  (non-reference genotype)
- gene model file: `gene_lists/FPGRA000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FPGRA000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FPGRA000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FPGRA000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FPGRA000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FPGRA000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_redolens_MPI_CAGE_AT_0023/  (non-reference genotype)
- gene model file: `gene_lists/FREDO001v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FREDO001v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FREDO001v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FREDO001v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FREDO001v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FREDO001v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_sporotrichioides_NRRL3299/  (non-reference genotype)
- gene model file: `gene_lists/FSPOR000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FSPOR000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FSPOR000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FSPOR000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FSPOR000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FSPOR000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_sporotrichioides_S17_16/  (non-reference genotype)
- gene model file: `gene_lists/FSPOR001v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FSPOR001v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FSPOR001v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FSPOR001v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FSPOR001v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FSPOR001v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_subglutinans_FV62720/  (non-reference genotype)
- gene model file: `gene_lists/FSUBG008v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FSUBG008v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FSUBG008v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FSUBG008v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FSUBG008v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FSUBG008v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_subglutinans_NRRL66333/  (non-reference genotype)
- gene model file: `gene_lists/FSUBG000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FSUBG000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FSUBG000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FSUBG000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FSUBG000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FSUBG000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_tjaetaba_NRRL66243/  (non-reference genotype)
- gene model file: `gene_lists/FTJAE000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FTJAE000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FTJAE000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FTJAE000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FTJAE000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FTJAE000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_vanettenii_77_13_4/  (non-reference genotype)
- gene model file: `gene_lists/FVANE000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FVANE000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FVANE000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FVANE000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FVANE000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FVANE000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_vanettenii_Fs6.1/  (non-reference genotype)
- gene model file: `gene_lists/FVANE001v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FVANE001v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FVANE001v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FVANE001v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FVANE001v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FVANE001v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_venenatum_A3_5/  (non-reference genotype)
- gene model file: `gene_lists/FVENE001v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FVENE001v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FVENE001v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FVENE001v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FVENE001v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FVENE001v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_venenatum_MPI_CAGE_CH_0201/  (non-reference genotype)
- gene model file: `gene_lists/FVENE003v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FVENE003v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FVENE003v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FVENE003v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FVENE003v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FVENE003v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_verticillioides_7600/  (non-reference genotype)
- gene model file: `gene_lists/FVERT000v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FVERT000v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FVERT000v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FVERT000v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FVERT000v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FVERT000v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/Fusarium_verticillioides_ITEM10027/  (non-reference genotype)
- gene model file: `gene_lists/FVERT006v1_gene_list.txt` (shared path, listed above under "Shared gene model files" — not inside this folder)
- `annotations/FVERT006v1_fun_enzyme_commission.txt` — Funannotate EC Numbers (delimiter: '\\t')
- `annotations/FVERT006v1_fun_go.txt` — Funannotate GO Terms (delimiter: '\\t')
- `annotations/FVERT006v1_fun_interpro.txt` — Funannotate InterPro Domains (delimiter: '\\t')
- `annotations/FVERT006v1_fun_pfam.txt` — Funannotate Pfam Domains (delimiter: '\\t')
- `annotations/FVERT006v1_fun_localization.txt` — Funannotate Localization (delimiter: '\\t')

## data/genotypes.txt
Auto-generated from your FETABuilder config (PREFIX -> GENOTYPE mapping used to auto-detect a genotype from pasted gene IDs). Regenerate rather than hand-edit.

## data/rnaseq/ and data/rnaseq_studies.txt
Curated RNA-seq studies. The studies file is tab-separated with Filename, Display Name, and one column per filter tag: Genotype, Curation Set, Tissue, Condition. A study can carry several values for one tag, semicolon-separated (e.g. `leaf;root`). Each Filename must exist under data/rnaseq/. To add a study later, drop the file in that folder and add a row here — no regeneration needed.

