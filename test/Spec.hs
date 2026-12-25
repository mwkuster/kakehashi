module Main where

import Data.List (sort)
import Data.Maybe (fromJust)
import qualified Data.Map.Strict as Map
import qualified Data.Text as T
import qualified Data.Text.Lazy as TL
import Kakehashi.Bolt (Value (..))
import Test.Hspec

import Kakehashi.Export.Csv (csvField)
import Kakehashi.Export.Latex (latexEscape)
import Kakehashi.Ingest.BaxterSagart (BSRow (..), bsId, parseRow)
import Kakehashi.Ingest.Jmdict (PLexeme (..), lexemesFromText, lexemesFromTextWith, parseExpressionList)
import qualified Data.Set as Set
import Kakehashi.Ingest.Kanjidic (isJoyo, splitKun, variantLinksFromText)
import Kakehashi.Ingest.Kyujitai (confirmedPairs, parseCuratedPairs, shinKyuPairsFromVariants)
import Kakehashi.Ingest.Similarity (SimRow (..), parseScores)
import Kakehashi.Ingest.Sinitic (SinRow (..), parseSiniticRow)
import Kakehashi.Ingest.Unihan (parseReadingLine)
import Kakehashi.Kanji (competes, isKanji, isKanjiWriting, kanjiCodepoints, kanjiSignature, kanjiSpans)
import Kakehashi.Model
import Kakehashi.OldJapanese (jtkSusceptible, koOtsuMora)
import Kakehashi.Export.Curation (renderCuration)
import Kakehashi.Ingest.Alignment
  (AlignmentRow (..), CurationFile (..), parseCuration, sameAlignment)
import Kakehashi.Export.Worksheet (renderWorksheet)
import Kakehashi.Query.Eval (Actual (..), EvalPair (..), samplePairs)
import Kakehashi.Query.Homophone
  (HomophoneSet (..), RawWriting (..), Writing (..), refineSet)
import Kakehashi.Query.Lens (okuriganaSplit)
import Kakehashi.Query.Worksheet (Worksheet (..), WsRow (..), WsSign (..), collapseRows, rowSigns)

main :: IO ()
main = hspec $ do
  describe "Kakehashi.Model" $ do
    it "constructs a Sign" $ do
      let s = Sign { signCodepoint = 0x6E2C  -- 測
                   , signRadical   = Just 85
                   , signStrokes   = Just 12
                   , signJoyo      = True
                   , signUnihanId  = Just "U+6E2C"
                   }
      signCodepoint s `shouldBe` 0x6E2C

  describe "Kakehashi.Ingest.Kanjidic.splitKun" $ do
    it "splits a reading with okurigana" $
      splitKun "はか.る" `shouldBe` ("はかる", Just "る")
    it "handles a reading without okurigana" $
      splitKun "もと" `shouldBe` ("もと", Nothing)
    it "strips a leading affix marker" $
      splitKun "-もと" `shouldBe` ("もと", Nothing)
    it "strips a trailing affix marker" $
      splitKun "あい-" `shouldBe` ("あい", Nothing)
    it "keeps okurigana after stripping affix markers" $
      splitKun "あ.う" `shouldBe` ("あう", Just "う")

  describe "Kakehashi.Ingest.Kanjidic.isJoyo" $ do
    it "treats kyōiku grades 1–6 as jōyō" $
      map (isJoyo . Just) [1 .. 6] `shouldBe` replicate 6 True
    it "treats grade 8 (general-use) as jōyō" $
      isJoyo (Just 8) `shouldBe` True
    it "treats grade 7 (unused) as non-jōyō" $
      isJoyo (Just 7) `shouldBe` False
    it "treats jinmeiyō grades 9–10 as non-jōyō" $
      map (isJoyo . Just) [9, 10] `shouldBe` [False, False]
    it "treats ungraded kanji as non-jōyō" $
      isJoyo Nothing `shouldBe` False

  describe "Kakehashi.Kanji.kanjiCodepoints" $ do
    it "extracts the kanji codepoint, dropping okurigana kana" $
      kanjiCodepoints "測る" `shouldBe` [0x6E2C]
    it "extracts multiple distinct kanji in order" $
      kanjiCodepoints "取り消す" `shouldBe` [0x53D6, 0x6D88]
    it "returns nothing for an all-kana writing" $
      kanjiCodepoints "ひらがな" `shouldBe` []
    it "deduplicates a repeated kanji" $
      kanjiCodepoints "段段" `shouldBe` [0x6BB5]

  describe "Kakehashi.Kanji.kanjiSignature" $ do
    it "gives the two encodings of 剝 塡 頰 𠮟 one signature, in the form of the table" $ do
      kanjiSignature "剥く"   `shouldBe` kanjiSignature "剝く"
      kanjiSignature "補填"   `shouldBe` [0x88DC, 0x5861]
      kanjiSignature "頬張る" `shouldBe` kanjiSignature "頰張る"
      kanjiSignature "叱る"   `shouldBe` [0x20B9F]
    it "leaves every other character alone, and kanjiCodepoints keeps the encoding" $ do
      kanjiSignature "測る"   `shouldBe` [0x6E2C]
      kanjiCodepoints "剥く"  `shouldBe` [0x5265]

  describe "Kakehashi.Kanji.kanjiSpans" $ do
    it "aligns a kanji with the part of the reading it stands for" $ do
      kanjiSpans "しびれをきらす" "しびれを切らす" `shouldBe` Just [("切", 4, 5)]
      kanjiSpans "しびれをきらす" "痺れをきらす"   `shouldBe` Just [("痺", 0, 2)]
    it "normalises katakana in reading and writing" $
      kanjiSpans "コーヒーをいれる" "コーヒーを入れる" `shouldBe` Just [("入", 5, 6)]
    it "aligns each run of kanji between the kana" $
      kanjiSpans "おいかける" "追い掛ける" `shouldBe` Just [("追", 0, 1), ("掛", 2, 3)]
    it "treats 々 as part of the kanji run" $
      kanjiSpans "ひとびと" "人々" `shouldBe` Just [("人々", 0, 4)]
    it "matches kana leniently: ー, the counter ケ/ヶ, dakuten, historical spellings" $ do
      kanjiSpans "かみひこうき" "紙ヒコーキ" `shouldBe` Just [("紙", 0, 2)]
      kanjiSpans "いっかげつ" "一ケ月"     `shouldBe` Just [("一", 0, 2), ("月", 3, 5)]
      kanjiSpans "かげつ" "ヶ月"          `shouldBe` Just [("月", 1, 3)]
      kanjiSpans "ことほき" "寿ぎ"         `shouldBe` Just [("寿", 0, 3)]
      kanjiSpans "さぶらう" "侍ふ"         `shouldBe` Just [("侍", 0, 3)]
    it "gives Nothing when the kana do not match the reading" $
      kanjiSpans "はかる" "計り" `shouldBe` Nothing

  describe "Kakehashi.Kanji.competes" $ do
    it "is false for kanji on different parts of the reading" $
      competes True (Just [("切", 4, 5)]) (Just [("痺", 0, 2)]) `shouldBe` False
    it "is true for different kanji on overlapping parts" $
      competes True (Just [("表", 0, 3)]) (Just [("現", 0, 2)]) `shouldBe` True
    it "takes a kanji that both runs contain to stand for the same part, within one word" $ do
      -- 挨拶代わり / あいさつ代わり: 代 in both
      competes True (Just [("挨拶代", 0, 6)]) (Just [("代", 4, 6)]) `shouldBe` False
      competes True (Just [("会社", 0, 4)]) (Just [("会者", 0, 4)]) `shouldBe` True
    it "lets two different words compete on nested kanji (風 / 風邪)" $
      competes False (Just [("風", 0, 2)]) (Just [("風邪", 0, 2)]) `shouldBe` True
    it "is true when a writing cannot be aligned" $
      competes True Nothing (Just [("人", 0, 2)]) `shouldBe` True
    it "is false for the two encodings of one character (剥 / 剝)" $
      competes False (Just [("剥", 0, 1)]) (Just [("剝", 0, 1)]) `shouldBe` False

  describe "Kakehashi.Kanji.isKanji" $ do
    it "accepts a CJK Unified ideograph" $
      isKanji 0x6E2C `shouldBe` True
    it "rejects hiragana" $
      isKanji 0x308B `shouldBe` False  -- る
    it "rejects the iteration mark 々" $
      isKanji 0x3005 `shouldBe` False

  describe "Kakehashi.Kanji.isKanjiWriting" $ do
    it "accepts kanji with kana, 々 and the counter ヶ" $
      map isKanjiWriting ["測る", "人々", "ヶ月", "紙ヒコーキ"] `shouldBe` replicate 4 True
    it "rejects kana-only forms and forms with numerals, Latin letters or symbols" $
      map isKanjiWriting ["ひらがな", "１月", "Ｘ線", "過・現・未", "１０万"] `shouldBe` replicate 5 False

  describe "Kakehashi.Query.Homophone.refineSet" $ do
    let raw o p = RawWriting o (Just p) Nothing Nothing ["1"]  -- one JMdict entry
        rawE e o p = RawWriting o (Just p) Nothing Nothing [e]
    it "collapses okurigana variants of the same kanji" $
      -- 上がる / 上る share kanji 上; 挙がる is a second kanji → size 2, not 3
      fmap hsSize (refineSet 2 ("あがる",
        [raw "上がる" "v5", raw "上る" "v5", raw "挙がる" "v5"]))
        `shouldBe` Just 2
    it "drops kana-only writings (the こう/公 case)" $
      -- only 公 carries kanji; こう (kana) is dropped → 1 writing → below min 2
      refineSet 2 ("こう", [raw "公" "n", RawWriting "こう" Nothing Nothing Nothing []])
        `shouldBe` Nothing
    it "keeps distinct-kanji sets and records collapsed forms as variants" $ do
      let hs = fromJust $ refineSet 2 ("はかる",
            [raw "測る" "v5r", raw "測ル" "v5r", raw "計る" "v5r"])
      hsSize hs `shouldBe` 2
      map wOrthography (hsWritings hs) `shouldBe` ["測る", "計る"]
      wVariants (head (hsWritings hs)) `shouldBe` ["測ル"]
    it "drops writings that differ only in which part is written in kana" $ do
      refineSet 2 ("しびれをきらす", [raw "しびれを切らす" "v5s", raw "痺れをきらす" "v5s"])
        `shouldBe` Nothing
      refineSet 2 ("おいかける", [raw "追いかける" "v1", raw "追い掛ける" "v1"])
        `shouldBe` Nothing
    it "keeps different kanji for the same part of the reading" $ do
      fmap hsSize (refineSet 2 ("いれる", [raw "入れる" "v1", raw "淹れる" "v1"]))
        `shouldBe` Just 2
      -- okurigana variants overlap: 表 = あらわ, 現 = あら
      fmap hsSize (refineSet 2 ("あらわす", [raw "表す" "v5s", raw "現わす" "v5s"]))
        `shouldBe` Just 2
    it "leaves out a member that competes with no other writing" $
      -- かき込む (込 = こ) competes neither with 書き込む nor 掻き込む (書 / 掻 = か)
      fmap (map wOrthography . hsWritings)
        (refineSet 2 ("かきこむ", [raw "かき込む" "v5m", raw "書き込む" "v5m", raw "掻き込む" "v5m"]))
        `shouldBe` Just ["掻き込む", "書き込む"]
    it "drops forms with characters other than kanji and kana (１月 beside 一月)" $
      refineSet 2 ("いちがつ", [raw "一月" "n", raw "１月" "n"]) `shouldBe` Nothing
    it "takes a shared kanji inside a run to stand for the same part" $ do
      -- 挨拶代わり / あいさつ代わり / 挨拶がわり: one word, partly in kana
      refineSet 2 ("あいさつがわり",
        [raw "挨拶代わり" "n", raw "あいさつ代わり" "n", raw "挨拶がわり" "n"]) `shouldBe` Nothing
      -- ヶ月 (ヶ = か) / 箇月 / か月: 月 stands for げつ in all three
      refineSet 2 ("かげつ", [raw "ヶ月" "ctr", raw "箇月" "ctr", raw "か月" "ctr"]) `shouldBe` Nothing
      -- 所々 / 処々: different kanji for ところ
      fmap hsSize (refineSet 2 ("ところどころ", [raw "所々" "n", raw "処々" "n"])) `shouldBe` Just 2
    it "keeps different words with nested kanji as a set (風 'wind' / 風邪 'a cold')" $
      fmap hsSize (refineSet 2 ("かぜ", [rawE "1" "風" "n", rawE "2" "風邪" "n"])) `shouldBe` Just 2
    it "does not make a set of the two encodings of one character" $ do
      -- 剥がす / 剥す / 剝がす: one character, JIS form and form of the table
      refineSet 2 ("はがす", [raw "剥がす" "v5s", raw "剥す" "v5s", raw "剝がす" "v5s"]) `shouldBe` Nothing
      -- 向く beside 剥く / 剝く: two characters, not three
      let hs = fromJust $ refineSet 2 ("むく", [raw "向く" "v5k", rawE "2" "剥く" "v5k", rawE "2" "剝く" "v5k"])
      hsSize hs `shouldBe` 2
      -- the signs are those of the representative writing, as encoded
      map wSigns (hsWritings hs) `shouldBe` [["剝"], ["向"]]
      fmap (map wSigns . hsWritings) (refineSet 2 ("むく", [raw "向く" "v5k", rawE "2" "剥く" "v5k"]))
        `shouldBe` Just [["剥"], ["向"]]
    it "carries the representative's priority through the collapse" $ do
      let hs = fromJust $ refineSet 2 ("はかる",
            [ RawWriting "測る" (Just "v5r") (Just "ichi1,news1") (Just "to measure") ["1600650"]
            , RawWriting "計る" (Just "v5r") (Just "ichi1") (Just "to measure") ["1600650"] ])
      wPriority (head (hsWritings hs)) `shouldBe` Just "ichi1,news1"
      wGloss    (head (hsWritings hs)) `shouldBe` Just "to measure"

  -- Real homophone-by-writing sets surfaced by the F5 analysis (common verbs):
  -- one spoken word, several kanji each carrying a distinct concept — the same
  -- phenomenon as はかる. Glosses are the JMdict sense-1 first clauses.
  describe "homophone-by-writing exemplars (data-derived, like はかる)" $ do
    let w o g = RawWriting o (Just "v5r,vt") (Just "ichi1") (Just g) []
        glossFor o hs = lookup o [ (wOrthography x, wGloss x) | x <- hsWritings hs ]
        sized n reading raws = do
          let hs = fromJust $ refineSet 2 (reading, raws)
          hsSize hs `shouldBe` n
          sort (map wOrthography (hsWritings hs)) `shouldBe` sort (map rwOrthography raws)
          pure hs

    it "とる — 6 kanji, 6 concepts (take / conduct / catch / adopt / ingest / photograph)" $ do
      hs <- sized 6 "とる"
        [ w "取る" "to take"
        , w "執る" "to take (trouble); to command (an army)"
        , w "捕る" "to catch (an animal)"
        , w "採る" "to adopt (a method); to decide on"
        , w "摂る" "to ingest (e.g. vitamins)"
        , w "撮る" "to take (a photograph)"
        ]
      glossFor "撮る" hs `shouldBe` Just (Just "to take (a photograph)")
      glossFor "摂る" hs `shouldBe` Just (Just "to ingest (e.g. vitamins)")

    it "きく — 5 kanji clustering into 3 concepts (be effective / hear / ask)" $ do
      hs <- sized 5 "きく"
        [ w "利く" "to be effective"
        , w "効く" "to be effective"
        , w "聞く" "to hear"
        , w "聴く" "to listen"
        , w "訊く" "to ask; to enquire"
        ]
      glossFor "訊く" hs `shouldBe` Just (Just "to ask; to enquire")
      glossFor "効く" hs `shouldBe` Just (Just "to be effective")

    it "なおす — the minimal pair 治す (cure) vs 直す (fix)" $ do
      hs <- sized 2 "なおす"
        [ w "治す" "to cure; to heal"
        , w "直す" "to repair; to mend; to fix"
        ]
      glossFor "治す" hs `shouldBe` Just (Just "to cure; to heal")
      glossFor "直す" hs `shouldBe` Just (Just "to repair; to mend; to fix")

    it "かく — 4 kanji, 4 concepts (write / draw / scratch / chip)" $ do
      hs <- sized 4 "かく"
        [ w "書く" "to write; to compose; to pen"
        , w "描く" "to draw; to paint; to sketch"
        , w "掻く" "to scratch"
        , w "欠く" "to chip; to nick; to lack"
        ]
      glossFor "書く" hs `shouldBe` Just (Just "to write; to compose; to pen")
      glossFor "掻く" hs `shouldBe` Just (Just "to scratch")

  describe "Kakehashi.Query.Lens.okuriganaSplit" $ do
    it "splits a stem + okurigana verb" $
      okuriganaSplit "測る" `shouldBe` [("測", True), ("る", False)]
    it "marks infixed kana in a compound verb" $
      okuriganaSplit "取り消す"
        `shouldBe` [("取", True), ("り", False), ("消", True), ("す", False)]
    it "treats an all-kanji compound as one kanji run" $
      okuriganaSplit "会計" `shouldBe` [("会計", True)]
    it "treats an all-kana writing as one kana run" $
      okuriganaSplit "はかる" `shouldBe` [("はかる", False)]

  describe "Kakehashi.Query.Eval.samplePairs" $ do
    let actuals = [ Actual "はかる" "測る" "測" "to measure" "measure, estimate"
                  , Actual "はかる" "図る" "図" "to plan"    "diagram, map" ]
        pool    = [ ("測", "measure, estimate"), ("鉱", "mine, ore"), ("諮", "consult") ]
        sinOf out k i = head [ epSinitic p | p <- out, epPairId p == i, epKind p == k ]
    it "emits one actual and one control per actual, sharing pair_id" $ do
      let out = samplePairs 42 Nothing actuals pool
      length out `shouldBe` 4
      sort (map epKind out) `shouldBe` ["actual", "actual", "control", "control"]
    it "draws a control with a different Sinitic gloss than the actual" $ do
      let out = samplePairs 42 Nothing actuals pool
      (sinOf out "actual" 0 /= sinOf out "control" 0) `shouldBe` True
      (sinOf out "actual" 1 /= sinOf out "control" 1) `shouldBe` True
    it "keeps the native gloss identical across an actual/control pair" $ do
      let out = samplePairs 42 Nothing actuals pool
          nat k i = head [ epNative p | p <- out, epPairId p == i, epKind p == k ]
      nat "actual" 0 `shouldBe` nat "control" 0
    it "respects the sample limit" $
      length (samplePairs 42 (Just 1) actuals pool) `shouldBe` 2
    it "is deterministic for a fixed seed" $
      samplePairs 7 Nothing actuals pool `shouldBe` samplePairs 7 Nothing actuals pool
    it "returns nothing with an empty pool" $
      samplePairs 42 Nothing actuals [] `shouldBe` []

  describe "Kakehashi.Query.Worksheet.collapseRows" $ do
    it "collapses okurigana variants and drops kanji-less writings" $ do
      let sign l = WsSign l Nothing Nothing 0x4E0A Nothing Nothing
          rows = [ WsRow "上がる" (Just "v5") (Just "to rise") Nothing [sign "上"]
                 , WsRow "上る"  (Just "v5") (Just "to rise") Nothing [sign "上"]
                 , WsRow "あがる" Nothing (Just "kana") Nothing [] ]
      map wsWriting (collapseRows rows) `shouldBe` ["上る"]
    it "collapses okurigana variants whatever the order of their candidate senses" $ do
      let sense l cp src = WsSign l Nothing Nothing cp Nothing (Just src)
          rows = [ WsRow "取り扱う" (Just "v5u") (Just "to handle") Nothing
                     [sense "扱" 0x6271 "unihan", sense "取" 0x53D6 "unihan", sense "扱" 0x6271 "wiktionary"]
                 , WsRow "取扱う" (Just "v5u") (Just "to handle") Nothing
                     [sense "取" 0x53D6 "wiktionary", sense "扱" 0x6271 "unihan", sense "取" 0x53D6 "unihan"] ]
      map wsWriting (collapseRows rows) `shouldBe` ["取扱う"]

  describe "Kakehashi.Query.Worksheet.rowSigns" $ do
    it "lists each sign once, in written order" $ do
      let sense l cp src = WsSign l Nothing Nothing cp Nothing (Just src)
          row = WsRow "取り扱う" (Just "v5u") (Just "to handle") Nothing
                  [ sense "扱" 0x6271 "unihan", sense "取" 0x53D6 "unihan"
                  , sense "扱" 0x6271 "baxter-sagart", sense "取" 0x53D6 "wiktionary" ]
      rowSigns row `shouldBe` ["取", "扱"]

  let measureWs = Worksheet "はかる"
        [ WsRow "測る" (Just "v5r,vt") (Just "to measure") (Just "1600650:1")
            [ WsSign "測" (Just "measure, estimate") (Just "cè") 0x6E2C
                     (Just "unihan:U+6E2C") (Just "unihan") ] ]
      twoSourceWs = Worksheet "はかる"
        [ WsRow "測る" (Just "v5r,vt") (Just "to measure") (Just "1600650:1")
            [ WsSign "測" (Just "measure, estimate") (Just "cè") 0x6E2C
                     (Just "unihan:U+6E2C") (Just "unihan")
            , WsSign "測" (Just "fathom (v.)") (Just "*[tsʰ]rək · MC tsrhik") 0x6E2C
                     (Just "bs:28204:0906f:*[tsʰ]rək:tsrhik:fathom (v.)") (Just "baxter-sagart") ] ]

  describe "Kakehashi.Export.Worksheet.renderWorksheet" $ do
    it "renders a section per writing with Sinitic candidate and curation fields" $ do
      let md = renderWorksheet measureWs
      T.isInfixOf "## 測る (測)" md                 `shouldBe` True
      T.isInfixOf "測: measure, estimate"  md       `shouldBe` True
      T.isInfixOf "Mandarin (modern) cè" md         `shouldBe` True
      T.isInfixOf "**Alignment basis:**" md         `shouldBe` True
    it "names each character once in the heading, however many sources it has" $ do
      let md = renderWorksheet twoSourceWs
      T.isInfixOf "## 測る (測)\n" md                         `shouldBe` True
      T.isInfixOf "測、測" md                                 `shouldBe` False
      T.isInfixOf "Sinitic candidate (unihan) — 測" md        `shouldBe` True
      T.isInfixOf "Sinitic candidate (baxter-sagart) — 測" md `shouldBe` True

  describe "Kakehashi.Export.Curation.renderCuration" $ do
    it "emits a TOML [[alignment]] table with ids pre-filled and blank fields" $ do
      let toml = renderCuration measureWs
      T.isInfixOf "reading = \"はかる\"" toml                 `shouldBe` True
      T.isInfixOf "[[alignment]]" toml                       `shouldBe` True
      T.isInfixOf "id       = \"はかる/測る/測/unihan:U+6E2C\"" toml `shouldBe` True
      T.isInfixOf "concept  = \"1600650:1\"" toml            `shouldBe` True
      T.isInfixOf "sinitic  = \"unihan:U+6E2C\"" toml        `shouldBe` True
      T.isInfixOf "basis          = \"\"" toml               `shouldBe` True

  describe "Kakehashi.Export.Curation.renderCuration (several sources)" $ do
    it "gives each candidate sense its own alignment id and labels its reading" $ do
      let toml = renderCuration twoSourceWs
          ids  = [ l | l <- T.lines toml, "id       = " `T.isPrefixOf` l ]
      length ids `shouldBe` 2
      (ids !! 0 /= ids !! 1) `shouldBe` True
      T.isInfixOf "# candidate (baxter-sagart): fathom (v.) / Old Chinese *[tsʰ]rək" toml `shouldBe` True

  describe "Kakehashi.Ingest.Alignment.sameAlignment" $ do
    let row = AlignmentRow "はかる/計る/計" "計る" "計" "1600650:1" "unihan:U+8A08"
                "*kˤij-s" "calculate" "meaning" "0.6" ["@Handel2019Sinography"] "" Nothing
        stored b = Map.fromList
          [ ("basis", T b), ("period", T "*kˤij-s"), ("periodSense", T "calculate")
          , ("confidence", F 0.6), ("sources", L [T "@Handel2019Sinography"]), ("notes", T "") ]
    it "accepts a stored record with the same judgement (reloading is idempotent)" $
      sameAlignment (stored "meaning") row `shouldBe` True
    it "rejects a stored record with a different judgement" $
      sameAlignment (stored "disputed") row `shouldBe` False

  describe "Kakehashi.OldJapanese.koOtsuMora" $ do
    it "finds no kō/otsu mora in はかる (a/u stem)" $ do
      koOtsuMora "はかる" `shouldBe` []
      jtkSusceptible "はかる" `shouldBe` False
    it "flags み in みる (i-rui had a 甲/乙 distinction)" $ do
      koOtsuMora "みる" `shouldBe` ["み"]
      jtkSusceptible "みる" `shouldBe` True
    it "lists distinct susceptible mora in order" $
      koOtsuMora "ところ" `shouldBe` ["と", "こ", "ろ"]

  describe "Kakehashi.Ingest.Alignment.parseCuration" $ do
    it "parses the reading and an alignment table with lists and defaults" $ do
      let toml = T.unlines
            [ "reading = \"はかる\""
            , "[[alignment]]"
            , "id = \"はかる/測る/測\""
            , "writing = \"測る\""
            , "sign = \"測\""
            , "concept = \"1600650:1\""
            , "sinitic = \"unihan:U+6E2C\""
            , "basis = \"meaning\""
            , "confidence = \"0.9\""
            , "sources = [\"@Handel2019\", \"@Seeley1991\"]"
            , "disputes = \"other\""
            ]
      case parseCuration toml of
        Left e   -> expectationFailure e
        Right cf -> do
          cfReading cf       `shouldBe` "はかる"
          length (cfRows cf) `shouldBe` 1
          let r = head (cfRows cf)
          arBasis r        `shouldBe` "meaning"
          arSources r      `shouldBe` ["@Handel2019", "@Seeley1991"]
          arDisputes r     `shouldBe` Just "other"
          arPeriodReading r `shouldBe` ""        -- absent key defaults to empty
    it "reports an error for malformed TOML" $
      case parseCuration "reading = " of
        Left _  -> pure ()
        Right _ -> expectationFailure "expected a parse failure"
    it "parses the set-classification fields" $ do
      let toml = T.unlines
            [ "reading = \"はかる\""
            , "oj_etymon = \"single\""
            , "period_homophonous = \"yes\""
            , "class = \"split\""
            , "oj_sources = [\"@NKD\"]"
            ]
      case parseCuration toml of
        Left e   -> expectationFailure e
        Right cf -> do
          cfOjEtymon cf          `shouldBe` "single"
          cfPeriodHomophonous cf `shouldBe` "yes"
          cfClass cf             `shouldBe` "split"
          cfOjSources cf         `shouldBe` ["@NKD"]

  describe "Kakehashi.Ingest.BaxterSagart.parseRow" $ do
    it "parses a B&S TSV row (測)" $
      parseRow "28204\t測\tcè\ttsrhik\t*[tsʰ]rək\tfathom (v.)\t0906f"
        `shouldBe` Just (BSRow 28204 "測" "cè" "tsrhik" "*[tsʰ]rək" "fathom (v.)" "0906f")
    it "tolerates a missing gsr field" $
      fmap bsGsr (parseRow "35336\t計\tjì\tkejH\t*kˤij-s\tcalculate")
        `shouldBe` Just ""
    it "rejects a row with a non-numeric codepoint" $
      parseRow "U+6E2C\t測\tcè\ttsrhik\t*x\tfathom\t0906f" `shouldBe` Nothing

  describe "Kakehashi.Ingest.BaxterSagart.bsId" $ do
    it "gives rows with the same GSR and OC but different glosses different ids" $ do
      let row g = BSRow 20844 "公" "gōng" "kuwng" "*kˤoŋ" g "1173a"
      (bsId (row "father; prince") /= bsId (row "impartial, just; public")) `shouldBe` True
    it "is stable for identical rows" $ do
      let r = BSRow 28204 "測" "cè" "tsrhik" "*[tsʰ]rək" "fathom (v.)" "0906f"
      bsId r `shouldBe` bsId r

  describe "Kakehashi.Ingest.Jmdict.lexemesFromText" $ do
    let doc = TL.unlines
          [ "<JMdict>"
          , "<entry><ent_seq>1</ent_seq>"
          , "<k_ele><keb>測る</keb><ke_pri>news1</ke_pri></k_ele>"
          , "<k_ele><keb>議る</keb><ke_inf>&sK;</ke_inf></k_ele>"
          , "<r_ele><reb>はかる</reb></r_ele>"
          , "<r_ele><reb>はかるう</reb><re_inf>&sk;</re_inf></r_ele>"
          , "<r_ele><reb>はかり</reb><re_restr>議る</re_restr></r_ele>"
          , "<sense><pos>&v5r;</pos><gloss>to measure</gloss></sense>"
          , "</entry>"
          , "<entry><ent_seq>2</ent_seq>"
          , "<k_ele><keb>測る</keb><ke_pri>ichi1</ke_pri></k_ele>"
          , "<r_ele><reb>はかる</reb></r_ele>"
          , "<sense><pos>&vt;</pos><gloss>to fathom</gloss></sense>"
          , "</entry>"
          , "</JMdict>" ]
        ls = either (const []) id (lexemesFromText doc)
    it "skips search-only kanji forms and readings, and readings restricted to them" $
      [ (plPhonology l, plOrthography l) | l <- ls ] `shouldBe` [("はかる", "測る")]
    it "marks a pair as frequent only if kanji form and reading are both tagged" $ do
      let entry reb = TL.concat
            [ "<JMdict><entry><ent_seq>3</ent_seq>"
            , "<k_ele><keb>合う</keb><ke_pri>ichi1</ke_pri></k_ele>"
            , "<r_ele><reb>あう</reb><re_pri>ichi1</re_pri></r_ele>"
            , "<r_ele><reb>おう</reb></r_ele>"
            , "<sense><pos>&v5u;</pos><gloss>to meet</gloss></sense></entry></JMdict>" ]
          got = [ (plPhonology l, plFrequent l, plPriority l, plReadingPriority l)
                | l <- either (const []) id (lexemesFromText (entry ())) ]
      got `shouldBe` [ ("あう", True, Just "ichi1", Just "ichi1"), ("おう", False, Just "ichi1", Nothing) ]
      map plFrequent ls `shouldBe` [False]      -- 測る above: no re_pri on its reading
    it "merges a (reading, writing) pair listed in two entries" $ do
      map plPriority ls `shouldBe` [Just "news1,ichi1"]
      map plPos ls      `shouldBe` [Just "v5r,vt"]
      map plConcepts ls `shouldBe` [[("1:1", "to measure"), ("2:1", "to fathom")]]
    it "flags expressions by their first sense, and only if every entry is one" $ do
      let entry n keb reb poss = TL.concat
            [ "<entry><ent_seq>", n, "</ent_seq><k_ele><keb>", keb, "</keb></k_ele>"
            , "<r_ele><reb>", reb, "</reb></r_ele>"
            , TL.concat [ "<sense>" <> TL.concat [ "<pos>&" <> p <> ";</pos>" | p <- ps ]
                          <> "<gloss>g</gloss></sense>" | ps <- poss ]
            , "</entry>" ]
          flags d = [ (plOrthography l, plExpression l)
                    | l <- either (const []) id (lexemesFromText ("<JMdict>" <> d <> "</JMdict>")) ]
      flags (entry "1" "コーヒーを入れる" "コーヒーをいれる" [["exp", "v1"]])
        `shouldBe` [("コーヒーを入れる", True)]
      -- 上がる has an exp sense, but not first
      flags (entry "2" "上がる" "あがる" [["v5r", "vi"], ["exp"]])
        `shouldBe` [("上がる", False)]
      -- the same writing in an expression entry and a word entry is a word
      flags (entry "3" "X入る" "xいる" [["exp"]] <> entry "4" "X入る" "xいる" [["v5r"]])
        `shouldBe` [("X入る", False)]
      -- an entry listed in mappings/expressions.tsv is one, whatever its tags
      let listed = parseExpressionList "# comment\n\n1605000\t目につく\tnote\n"
          doc = "<JMdict>" <> entry "1605000" "目につく" "めにつく" [["v5k"]] <> "</JMdict>"
      listed `shouldBe` Set.fromList ["1605000"]
      map plExpression (either (const []) id (lexemesFromTextWith listed doc)) `shouldBe` [True]

  describe "Kakehashi.Ingest.Kanjidic.variantLinksFromText" $ do
    it "resolves JIS and UCS variant codes to codepoints and ignores index codes" $ do
      let doc = TL.unlines
            [ "<kanjidic2>"
            , "<character><literal>図</literal><codepoint>"
            , "<cp_value cp_type=\"ucs\">56f3</cp_value><cp_value cp_type=\"jis208\">1-31-62</cp_value>"
            , "</codepoint><misc><variant var_type=\"jis208\">1-52-06</variant>"
            , "<variant var_type=\"deroo\">3675</variant></misc></character>"
            , "<character><literal>圖</literal><codepoint>"
            , "<cp_value cp_type=\"ucs\">5716</cp_value><cp_value cp_type=\"jis208\">1-52-06</cp_value>"
            , "</codepoint><misc><variant var_type=\"ucs\">56f3</variant></misc></character>"
            , "</kanjidic2>" ]
      variantLinksFromText doc `shouldBe` Right [(0x56F3, 0x5716), (0x5716, 0x56F3)]

  describe "Kakehashi.Ingest.Kyujitai.confirmedPairs" $ do
    it "keeps Unihan pairs that KANJIDIC2 confirms, all curated pairs, and no self-pairs" $
      confirmedPairs
        [(0x4F53, 0x9AD4)]                                  -- KANJIDIC2: 体 ~ 體
        [(0x56F3, 0x5716)]                                  -- curated: 図 → 圖
        [(0x4F53, 0x9AD4), (0x673A, 0x6A5F), (0x4E7E, 0x4E7E)]  -- Unihan: 体→體, 机→機, 乾→乾
        `shouldBe` [(0x4F53, 0x9AD4), (0x56F3, 0x5716)]

  describe "Kakehashi.Ingest.Kyujitai" $ do
    it "extracts shin→kyū pairs from Unihan variant lines" $
      shinKyuPairsFromVariants
        "U+7D4C\tkTraditionalVariant\tU+7D93\n\
        \U+56F3\tkMandarin\ttú\n\
        \U+4E9C\tkZVariant\tU+4E9E\n"
        `shouldBe` [(0x7D4C, 0x7D93), (0x4E9C, 0x4E9E)]
    it "parses curated shinjitai→kyūjitai char pairs (図→圖)" $
      parseCuratedPairs "# c\n図\t圖\n弐\t貳\n"
        `shouldBe` [(0x56F3, 0x5716), (0x5F10, 0x8CB3)]

  describe "Kakehashi.Ingest.Similarity.parseScores" $ do
    it "parses score rows and skips the header" $ do
      let csv = T.unlines
            [ "reading,orthography,sign,cosine,model"
            , "はかる,測る,測,0.3081,sentence-transformers/all-MiniLM-L6-v2"
            , "はかる,図る,図,0.066,all-MiniLM" ]
          rows = parseScores csv
      length rows           `shouldBe` 2
      srSign (head rows)    `shouldBe` "測"
      srCosine (head rows)  `shouldBe` 0.3081
      srModel (head rows)   `shouldBe` "sentence-transformers/all-MiniLM-L6-v2"
    it "skips a row with an unparseable cosine" $
      parseScores "reading,orthography,sign,cosine,model\nx,y,z,abc,m" `shouldBe` []

  describe "Kakehashi.Ingest.Sinitic.parseSiniticRow" $ do
    it "parses a generic codepoint/reading/gloss row" $
      parseSiniticRow "22259\ttú\tto consider; to plan (Middle Chinese)"
        `shouldBe` Just (SinRow 22259 "tú" "to consider; to plan (Middle Chinese)")
    it "ignores extra trailing columns" $
      fmap srCp (parseSiniticRow "28204\tcè\tto fathom\textra\tcols") `shouldBe` Just 28204
    it "rejects a non-numeric codepoint" $
      parseSiniticRow "U+56F3\ttú\tplan" `shouldBe` Nothing

  describe "Kakehashi.Ingest.Unihan.parseReadingLine" $ do
    it "parses a kDefinition line" $
      parseReadingLine "U+6E2C\tkDefinition\tmeasure, estimate, conjecture"
        `shouldBe` Just (0x6E2C, "kDefinition", "measure, estimate, conjecture")
    it "parses a kMandarin line" $
      parseReadingLine "U+6E2C\tkMandarin\tcè"
        `shouldBe` Just (0x6E2C, "kMandarin", "cè")
    it "ignores fields other than kDefinition/kMandarin" $
      parseReadingLine "U+6E2C\tkJapaneseOn\tSOKU" `shouldBe` Nothing
    it "ignores comment lines" $
      parseReadingLine "# Unihan_Readings.txt" `shouldBe` Nothing

  describe "Kakehashi.Export.Csv.csvField" $ do
    it "wraps a plain field in quotes" $
      csvField "v5r,vt" `shouldBe` "\"v5r,vt\""
    it "doubles embedded quotes" $
      csvField "a\"b" `shouldBe` "\"a\"\"b\""

  describe "Kakehashi.Export.Latex.latexEscape" $ do
    it "leaves Japanese text untouched" $
      latexEscape "測る" `shouldBe` "測る"
    it "escapes ampersand and underscore" $
      latexEscape "a_b&c" `shouldBe` "a\\_b\\&c"
    it "escapes a backslash" $
      latexEscape "\\" `shouldBe` "\\textbackslash{}"
