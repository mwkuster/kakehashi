"""List of the native-type verb sets of the homophone-by-writing universe (F5).

`universe.py` counts the native-type verb sets (in all, among common writings,
among common kanji forms in any reading, and without outdated, irregular and
rarely used forms and readings). This script lists them, with the same
selection, so the counts can be looked up set by set:

  * a set = a reading with >= 2 kanji signatures among its verb writings;
  * native-type = each writing uses a single kanji (with okurigana) and is not
    a Sino-Japanese verb (愛する, 感じる);
  * search-only forms are skipped, okurigana variants count once, so do the two
    encodings of 剝 塡 頰 𠮟 (`universe.TABLE_FORM`), and only
    kanji writings count (`universe.is_kanji_writing`);
  * writings compete only if different kanji stand for overlapping parts of
    the reading (`universe.kanji_spans`), so しびれを切らす / 痺れをきらす is
    not a set; characters that compete with no other writing are left out.

For each character of a set the report gives its writings and the first sense
of the first JMdict entry that has the writing. Common (ke_pri) writings are in
bold; ° marks a character found only in oK / iK / rK forms. The sets are listed
twice: the common ones (common writings only), then all of them by reading.
Nothing is classified: the list mixes the classes (i)-(iii) of the article.

    python3 eval/native_sets.py [--data data] [--report data/native_sets.md]

Standard library only; reads the raw JMdict and KANJIDIC2 files, no database.
"""

import argparse
import collections
import re
from pathlib import Path

from universe import (frequent, frequent_form, is_kanji_writing, kata_to_hira, load_lexemes, native_verbs,
                      readings, signature, universe, usual)

GLOSS_WIDTH = 48

# Hepburn-style romanisation, without macrons (long vowels spelled out: とおる tooru)
ROMAJI = dict(zip(
    "あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん"
    "がぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽゐゑ",
    "a i u e o ka ki ku ke ko sa shi su se so ta chi tsu te to na ni nu ne no "
    "ha hi fu he ho ma mi mu me mo ya yu yo ra ri ru re ro wa o n "
    "ga gi gu ge go za ji zu ze zo da ji zu de do ba bi bu be bo pa pi pu pe po i e".split()))
SMALL_Y = {"ゃ": "a", "ゅ": "u", "ょ": "o"}

# gojūon rows for the headings of the full list
ROWS = [("あ", "あいうえお"), ("か", "かきくけこがぎぐげご"), ("さ", "さしすせそざじずぜぞ"),
        ("た", "たちつてとだぢづでど"), ("な", "なにぬねの"),
        ("は", "はひふへほばびぶべぼぱぴぷぺぽ"), ("ま", "まみむめも"), ("や", "やゆよ"),
        ("ら", "らりるれろ"), ("わ", "わゐゑをん")]


def romaji(s):
    s = kata_to_hira(s)
    out, i = "", 0
    while i < len(s):
        c, nxt = s[i], s[i + 1] if i + 1 < len(s) else ""
        if c == "っ" and nxt in ROMAJI:
            r = ROMAJI[nxt]
            out += "t" if r.startswith("ch") else r[0]
        elif nxt and nxt in SMALL_Y:
            r = ROMAJI.get(c, c)
            out += r[:-1] + SMALL_Y[nxt] if r[:-1] in ("sh", "ch", "j") else r[:-1] + "y" + SMALL_Y[nxt]
            i += 1
        elif c == "ん" and nxt and ROMAJI.get(nxt, "x")[0] in "aiueoy":
            out += "n'"
        elif c == "ー" and out and out[-1] in "aiueo":
            out += out[-1]
        else:
            out += ROMAJI.get(c, c)
        i += 1
    return out


def first_glosses(path):
    """(reading, kanji writing) -> first-sense gloss of the first entry that has it."""
    text = Path(path).read_text(encoding="utf-8")
    out = {}
    for e in re.findall(r"<entry>.*?</entry>", text, re.S):
        sense = re.search(r"<sense>(.*?)</sense>", e, re.S)
        g = "; ".join(re.findall(r"<gloss>(.*?)</gloss>", sense.group(1))) if sense else ""
        kebs = re.findall(r"<keb>(.*?)</keb>", e)
        for reb in re.findall(r"<reb>(.*?)</reb>", e):
            for keb in kebs:
                out.setdefault((reb, keb), g)
    return out


def source_versions(data):
    """JMdict creation date and KANJIDIC2 database version, from the file headers
    (everything before the first record: the DTD alone runs to several hundred lines)."""
    def header(path, first_record):
        text = Path(path).read_text(encoding="utf-8")
        i = text.find(first_record)
        return text if i < 0 else text[:i]
    jm = re.search(r"JMdict created: ([0-9-]+)", header(data / "JMdict_e", "<entry>"))
    kd = re.search(r"<database_version>(.*?)</database_version>",
                   header(data / "kanjidic2.xml", "<character>"))
    return (jm.group(1) if jm else "?"), (kd.group(1) if kd else "?")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data", type=Path)
    ap.add_argument("--report", default=None, type=Path)
    args = ap.parse_args()
    lex = load_lexemes(args.data / "JMdict_e")
    rd = readings(args.data / "kanjidic2.xml")
    gloss = first_glosses(args.data / "JMdict_e")

    # the selection of universe.py (main), unchanged
    nv = native_verbs(lex, rd)
    u_all = universe(nv)
    u_com = universe([l for l in nv if frequent(l)])
    u_wide = universe([l for l in nv if frequent_form(l)])       # common forms in any reading
    u_usual = universe([l for l in nv if usual(l)])

    # reading -> kanji -> {writings: {orth: level}, usual, gloss}; level 2 = common writing
    # (kanji form and reading tagged), 1 = common form in a reading that is not tagged, 0 = other
    sets = {r: collections.OrderedDict() for r in u_all}
    for l in nv:
        reb, keb = l[:2]
        if reb not in sets or not is_kanji_writing(keb) or signature(keb) not in u_all[reb]:
            continue                                                # competing kanji writings only
        d = sets[reb].setdefault(signature(keb)[0],
                                 {"writings": collections.OrderedDict(), "usual": False, "gloss": None})
        level = 2 if frequent(l) else (1 if frequent_form(l) else 0)
        d["writings"][keb] = max(level, d["writings"].get(keb, 0))
        d["usual"] |= usual(l)
        if d["gloss"] is None:
            d["gloss"] = gloss.get((reb, keb), "")
    for r in u_all:
        assert len(sets[r]) == len(u_all[r]), r

    def cell(reb, within=None, least=0):
        """The characters of a set with their writings. within: only the characters of
        that universe's set; least: only writings of at least that level."""
        parts = []
        for k, d in sets[reb].items():
            if within is not None and (k,) not in within[reb]:
                continue
            show = lambda w, lv: w if least == 2 else (f"**{w}**" if lv == 2 else (w + "†" if lv == 1 else w))
            ws = [show(w, lv) for w, lv in d["writings"].items() if lv >= least]
            g = d["gloss"].replace("|", "/")
            if len(g) > GLOSS_WIDTH:
                g = g[:GLOSS_WIDTH - 2].rstrip("; ,") + "…"
            parts.append(f"{', '.join(ws)}{'' if d['usual'] else '°'} *{g}*")
        return " · ".join(parts)

    jm, kd = source_versions(args.data)
    lines = [
        "# Native-type verb sets of the homophone-by-writing universe", "",
        f"From the raw JMdict_e (created {jm}) and KANJIDIC2 (database {kd}), with the "
        "selection of `universe.py`.", "",
        f"- native-type verb sets: {len(u_all):,}",
        f"- among common writings: {len(u_com):,}",
        f"- among common kanji forms in any reading (a category of its own): {len(u_wide):,}",
        f"- without outdated, irregular and rarely used kanji forms and readings (oK/iK/rK, ok/ik/rk): {len(u_usual):,}", "",
        "A set is a reading with at least two different kanji among its verb writings, each "
        "writing using a single kanji with okurigana; Sino-Japanese verbs (愛する, 感じる, 記す) and "
        "search-only forms are left out, okurigana variants count once, and so do the two "
        "encodings of 剝, 塡, 頰 and 𠮟 (剥, 填, 頬, 叱). Writings count as "
        "different only if different kanji stand for overlapping parts of the reading "
        "(しびれを切らす / 痺れをきらす is not a set). Some entries are set "
        "phrases that JMdict tags as verbs (コーヒーを入れる). The list mixes single-word "
        "splits, distinct words and Old Japanese artefacts; nothing is classified.", "",
        "Each character is given with its writings and the first sense of the first JMdict "
        "entry that has the writing. **Bold**: common writing (JMdict tags the kanji form and the "
        "reading). †: common kanji form in a reading that is not tagged. °: character found only "
        f"in irregular, outdated or rare forms or readings. ★: set also counted among common writings. Glosses are cut at "
        f"about {GLOSS_WIDTH - 3} characters.", "",
        f"## The {len(u_com)} sets among common writings", "",
        "Common writings only, by number of characters, then by reading.", "",
        "| reading | | n | characters (common writings) |", "|---|---|---|---|",
    ]
    for r in sorted(u_com, key=lambda r: (-len(u_com[r]), r)):
        lines.append(f"| {r} | *{romaji(r)}* | {len(u_com[r])} | {cell(r, within=u_com, least=2)} |")

    # the category of its own: sets among common kanji forms that need a reading without a tag
    extra = sorted(set(u_wide) - set(u_com))
    more = sorted(r for r in set(u_wide) & set(u_com) if u_wide[r] != u_com[r])
    lines += ["", "## Common kanji forms in a reading that is not marked common", "",
              f"A category of its own: the kanji form is common, the reading is not tagged (合う read おう, "
              f"描く read かく). {len(extra)} sets exist only in this way, {len(more)} sets of the list above "
              "gain a character. † marks the writings concerned.", "",
              "| reading | | n | | characters (common kanji forms) |", "|---|---|---|---|---|"]
    for r in extra + more:
        lines.append(f"| {r} | *{romaji(r)}* | {len(u_wide[r])} | {'new set' if r in extra else 'more characters'} "
                     f"| {cell(r, within=u_wide, least=1)} |")

    groups = collections.OrderedDict((h, []) for h, _ in ROWS)
    groups["other"] = []
    for r in sorted(u_all):
        h = next((h for h, chars in ROWS if kata_to_hira(r[0]) in chars), "other")
        groups[h].append(r)
    lines += ["", f"## All {len(u_all):,} sets", "",
              "By reading, grouped by the first kana. n = number of characters in all writings.", "",
              " · ".join(f"{h}行 ({len(rs)})" for h, rs in groups.items() if rs and h != "other")]
    for h, rs in groups.items():
        if not rs:
            continue
        lines += ["", f"### {h}行" if h != "other" else "### other", "",
                  "| reading | | n | ★ | characters and writings |", "|---|---|---|---|---|"]
        for r in rs:
            lines.append(f"| {r} | *{romaji(r)}* | {len(sets[r])} | {'★' if r in u_com else ''} | {cell(r)} |")

    text = "\n".join(lines) + "\n"
    (args.report or args.data / "native_sets.md").write_text(text, encoding="utf-8")
    print(f"native-type verb sets: {len(u_all):,} (common {len(u_com):,}, "
          f"without irregular forms and readings {len(u_usual):,}) -> {args.report or args.data / 'native_sets.md'}")


if __name__ == "__main__":
    main()
