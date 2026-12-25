"""Check the numbers of the article against the reports in data/.

The article "Writing Systems as Cultural Maps" (Grafematik 2026) quotes its
results from the reports that the Makefile targets write to data/. This script
rebuilds, for every such number, the wording the article should contain from
the reports themselves and looks for it in the article's Markdown source (the
file assembled for pandoc). A number that was changed in a report but not in
the text, or the other way round, shows up as a failed check.

What is checked: the universe and the native-type sets (§6.3, §7.1), the
similarity test with its controls and breakdowns (§7.2-7.4, Tables 6-7,
§8, §9.2, §10, abstract), the shared-vocabulary footnote (§8.1), the gloss
readings (§4.3, §7.6, Table 8, and the footnote on the list of characters
before 2010), the later mergers (§4.5, §6.4), the corpus
counts (Table 5), the similarity values of the worked examples (Tables 3-4),
the number of unit tests (§6.6), the release and its DOI (Appendix A), and
that every `make` target named in Table A2 exists.

Three kinds of check:
  * wording: a sentence built from the reports must occur in the article;
  * consistent: a rounded statement of the article ("some 870", "about 93%",
    "p < 10^-65") must agree with the exact figure of the reports;
  * pinned: where the article romanises or paraphrases (the largest sets, the
    merger sets), the report must still say what the article was written from.
    If such a check fails, the article's sentence needs a look, and then the
    pinned value here.

The checks follow the wording of the article as published with release 0.2.7;
a rewritten sentence needs its check adjusted. Run it after the targets that
write the reports (README, "Reproducing the article"):

    python3 eval/check_article.py --article PATH/TO/article.md [--data data] [-v]
    make check-article ARTICLE=PATH/TO/article.md

Standard library only. Exit status 1 if a check fails, 2 if a report is missing.
"""

import argparse
import csv
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
         10: "ten", 11: "eleven", 12: "twelve"}
SUPER = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def ordinal(share):
    """0.928 -> '93rd' (a percentile)."""
    n = round(float(share) * 100)
    return str(n) + ("th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def num(text):
    return int(str(text).replace(",", ""))


def pct(text):
    return float(str(text).rstrip("%"))


class Checker:
    def __init__(self, article, data):
        self.raw = Path(article).read_text(encoding="utf-8")
        flat = re.sub(r"`\\index\{[^`]*`\{=latex\}", "", self.raw)      # index commands
        self.flat = re.sub(r"\s+", " ", flat)
        self.data = Path(data)
        self.results = []                                              # (ok, kind, label, detail)

    # -- reports
    def read(self, name):
        return (self.data / name).read_text(encoding="utf-8")

    def rows(self, name):
        """The table rows of a Markdown report, as lists of cells."""
        return [[c.strip() for c in l.strip().strip("|").split("|")]
                for l in self.read(name).splitlines() if l.startswith("|") and not l.startswith("|---")]

    # -- checks
    def wording(self, label, expected):
        self.results.append((expected in self.flat, "wording", label, expected))

    def consistent(self, label, ok, detail):
        self.results.append((bool(ok), "consistent", label, detail))

    def pinned(self, label, wording, report_value, expected_value):
        ok = wording in self.flat and report_value == expected_value
        self.results.append((ok, "pinned", label, f"article: “{wording}”; report: {report_value}"))

    def find(self, pattern):
        """First match of a pattern in the article, or None (recorded as a failure by the caller)."""
        return re.search(pattern, self.flat)


# ---------------------------------------------------------------- sections

def universe(c):
    text = c.read("universe_report.md")
    rows = c.rows("universe_report.md")
    u = {r[0]: r for r in rows if len(r) == 3 and r[0] != "subset"}
    steps = {r[0]: r for r in rows if len(r) == 4 and r[0] != "subset"}        # signatures only | + competition | final
    N = lambda k: u[k][1]
    nat, natc = "native-type verbs (single kanji)", "native-type verbs, common"
    raw = re.search(r"dropping kanji-less forms\): ([\d,]+)", text).group(1)
    c.wording("§6.3 universe", f"modern Japanese contains {N('all writings')} readings")
    c.wording("§6.3 without the two rules", f"without the last two, there would be {steps['all writings'][1]}")
    c.wording("§6.3 raw spellings", f"Counting raw spellings instead would give {raw}")
    c.wording("§7.1 universe", f"yields {N('all writings')} readings")
    c.wording("§7.1 frequent readings", f"the number falls to {N('common writings')}")
    c.wording("§7.1 frequent forms in any reading", f"it would be {N('common forms in any reading')} if frequent forms were also counted")
    c.wording("§7.1 verb readings", f"JMdict has {N('verbs (all)')} verb readings")
    c.wording("§7.1 native-type sets", f"Of these, {N(nat)} are native-type sets")
    c.wording("§7.1 strict variant", f"({N('native-type verbs, without irregular forms and readings')} sets remain if kanji forms and readings that JMdict marks as outdated")
    c.wording("§7.1 without the two rules", f"there would be {steps[nat][1]} native-type sets")
    c.consistent("§7.1 'the frequent writings are not affected'", steps[natc][1] == steps[natc][3] and
                 "the frequent writings are not affected" in c.flat, f"frequent native-type sets before/after the two rules: {steps[natc][1]} / {steps[natc][3]}")
    c.wording("§7.1 frequent native-type sets", f"Among frequent writings, {N(natc)} such sets remain")
    c.wording("§10 frequent native-type sets", f"{N(natc)} of them among everyday writings")
    m = re.search(r"distinct set of characters: ([\d,]+) of ([\d,]+) readings \((\d+) groups.*?among common writings ([\d,]+) of ([\d,]+)", text)
    c.wording("§7.1 distinct sets of characters", f"The {m.group(2)} readings share {m.group(1)} distinct sets of characters, the {m.group(5)} frequent ones {m.group(4)}")
    m = re.search(r"only through a common form in a reading that is not tagged: (\d+) .*?sets that gain a character that way: (\d+)", text)
    c.wording("§7.1 rare readings: new sets and added characters",
              f"{WORDS[int(m.group(1))].capitalize()} more arise, and {WORDS[int(m.group(2))]} gain a character")
    # rounded statements
    for label, pattern, value in [("abstract / §7.1 / §10 'some … readings'", r"some (\d+) readings of native verbs", num(N(nat))),
                                  ("§7.1 'some … across the lexicon'", r"some (\d+) across the lexicon", num(N(nat)))]:
        m = c.find(pattern)
        c.consistent(label, m and abs(int(m.group(1)) - value) <= 5, f"article: {m.group(1) if m else 'not found'}; report: {value}")
    m = c.find(r"almost (\d+) readings of native verbs")
    c.consistent("§7.1 'almost … readings'", m and 0 < int(m.group(1)) - num(N(natc)) <= 5,
                 f"article: {m.group(1) if m else 'not found'}; report: {N(natc)}")
    # the largest sets, romanised in the article
    c.pinned("§7.1 largest sets", "*kō* (52 different characters), and *shi*, *kan* and *shō* (43 each)",
             u["all writings"][2].split(", そう")[0], "こう (52), し (43), かん (43), しょう (43)")
    c.pinned("§7.1 largest native-type sets", "*tsuku* (16 characters in all writings), *iru* (14), *toru* (11), and *yoru* and *kakeru* (10 each)",
             u[nat][2], "つく (16), いる (14), とる (11), よる (10), かける (10)")
    c.pinned("§7.1 largest frequent native-type sets", "*kaeru* (7), *tatsu*, *toru*, *iru* and *tsuku* (6 each)",
             u[natc][2], "かえる (7), たつ (6), とる (6), いる (6), つく (6)")
    return num(N(natc))


def strata(c, name):
    return {r[0]: r for r in c.rows(name) if r[0] != "stratum"}     # pairs, win, sign, rbc, med a, med c, z, log10 p


def similarity(c):
    st, sb, sw = strata(c, "rq3_strata.md"), strata(c, "rq3_strata_bs.md"), strata(c, "rq3_strata_wikt.md")
    kun = st["kun (both)"]
    row = lambda name, r: f"| {name} | {num(r[1]):,} | {r[5]} / {r[6]} | {r[2]} | {r[4]} | {r[7]} |"
    c.wording("Table 6 native writings", row("native (*kun*) writings", kun))
    c.wording("Table 6 Sino-Japanese, single character", row("Sino-Japanese, single character", st["on-single"]))
    c.wording("Table 6 compounds", row("compounds", st["compound"]))
    c.wording("Table 6 all", row("all", st["all"]))
    c.wording("§7.2 number of pairs", f"covers {num(st['all'][1]):,} pairs")
    c.wording("§7.2 native writings beat a random control", f"than a random character in {kun[2]} of pairs")
    c.wording("§7.2 medians", f"({kun[5]} against {kun[6]})")
    c.wording("§7.2 rank-biserial", f"(rank-biserial {kun[4]})")
    c.wording("§5.2 footnote: median of native writings", f"have a median of {float(kun[5]):.2f} (")
    m = c.find(r"all p < 10⁻([⁰¹²³⁴⁵⁶⁷⁸⁹]+) \(native writings: p < 10⁻([⁰¹²³⁴⁵⁶⁷⁸⁹]+)\)")
    if m:
        b_all, b_kun = (int(g.translate(SUPER)) for g in m.groups())
        weakest = max(int(st[k][8]) for k in ("kun (both)", "on-single", "compound", "all"))      # the rows of Table 6
        c.consistent("Table 6 caption: bound for all rows", weakest <= -b_all, f"article: p < 10^-{b_all}; weakest log10 p of the rows: {weakest}")
        c.consistent("Table 6 caption: bound for native writings", int(kun[8]) <= -b_kun, f"article: p < 10^-{b_kun}; log10 p: {kun[8]}")
    else:
        c.consistent("Table 6 caption: p bounds", False, "caption not found")
    m = c.find(r"better than a random character in about (\d+)% of all cases")
    c.consistent("abstract 'about …%'", m and abs(int(m.group(1)) - pct(kun[2])) <= 0.5, f"article: {m.group(1) if m else 'not found'}%; report: {kun[2]}")
    c.consistent("§9.2 'in more than nine cases out of ten'", "than a random character in more than nine cases out of ten" in c.flat and pct(kun[2]) > 90, kun[2])
    c.wording("§10 native writings", f"character in {kun[2]} of cases")
    # seeds
    m = re.search(r"## unihan.*?- kun: mean ([\d.]+)%, range ([\d.]+)%–([\d.]+)%", c.read("rq3_seeds.md"), re.S)
    c.wording("§7.2 ten seeds", f"gives between {m.group(2)}% and {m.group(3)}% (mean {m.group(1)}%)")
    # the category of its own
    rare = strata(c, "rq3_strata_rare.md")["kun (both)"]
    c.wording("§7.2 frequent forms in rare readings", f"of their {num(rare[1]):,} native pairs, {rare[2]} beat a random control")
    return st, sb, sw


def controls(c, st, sb, sw):
    text = c.read("rq3_controls.md")
    secs = re.split(r"\n## ", text)
    sec = lambda prefix: next(s for s in secs if s.startswith(prefix))
    def kunrow(s):                                   # pairs, mean pct, > median, > 90th, mean pct jōyō, > median jōyō
        return [x.strip() for x in re.search(r"\| kun \|.*", s).group(0).strip("|").split("|")]
    def within(s):
        m = re.search(r"comparisons: (\d+) \(ties \d+\) in (\d+) sets; own character fits better in \*\*([\d.]+)%", s)
        m2 = re.search(r"majority of wins ([\d.]+)%, exactly half ([\d.]+)%", s)
        return int(m.group(1)), int(m.group(2)), m.group(3), float(m2.group(1)), float(m2.group(2))
    cu, cb, cw = sec("Unihan"), sec("Baxter"), sec("Wiktionary")
    ku, kb, kw = kunrow(cu), kunrow(cb), kunrow(cw)
    wu, wb, ww = within(cu), within(cb), within(cw)
    c.wording("§7.2 pool percentile", f"at the {ordinal(ku[2])} percentile of the full pool, and {round(pct(ku[4]))}% of them lie in its top tenth")
    c.wording("§7.2 jōyō pool", f"{ku[6]} are still above its median")
    c.wording("§7.2 within-set", f"it wins {wu[2]}% of {wu[0]:,} comparisons in {wu[1]} sets")
    c.wording("§7.2 within-set, per set", f"In {round(wu[3])}% of the sets it wins the majority, and in {round(wu[4])}% exactly half")
    c.wording("§8.2 sets with a majority of wins", f"({round(wu[3])}% with a majority of wins)")
    c.wording("§10 within-set", f"closer than the other characters with the same reading in {wu[2]}%")
    m = c.find(r"In (almost|more than) (\w+) cases out of ten, it is also closer")
    tens = {v: k * 10 for k, v in WORDS.items()}
    if m and m.group(2) in tens:
        t, x = tens[m.group(2)], float(wu[2])
        ok = t < x < t + 10 if m.group(1) == "more than" else t - 5 <= x < t
        c.consistent("§9.2 within-set 'cases out of ten'", ok, f"article: {m.group(1)} {m.group(2)}; report: {wu[2]}%")
    else:
        c.consistent("§9.2 within-set 'cases out of ten'", False, "sentence not found")
    kun_u, kun_b, kun_w = st["kun (both)"], sb["kun (both)"], sw["kun (both)"]
    c.wording("Table 7 row 1", f"| actual > one random control | {kun_u[2]} ({num(kun_u[1]):,}) | {kun_b[2]} ({num(kun_b[1]):,}) | {kun_w[2]} ({num(kun_w[1]):,}) |")
    c.wording("Table 7 row 2", f"| actual above median of full pool | {ku[3]} | {kb[3]} | {kw[3]} |")
    c.wording("Table 7 row 3", f"| actual in top 10% of full pool | {ku[4]} | {kb[4]} | {kw[4]} |")
    c.wording("Table 7 row 4", f"| actual above median of jōyō pool | {ku[6]} | {kb[6]} | {kw[6]} |")
    c.wording("Table 7 row 5", f"| own character beats other characters of the same set | {wu[2]}% ({wu[0]:,} comparisons, {wu[1]} sets) | "
                               f"{wb[2]}% ({wb[0]:,}; {wb[1]}) | {ww[2]}% ({ww[0]:,}; {ww[1]}) |")
    c.wording("§7.4 Wiktionary", f"{kun_w[2]} of native writings beat a random control, and {ww[2]}% beat the other characters of their set")
    c.wording("§8.1 Old Chinese", f"writings outdo a random control in {kun_b[2]} of cases, and their own character beats the other characters of the same set in {wb[2]}%")
    # breakdown of the within-set result
    verbs = re.search(r"by kind of pair: both verbs ([\d.]+%) \((\d+) comparisons", cu)
    fifths = re.search(r"fifths from least to most similar: ([\d.% ·]+)", cu).group(1).split(" · ")
    close = re.search(r"cosine ≥ 0.5\): own character fits better in ([\d.]+%) of (\d+) comparisons", cu)
    c.wording("§7.2 by similarity of meaning", "won in " + ", ".join(fifths[:-1]) + f" and {fifths[-1]} of cases")
    c.wording("§7.2 pairs of verbs", f"are won in {verbs.group(1)} of {num(verbs.group(2)):,} comparisons")
    c.wording("§7.2 nearly coinciding glosses", f"The {close.group(2)} comparisons between writings whose native glosses nearly coincide")
    c.wording("§7.2 nearly coinciding glosses, share", f"are won in {close.group(1)}. The own character")
    # period anchoring
    c.wording("§7.3 Old Chinese against modern", f"writings: {sb['all'][2]} against {st['all'][2]})")
    m = re.search(r"Pairs scored with both sources: (\d+)\. On these the actual pair beats its random control in ([\d.]+%) with modern", text)
    c.wording("§7.3 the same pairs", f"on the same {num(m.group(1)):,} pairs the modern glosses still win in {m.group(2)}")
    period = sec("C. Period")
    crow = lambda group: [x.strip() for x in re.search(rf"\| kun \| {re.escape(group)}.*", period).group(0).strip("|").split("|")]
    miss, high = crow("miss (< median)"), crow("high (≥ 75th)")
    c.wording("§7.3 writings below the median", f"the {miss[2]} native writings that rank below the pool median under modern glosses rise on average from "
              f"the {ordinal(miss[3])} to the {ordinal(miss[4])} percentile under Old Chinese glosses, and {round(pct(miss[6]))}% of them now rank above the median")
    c.wording("§7.3 top quarter", f"from the {ordinal(high[3])} to the {ordinal(high[4])} percentile")
    for w in ["計る", "図る", "治す"]:
        m = re.search(rf"{w}: modern pct ([\d.]+) → OC pct ([\d.]+)", text)
        c.wording(f"§7.3 {w}", f"from the {ordinal(m.group(1))} to the {ordinal(m.group(2))} percentile")


def overlap(c):
    ov = {(r[0], r[1]): r for r in c.rows("rq3_overlap.md")}
    a, b = ov[("Unihan", "kun")], ov[("Baxter–Sagart", "kun")]
    whole = lambda x: f"{round(pct(x))}%"
    c.wording("§8.1 footnote: shared words", f"content word in {whole(a[3])} of actual pairs, but only in {a[4]} of controls")
    c.wording("§8.1 footnote: Old Chinese", f"almost as often ({whole(b[3])})")
    ma, mb = re.match(r"([\d.]+%) \((\d+)\)", a[6]), re.match(r"([\d.]+%) \((\d+)\)", b[6])
    c.wording("§8.1 footnote: without shared words", f"in {ma.group(1)} of the remaining {ma.group(2)} pairs with modern glosses and in "
                                                      f"{mb.group(1)} of {mb.group(2)} pairs with Old Chinese glosses")


def gloss_readings(c):
    text = c.read("fossil_report.md")
    npairs = int(re.search(r"Pairs: (\d+)", text).group(1))
    block = text.split("**all**")[1].split("**verbs**")[0]
    rows = [[x.strip() for x in l.strip().strip("|").split("|")] for l in block.splitlines()
            if l.startswith("| ") and not l.startswith("| class")]
    # the overall share is not in the report (its class shares are rounded): recompute it
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import fossil
    written, common = fossil.load_written(c.data / "JMdict_e")
    pairs, _ = fossil.load_pairs(c.data / "kanjidic2.xml", written, common)
    c.consistent("§7.6 the classes add up to the pairs", sum(int(r[1]) for r in rows) == npairs == len(pairs), f"{npairs} pairs")
    c.wording("§7.6 pairings", f"Of {npairs:,} pairings")
    c.wording("§7.6 gloss-only overall", f"one of its *kun* readings, {sum(not p[2] for p in pairs) / len(pairs):.1%} are never used")
    names = {"1:1": "character and native word are linked only to each other", "A only": "the character has several *kun* readings",
             "B only": "the native word is written with several characters", "A and B": "both"}
    for r in rows:
        c.wording(f"Table 8 {r[0]}", f"| {names[r[0]]} | {int(r[1]):,} | {r[2]} |")
    cell = re.search(r"\| 4\+ \| .*\| ([\d.]+%) \(\d+\) \|\s*$", text, re.M).group(1)
    c.wording("§7.6 verbs, both highly connected", f"the share reaches {cell} where both")
    hakaru = [l for l in text.split("## 4. Example: はかる")[1].split("\n## ")[0].splitlines() if l.startswith("- ")]
    kind = lambda k: [l[2] for l in hakaru if l.endswith(k)]
    n, common_, gloss = len(hakaru), kind("common writing"), kind("gloss-only")
    c.wording("§4.3 characters with the reading hakaru", f"lists {WORDS[n]} characters for general use")
    for label, intro, chars in [("§4.3 common writings of hakaru", f"Only {WORDS[len(common_)]} of them (", common_),
                                ("§4.3 gloss readings of hakaru", f"The other {WORDS[len(gloss)]} (", gloss)]:
        m = c.find(re.escape(intro) + r"([^)]*)\)")
        c.consistent(label, m and sorted(m.group(1).replace(", ", "")) == sorted(chars),
                     f"article: {m.group(1) if m else 'not found'}; report: {''.join(chars)}")
    c.consistent("§7.6 hakaru: 'half of the …'", len(gloss) * 2 == n and f"half of the {WORDS[n]} characters" in c.flat,
                 f"{len(gloss)} gloss readings of {n} characters")
    # the footnote of §7.6: the same count for the list of characters as it stood before 2010
    sec = text.split("## 5. The list before the revision of 2010")[1]
    table = [[x.strip() for x in l.strip().strip("|").split("|")] for l in sec.splitlines() if l.startswith("| ")]
    row = {r[0]: r for r in table}
    added, others, before = row["added in 2010"], row["other characters of the list of 2010"], row["list before 2010"]
    n_added = re.search(r"\((\d+) characters added", sec).group(1)
    c.wording("§7.6 footnote: characters added in 2010", f"The {n_added} characters added to it in 2010")
    c.wording("§7.6 footnote: their gloss readings",
              f"have gloss readings in {added[4]} of their pairings, against {others[4]} for the other characters")
    c.wording("§7.6 footnote: list before 2010", f"the overall share is {before[4]} (of {int(before[2]):,} pairings)")
    old = [row[k][2] for k in ("1:1", "A only", "B only", "A and B")]
    verbs_old = re.search(r"\(as section 3\): ([\d.]+%)", sec).group(1)
    c.wording("§7.6 footnote: shares by position and among verbs",
              f"are {old[0]}, {old[1]}, {old[2]} and {old[3]}, and the share among verbs is {verbs_old}")
    new = [r[2] for r in rows]
    rank = lambda xs: sorted(range(4), key=lambda i: pct(xs[i]))
    c.consistent("§7.6 footnote: 'lower, but in the same order'",
                 all(pct(o) < pct(n_) for o, n_ in zip(old, new)) and pct(verbs_old) < pct(cell) and rank(old) == rank(new)
                 and "lower, but in the same order" in c.flat,
                 f"before 2010: {' / '.join(old)}, verbs {verbs_old}; list of 2010: {' / '.join(new)}, verbs {cell}")


def mergers(c, n_frequent_sets):
    text = c.read("historical_kana.md")
    allv = text.split("## native-type verbs: ")[1].split("## native-type verbs, common")[0]
    com = text.split("## native-type verbs, common: ")[1].split("## native-type verbs, ")[0]
    ncom = int(re.match(r"(\d+) sets", com).group(1))
    c.consistent("universe and merger check agree on the frequent sets", ncom == n_frequent_sets, f"{ncom} / {n_frequent_sets}")
    c.wording("§4.5 frequent native-type sets", f"Among the {ncom} common native-type sets")
    flagged = re.search(r"kō/otsu-flagged sets in this subset: (\d+)", com).group(1)
    c.wording("§4.5 sets with a vowel-class syllable", f"This compares with {flagged} sets that contain a syllable with a vowel-class distinction")
    candidates = re.search(r"\| candidate \| (\d+)", allv).group(1)
    rejected = len(re.findall(r"^- [^*].*: .* (?:is|are) also ", text.split("Rejected candidates:")[1], re.M))
    c.wording("§6.4 candidates of the script", f"of the {candidates} native-type sets the script reported, {rejected} proved on inspection")
    m = re.search(r"Verified later-merger sets among common writings: (.*?); among common kanji forms in any reading: (.*?); in all writings", text)
    frequent, wider = m.group(1).split(), m.group(2).split()
    extra = sorted(set(wider) - set(frequent))
    c.pinned("§4.5 later mergers among frequent sets", "such mergers account for two sets (*oru*, *taeru*), or three with *yū*",
             " ".join(frequent), "おる たえる ゆう")
    c.pinned("§4.5 later mergers among rare readings", "add three more: *eru* (彫る beside 得る), *iu* (結う beside 言う) and *ō* (合う beside 負う and 追う)",
             " ".join(extra), " ".join(sorted(["える", "いう", "おう"])))
    c.pinned("§6.4 sets the script had missed", "found three that the script had missed",
             " ".join(sorted(s for s in wider if s not in ("える", "おる", "たえる"))), " ".join(sorted(["いう", "ゆう", "おう"])))


def corpus(c):
    rep = {r[0]: r[1] for r in c.rows("report.md") if len(r) == 2 and r[1].isdigit()}
    c.wording("Table 5 KANJIDIC2", f"{int(rep['Sign nodes']):,} characters, {int(rep['Reading nodes']):,} readings")
    c.wording("Table 5 JMdict", f"{int(rep['Lexeme nodes']):,} word–writing nodes, {int(rep['Concept nodes']):,} senses")


def examples(c):
    load = lambda name: {(r["reading"], r["orthography"]): float(r["cosine"])
                         for r in csv.DictReader(open(c.data / name, encoding="utf-8"))}
    sim, sim_oc = load("sim_scores.csv"), load("sim_scores_bs.csv")
    two = lambda x: f"{x:.2f}"
    for w in ["測る", "計る", "量る", "図る", "諮る"]:
        line = next((l for l in c.raw.splitlines() if l.startswith(f"| {w} |")), "")
        c.consistent(f"Table 3 {w}", line.rstrip(" |").endswith(two(sim[("はかる", w)])), f"report: {two(sim[('はかる', w)])}; article row ends: …{line[-14:]}")
    c.wording("§5.1 Old Chinese values", f"the values rise to {two(sim_oc[('はかる', '計る')])} and {two(sim_oc[('はかる', '図る')])}")
    for reading, ws in [("とる", ["取る", "執る", "捕る", "採る", "摂る", "撮る"]), ("みる", ["見る", "観る", "診る", "看る"]),
                        ("なおす", ["直す", "治す"]), ("こす", ["越す", "超す"])]:
        c.wording(f"Table 4 {reading}", " · ".join(two(sim[(reading, w)]) for w in ws))


def release(c):
    cff = (REPO / "CITATION.cff").read_text(encoding="utf-8")
    version = re.search(r"^version: (\S+)", cff, re.M).group(1)
    m = re.search(r"value: (\S+)\n\s+description: \"Version (\S+), the version used for the Grafematik 2026 article\"", cff)
    c.consistent("CITATION.cff names this version as the article's", m and m.group(2) == version,
                 f"version {version}; article's version in CITATION.cff: {m.group(2) if m else 'none'}")
    c.wording("Appendix A: release", f"this article is release {version} (commit `")
    if m:
        c.wording("Appendix A: DOI", f"archived on Zenodo as <https://doi.org/{m.group(1)}>")
    tests = len(re.findall(r'^\s*it "', (REPO / "test" / "Spec.hs").read_text(encoding="utf-8"), re.M))
    c.wording("§6.6 unit tests", f"covered by {tests} unit tests")
    makefile = (REPO / "Makefile").read_text(encoding="utf-8")
    targets = set(re.findall(r"^([A-Za-z0-9_-]+):", makefile, re.M))
    named = [t for cmd in re.findall(r"`make ([a-z0-9 -]+)`", c.raw) for t in cmd.split()]
    missing = sorted(set(named) - targets)
    c.consistent("Appendix A: every make target named exists", named and not missing, f"{len(set(named))} targets named; missing: {missing or 'none'}")


def main():
    ap = argparse.ArgumentParser(description="Check the numbers of the article against the reports in data/.")
    ap.add_argument("--article", required=True, type=Path, help="the article's Markdown source (as assembled for pandoc)")
    ap.add_argument("--data", default=REPO / "data", type=Path)
    ap.add_argument("-v", "--verbose", action="store_true", help="list every check, not only the failures")
    args = ap.parse_args()
    c = Checker(args.article, args.data)
    state = {}
    sections = [
        ("universe", lambda: state.update(frequent=universe(c))),
        ("similarity test", lambda: state.update(strata=similarity(c))),
        ("controls", lambda: controls(c, *state["strata"])),
        ("shared vocabulary", lambda: overlap(c)),
        ("gloss readings", lambda: gloss_readings(c)),
        ("later mergers", lambda: mergers(c, state["frequent"])),
        ("corpus", lambda: corpus(c)),
        ("worked examples", lambda: examples(c)),
        ("release", lambda: release(c)),
    ]
    for name, run in sections:
        try:
            run()
        except FileNotFoundError as exc:
            print(f"check-article: {exc.filename} is missing: run the targets that write the reports first "
                  f"(README, 'Reproducing the article')", file=sys.stderr)
            return 2
        except Exception as exc:          # a report of another version, or a section that depends on a failed one
            c.consistent(f"{name}: could not be checked", False, f"{type(exc).__name__}: {exc} "
                         "(a report that does not have the expected form?)")
    failed = [r for r in c.results if not r[0]]
    for ok, kind, label, detail in c.results:
        if args.verbose or not ok:
            print(f"{'ok  ' if ok else 'FAIL'} [{kind}] {label}" + ("" if ok and kind == "wording" else f"\n       {detail}"))
    print(f"check-article: {len(c.results)} checks, {len(c.results) - len(failed)} pass, {len(failed)} fail")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
