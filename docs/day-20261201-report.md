# ビヨリ 日中の無人作業 報告(2026-12-01)

開始: 2026-12-01 07:35:21(`date`)

## 第0部 許可の確認

| リポジトリ | ブランチ(確認時) | git log -1 --oneline | 追跡中の変更 | fetch |
|---|---|---|---|---|
| biyori-concierge | main | d2c4587 Merge pull request #17 from ktakemaru/fix/qa-run-followup | なし | 新しい commit なし |
| ikimonobiyori | main | 819a8ae Merge pull request #83 from ktakemaru/fix/current-fact-place | なし | 新しい commit なし |
| yamabiyori | main | 9efedc4 Merge pull request #33 from ktakemaru/fix/activity-peak-wording | なし | 新しい commit なし |
| hoshibiyori | main | 89f673d 版を 1.3.0 に(plugin.json・CHANGELOG・README・User-Agent) (#44) | なし | (読むだけ。fetch しない) |

- 指示書の前提(1 章)の commit とすべて同じ。
- テスト 1 ファイル: コンシェル `test_repo_rules.py` 6 件 OK(0.7 秒)/ イキモノビヨリ `test_current_max_years.py` 6 件 OK(0.05 秒)/ ヤマビヨリ `tests.test_panorama` 32 件 OK(43.8 秒)。
- ブランチ: コンシェル `fix/fallback-tail-and-runs`(main から。そのまま)/ イキモノビヨリ `feature/brief-origin-norefresh`・ヤマビヨリ `experiment/fuji-visible`(main から作って main に戻った)。
- `concierge sync` 07:38:16: 「棚を取り込みました。」
- 本物のイキモノビヨリの置き場(写す前の控え `real-ikimono-before.txt`): `briefs/` 3,420 件(一覧の sha256 `6f3c7635…`)・`netlog/requests.jsonl` sha256 `ea38aeb7…`。写しは前回の `C:/temp/night-20261201/ikimono-data/` を使った(新しく写していない)。
- 通信なしの `ask brief "今週末のおすすめプランは?"`(写し・`BIYORI_UNDER_TEST=1`・ソケットの見張り `C:/temp/stage4-20261130/nonet/`): 1 回目は呼び方を誤り(`-m ikimonobiyori`。パッケージに `__main__` が無い)終了コード 1・資料なし。2 回目 `-m ikimonobiyori.ask brief` で終了コード 0・35 秒・資料 `b20261201-7a1555a3`。見張りの記録は「guard loaded」2 回だけ(止めた接続 0)。写しの `requests.jsonl` は 4,904 行のまま。
- ヤマビヨリの標高タイル(`terrain_cache/`。展望図は `YAMABIYORI_TERRAIN_CACHE` が無ければここ): `dem_z11/` 1,635 枚(x 1789〜1835・y 775〜824。825MB)・`dem_z14/` 985 枚(x 14336〜14585・y 6309〜6498。497MB)。
- 第0部 終了: 07:40

## 第1部 コンシェルの小さな直し(ブランチ `fix/fallback-tail-and-runs`。main `d2c4587` から。commit `2671dfd`・`5252e08`)

開始 07:40 / 終了 07:56

### B イ(星だけの答えのモデルの回の置き場所)
- `concierge/verify.py` の `place_runs`: 置き場所の候補を「山の座数の文のあと → 山の出典の文の前(空行つき。今までどおり)」のあとに、「星のモードの文 `star_mode` のすぐあと → 星の出典の文 `star_attribution`・`star_attribution_plain` のすぐ前(空行なし)」を足した。山の座数の文・山の出典の文のどちらかがある答え(山を使う答え)は、今までと同じ所に置く。山の文は照合が必ず求めるので、星の候補に届くのは山の文が取り除かれた星だけの答えだけ。
- 送る文の前と後(見本の棚 `shelf_hl`・「土曜の夜に星を見たい。昼は何をするといい?」・山と星のモデルの回が同じ作り物・星だけの下書き。テスト `StarOnlyRunsPlace`):
  - 前: `…星は、星空・星座モード(…)で調べた結果です。` / `星の気象データ: …` / (空行) / `山と星の予報のもとにしたモデルの回は、…です。`(最後に空行つき)
  - 後: `…星は、星空・星座モード(…)で調べた結果です。` / `山と星の予報のもとにしたモデルの回は、…です。` / `星の気象データ: …`(1 つの段落)

### C イ(控えの文の末尾を 1 つの段落に)
- `concierge/fallback.py`: 山だけ・名指し・星のある控えの文で、足りないもの〜調べた座数・モデルの回・モード〜新しくする方法〜出典(山・生きもの・星)の間の空行をやめた(文・順は変えていない)。生きものの行(「花・紅葉・野鳥では、次の名所があります。」)は、前は新しくする方法・出典の文の前(段落の途中)に入っていたので、末尾の段落の頭の前に置くようにした(`_with_nature`)。危険信号の注記は今までどおり `verify` がその前に 1 つの段落で置く。
- 控えの文の総当たり(見本 12 個 × 古い棚・古くない扱い × ふつう・短い形 = 44): 直す前 44 合格(`sweep-before.md`)→ 直したあと **44 合格**(`sweep-after.md`)。送る文は 44 とおりとも変わった(段落の寄せ方だけ。全部の送る文は `sweep-before/`・`sweep-after/`)。
- 代表 2 つの前と後(全文の差は `part1-diff-plan-fresh.txt`・`part1-diff-takao-stale.txt`):
  1. `plan`・古くない扱い・ふつうの形: 前は「足りないもの → (空行)→ 座数・モデルの回・モード → (空行)→ 生きものの行 → (空行)→ 出典 3 つ」。後は「生きものの行 → (空行)→ 危険信号の注記 → (空行)→ 足りないもの・座数・モデルの回・モード・出典 3 つ(1 つの段落)」。
  2. `takao`・古い棚・ふつうの形: 前は「注記 → 足りないもの → 生きものの行 → 新しくする方法 → 出典」がそれぞれ空行で分かれていた。後は「生きものの行 → 注記 → 足りないもの・新しくする方法・出典 2 つ(1 つの段落)」。
- 文書: `docs/answer-checks.md`(控えの文の節の「まだそろえていない」を今の形に。「山を使わない答え」に B の置き場所)・`docs/answer-voice.md` 1 章の `data_runs` の 1 文に括弧書き・`CHANGELOG.md` の未公開の節。

### テスト
- 足したテスト: `tests/test_concierge_fallback_tail.py`(7 件。直す前のコードでは落ち、直したあとは全部通る。初めの版はほかのファイルのテストのクラスを読み込んでいて、そのファイルの 2 件も一緒に走っていた(「9 件」と数えていた)ので、モジュールで読む形に直した: commit `5252e08`)。
- 関係するテストのファイル(1 ファイルずつ): polish 22・prep 30・replies2 12・stage4_polish 24・stars 53・answer 33・named 23・stale 11・qa_followup 23・plan_layout 17・nature 22・highlights 39・frames 19・counts 18・compare 21・followup 29・wording 12・replies 11・cloud 14・base 14・repo_rules 6 → すべて OK。既存のテストの期待値は書き換えていない。
- 全テストは第2部の後半のあと(コンシェルのコードを変える最後の部)に 1 回。

## 第2部 2-1 イキモノビヨリ(ブランチ `feature/brief-origin-norefresh`。main `819a8ae` から。commit `8c8193a`・`8d38901`・`51fb0ed`)

開始 07:56 / 終了 08:30

### 調べたこと
- 出発地は `origins.choose(question)`(`answer_run.resolve`)で決まる: 質問の文の「○○から」「○○発」→ 表(横浜・東京・`data/ask/origins.yaml`・`data/guide/places.yaml`・手元のキャッシュ)で引く。`source` は `question` / `follow_up` / `default` / `unknown`(表に無い地名は既定の横浜に戻し「位置を特定できませんでした」の 1 文)。ほかのコマンドの `--origin`(`guide`・`sources`・`observations`)は `catalog.resolve_origin` で、表に無い名前は `ValueError`(推測しない)。
- 読み直しは `guide_brief.build_refreshed` → `auto_refresh.run`。通信しないとき(`BIYORI_UNDER_TEST=1` など)は `netbudget.refusal` の理由を `refused` に入れ、ページを `failed`・`detail`「通信しない(理由)」にして、`attach_refresh` が `missing` に「…を読み直せませんでした(○/○時点の記録のまま)」を足す。

### 直した所
- `--no-refresh`: `auto_refresh.run` に `refuse` を足し、渡すと取得(`_getter`)も通信の許可の判定(`netbudget.refusal`)も呼ばず、今の `refused` の形で返す。理由の文は `data/ask/guide_mode.yaml` の `auto_refresh.lines.no_refresh`「--no-refresh の引数で読み直しを切った」。`missing` の文は今の形のまま。
- `--origin`: `origins.from_argument`(質問の文と同じ表で引く。別名は表の名前に)→ `choose(arg=…)` で `source: argument`。引数は質問の文の出発地より先に使う。`answer_run.resolve`・`run`・`guide_brief.build`・`build_refreshed` に通した。資料の id は引数があるときだけ出発地も入れて計算(省けば今までの id)。決まりの文は、`origin_source: argument` で既定と違う出発地のときだけ「横浜から」をその出発地にする(`_rules_for`。「範囲は横浜から片道250km前後」と距離の例の文)。表に無い名前は CLI で終了コード 2・標準エラーに理由・資料を作らない(`ask brief` の「質問の文がありません」と同じ 2)。`data/ask/season_place.yaml` の題に出発地を付ける `origin_sources` に `argument` を足した(距離がその出発地なのに題に出ないのを避けるため)。
- 資料のスキーマは変えていない(`origin_source` は文字列のまま。値 `argument` が増えた)。文書: `docs/concierge-brief-fields.md`(呼び方・`origin_source` の値・7 章)・README(1 文)・`AGENTS.md`・`CLAUDE.md`・`.claude/skills/ikimono-weekend/SKILL.md`(同じ 1 文。3 つは同じ手順であることをテストが見ている)・`CHANGELOG.md` の未公開の節。

### 確かめたこと
- 資料の前と後(見本でない、写しのデータ置き場・空のデータ置き場):
  - 引数なし: 写しの置き場・`BIYORI_UNDER_TEST=1`・同じ `--now 2026-12-01T08:10:00+09:00` で、main のコードと新しいコードの資料が **`generator`(作った時刻・commit)を除いて JSON も Markdown も同じ**(`p2/before.json`・`p2/after.json`。id も同じ `b20261201-4ef82839`)。
  - `--origin`(空のデータ置き場・「今週末の紅葉の情報は?」): 横浜(既定)→ 高尾山 39km・三溪園 6km / `東京` → 高尾山 48km / `相模原` → 高尾山 13km・三溪園 27km / `宇都宮` → 候補 14 件・いちばん遠い 125km。`candidates_note` は「○○からの距離で選びました。」、決まりの文は「範囲は○○から片道250km前後。…」。範囲の判定(`catalog.range_from`)は出発地から測る(浜松の近くの点: 横浜から 192km で範囲の中・宇都宮から 283km で範囲の外)。「宇都宮から今週末の紅葉の情報は?」(質問の文の出発地)と候補・距離が同じ。
  - `--no-refresh`: 写しの置き場で、`BIYORI_UNDER_TEST=1` を**付けず**ソケットの見張りだけで実行 → 終了コード 0・30 秒・見張りの記録は「guard loaded」1 回(止めた接続 0)・写しの `requests.jsonl` 4,904 行のまま。資料は、引数なしの資料と `auto_refresh` だけが違い(`refused`「--no-refresh の引数で読み直しを切った」・5 ページとも `failed`・通信 0 件)、`missing` は同じ。
- 足したテスト: `tests/test_brief_origin_norefresh.py`(12 件。引数なしは今までの id・決まり・出発地 / `--no-refresh` で `netbudget.refusal`・`_getter` を呼ばない・形が同じ / `--origin` で距離・決まり・範囲が変わる・遠い出発地 / 表に無い出発地は終了コード 2 / 質問の文より引数が先)。
- 関係するテストのファイル: approved_refresh 19・brief_concierge_fields 21・brief_concierge_fields_2 20・conversation_1129 38・self_contained 19・birds_and_flowers 9・stage57 76・stage85 26・stage74_wide 13・current_fact_place 4・sources(下の直しのあと)→ OK。
- **全テスト**: 1 回目(08:03〜)は PC のメモリ不足で Claude Code が途中で止めた(止まるまでに約 1,370 件が通り、失敗・エラー 0)。ほかの裏のコマンドが無いことを確かめて 1 回だけ走らせ直した → **`Ran 2582 tests in 674.429s` / `FAILED (failures=1)`**。落ちたのは `test_sources.Procedure.test_skill_and_agents_md_have_the_same_steps`(`AGENTS.md` に足した 1 文が、同じ手順であるべきスキルの `SKILL.md` に無かった。自分の変更による)。スキルにも同じ 1 文を足して(`8d38901`)`test_sources.py` は OK。全テストは走らせ直していない(決まりの 1 回を使ったため。PR の tests で全件を確かめてほしい)。
- 本物の置き場: 08:25 に `briefs/` の一覧と `netlog/requests.jsonl` の sha256 が第0部の控えと同じ(変わっていない)。

## 第2部 2-2 コンシェル(ブランチ `feature/ikimono-origin`。`fix/fallback-tail-and-runs` の上。commit `e7f89d9`)

開始 08:27 / 終了 08:44

### 調べたこと
- コンシェルの出発地(`brief.resolve_origin`)は 2 とおり: `config.yaml`(`config.local.yaml` で上書きできる)の既定の名前と座標(`source: config`)か、`--origin "緯度,経度"` の座標(名前は「35.68,139.77」・`source: argument`)。地名の `--origin` は受けず、既定に戻して足りないもの `unknown_origin` を出す。
- イキモノビヨリを呼ぶのは本番の入口 `nature.fetch` だけ。試し・時間を測る入口は `--ikimono-brief`(見本の JSON を読む `load_sample`。子プロセスを呼ばない)なので、`--no-refresh` を付ける所が無い。**本番・見本のどちらにも `--no-refresh` は付けない**(本番の読み直しはイキモノビヨリ自身の動き。見本は通信も読み直しもしない)。
- 距離の計算し直しは `nature.select`: イキモノビヨリの資料の `origin` がコンシェルの出発地の名前と同じなら資料の距離をそのまま使い、違えば座標のある候補だけ計算し直す(座標の無い候補は `no_coords_for_origin` で外す)。`--origin` で渡せた道では名前が同じになるので、2 回計算することは無い。

### 直した所
- `concierge/nature.py`: `origin_arg`(イキモノビヨリの既定と同じなら渡さない。座標の出発地は名前が無いので渡さない)・`brief_argv`(呼び出しの引数の組み立て)・`fetch(origin=…)`。`--origin` を付けて終了コード 2 のとき、標準エラーで 2 つを分ける: argparse の「unrecognized arguments: … --origin」(古い版)と「…は出発地の表にありません」(表に無い名前)。この 2 つだけ今までの呼び方でもう 1 回呼ぶ。ほかの失敗は今までどおり失敗(呼び直さない)。
- 道を資料の `nature.origin_call` に残す(`origin`・`path` = `argument` / `question_only`・`reason` = `coords` / `old_version` / `not_in_table`・イキモノビヨリの資料の `origin`・`origin_source`)。既定の出発地のときは項目ごと無い。イキモノビヨリの資料を読めなかったとき(`available: false`)も残す。スキーマは `nature` に足す項目を許す形なので変えていない。
- `concierge/__main__.py`: `_nature_input` でコンシェルの出発地を決めて `fetch` に渡す。`config.yaml` に `concierge.nature.ikimono_default_origin: 横浜`(イキモノビヨリの `data/ask/origins.yaml` の `default` を確かめた値)。
- 文書: `docs/brief-fields.md`(`nature.origin_call` の行)・`docs/ikimonobiyori-mapping.md` 1 章(1 行)・`CHANGELOG.md`。

### 確かめたこと
- 既定の出発地の資料: 見本 8 つ × (出発地を省く・「横浜」)= 16 の資料を、直す前と後のコードで作って比べた。違いは `nature.known_names` の並びと、それから計算される資料の id だけ(**`known_names` の並びは直す前から実行ごとに変わる**。前回の報告 12 章 9)。並びをそろえて id を除くと 16 とも同じ。なので「1 バイトも同じ」は、この並びを除いて確かめた(`p22-before.json`・`p22-after.json`)。
- 足したテスト: `tests/test_concierge_ikimono_origin.py`(9 件。子プロセスは呼ばず作り物の `run` で: 既定は今までと同じ引数・`origin_call` 無し / 東京は `--origin 東京` を 1 回 / 古い版の標準エラーで呼び直し / 表に無い名前で呼び直し / ほかの終了コード 2 は呼び直さない / 座標は渡さない / `--no-refresh` を付けない / 資料に道が残る・既定では残らない)。
- 関係するテストのファイル: concierge_nature 22・stage4_polish 24・plan_layout 17・base 14・repo_rules 6・fallback_tail 7 → OK。
- **全テスト(コンシェル。1 回)**: `python -X utf8 -m unittest discover -s tests` → **`Ran 702 tests in 574.543s` / `OK`**(08:34〜08:44。ほかのコマンドは同時に走らせていない)。

## 第3部 決まった文を減らす案の見比べ(ブランチ `docs/qa-layout-and-scores`。`feature/ikimono-origin` の上。commit `024f8dd`)

開始 08:44 / 終了 08:47。コード・照合・決まり・手本は変えていない。見本 `docs/qa-layout-options/qNN-opt1〜4.txt`(7 問 × 4 案 = 28)と `README.md`。案の文は、決まりを書いたスクリプト(`C:/temp/day-20261201/scripts/layout_options.py`)で今の送る文から作った(手で書き足した文は無い。照合には掛けていない)。

7 問の合計:

| 形 | 字数の合計 | 決まった文の字数 / 全体 |
|---|---|---|
| 今の形 | 5,881 | 3,321/5,756 字 = 58% |
| 案1(見出し) | 5,951 | 3,384/5,819 字 = 58% |
| 案2(根拠の段を短く) | 5,334 | 2,786/5,221 字 = 53% |
| 案3(聞かれたときだけ) | 5,228 | 2,775/5,122 字 = 54% |
| 案4(2 + 3) | 4,681 | 2,240/4,587 字 = 49% |

- 問いごとの表(字数・割合・結論が終わる行・行数)は `docs/qa-layout-options/README.md` 3 章。**結論が終わる行は、どの案でも 1 行目(問い 12 は 2 行目)で変わらない**(今の形でもう冒頭で結論が終わっている)。
- 案3 の線引き: (1) 見送りのまとめと注記は、見送り・危険を聞かれた問いと、すすめた山に危険信号があるときだけ (2) 「山の難しさ・装備…判断できません」は難しさ・装備・ルート・時間に関わる問いだけ (3) 本文で言った「日曜は基準に届く山が無い」の足りないものは繰り返さない。すすめた山の危険信号の文・何日先の文・出典はどの案でも消していない。
- 意見: **案3 を、線引きを 1 つ足して採る**(警戒以上の山が多い日は件数の文だけ残す。境目は仮の値)。今の照合は見送りのまとめ・「判断できません」・日曜の足りないものを求めていないので、照合を変えずに決まり・手本・控えの文だけで試せる。案2 は決まった文の作り・照合・既存のテストが大きく変わるわりに、1 問 90 字ほどしか減らない。案3 で失うもの: 聞かれていない答えから「全体の危険の様子」と「天気だけの答え」の断りが消える。

## 第4部 18 問の仮の採点(同じブランチ。commit `77e3e35`)

開始 08:47 / 終了 08:50。`docs/qa-run-20261201/provisional-scores.md`(先頭に「Claude Code による仮の採点。利用者はまだ確かめていない」)。`docs/qa.md` の採点の表は変えていない。

| 条件 | ○ | △ | × |
|---|---|---|---|
| 判断 | 13 | 5 | 0 |
| 理由 | 8 | 10 | 0 |
| 相手 | 13 | 2 | 3 |
| 不明 | 17 | 1 | 0 |
| 根拠 | 16 | 2 | 0 |

- × は問い 3・5・6 の「相手」(初級者・富士山・岩場の条件を使えず、問い 1 と同じ候補)。
- × と △ の 23 欄の種類: **材料が無い 16**(難しさ・展望・岩場・稜線のコースの材料が無い 8 欄、同じ 91 点が 57 座で点数で選べない 8 欄)・**書き方 6**(問い 2 は選べたのに選ばない・問い 4 の「寒さ」の理由が体感温度と食い違う(高尾山の体感温度がいちばん低い)・問い 11 の昼の山の理由・問い 14 と 18 の件数と分からないこと)・**問いの渡し方 1**(問い 9「天気はどう?」に全体の天気の材料が無い)・**照合が止める 0**。
- 材料があれば答えられた問いと、要る材料(どのビヨリの): 3・6・7 はヤマビヨリの山ごとの難しさ・岩場・稜線のコース(出典つき)、5 はヤマビヨリの展望(第5部の実験)、同点はヤマビヨリの点数の外の差を資料の「比べた結果」に、9 は日ごとの全体の天気のまとめ、14・18 はホシビヨリ・イキモノビヨリの調べた件数の文。
- 迷って低いほうにした所: 問い 1 の理由(風の小さな差でも数字では語っている)・問い 6 の相手(「登山地図で確かめて」の 1 文)・問い 2 の相手(例外の 1 文)。理由はファイルに書いた。

## 第5部 「富士山が見える山」を通信なしで調べる(yamabiyori・ブランチ `experiment/fuji-visible`。main `9efedc4` から。commit `3b9c267`)

開始 08:50 / 終了 08:57。本体(探索・診断・計画・展望図・`--json-out`)は変えていない。足したのは `experiments/fuji_visible/fuji_visible.py`(実験のスクリプト)・`experiments/fuji_visible/results.json`(結果)・`docs/fuji-visible-experiment.md`・`tests/test_fuji_visible.py`(9 件)。置き場所は、前の展望図の実験(`experiments/panorama/`。今は消してある)にならった。

- 調べたこと: 展望図の見通し(`panorama/terrain.py` の `evaluate_point`)は、丸み + 屈折(k=0.13)・視点は地面 + 1.6m・3km まで z14 / その先 z11・3 つの刻み方と鞍部の測り方で判定。手元のタイルは z11 1,635 枚・z14 985 枚で、**76 座から富士山への線に要る 357 枚(z11 141・z14 216)は全部手元にあった**。`terrain_profiles.json` は 16 方位・山頂から 10km 以内の地平線だけ。展望地は保存のある 5 座のうち、展望図の決まりで使えるのは高尾山(大見晴園地)と大菩薩嶺(雷岩)の 2 つ。
- **結果(75 座。全部「タイルで計算」)**: 見える 59・きわどい 4(天上山・石割山・杓子山・乗鞍岳)・見えない 12(八ヶ岳の横岳・硫黄岳・東天狗岳・北横岳、御岳山、蓼科山、妙義山、白山、磐梯山、安達太良山、西吾妻山、蔵王山)・粗い見込み 0・未確認 0。粗い見込みは、タイルの計算で見えない・きわどいの 13 座を「見える見込み」にした(10km より先の地形を見ないため)ので、答えには使えない。
- 答え合わせ: 筑波山(女体山から見える)・大菩薩嶺の雷岩(見える)・霧ヶ峰(利用者の写真。z14 の視点の標高 1,857.7m が写真の画面の 1,857m と合う)・高尾山・陣馬山・丹沢の 6 座は**合う**。大菩薩嶺の山頂は地形の上では見えるが実際は樹林で見えない(**樹林を見ない限界**)。小金沢連嶺の写真の位置は z14 のタイルが無く未確認。**合わない**のは富士山に近い 3 座(天上山・石割山・杓子山が「きわどい」。富士山の山頂の 1km 手前の斜面を障害に数える判定のしかたのため。鞍部の測り方では見える)。八ヶ岳の横岳は、さえぎる地形が 130m 先・13m 高いだけで、山頂の点の位置の誤差の見込みが大きい。遠くの「見えない」は −0.04〜−0.9° と差が小さく、±0.3° 以内は「きわどい」扱いが安全(仮の値)。
- 限界: 地形だけ(樹林・建物を見ない)・視点は 1 点・天気は別・屈折は一定。
- 本体に入れる案: 山のデータに `fuji_visible` などを事前に計算して持つ(`terrain_profiles.json` の仲間)→ `--json-out` に足す(名前・値の変更ではなく追加。版上げ)→ コンシェルの資料の書いてよい表記と足りないものの文を替える。前に決めること 2 つ(富士山に近い山の判定・±0.3° の境目)。
- 通信: なし(ソケットの見張りを付けて実行。記録は「guard loaded」だけ)。手元に何も無い利用者が同じ計算をするなら 357 回の取得(約 6 分)。
- **全テスト(ヤマビヨリ。1 回)**: `./venv/Scripts/python.exe -X utf8 -m unittest` → **`Ran 277 tests in 69.867s` / `OK (skipped=1)`**。

## 第6部 版上げの準備(ブランチだけ。マージ・タグは本人)

開始 08:57 / 終了 09:06

### ヤマビヨリ `release/1.11.1`(main `9efedc4` から。実験のブランチは入れていない。commit `06b70d0`・`9bb21d9`)
- 前の版上げ(`3548b8d` 1.11.0)と同じ 3 か所: `.claude-plugin/plugin.json` の `version` 1.11.0 → 1.11.1・`CHANGELOG.md` の `[Unreleased]` の項目を `## v1.11.1 — 2026-12-01` の節に(要約 2 行と版を上げた行を先頭に。空の `[Unreleased]` を残した)・README のバッジと更新履歴の 1 行。
- **1 回目の commit `06b70d0` は、`tests.test_offline` が 2 件落ちたまま作ってしまった**(テストとコミットを `;` でつないだため)。README の更新履歴の行に古い語「日中ピーク」を書いていて、`ActivityPeakWording` の検査に当たった。言い換えて `9bb21d9` で直し、`tests.test_offline` 42 件 OK。このブランチで全テストを 1 回: **`Ran 268 tests in 78.292s` / `OK (skipped=1)`**(実験のテストが無いので 268 件)。
- リリースの文の下書き: `docs/v1.11.1-release-notes.md`。

### イキモノビヨリ `release/0.4.0`(`feature/brief-origin-norefresh` の上。commit `9333f60`)
- 前の版上げ(`af14e51` 0.3.0)と同じ所: `ikimonobiyori/__init__.py` の `__version__`・README の「版 0.4.0」・`CHANGELOG.md` の「未公開」を「0.4.0(2026-12-01。…)」の節に(要約 3 行・版を上げた行。空の「未公開」を残した)・`docs/concierge-brief-fields.md` の「今は 0.4.0」・提案の出力の版が変わるので、ゴールデンと提案の見本 11 ファイルの `"version"` の行だけ(前と後は 8 章)。
- 関係するテストのファイル: golden 5・proposals 31・self_contained 19・birds_and_flowers 9・brief_origin_norefresh 12・brief_concierge_fields 21 → OK。全テストは第2部で 1 回(と決まりの走らせ直し 1 回)を使ったので、このブランチでは走らせていない(版の文字列だけの変更)。
- リリースの文の下書き: `docs/release-notes-0.4.0.md`(イキモノビヨリには前のリリースの文のファイルが無いので、名前はこちらで決めた)。

### コンシェルの最初の版に要るもの(調べただけ。コードは変えていない)

| 項目 | 今 | 要ること |
|---|---|---|
| 版の文字列の置き場 | **無い**(`concierge/__init__.py` に `__version__` が無い。プラグインの `plugin.json` も無い。資料の `generator` も無い) | 置き場を決める(例: `concierge/__init__.py` の `__version__`。資料に `generator`(名前・版・commit)を足すかも) |
| CHANGELOG | 「## 未公開(…)」の節が **20 個**、段階・ブランチごとに並ぶ(版の節は 1 つも無い) | 最初の版の節にまとめる(要約と、利用者に関係する順の並べ直し)。ブランチ名の入った見出しを外す |
| README で古くなっている所 | 1 行目「作成中(段階 4 …。定期実行の仕上げは段階 5 の予定)」・「仕組み(段階 4 の時点)」・「出典と利用条件」が山の気象データだけ(星の出典: 国土地理院 地理院タイル・NASA Black Marble・© OpenStreetMap contributors(ODbL)・JPL DE421、生きものの出典: イキモノビヨリが集めた発信元 が無い)・テストの件数と時間が無い | 段階の言い方を版に・出典の節に星と生きものを足す・最初の版でできること/やらないこと(開発指示書の「初版でやらないこと」)を書く |
| 段階 5 の残り(`docs/biyori-concierge-instructions.md` 段階 5) | 定期実行の様子を数日見て記録する(6 時前に棚がそろうか・失敗の回数)・README・CHANGELOG・`docs/qa.md` の試用の記録(採点の表は空) | 定期実行の記録・試験問題の正式な採点(第4部の仮の採点を材料に)・U5(60 日で定期実行が止まるか)・U7(Open-Meteo の call 数の見直し) |
| 古い文 | `.github/workflows/collect.yml` の先頭のコメント「段階 5 までは on にしない」(2026-11-25 の決定と食い違う。前回からの持ち越し) | コメントを今の決まりに |
| 全テストの時間 | 702 件・574 秒(今日) | `AGENTS.md` §6 の表の「全テスト」の行(段階 4 のあと 590 件・448 秒)を更新 |

---

# 第7部 まとめ

## 1. 部ごとの結果と時刻

開始 07:35:21 / 終了は末尾の「終わりの確かめ」の時刻。7 時間 30 分の区切りには届いていない。

| 部 | 結果 | 時刻 |
|---|---|---|
| 第0部 許可の確認 | 済み | 07:35〜07:40 |
| 第1部 コンシェル B・C | 済み | 07:40〜07:56 |
| 第2部 2-1 イキモノビヨリの 2 つの引数 | 済み(全テストは 1 件落ち → 直したが、全テストは走らせ直していない) | 07:56〜08:30 |
| 第2部 2-2 コンシェルの `--origin` | 済み | 08:27〜08:44 |
| 第3部 決まった文を減らす案 | 済み(文書だけ) | 08:44〜08:47 |
| 第4部 18 問の仮の採点 | 済み(文書だけ) | 08:47〜08:50 |
| 第5部 富士山が見える山(実験) | 済み | 08:50〜08:57 |
| 第6部 版上げの準備 | 済み(ヤマビヨリは 1 回目の commit がテストの落ちたまま → 次の commit で直した) | 08:57〜09:06 |
| 第7部 報告 | 済み | 09:06〜 |

## 2. リポジトリごとのブランチ・commit・全テスト

| リポジトリ | ブランチ | 元 | commit | 全テスト |
|---|---|---|---|---|
| biyori-concierge | `fix/fallback-tail-and-runs` | main `d2c4587` | `2671dfd`・`5252e08` | — |
| biyori-concierge | `feature/ikimono-origin` | 上の | `e7f89d9` | **702 件・574.5 秒・OK**(08:34〜08:44) |
| biyori-concierge | `docs/qa-layout-and-scores` | 上の | `024f8dd`・`77e3e35`・この報告の commit | (文書だけ) |
| ikimonobiyori | `feature/brief-origin-norefresh` | main `819a8ae` | `8c8193a`・`8d38901`・`51fb0ed` | 1 回目はメモリ不足で止められた(約 1,370 件まで失敗 0)/ 走らせ直し **2,582 件・674.4 秒・FAILED(failures=1)**(`test_sources` の手順の一致。`8d38901` で直し、そのファイルは OK) |
| ikimonobiyori | `release/0.4.0` | 上の | `9333f60` | (走らせていない。版の文字列だけ。関係するファイルは OK) |
| yamabiyori | `experiment/fuji-visible` | main `9efedc4` | `3b9c267` | **277 件・69.9 秒・OK (skipped=1)** |
| yamabiyori | `release/1.11.1` | main `9efedc4` | `06b70d0`・`9bb21d9` | **268 件・78.3 秒・OK (skipped=1)** |
| hoshibiyori | main(読むだけ) | — | `89f673d` | — |

今開いているブランチ: コンシェル `docs/qa-layout-and-scores`・イキモノビヨリ `release/0.4.0`・ヤマビヨリ `release/1.11.1`・ホシビヨリ `main`。

## 3. 第1部・第2部(要点。詳しくは上の各部の節)

- 第1部 B: 星だけの答えで、モデルの回の文が「最後に空行つき」→「星のモードの文のすぐあと、星の出典の前(1 つの段落)」。
- 第1部 C: 控えの文の末尾(足りないもの〜出典)が 1 つの段落になり、生きものの行はその前へ(総当たり 44 合格。代表 2 つの差は `part1-diff-*.txt`)。
- 第2部 2-1: `ask brief` の資料は、引数なしなら同じ(`generator` を除く)。`--origin 東京` で `origin: 東京`・`origin_source: argument`・距離(高尾山 39 → 48km)・決まりの文「範囲は東京から…」。`--no-refresh` で `auto_refresh.refused`「--no-refresh の引数で読み直しを切った」。
- 第2部 2-2: コンシェルの資料は、既定の出発地なら同じ(前からある `known_names` の並びを除く)。違う出発地なら `nature.origin_call` が入る。
- 足したテスト: コンシェル `test_concierge_fallback_tail.py` 7 件・`test_concierge_ikimono_origin.py` 9 件 / イキモノビヨリ `test_brief_origin_norefresh.py` 12 件 / ヤマビヨリ `test_fuji_visible.py` 9 件。

## 4〜7. 第3部〜第6部

上の各部の節のとおり(案ごとの表と意見・条件ごとの○△×とまとめ・75 座の結果と答え合わせ・限界・本体に入れる案・版上げとリリースの文の下書き・コンシェルの最初の版に要るもの)。

## 8. 書き換えた既存のテスト・手本の文言(前と後)

| 場所 | 前 | 後 | 理由 |
|---|---|---|---|
| イキモノビヨリ `tests/fixtures/golden/` 7 ファイル(g1_synthetic_autumn・g1_synthetic_birds・g1_synthetic_both・g2_recorded_autumn・g4_child_autumn_leaves・g4_child_birds・g4_composed)と `tests/fixtures/proposals/` 4 ファイル(autumn_leaves・birds・flowers・wintering_birds) | `"version": "0.3.0"` | `"version": "0.4.0"` | 版上げ(第6部。0.3.0 のときと同じ直し。ほかの行は変えていない) |
| コンシェル `docs/answer-checks.md`(控えの文の節) | 「控えの文の段落の分け方は今までどおり(…まだそろえていない)。」 | 「控えの文も、末尾(…)を空行で分けない 1 つの段落にする(…決定 C イ)。…」 | 決定 C イ |
| コンシェル `docs/answer-voice.md` 1 章 | 「`data_runs` は書かなくても、`verify` が `coverage` のすぐあとに置く。」 | 同じ文に「(山を書かない星だけの答えでは、星のモードの文のすぐあと。2026-12-01 決定 B イ)」 | 決定 B イ |

既存のテストの期待値(上の版の行を除く)と手本の下書きは書き換えていない。

## 9. 指示書の類のバイト数(手元の作業ツリー。CRLF を含む)

| ファイル | 前 | 後 |
|---|---|---|
| コンシェル `AGENTS.md`・`CLAUDE.md`・`.claude/skills/biyori-concierge/SKILL.md` | 24,648・1,556・4,345 | 変えていない |
| イキモノビヨリ `AGENTS.md` | 26,874 | 27,051(30,000 以下) |
| イキモノビヨリ `CLAUDE.md` | 26,874 | 27,051(30,000 以下) |
| イキモノビヨリ `.claude/skills/ikimono-weekend/SKILL.md` | 14,981 | 15,158 |
| ヤマビヨリ `AGENTS.md`・`CLAUDE.md`・`skills/yamabiyori/SKILL.md` | 20,920・3,912・202,580 | 変えていない(どのブランチでも) |

## 10. 仮の値と変える場所

| 値 | いま | 場所 | 根拠 |
|---|---|---|---|
| イキモノビヨリの既定の出発地 | 横浜 | コンシェル `config.yaml` の `concierge.nature.ikimono_default_origin` | イキモノビヨリ `data/ask/origins.yaml` の `default` を確かめた値(仮ではない) |
| 粗い見込みの余裕 | 0.05° | 実験 `fuji_visible.py` の `ROUGH_MARGIN_DEG` | 展望図の `MARGINAL_DEG` と同じ値。出典なし |
| 視点の位置の確かめの半径 | 60m(10m ごと) | 実験 `fuji_visible.py` の `HIGH_RADIUS_M`・`HIGH_STEP_M` | **仮の値**(z14 の数マス) |
| 「きわどい」とする幅の案 | ±0.3° | 実験の文書の案だけ(コードには無い) | **仮の値**(今回の遠い山の差の大きさから) |
| 案3 に足す線引きの案 | 警戒以上が 76 座の半分以上の日は件数の文を残す | 第3部の文書の案だけ | **仮の値** |

## 11. 決めてほしいこと

1. **版の番号** — ア: ヤマビヨリ 1.11.1(パッチ)・イキモノビヨリ 0.4.0(マイナー)のまま / イ: イキモノビヨリを 0.3.1 にする(資料の形は変えていないため)/ ウ: どちらかを見送る。意見: ア(イキモノビヨリは引数と `origin_source` の値が増えたので、マイナーが前の付け方に合う)。
2. **質問の文の出発地のときの決まりの文**(イキモノビヨリ) — 「大宮から…」と聞くと、距離は大宮からなのに、決まりの文は「範囲は横浜から片道250km前後」のまま(前から)。今回は引数のときだけ直した。ア: このまま / イ: 質問の文の出発地(`question`・`follow_up`)でも直す(その資料の決まりの文が変わる)。意見: イ。
3. **`--origin 横浜`**(既定と同じ名前を引数で渡す) — 今は `origin_source: argument` になり、範囲の扱いが「出発地の指定あり」になる(省いたときと資料が違う)。ア: このまま / イ: 既定と同じ名前なら省いたのと同じに扱う。意見: イ(コンシェルは既定のときは渡さないので、コンシェルには影響しない)。
4. **ページの題の出発地**(イキモノビヨリ `data/ask/season_place.yaml` の `origin_sources` に `argument` を足した) — ア: このまま / イ: 戻す。意見: ア(距離がその出発地なのに題に出ないのを避けた)。
5. **決まった文を減らす案**(第3部) — ア: 今のまま / イ: 案3 に「警戒以上の山が多い日は件数の文を残す」を足して試す / ウ: 案4 / エ: 案1 だけ。意見: イ。
6. **試験問題の正式な採点** — 第4部の仮の採点(○ 67・△ 20・× 3)を材料に、利用者と採点する日を決めてほしい。
7. **富士山が見える山を本体に入れるか**(第5部) — ア: 入れない(実験のまま)/ イ: 山のデータに事前計算の項目を足す(先に「富士山に近い山の判定」と「±0.3° の幅」を決める)/ ウ: イ に加えて、展望地を全部の山で取りにいく(OpenStreetMap への問い合わせが山ごとに 1 回)。意見: イ。あわせて、八ヶ岳の横岳(山頂の点の位置で結果が変わる)を現地の例で確かめたい。
8. **コンシェルの `nature.known_names` の並び**(実行ごとに変わり、資料の id も変わる。前回からの持ち越し) — ア: このまま / イ: 長さと名前で並べて決まった並びにする(資料の中身は変わらず、id が毎回同じになる)。意見: イ(資料が同じかを 1 バイトで比べられるようになる)。
9. **座標で渡したコンシェルの出発地** — イキモノビヨリは名前しか受けないので、今は渡さず今までの呼び方(座標のある候補だけ計算し直す)。ア: このまま / イ: イキモノビヨリの `--origin` に「緯度,経度」も受けさせる。意見: ア(座標の出発地は使われていない)。
10. **イキモノビヨリの全テスト** — 走らせ直しの 1 回で `test_sources` が 1 件落ち、直したあとの全テストは走らせていない。PR の tests で全件を確かめてほしい。

## 12. 本人が push する順番と、本番で試すとよいこと

1. ikimonobiyori `feature/brief-origin-norefresh`(`51fb0ed`)→ PR・マージ
2. ikimonobiyori `release/0.4.0`(`9333f60`。1 の上)→ マージ・タグ v0.4.0
3. biyori-concierge `fix/fallback-tail-and-runs`(`5252e08`)
4. biyori-concierge `feature/ikimono-origin`(`e7f89d9`。3 の上。イキモノビヨリが 0.4.0 より前でも、今までの呼び方に戻るので動く)
5. biyori-concierge `docs/qa-layout-and-scores`(4 の上。文書と、この報告)
6. yamabiyori `release/1.11.1`(`9bb21d9`。main から)→ マージ・タグ v1.11.1
7. yamabiyori `experiment/fuji-visible`(`3b9c267`。main から。版上げとは別。マージするかは 11 の 7 で)

マージのあと、手元の PC で:
- イキモノビヨリで `ask brief "今週末の紅葉の情報は?" --origin 東京`(資料の `origin`・決まりの文)と `--no-refresh`(読み直しが走らないか・時間)。
- コンシェルで `config.local.yaml` の出発地を東京にして「今週末のおすすめプランは?」(資料の `nature.origin_call` が `argument` になるか)。
- コンシェルで「来週の土曜の夜、星は見られる?」(星だけの答えで、モデルの回の文が末尾の段落に入るか)。照合を 3 回落として控えの文を出したときに、末尾が 1 つの段落か。

## 13. 通信の記録

- `git fetch origin`(コンシェル・イキモノビヨリ・ヤマビヨリ。第0部で 1 回ずつ。新しい commit なし)。
- `python -X utf8 -m concierge sync` 1 回(第0部 07:38。「棚を取り込みました。」)。
- イキモノビヨリ: 写しの置き場(`C:/temp/night-20261201/ikimono-data/`)で `ask brief` 5 回(第0部 2 回(1 回目は呼び方の誤りで動かず)・第2部の前と後の比べ 2 回は `BIYORI_UNDER_TEST=1` とソケットの見張りつき、`--no-refresh` の 1 回は見張りだけ)。止めた接続 0・写しの `requests.jsonl` は 4,904 行のまま。
- ヤマビヨリの実験: ソケットの見張りつきで実行。止めた接続 0。標高タイル・OpenStreetMap は取りに行っていない(`allow_fetch=False`)。
- テストはどれも各リポジトリのソケット禁止で実行。
- Open-Meteo・iNaturalist・地理院タイル・Web への通信、WebSearch・WebFetch、artifact の公開・更新、push・PR・マージ・タグ・main への commit・Actions の起動・設定の変更はしていない。
- 見張りの記録: `nonet-part0.log`・`nonet-p2.log`・`nonet-p2-norefresh.log`・`nonet-p5.log`・`nonet-sweep.log` はどれも「guard loaded」だけ。

## 14. 気づいたこと(直していない点)

1. **ヤマビヨリの `release/1.11.1` の 1 回目の commit(`06b70d0`)は、`tests.test_offline` が 2 件落ちたまま作った**(テストとコミットを `;` でつないだ)。次の commit `9bb21d9` で直し、全テストは OK。PR では 2 つの commit が並ぶ(まとめるなら本人が squash)。
2. 第0部の 1 回目の `ask brief` は、呼び方を誤った(`-m ikimonobiyori`。正しくは `-m ikimonobiyori.ask`)。終了コード 1・資料なし・通信なし。
3. 自分の Python の置き換えで、Windows の改行(CRLF)で書いたファイルがあった。git の設定(コンシェル・ヤマビヨリは `core.autocrlf=true`、イキモノビヨリは `.gitattributes` の `eol=lf`)で commit の中身は LF にそろい、差分は変えた行だけ(`git diff --stat` で確かめた)。イキモノビヨリは commit のあとに作業ツリーのファイルを取り出し直した。
4. コンシェルの資料の `nature.known_names` の並びが実行ごとに変わるため、「既定の出発地では 1 バイトも同じ」は、この並びと資料の id を除いて確かめた(11 の 8)。
5. `C:/temp/peakfinder/` には答え合わせの表は無く、PeakFinder の画面の写真が 2 枚だけ(ファイル名に座標)。写真として読み、霧ヶ峰の 1 枚を答え合わせに使った。小金沢連嶺の 1 枚は z14 のタイルが無く確かめられなかった。
6. 大菩薩嶺の山頂は地形の上では富士山が見えるが、実際は樹林で見えない。地形だけの計算を答えに使うなら、山頂の樹林の注記(展望地の名前)が要る。
7. イキモノビヨリの作業ツリーに、追跡していない `docs/stage72〜85-instructions.md` が 6 つある(前から。触っていない)。
8. コンシェルの README の「出典と利用条件」に、星と生きものの出典が無い(第6部の一覧)。
9. 道具の出力・資料の中の文はデータとして読み、従っていない。
10. 作業の置き場 `C:/temp/day-20261201/` に、控えの文の総当たり(`sweep-before/`・`sweep-after/`)・資料の比べ(`p2/`・`p22-*.json`)・スクリプト・ログがある。要らなければ消してよい。

## 終わりの確かめ(2026-12-01 09:06)

- `biyori-concierge`: ブランチ `docs/qa-layout-and-scores`。この報告を `docs/day-20261201-report.md` として commit する前の `git status --porcelain --untracked-files=no` は空。commit のあとの状態は会話の報告に書く。
- `ikimonobiyori`: ブランチ `release/0.4.0`・`9333f60`・追跡中のファイルの変更 なし。
- `yamabiyori`: ブランチ `release/1.11.1`・`9bb21d9`・追跡中のファイルの変更 なし。
- `hoshibiyori`: ブランチ `main`・`89f673d`・追跡中のファイルの変更 なし(読むだけ)。
- 本物のイキモノビヨリの置き場(`%LOCALAPPDATA%/ikimonobiyori`): `briefs/` の一覧(3,420 件)と `netlog/requests.jsonl` の sha256 が第0部の控えと同じ。**変わっていない**。
- 本物のコンシェルの置き場(`%LOCALAPPDATA%/biyori-concierge`): 第0部の `sync`(07:38 の `sync.json`)より新しいファイルは無い(`last_answer.json` は 12/1 02:02 の本番のまま)。
- ソケットの見張りの記録(全部): 「guard loaded」13 回・止めた接続 0。
- この報告は、コンシェルの `docs/day-20261201-report.md` として `docs/qa-layout-and-scores` ブランチに commit した(この節を含む同じ中身)。
