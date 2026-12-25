# kakehashi — RQ3 evaluator

Tests the article's claim that **kanji are selected for native words by perceived
similarity of meaning** (Phase 3). Batch, reproducible; no running service.

## Pipeline
1. Export the dataset from the graph (Haskell, system of record):
   ```sh
   make eval-pairs          # -> data/eval_pairs.csv  (actual + control pairs)
   ```
2. Run the evaluator (Python):
   ```sh
   python3 -m venv eval/.venv && eval/.venv/bin/pip install -r eval/requirements.txt
   eval/.venv/bin/python eval/rq3.py        # -> data/rq3_report.md
   ```

## What it does
For each real (native concept gloss ↔ real Sinitic source gloss) pairing it
compares the embedding cosine similarity against a **control** (same native
gloss vs a random other Sinitic gloss), paired by `pair_id`, and runs a
one-sided Wilcoxon signed-rank test (H1: actual > control), reporting median Δ,
win rate, p-value, and a rank-biserial effect size.

## Notes
- **Monolingual on purpose:** both glosses are English (JMdict gloss / Unihan
  `kDefinition`), so MiniLM (`all-MiniLM-L6-v2`) suffices — no LaBSE.
- Embedding lives in `embed.py` (one `embed()` function) so it can be wrapped in
  an HTTP sidecar later for an interactive F7 panel without rewriting.
- Override the model with `KAKEHASHI_EMBED_MODEL=...`.
- Caveat: `kMandarin`/`kDefinition` are modern; curated Baxter–Sagart senses
  (the `align` workflow) will give a period-accurate re-run.

## Encoding vs decoding (`fossil.py`)
Tests whether *several kanji → one kun reading* (はかる) behaves like a trace of
decoding (kanbun kundoku), as opposed to *one kanji → several kun readings*
(Handel 2019, p. 184 n. 22: encoding). For every (jōyō kanji, KANJIDIC2 kun
reading) pair it checks whether JMdict has a written form with that kanji and
reading (search-only forms do not count); pairs without one are *gloss
readings*. Verbs are native words that KANJIDIC2 gives with okurigana and that
end in -u. Reports their share by pattern
class and degree, plus Baxter–Sagart coverage. A reading counts as written if
JMdict has it with either encoding of 剝, 塡, 頰 and 𠮟 (剥, 填, 頬, 叱).

The shares depend on the list of characters. KANJIDIC2 marks today's list, the
revision of 2010. Section 5 of the report repeats the count for the list as it
stood before, with the 196 added and 5 removed characters of
`mappings/joyo_2010_revision.tsv`.

```sh
make fossil              # -> data/fossil_report.md (stdlib only, no Neo4j)
```

Result (2026-12-25, release 0.2.7): gloss readings make up 4.8%
of 1:1 pairs but 25.1% where both kanji and native word are polyvalent (はかる:
6 of 12 kanji gloss-only); 16.7% of all 3,540 pairs. The 196 characters added
in 2010 have 44.2% gloss readings, the others 13.3%; on the list before 2010
the shares are 3.9% and 20.8% (13.3% of 3,160 pairs).
Both degrees contribute, so the *direction* of alignment cannot be inferred
from synchronic data; diachronic attestation would be needed.

## Effect sizes and strata (`rq3_strata.py`)
`rq3.py` reports the matched-pairs rank-biserial correlation (Kerby 2014) and,
separately, the sign effect (wins − losses)/(wins + losses). Reports before
2026-10-19 labelled the sign effect (0.759) as "rank-biserial"; the proper value
is 0.913.

The RQ3 population mixes *kun* writings with Sino-Japanese compounds (87% of
pairs), where native and Sinitic glosses describe the same borrowed morpheme.
`rq3_strata.py` re-runs the paired test per writing type. A one-kanji writing
is a *kun* writing if the kanji's share of the reading with its okurigana is a
KANJIDIC2 kun reading (死ぬ), or failing that if the share is not an on reading;
so Sino-Japanese verbs written with one kanji (愛する, 感じる, 記す) and
Sino-Japanese words with a kana prefix or suffix (ご飯, 気づく) count as *on*
writings, reduplications with 々 as compounds:

```sh
make rq3-strata          # -> data/rq3_strata{,_bs,_wikt}.md
```

The report gives the Wilcoxon test as z (normal approximation) and log₁₀ p,
since p itself underflows to 0.

Result (2026-12-19, release 0.2.6): *kun* writings (1,058 pairs) win 93.0% / 90.1% / 95.2% (Unihan / Baxter–Sagart / Wiktionary), rank-biserial 0.966, z = 27.2; compounds 87.7% / 81.0% / 88.1%.

`make rq3-rare` runs the same test on a category of its own, the frequent kanji
forms in a reading that JMdict does not mark as frequent (合う read おう, 描く read
かく) → `data/rq3_strata_rare.md`. Result (2026-12-19): 948 pairs, of which 136
*kun* writings win 94.9%.

## Stronger controls (`rq3_controls.py`), universe (`universe.py`), figure (`fig_rq3.py`)
- `make rq3-controls` → `data/rq3_controls.md`: (A) each actual pair ranked against
  the native gloss's similarity to every character in the pool (all KANJIDIC2 /
  jōyō only); (B) within-set discrimination: own character vs the other characters
  of the same homophone set (kun writings, chance = 50%); (C) period re-anchoring:
  modern vs Old Chinese pool percentiles, with the regression-to-the-mean caveat.
  Result (2026-12-19, Unihan): kun writings at the 93rd percentile on average; own character wins 85.0% of 1,256 within-set comparisons (309 sets).
  A set is a reading, so (B) mixes comparisons between different words (花 / 鼻) with
  comparisons between facets of one word; since 0.2.5 the report breaks it down by the
  kind of pair and by the similarity of the two native glosses. Result (2026-12-19,
  Unihan): pairs of verbs 81.5% (642), neither a verb 87.4% (524), mixed 96.7% (90);
  by fifths of native-gloss similarity 94.4 · 91.7 · 89.5 · 79.0 · 70.4%; native glosses
  with cosine ≥ 0.5: 61.3% of 106. (C) also gives the single-control win rate of both
  sources on the pairs they share (10,423: 88.0% modern, 81.8% Old Chinese).
- `make universe` → `data/universe_report.md`: F5 universe from raw JMdict,
  search-only forms and expressions excluded, only kanji writings counted (kanji
  and kana: no numerals or symbols, １月), writings compared by which part of the
  reading their kanji stand for, a kanji shared by two runs taken to stand for
  the same part within one JMdict entry (20,877 readings; 868 native-type verb
  sets, 178 among common writings; 624 without irregular, outdated and rarely used
  forms and readings). Common writings are pairs of which JMdict tags the kanji
  form and the reading; tagged kanji forms in any reading are reported as a
  category of their own (2,993 readings against 2,728; 184 native-type sets
  against 178). The report also gives the counts before the competition and
  expression rules (32,912; 1,009; 762) and the number of distinct sets of
  characters among the native-type sets (695; among common writings 168).
  The two encodings of 剝, 塡, 頰 and 𠮟 (JIS forms 剥, 填, 頬, 叱) count as one
  character (`universe.TABLE_FORM`); the report says what they would add if
  kept apart (20,929 readings, 874 and 628 sets, as up to 0.2.6).
  Native-type: single-kanji verb writings read with a kun reading (the rule of
  the RQ3 writing types, `universe.stratum`), so without Sino-Japanese verbs
  (感じる, 記す). Forms and readings that JMdict tags as irregular, outdated or
  rarely used (oK/iK/rK, ok/ik/rk: 合う read おう) count except in the last two rows.
- `make native-sets` → `data/native_sets.md`: the native-type verb sets of
  `universe.py` listed set by set (same selection), each character with its
  writings and first JMdict gloss; common writings in bold, ° for characters
  found only in oK/iK/rK forms, ★ for sets counted among common writings.
- `make fig-rq3` → `data/fig_rq3_hist.csv`, input for the article's pgfplots figure.

## Gloss circularity (`rq3_overlap.py`)
`make rq3-overlap` → `data/rq3_overlap.md`: how often native and Sinitic glosses
share an English content word (actual vs control), and the win rate after
excluding every pair in which either side shares one. Result (2026-12-19, kun
writings): shared word in 58% of actual pairs vs 0.7% of controls (Baxter–Sagart:
48%); without shared words, 85.3% (Unihan, 441 pairs) / 81.4% (B&S, 424) still win.

## Seed stability (`rq3_seeds.py`)
`make rq3-seeds` exports the pairs again with ten `eval-pairs` seeds per Sinitic
source (the actual pairs stay the same; only the random controls change) →
`data/rq3_seeds.md`: the share of actual pairs that beat their control, per seed
and as a range. The pool-based and within-set tests draw nothing at random.
Result (2026-12-19), *kun* writings over ten seeds: 92.0–93.4% (Unihan), 88.8–90.7% (Baxter–Sagart), 94.3–96.1% (Wiktionary); all writings vary by less than one point.

## Later kana mergers (`historical_kana.py`)
`OldJapanese.hs` flags only the kō/otsu syllables of Old Japanese. Later sound
changes also turned distinct words into modern homophones: *wo/o*, *wi/i*,
*we/e*, *h* between vowels (ハ行転呼) and the yotsugana (ぢ/じ, づ/ず).
`historical_kana.py` takes the historical kana spelling (歴史的仮名遣い) of each
writing from the English Wiktionary (`data/kaikki-Japanese.jsonl`, head-template
arguments `hhira` / `hist*`) and compares the spellings inside each native-type
set of `universe.py`:

```sh
make historical-kana     # -> data/historical_kana.md
```

Many Wiktionary entries lack the historical spelling, so the script reports
*candidates*, not decisions. The hand review is recorded in the script
(`VERIFIED`, `REJECTED`). The report also counts the readings that a
merger-aware hint would flag, checks the article's worked examples, and reruns
the RQ3 win rate without the readings of the verified sets.

Result (2026-12-19, release 0.2.6): of the 178 common native-type sets, 61
contain a syllable a merger may have produced (68 contain a kō/otsu syllable).
Genuine later-merger sets among them: おる (織 / 居・折) and たえる (絶 / 堪・耐), plus
ゆう through a variant reading of 言う. The category of common kanji forms in any
reading (184 sets, 63 susceptible) adds える (得 / 彫), いう and おう (合 / 負・追). In
the full set: 16 candidates, 5 genuine (also いる 入 / 居・率 and おす 押 / 食), 11
rejected. The worked examples (はかる, とる, みる, なおす, こす, かく, きく) each have one
historical spelling. RQ3 without the verified readings: unchanged (88.3%). The
historical spellings of the review are the reviewer's own, not taken from a dictionary.

## Checking the article (`check_article.py`)
`make check-article ARTICLE=path/to/article.md` compares the article with the
reports in `data/`. For every number the article quotes, the script rebuilds the
wording the article should contain from the reports (a table row, a sentence
with its figures) and looks for it in the article's Markdown source, the file
assembled for pandoc. Three kinds of check: *wording* (the sentence must occur),
*consistent* (a rounded statement such as "some 870", "about 93%" or a bound
"p < 10⁻⁶⁵" must agree with the exact figure) and *pinned* (where the article
romanises or paraphrases, as for the largest sets, the report must still say what
the sentence was written from). It also checks the unit-test count, the release
and DOI against `CITATION.cff`, and that every `make` target the article names
exists. Exit status 1 if a check fails, 2 if a report is missing; `-v` lists
every check. The checks follow the article as published with release 0.2.7 (106
checks, all passing); a rewritten sentence needs its check adjusted. Standard
library only; the article's source is not part of this repository.

## Graph fingerprint (`graph_fingerprint.py`)
`make graph-fingerprint` → `data/fingerprint/`: one file per node label and per
relationship type, with every item as a canonical JSON line (nodes identified by
their natural key), and `SUMMARY.txt` with the count and a SHA-256 per file. The
result depends neither on the driver nor on internal ids or the Neo4j version, so
two graphs compare with `diff A/SUMMARY.txt B/SUMMARY.txt`. Connection settings
come from the `KAKEHASHI_NEO4J_*` variables (HTTP port `KAKEHASHI_NEO4J_HTTP_PORT`,
default 7474). Result (2026-11-02): the graph built with bolty on Neo4j 5.26
equals the one built with hasbolt on Neo4j 4.4 (7 labels, 11 relationship types).
