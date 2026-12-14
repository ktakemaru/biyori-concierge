# イキモノビヨリの資料 → コンシェルの資料 の対応表(段階 4)

作成 2026-11-30(段階 4 第 3 部 3-2)。開発指示書 6.4「どの項目を使えるかは、最初に実物の資料を見て書いてから実装する」に従い、実物の資料を見て書いた。

- 見た実物: イキモノビヨリ 0.3.0(main `678506d`)の `ask brief` の資料(`ikimonobiyori-guide-brief/1`)9 つと、花暦 `guide wildflower --json`(`ikimono-wildflower/1`)27 個。
  作り方は、本物のデータ置き場の**写し**を `IKIMONOBIYORI_DATA_DIR` で指し、`BIYORI_UNDER_TEST=1` とソケットを禁じた状態で、`--now 2026-11-28T09:00:00+09:00`(1 つだけ 11-27)。読み直しは起きず(`auto_refresh.requests` 0・`refused` に理由)、本物の置き場は変わっていない(報告 `docs/stage4-report.md` 第 3 部 3-1)。
- 見本は `tests/fixtures/ikimono/briefs/*.json`(9 つ)・`tests/fixtures/ikimono/wildflower/mNNN-M.json`(27 個)。利用者の名前・PC のユーザー名を含むパス・メールアドレスは入っていなかった(置き換えなし)。
- 下調べはイキモノビヨリの `docs/concierge-brief-fields.md`(項目の意味の正本)。この文書は「コンシェルがどれを使うか」だけを書く。

## 1. いつ使うか

- 質問の興味の語に、イキモノビヨリの語(`schemas/biyori-vocabulary.yaml` の note が ikimonobiyori の語: 紅葉・花・野の花・野鳥・冬鳥など)があるときだけ、`ask brief` を呼ぶ。山・星だけの質問の資料は 1 バイトも変えない。
- することを決めていない質問(「今週末のおすすめプランは?」)は、エージェントが `--interest 登山・ハイキング --interest 星空 --interest 紅葉 --interest 花 --interest 野鳥` を渡す(`AGENTS.md` §2)。
- コンシェルの出発地がイキモノビヨリの既定(東京 = 東京駅。2026-12-14 から。以前は横浜)と違うときは、`ask brief --origin <出発地の名前>` で渡す(2026-12-01。イキモノビヨリ 0.4.0 の予定の版から)。座標で渡された出発地・引数を受けない古い版・イキモノビヨリの表に無い名前のときは、今までどおり質問の文のまま呼び、座標のある候補だけ距離を計算し直す。どちらの道かは資料の `nature.origin_call`。本番では `--no-refresh` を付けない(読み直しはイキモノビヨリ自身の動き)。
- 興味の語 → イキモノビヨリの候補の `subject`: 紅葉 → `autumn_leaves`、花・野の花・ヒガンバナ・ヒマワリ・桜 → `flowers`、野鳥・冬鳥 → `birds`。ホタル・発光生物は対応する `subject` が資料に無いので使わない(足りないものに入る)。

## 2. 項目の対応

### 2.1 資料のいちばん上

| イキモノビヨリ | コンシェル(`biyori-brief/1`) | 扱い |
|---|---|---|
| `schema` | — | `ikimonobiyori-guide-brief/1` でなければ使わない(`nature.problem: schema`。山・星だけで答える) |
| ★ `generator` | `nature.generator` | そのまま写す(`name`・`version`・`commit`・`dirty`・`generated_at`)。`commit` が `null` のとき(テストの仕組みの下・実行用のコピー)は `version` だけが版の手がかり |
| `id` | `nature.source_brief` | イキモノビヨリの資料の id |
| `now` | `nature.now` | コンシェルの `--now` を渡すので同じになるはず。違えば `nature.problem: now_mismatch` にはしない(記録だけ) |
| `dates.periods` | `nature.periods` | コンシェルの対象の日がどの期間にも入らないときは、その日に生きものの候補を付けず、足りないもの `nature_day_mismatch` を出す |
| ★ `origin`・`origin_source` | `nature.origin` | 距離はイキモノビヨリの出発地から。コンシェルの出発地と名前が違うときは、イキモノビヨリの距離を使わず、座標のある候補だけコンシェルの出発地から計算し直す(座標の無い候補は外す。理由 `no_coords_for_origin`) |
| `subjects` | `nature.subjects` | 記録だけ |
| ★ `candidates` | `nature.facts`(印 `[E…]`) | 2.2 |
| ★ `facts` | `nature.facts[].evidence` | 2.3 |
| ★ `cards` | `nature.cards`(印 `[R…]`) | 2.4 |
| `missing` | `nature.missing` | 資料の Markdown に出すだけ(イキモノビヨリの足りないもの。答えには写さない。印も付けない) |
| `rules` | — | 使わない。コンシェルの決まり(`rules`)に生きものの決まりを足す(イキモノビヨリの決まりの文は、答えの形が違うので写さない) |
| `fallback` | — | **使わない**(イキモノビヨリが仕上げた文。開発指示書 6.4 で、仕上げた文はつながない) |
| `narrative`・`research`・`refresh_pages`・`seasonal_obs`・`photos`・`asked_mountain`・`current_status`・`candidate_merges` | — | 使わない(答えの形がイキモノビヨリの答え向け。観察記録 `seasonal_obs` は確かさの段が「例年の目安」で、今回は入れない) |
| `auto_refresh` | `nature.refresh`(`requests`・`refused`・`elapsed_s` だけ) | 記録だけ。読み直しはイキモノビヨリ自身の動きで、コンシェルは止めない・増やさない |

### 2.2 候補(`candidates[]` → `nature.facts[]`)

| イキモノビヨリ | コンシェル | 扱い |
|---|---|---|
| ★ `rank` | `rank` | その対象の中の順位。並べるだけに使い、答えに書かない |
| ★ `name` | `name` | 名所の名前。答えに書いてよい名前はこれだけ |
| `subject` | `subject`・`subject_label` | 興味の語に合う候補だけ。`null` の候補(町・種の名所など)は外す(理由 `no_subject`) |
| ★ `distance_km`・`distance_text` | `distance_km`・`distance_say` | 出発地が同じなら、そのまま(「直線で約39km」)。250km を超える候補は外す(`out_of_range`)。`null` は距離を書かない |
| `outlook` | `outlook` | 見込みの語(「見頃に向かう見込み」)。「見込み」の語として書いてよい。**野鳥の候補では出さない**(`outlook_dropped`・`outlook_dropped_why: birds`。代わりに観察の記録 `bird_records`。2026-11-30 夜 決定 A) |
| ★ `current_state`・`current_date` | `current_state`・`current_date` | 今年の現況の語と日付。日付が `null` の現況は「日付の無い現況」として、状態の語を対象の日の状態として書かせない |
| `prefecture`・`city` | `prefecture`・`city` | 座標の無い候補は、これと名前・距離だけで扱う |
| `basis` | `basis` | `current`・`typical` などの区別(確かさの段 2.5) |
| ★ `place_id` | `place_id` | 記録だけ(同じ名所でも対象ごとに別の ID がある) |
| ★ `lat`・`lon`・`coord_precision` | `lat`・`lon`・`coord_precision` | 山・星の地点との距離(`combo.near_km` = 20km)に使う。`area_10km`(野鳥)は 5〜7km ずれうるので、資料の Markdown にその旨を出す |
| ★ `mountain_site_ref` | `mountain_site_ref` | `yamabiyori:mNNN`。主役の山の ID と同じなら、距離によらず「山の名所」として組にする |
| `score`・`breakdown` | — | **使わない**(イキモノビヨリの中の点数。山・星の点数と尺度が違う。比べる文は照合が落とす) |
| `chosen`・`aim`・`reasons`・`not_chosen_reason`・`group`・`phrase` | — | 使わない |

- 値が `null` の候補: 座標の無い候補は、名前・都県・市区町村・出発地からの距離だけで扱う。山・星の地点との組は `mountain_site_ref` が合うときだけ作る(座標で近さを測れないため)。
- 9 つの見本で(重なりを数えて)、座標が `null` の候補は 192 件中 96 件、`mountain_site_ref` が `null` の候補は 192 件中 180 件(結びつきがあるのは高尾山 `m029`・大山寺・大山阿夫利神社下社 `m027` の 2 か所だけ。報告 3-6)。

### 2.3 確かめた事実(`facts[]` → 候補の `evidence`)

- 候補と同じ名前の場所(`place`)の事実のうち、`kind` が `current`(今年の現況)・`typical`(例年の目安)・`event`(行事)・`safety`(安全・規制)のものを、その候補の `evidence` に写す(`id`・`kind`・`content`・`source`・`source_class`・`url`・`observed`・`fields.stale_days`)。`facility`・`other` は写さない(施設の案内・その他)。
- 事実の文(`content`)は**資料の Markdown で書き手に見せるだけ**。答えに書いてよい表記(`say`)には、事実の文から取った日付・状態の語・出典の名前だけを入れる(文をそのまま写させない)。
- 2026-11-30: 候補の現況(`current_date`)より新しい、同じ名所の公式の今年の現況の事実(`observed` が今年で、状態の部分が文から取れるもの。施設の発信の「『…』と発信しています」の括弧の中など)があれば、それを答えに使う現況にする(`current_from: fact`。候補の値は `current_before`)。イキモノビヨリ 0.3.0 の main では施設の発信の事実の `place`・`observed` が `null` なので結べない。ブランチ `fix/current-fact-place` で入るようになった(見本 `*-1130.json`)。
- 2026-11-30: 対象の日より 1 年以上前の `current_date`(県立座間谷戸山公園の 2002-11-30 など)と、同じ古さの現況の事実は、現況として数えない(`old_current_date`)。
- 2026-11-30: 花の候補は、現況の事実の文から花の名前と状態を取る(「サザンカ: 開花中」・「見ごろの植物: サザンカ・秋バラ」・「皇帝ダリアは満開」の 3 つの形だけ。拾わない語は `verify.yaml` の `nature.not_flower_names`)。
- イキモノビヨリの事実の id(`F001`)は、コンシェルの印と別の番号(`[E…]` の中の記録)として残すだけ。答えの印にはしない。

### 2.4 知識カード(`cards[]` → `nature.cards[]`、印 `[R…]`)

- 候補に選んだ名所の名前・その山の名前を `place`・`where` に含むカードと、一般の話(`link` が「一般の話(テーマ)」)のカードを、`concierge.nature.cards_max`(仮の値)枚まで写す(`title`・`facts`・`source`・`url`・`source_class`・`confidence`・`months`)。
- 書いてよいのはカードの `facts` の文の中身(種の見分け方・特徴は、カードにあることだけ。開発指示書 6.5)。印 `[R…]` は、コンシェル自身のカード `[K…]` と重ならないよう別の文字にした。

### 2.5 確かさの段階の言い分け(イキモノビヨリに項目は無い。`concierge-brief-fields.md` 2.6)

| 段(コンシェルの `certainty`) | 決め方 | 答えでの言い方 |
|---|---|---|
| `official_current`(公式で確認) | 候補の `current_state` があり、その名前の `current` の事実の `source_class` が `official` | 「11月27日時点、高尾ビジターセンターの発表では…」(日付と発信元を付ける) |
| `current`(紹介サイトの現況) | `current_state` はあるが、公式の事実が無い | 「紹介サイトによると、11月20日時点では…」 |
| `typical`(例年の目安) | `current_state` が無い(または日付が無い)。例年の目安の事実がある | 「例年は 11月中旬〜12月上旬が見頃です」 |
| `none` | どちらも無い | 名前と距離だけ。状態を書かない |

- **古い現況**: 事実に `fields.stale_days`(イキモノビヨリが「対象の日より 7 日以上前」と付けた印。`data/ask/guide_mode.yaml` の `auto_refresh.stale_days`)があるか、候補の `current_date` が対象の日より前のとき、その現況を「今週末は見頃です」のように対象の日の状態として言い切る文は不合格(イキモノビヨリの照合 `stale_as_target` と同じ考え方)。時点を書く(「11月6日時点では色づき始めでした」)か、見込みで書く(「…の見込みです」「…かもしれません」)。コンシェルは日数の境目を自分で持たない。

### 2.6 出典と帰属

- 決まった文 `lines.nature_attribution`: 「花・紅葉・野鳥の情報は、イキモノビヨリ {generator.version} が集めた、{選んだ候補の事実の出典の名前(重ねない・公式を先)}の発表と例年の目安です。」生きものの印(`[E…]`・`[W…]`・`[R…]`)を 1 つでも使った答えに無ければ不合格(`line_missing`)。 送る文では `verify` が、答えで使った名所 `[E…]`・山の花 `[W…]` の発信元だけに作り直す(知識 `[R…]` だけならその出典。2026-11-30 夜 決定 C)。
- 花暦を添えたときは、花暦の `flowers[].sources[].publisher` を同じ文に足す。

### 2.7 点数

- イキモノビヨリの点数(`score`・`breakdown`)は資料に入れない。山の点数・星の順位と比べる文(「紅葉の名所の点数のほうが高い」など)は不合格(`score_across_biyori` を生きものの印にも広げ、`nature_score` を足した)。

## 3. 花暦(`ikimono-wildflower/1`)

| `status` | 扱い |
|---|---|
| `ok` | 主役の山(`mountain_id` = `site.id`)の、その月の花を添える事実 `[W…]` を作る(花の名前 `flowers[].name`・花期 `bloom`・山域 `area`・出典 `sources[].publisher`)。花の名前は `concierge.nature.flowers_max`(仮の値)件まで。`caveats` は資料の Markdown に出す |
| `no_data` | 何も添えない(花暦はあるが、その月の記録が無い) |
| `preparing` | 何も添えない(花暦が準備中・山域に結ばれていない) |
| 呼べない・読めない | 何も添えない(足りないものにも入れない。山の答えは変わらない) |

- 呼ぶのは、生きものの興味の語がある質問の、主役の枠と名指しの山だけ。同じ (山, 月) は 1 回だけ。

## 4. 組み合わせ(開発指示書 6.3)

- 枠 `day_nature`(日中(生き物))に入れる。山が起点の案: 候補の `mountain_site_ref` がその山と同じ、または座標どうしが `combo.near_km`(20km)以内の候補を 1 つ(並びは イキモノビヨリの順位 → 山からの直線距離 → 名前)。星が起点の案: 星の地点から 20km 以内の候補を 1 つ(座標のある候補だけ)。
- 2026-11-30: 別の山の名所(`mountain_site_ref` が別の山を指す、または名前(括弧の前)がヤマビヨリの別の山の名前と同じ)は、山が起点の案の「近く」に添えない(同じ日に回れないため)。星が起点の案(`for_star`。星の地点から 20km 以内)は、案に昼の山があるときだけ、同じに別の山の名所を外す(その山自身の名所は残す。距離の決まりは星の地点のまま。昼の山の無い星の案は今までどおり。利用者の決定 2026-11-30 の返事 3 イ)。
- 2026-11-30: 新しい発表を使った名所(`current_from: fact`)は、イキモノビヨリの `outlook`(前の現況から作られた見込み)を資料に出さない(`outlook_dropped`。返事 2 ア)。
- 2026-11-30: 花の名前が資料に無い花の候補は、生きものが起点の案にしない(山・星に添える候補には残す)。
- 生きものが起点の案: 生きものの興味の語があるとき、日ごとに上位 `concierge.nature.top_per_day`(仮の値)件。何も言わない質問では、山・星・生きものが起点の案を 3 つまで答えに使う(控えの文は 1 種類ずつ)。
- 並べる軸は時刻(朝〜日中の山 → 日中の生き物 → 夜の星)。山の点数・星の順位・イキモノビヨリの順位を比べて並べない。
