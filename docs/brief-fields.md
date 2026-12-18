# 資料(`biyori-brief/1`)に出す予報の値と決まった文の出典

`concierge brief` が、棚の提案(`proposals/yamabiyori.json`)の `evidence[]` から資料に出す値の一覧。
名前と単位は、ヤマビヨリ(`C:/yamabiyori`、commit `fdadece`・1.10.1)の README と画面の列名に合わせた。**名前の出典が見つからない値は出さない。**
コードの対応表は `concierge/brief.py` の `VALUE_FIELDS`。

## 出す値

| 値(`metric`) | 答えに出る名前(資料での名前) | 単位 | 「約」の表記 | 出典の場所 |
|---|---|---|---|---|
| `score`(提案の `suitability.score.value`) | 点数(基準 70 点) | 点 | 1 点の刻み | README「行ける」の目安 70点以上・`mountain_weather_mvp.py` 表の列「スコア」 |
| `ridge_wind_ms` | 稜線風速 | m/s | 1 m/s の刻み | `mountain_weather_mvp.py` `print_ranking_table()` の列「稜線風速m/s」・README 探索モードの表「稜線風速」 |
| `day_peak_wind_ms`(+ `day_peak_wind_hour`) | 行動時間帯のピークの風速(と、その時刻「6時」。行動時間帯は日の出の 1 時間前〜日没の 30 分後。強風の危険信号のもと。点数には風を使わない。2026-12-01 に「日中ピーク」から言い換え) | m/s | 1 m/s の刻み | README「スコアの仕組み」の危険信号「稜線の強風(行動時間帯のピーク)」・`hazard_warning_cell()` の「強風…(06時16.4m/s)」 |
| `cloud_pct` | 雲量 | % | 1 % の刻み | README 探索モード「雲量%(較正/生)は左が採点に使う較正後の実効雲量」。**値はヤマビヨリが採点に使う実効雲量(予報の雲量を過去の的中率で直した較正後の値)**。README「スコア」の表は「雲量 … 実効雲量」と「雲量」の名前で書いている。答えには「較正」と書かない(資料の Markdown の注にだけある) |
| `ridge_visibility` | 視程(稜線) | m | 「約○ km」(1 km の刻み) | `print_ranking_table()` の列「視程m(稜線)」 |
| `precip_wet_pct` | 雨天割合(活動時間) | % | 1 % の刻み | 同「雨天割合%(活動時間)」・README「活動時間中の雨天割合」 |
| `day_total_precip_mm` | 降水量(全日) | mm | 1 mm の刻み | 同「降水量mm(全日)」 |
| `chill` | 体感温度(稜線) | ℃ | 1 ℃ の刻み | 同「体感温度℃(稜線)」 |

- 答えに出る名前は、ヤマビヨリの README・手順書・画面の列名にある言い方だけを使う。範囲の外になる言い換えはしない(候補は `docs/stage2-finish-report.md` 5 章)。
  「雨天割合(活動時間)」「視程(稜線)」は、ヤマビヨリ側で言い方を決めるまで今のまま(利用者の決定 2026-11-23)。
- **生の雲量(`cloud_pct_raw`)がちょうど 0 % の山**: 事実に印 `cloud_clear: true` を付け、`cloud_pct` の「書いてよい表記」を数字でなく「雲はほとんど無い予報」にする(利用者の決定 2026-11-25。
  補正で 0 % が 18.6 % などになり、空の 2 割が雲のように読めるため)。資料の Markdown にも数字を出さない(JSON の `values` の値は残る)。生の値そのものは資料に入れない。
  生の値が棚に無い山・0 % でない山は `false` で、今までどおり補正後の数字を書く。点数だけの山(簡易行)も `false`。
- 「約」の表記(丸め)は `brief` だけが作る(四捨五入。AI は丸めない)。丸めの刻みは仮置き。
- 70 点未満の山(簡易行)は `evidence` が空なので、点数と危険信号の段階(種類なし)だけを持つ。

## 答えに出さない値

名前と単位の出典はあるが、答えに出さないと決めた値。資料(JSON・Markdown・書いてよい表記)に入れないので、書くと照合が止める。
段階の語(「雷注意」など)は、危険信号として今までどおり出す。

| 値 | 名前・単位 | 出さない理由 | 決めたこと |
|---|---|---|---|
| `cloud_pct_raw` | 山頂雲量(予報そのまま)・% | 「雲量」(採点に使う実効雲量)と並ぶと、違いが読む人に分からない | 利用者の決定 2026-11-23 |
| `cape` | 雷リスク(CAPE)・J/kg | CAPE と J/kg が読む人に分からない。危険信号の文は「雷注意」「雷警戒」のように段階だけにする | 利用者の決定 2026-11-23 |

## 出していない値

| 値 | 理由 |
|---|---|
| `precip_wet_hours`・`precip_total_hours`・`precip_msm_hours`・`precip_moist_hours`・`precip_prob_hours` | 雨天割合の内訳(どの規則で雨と数えたか。README 探索モードの `M`/`湿n`/`確n` の説明)。画面ではセルの中の記号で、答えに使う名前と単位の出典がない |
| `precip_total_mm` | 雨天割合のセルに添える量(`report` の `mm_tag`)。列の名前がない。全日の量は `day_total_precip_mm` を出す |
| 提案の `details`(`native_row`・`cells` など) | スキーマ `biyori-proposal/1` が「窓口は根拠として使わない」としている |
| 提案の `constraints[].text` | 簡易行は「種別はネイティブの簡易行にない」のような内部の言い方。文は `brief` が段階の語から作る |
| 確信度 | 探索モードは出力しない(提案の `uncertainty.confidence.value` は null) |

## 決まった文(`lines`)

| 文 | 中身 | 出典 |
|---|---|---|
| `data_time` | 「山の予報は 11月22日(日) 7:32 時点のものです(気象庁 MSM は … の回、ECMWF は … の回)。」棚が `collect.stale_after_hours`(24 時間)以上古いときは「… 時点のもので、○ 時間前の古い予報です」。前回のファイルを残した回(`kept_previous`)はその旨を足す | 棚の `manifest.json` の `agents.yamabiyori.data_time`・`model_runs` |
| `coverage` | 「山は、ヤマビヨリの 76 座のうち 76 座を調べた予報です。」山を 2 座以上名指しした質問で、全部そろっているときは「ヤマビヨリの 76 座すべての予報がそろっています。」`incomplete` や取れなかった山があるときは「… 座だけを調べた予報です(調べられなかった山があります)。」 | 同 `coverage` |
| `lead_time` | 「11月29日(日)は 7 日先の予報です。ヤマビヨリが山頂の値として信用してよいとしているのは 3 日先までなので、傾向として読んでください。」(対象の日が `data_time` の日から 4 日以上先のとき) | README「精度と限界」「3日前までは山頂の値として信用してよく…14日表示は『傾向』として読む」。境界の日数は `collect/yamabiyori.py` の `RELIABLE_UP_TO_DAYS`(3) |
| `hazards` | 「11月22日(日)の権現岳は、危険信号が出ています: 強風危険(6時に16.4 m/s)・低体温症危険(体感 -24.2℃)。」危険信号のある事実ごとに 1 文 | 段階の語(注意・警戒・危険)と種類(雷・強風・低体温症)は README「危険信号はスコアに混ぜない…注意 / 警戒 / 危険の3段階で別枠表示」、強風と低体温症の括弧の中の形は `mountain_weather_mvp.py` の `hazard_warning_cell()`(「強風危険(06時16.4m/s)」「低体温症危険(体感-24.2℃)」)。雷は段階だけ(CAPE の数字は出さない)。装備などの注意の中身は足さない |
| `skips` | 「11月29日(日)は、富士山(剣ヶ峰)・金峰山・甲武信ヶ岳に強風危険・低体温症危険の危険信号が出ています。」見送りの枠の山がある日ごとに 1 文。枠の並びのまま、危険信号の中身(種類と段階の組)が同じ山どうしをまとめる(違う山は「A・Bに強風危険・低体温症危険、Cに強風危険・低体温症注意の危険信号が出ています。」)。数字は入れない。枠の外の名指しの山は入れない。2026-11-24 に追加 | 段階の語と種類は `hazards` と同じ |
| `hazard_note` | 「危険信号は、点数とは別に出る警告です。」資料に危険信号つきの山が 1 つでもあれば入る。答えに危険信号の決まった文が 1 つでもあれば、`verify` が正しい位置に 1 回入れる(`docs/answer-checks.md`) | README「危険信号はスコアに混ぜない」 |
| `attribution` | 「気象データ: Weather data by Open-Meteo.com(CC BY 4.0)。元の予報は気象庁 MSM と ECMWF IFS で、ヤマビヨリ 1.10.1 が山頂の標高に合わせて計算した値です。」 | `collect/ATTRIBUTION.md`(棚の `ATTRIBUTION.md`)・README の出典と利用条件 |

## その日の順位

| 項目 | 中身 |
|---|---|
| `rank`・`rank_ties` | その日の順位(対象の日・直線 250km 以内・地域で絞った、基準点以上の山の中)と、その順位の山の数。**同点は同じ順位**(100 点が 5 座なら 5 座とも 1 位、次は 6 位)。書いてよい表記は「1位(同点 5 座)」。同点がなければ「1位」「1番目」 |

順位を表す項目はこの 1 つだけ(2026-11-24 に `day_rank` をやめてまとめた)。並び順そのもの(点数 → 危険信号の軽さ → 稜線風速(値の無い山は最後)→ 距離 → 山の ID。稜線風速は 2026-11-30 に足した)は、資料の `facts` の順で表す。
- **点数では差がつかない組(`band_top`。2026-12-07)**: その日の 1 位の点数(表示の桁)から `concierge.brief.frame_band_points`(仮置き 1.0 点)以内の山には `band_top`(その日の 1 位の点数)が入り、主役の枠・見送り以外の並び(`main_key`)は、組の中を点数で並べず「危険信号の軽い順(なし → 注意)→ 稜線風速の弱い順 → 出発地から近い順 → 山の ID の順」にする。組の外の山・`frame_band_points` が 0 の資料には `band_top` が無い(今までの並び)。**順位 `rank`・`rank_ties` は変えない**(ヤマビヨリの順位のまま。1 番目に挙げる山が「24位」のこともある。そのときは「点数が 1 位の山との違い」`[C…]` で先に挙げる理由を書く)。

## 古い予報のときの決まった文 `refresh`(利用者の決定 2026-11-25)

`shelf.stale` が真のときだけ入る、新しくする方法の文(GitHub の Actions → collect → Run workflow。入力は `docs/manual-collect.md`)。境目は `config.yaml` の `collect.stale_after_hours`(24 時間)。古さは「丸1日以上前の予報」とも書ける(`data_time` の印を付ける。日数は、実際の古さを超えない数だけ)。

## 比べた結果(`comparisons`。印 `[C1]`〜)

日ごとに、主役の枠の山(`selected_by` が `top`)の中だけで比べる。枠の山が 2 座に満たない日・値のない山がある日・いちばんの山が 2 つ以上ある日は作らない。対象は仮置き(増やすのは、実際の質問を見てから)。

| `kind` | 書いてよい言い方 | 比べる値 |
|---|---|---|
| `ridge_wind_min` | おすすめの候補の中で稜線の風がいちばん弱い | `ridge_wind_ms`(小数のまま) |
| `nearest` | おすすめの候補の中で(出発地の名前)からいちばん近い(既定の出発地なら「東京から」) | 出発地からの直線距離(0.1km) |

## 名指しの山どうしの差(`named_gaps`。印 `[C…]`。比べた結果のあとの番号)

名指しの山が 2 座以上ある質問で、日ごと・2 座ずつの、行動時間帯のピークの風速(`day_peak_wind_ms`)の差。値のない山がある組は作らない。書いてよい言い方は「行動時間帯のピークの風速の差は ○ m/s」。
差が `config.yaml` の `concierge.brief.small_wind_diff_ms`(仮の値 0.5 m/s。出典なし)以下なら「差はわずか」も書いてよい。`hazard_differs` は、強風の段階が 2 座で違うとき真。

## 危険信号の件数(`hazard_counts`。印 `[N1]`〜)

日ごと(基準点以上の山がある日だけ)に、その日の基準点以上の山(直線 250km 以内・地域で絞った中)のうち、危険信号が「警戒」「危険」の山の数。山のいちばん重い段階で数える(危険と警戒が両方ある山は危険)。

| 項目 | 中身 |
|---|---|
| `above` | 基準点以上の山の数 |
| `all` | 警戒以上の山の数 `total` と、その内訳 `warning`(警戒)・`danger`(危険)。見送りの枠の中と外を合わせた全体 |
| `outside` | 同じ数え方で、見送りの枠の外だけ(答えには書かない。書き手が見るだけ) |
| `say` | 「危険信号が警戒以上の山は 30 座」「このうち危険は 12 座」「危険信号が危険の山は 12 座」「危険信号が警戒の山は 18 座」「基準の70点以上の山は 33 座」 |

種類(強風・低体温症・雷)ごとの数は持たない。

`many`(2026-12-01 返事 5 イ): 警戒以上の山 `all.total` が、調べた座数(`ask_only.examined`)の `concierge.brief.ask_only.many_hazard_ratio`(`config.yaml`。仮の値 0.5)以上の日は `true`。見送りのまとめを書かない答えでも、山を書く答えなら、この日の件数の文だけは日付を付けて書く(山を書かない答えに `[N…]` を書くと、山の決まった文が要る答えとして `line_missing` で止まるため)。

## 聞かれたときだけ出す決まった文(`ask_only`。2026-12-01 返事 5 イ)

| 項目 | 中身 |
|---|---|
| `skip_asked` | 質問の文に `config.yaml` の `concierge.brief.ask_only.skip_words`(見送・危険など。仮の値)がある。`false` なら、見送りのまとめと件数の文を書かない(すすめた山に危険信号があるときと、`many` の日の件数の文は別) |
| `safety_asked` | 質問の文に `safety_words`(初級・苦手・岩場・装備・日帰りなど。仮の値)がある。`false` なら、足りないもの「山の難しさ・必要な装備…判断できません」を書かない |
| `many_hazard_ratio`・`examined` | `many` の境目と、調べた座数 |

照合(`verify`)はこの項目を見ない(前から、見送りのまとめとその足りないものを書くことを求めていない)。控えの文はこの項目に従う(項目の無い前の形の資料では、今までどおり全部書く)。

## 主役にできない山

- 点数が基準(70 点。`collect/yamabiyori.py` の `GO_THRESHOLD`、README「行ける」の目安)未満。
- 危険信号が「警戒」「危険」(簡易行は「警戒以上」)。段階の語はヤマビヨリの `report_data.py` の `hazard_class()`(警戒・危険を含むと warning)と `mountain_weather_core.py` の `HAZARD_LEVELS`。
- 「注意」の山は主役にしてよい。すすめるときは `hazards` の文を必ず入れる(照合が止める)。

## 星(段階 3。`stars`・`lines.star_*`・`plans[].frames`)

星の項目は、星の興味の語(`stars`・`milky_way`・`astrophotography`)を渡した質問で、星の棚が使えるときだけ入る。それ以外の資料は 1 バイトも変わらない。
元はホシビヨリの `--json-out`(棚の `hoshibiyori/stars.json`・`milkyway.json`)。対応表は `docs/hoshibiyori-mapping.md`。

| 印 | 項目 | 中身 |
|---|---|---|
| `[S001]`〜 | `stars.facts[]` | 地点と夜。`site_id`・書いてよい名前(`site_index` の `label`。市町村つき)・夜の表記・状態(`status`)・理由・予報の区分(`regime`)・出発地からの直線距離・`requires_lift_access`・順位 `rank`(並びにだけ使い、答えに書かない)・`near`(案で組になる山からの直線距離) |
| `[H1]`〜 | `stars.highlights.facts[]` | 夜に見られる星や惑星(見どころ。ホシビヨリの新しい出力の `highlights` があるときだけ)。1 件は「夜と対象」。`kind` = `star_highlight`(時間帯に入っている対象。`slots[]` に時間帯ごとの時刻 `start`〜`end`・いちばん高い時刻と高度)/ `star_hidden`(今の時期は見えない対象 = `not_visible`)。名前は `members[]`・`not_visible` の名前。**座標を照らしていない対象(`coordinates_unverified: true`)は入れない**。星の地点が付く夜だけ |
| `[M1]`〜 | `stars.highlights.showers[]` | 流星群(極大の夜が聞かれた夜で、星の地点が付くときだけ)。名前・極大の時刻・放射点が高度 20 度以上の時間帯・出現数の目安 |
| `[T1]`〜 | `stars.counts[]` | 夜ごとの状態と件数。`state` = `passed`(250km 以内に条件を通った地点がある)/ `moon`(月の無い時間帯で調べていない = `window_kind: dark`)/ `none_passed`(調べたが無い)/ `not_examined`(調べていない) |

- 資料に入れる地点は、`window_kind` が `moon_free` の夜に `status` が `passed` で、`site_id` があり、出発地から直線 250km 以内のもの。`dark` の夜の `passed`(月が出ている夜に雲と光害だけ通った地点)は使わない(仮置き)。
- 夜ごとに `top_per_night`(5)+ 近くに山がある地点 `with_mountain_per_night`(3)+ 案で山に付く地点。並びは 主軸を先 → ホシビヨリの答えの一覧の順(`list_rank`。近場の枠つき。棚にあるときだけ。2026-12-18)→ ホシビヨリの順位(候補の夜だけにある `rank`)→ その夜の中の順位(`night_rank`。新しい出力だけ。資料の `night_rank`。答えに書かない)→ 直線距離 → `site_id`。
- 値(`values`): 晴れ間の時間帯(`clear_start`〜`clear_end`)・月の無い時間帯(`window_start`〜`window_end`)・晴れ間の長さ(`clear_hours`。0.1 時間の刻み。丸めたら「約」)。名前は、ホシビヨリの画面・README の「晴れ間」「月の無い時間帯」。
- 出していない値: `mean_obstruction`(視界遮蔽雲量。山の雲量と並ぶと読み違えるため)・`alr`(日本で未較正の相対指数)・`score`・`lp_index`・`winter_milky_way`。
- モード: 天の川モードの候補(`finals` + `outlooks`)が `thresholds.milkyway_few_results`(5)より少なければ星空・星座モード、そうでなければ天の川モード(ホシビヨリの画面の案内と同じ決まり。`config.yaml` `concierge.stars.mode_rule`。仮置き)。
- `plans[].frames`: 朝〜日中(山)→ 日中(生き物。段階 4 まで空)→ 夜(星)。順番はコードが決める。夜(星)の枠に地点があり、その夜の見どころがあれば、`highlights`(`[H…]` の id)・`showers`(`[M…]` の id)が付く。
- 見どころ(`stars.highlights`)の値はホシビヨリの `highlights` のまま(時刻は分より下を切り捨て、0 時を過ぎたら「翌」。高度は整数に丸めて「約」)。`objects` = 全部の夜の見どころの名前(事実に無い名前を照合で止めるため)、`unverified` = 座標を照らしていない対象の名前、`unverified_count` = 事実にしなかった件数、`null_nights` = 星の地点が付くのに見どころの無い夜。
  `highlights` の無い出力(1.2.0)では、`stars.highlights` も、見どころの決まった文・決まりも入らない(資料は段階 3 と 1 バイトも変わらない)。

| 文 | 中身 |
|---|---|
| `star_data_time` | 「星の予報は … 時点のものです(… の回)。」24 時間以上前なら「○ 時間前の古い予報です」。山と別の文 |
| `star_mode` | どちらのモードの結果か。語はホシビヨリの `AGENTS.md` 5 章(「星空・星座モード。銀河中心の高度・地形を条件にしない」)と画面(「対象: 天の川銀河中心」) |
| `star_regime` | ECMWF の夜だけ。「…は、ECMWF の予報だけの夜で、雲量は目安です。」(出力の `notes`「forecast_regime が ECMWF の夜の雲量は目安です。」・`AGENTS.md`「ECMWFだけの予報(目安)」) |
| `star_lifts` | `requires_lift_access` の地点ごとに「…はリフト要の地点で、運行は確かめていません。」。登山の地点ごとに「…は、登山が必要(一般向けではありません)。」と、12〜3 月は最後に山小屋の注意(`star_access.py` の `HUT_NOTE`)、11〜5 月は続けて冬山の注意(棚の `winter_note`。欄の無い棚では `concierge/star_access.py` が同じ条件で決める。2026-12-17)。【仮】同じ夜に同じ注意の登山の地点が 2 つ以上あるときは、注意はその夜の最初の地点の文にだけ続け、その文の `facts` にその夜の同じ注意の地点の事実をすべて入れる(どれかを書いたらその文を写す。2026-12-18)。棚に地点の注意(`site_note`)があれば「…は、{注意の文}。」(例: 冬期の通行止め。2026-12-17) |
| `star_skips` | 月の夜・条件を通った地点の無い夜ごとに 1 文。理由は、その夜の天気と暦で変わるもの(「月が出ている」「雲」「月明かり」「天の川の方角」)だけ。光害は地点ごとに決まった値なので理由に書かず、光害の条件を通る地点を「暗い空の候補 N 地点」と数える(2026-12-16) |
| `star_attribution` | 星の帰属(ホシビヨリの README「データ出典と利用上の注意」) |
| `star_attribution_plain` | 地点の出どころ(`origin`)がある出力のときだけ。`star_attribution` から「地点は © OpenStreetMap contributors(ODbL)、」を除いた文。OSM 由来の地点を使わない答え用(`config.yaml` `concierge.stars.odbl_by_origin` が true のときだけ。既定は false = いつも ODbL のある文。仮置き) |
| `star_basis` | 見どころの事実があるときだけ。「見られる星や惑星と時刻は、{`highlights.basis.text`}です。」(基準の地点・平らな地平線の目安。地形・雲は見ていない) |
| `star_peak` | 聞かれた日(1 日だけでも。2026-12-17)に、流星群の極大の夜が入るときだけ。「{夜}は、{名前}の極大({日時})の夜です。」。必ず写す(ダイジェストでも)。ダイジェストでない資料で同じ夜の `star_calendar` があれば作らず、そちらを必須にする(2026-12-17) |
| `star_sky` | 月と惑星・すばるの接近と、見える惑星(2026-12-17)。夜ごとに 1 行、事実のある夜だけ。元は `stars.highlights.sky`(棚の `highlights.calendar` の `moon_conjunctions`・`planets`。欄の無い棚では、どちらも作らない)。惑星の時刻は、その夜の地点の晴れ間の幅の中だけ。聞かれた日が 2 日以内の星の答えでは必ず写す。長い期間では接近の文だけ。ダイジェストには作らない |
| `star_showers` | 流星群の事実ごと。「{名前}の出現数は、{`zhr_note`}です。{`caveat`}。」 |
| `star_window_ends` | 2026-11-29。星の事実ごと(理由が分かるときだけ)。晴れ間の時間帯が終わる理由。月の出なら「{夜}の{地点}は、{時刻} ごろに月(輝面{N}%)が出るので、宵のうちが狙い目です。」(22:00 より後なら「それまでが狙い目です」)、雲なら「{時刻} ごろから雲が広がる見込みです。」。月の出は、晴れ間の終わりが地点の月の無い時間帯の終わりと同じで、その夜の `window_end` が `moon.up_intervals` の始まり(暗い時間帯の終わりでない)のとき。輝面は `requested_nights[].moon.illuminated_fraction`(無ければ文を作らない)。星の事実の `window_end`(`cause`・`at`・`illuminated_pct`)にも入る |

## 生きもの(段階 4。`nature`・`lines.nature_attribution`・`plans[].frames` の `day_nature`)

生きものの項目は、生きものの興味の語(`schemas/biyori-vocabulary.yaml` の note が ikimonobiyori の語)を渡した質問で、`brief` がイキモノビヨリを読んだときだけ入る。それ以外の資料は 1 バイトも変わらない。
元はイキモノビヨリの `ask brief` の資料(`ikimonobiyori-guide-brief/1`)と花暦(`ikimono-wildflower/1`)。対応表は `docs/ikimonobiyori-mapping.md`。

| 項目 | 中身 |
|---|---|
| `nature.available`・`problem` | 使えたか。使えなかった理由(`not_found`・`timeout`・`exit_N`・`read_failed: …`・`schema: …`・`under_test`)。使えなかったときは、この 2 つだけ |
| `nature.generator`・`source_brief`・`now`・`origin`・`periods`・`subjects`・`refresh` | イキモノビヨリの資料の版(`generator` をそのまま)・id・基準の時刻・出発地・対象の期間・対象・読み直しの記録(`requests`・`refused`・`elapsed_s`) |
| `nature.origin_call` | コンシェルの出発地がイキモノビヨリの既定(東京 = 東京駅。2026-12-14 から。以前は横浜。`config.yaml` の `concierge.nature.ikimono_default_origin`)と違うときだけ入る(2026-12-01。既定のときは項目ごと無い): `origin`(コンシェルの出発地)・`path`(`argument` = `ask brief --origin` で渡した / `question_only` = 今までどおり質問の文のまま呼んだ)・`reason`(`question_only` の理由: `coords` = 座標で渡された出発地で名前が無い(2026-12-01 夕方の返事 9 イのあとは使わない。座標も「緯度,経度」の名前で渡す) / `old_version` = 引数を受けない古いイキモノビヨリ / `not_in_table` = イキモノビヨリの出発地の表に無い名前。座標を受けない版のイキモノビヨリに座標を渡したときもこれ)・`ikimono_origin`・`ikimono_origin_source`(イキモノビヨリの資料の `origin`・`origin_source`。資料を読めたときだけ)。`question_only` のときは、今までどおり座標のある候補だけ距離を計算し直す |
| `nature.facts[]`(印 `[E001]`〜) | 使った名所: `subject`・`subject_label`・`name`・`rank`(並べるだけ。答えに書かない)・`place_id`・`lat`/`lon`/`coord_precision`・`mountain_site_ref`・`prefecture`/`city`・`distance_km`/`distance_say`・`outlook`・`current_state`/`current_date`/`current_source`・`certainty`(`official_current`・`current`・`typical`・`none`)・`stale_days`(イキモノビヨリの古さの印)・`sources`・`evidence`(同じ場所の事実の写し)・`say`(書いてよい表記)・`say_more`(事実の文。照らすときにだけ使う)・`selected_by`(`top`・`near_mountain`・`near_stars`)・`dates` |
| `nature.facts[]` に 2026-11-30 に足した項目 | `current_from`(`fact` = 候補の現況より新しい公式の今年の現況の事実を使った・`candidate` = 候補の現況・`null`)・`current_fact`(使った事実の id)・`current_before`(`{state, date, source}`。新しい発表を使ったときの候補の現況)・`old_current_date`(対象の日より 1 年以上前で、現況として数えなかった日付)・`flower_names`(花の名所の事実の文から取った `{name, state, date, fact, source}`)・`outlook_dropped`(新しい発表を使ったので外した見込み。そのとき `outlook` は `null`。返事 2 ア)。2026-12-07 夜(第4部): `flower_names[].part`・`evidence[].part`(イキモノビヨリの事実の `fields.part`。温室など名所の中の場所。あれば `say` にも入る。花の名前と書くときは場所も書く = `nature_part_missing`)・`phrase`(イキモノビヨリの候補の古い記録を弱める言い方。`outlook` があるときだけ。`say` にも入る。見込みを書く文に無ければ `nature_phrase_missing`)。`current_from: fact` のとき `current_state` は事実の文の状態の部分(段で分かれた状態はまとめない)・`current_date` はその観察の日・`certainty` は `official_current` |
| `nature.facts[]` に 2026-11-30 夜に足した項目 | `outlook_dropped_why`(`outlook_dropped` の理由。`newer` = 新しい発表を使った・`birds` = 野鳥には「見頃」の見込みを使わない(利用者の決定 A)。`null` は外していない)・`bird_records`(野鳥の観察の記録 `[{date, source, fact, count, names, text}]`。今年の日付つきの現況の事実で、「状態不明」「記載なし」(`verify.yaml` の `nature.not_bird_record`。仮置き)でないもの。`count` は「39種」の数、`names` は種の数のあとの括弧の中の片仮名の名前(途中で切れた最後の名前は入れない)、`text` は事実の文から名所の見出しと時点の括弧を外したもの。新しい順。野鳥でない名所は `[]`)。野鳥の候補は `outlook` が `null`(書いてよい表記にも入らない) |
| `nature.map_pool[]` | 地図(`map --html`)の小さいマークだけに使う生きものの候補(2026-12-16): `name`・`subject`・`place_id`・`lat`/`lon`・`line`(今年の様子・見込み・例年の時期のどれか 1 行。無ければ項目なし)。`nature.facts` に入った名所は入れない。**答えに書ける事実ではない**(資料の Markdown に出さない・照合の `say` に入れない)。種の名所は、今年の現況が無く、例年の時期の外か時期の文が読めないものを入れない。数えは `nature.counts.map_pool`(`shown`・`no_coords` = 座標が無くて飛ばした数・`out_of_season`・`season_unknown`。作業用で、利用者に見せない) |
| `nature.facts[]` の `basis`・`season`・`in_season` | 種の名所(`basis: species`)から来た事実だけに付く(2026-12-16): 例年の時期の文と、対象の日が入るか(`true`・`false`・時期の文が読めなければ `null`)。`false`・`null` で今年の現況も無い事実は、すすめたときだけ地図に出る |
| `nature.asked_species`・`limits.nature_top_species_question` | 種類を名指しした質問だけ(2026-12-17): 聞かれた種の名前と、その質問で載せる名所の数の上限(`concierge.nature.top_species_question`)。印はイキモノビヨリの資料の種の名所(`basis: species`)で、質問の文は読み直さない |
| `nature.more`・`lines.nature_more` | 種類を名指しした質問で、上限で載せられなかった名所があるときだけ(2026-12-17): `places`(名前と例年の時期。`concierge.nature.more_places_max` = 3 か所まで)・`rest`(残りの数)と、その決まった文「ほかに、○○(例年…)・□□(例年…)もあります。」(残りがあれば「、ほか N か所もあります。」)。写すかどうかは自由 |
| `nature.no_record`・`nature.no_record_near`・`lines.nature_no_record` | 名指しの場所に今年の記録が無いときだけ(2026-12-17): その場所の名前(イキモノビヨリの `asked_place` の `this_year: false`)・そこから直線 `combo.near_km` 以内の名所の事実の番号・決まった文「…の今年の記録を確認できていません。」。名所の文より先に写す |
| `nature.facts[]` の `species_season` | 種類を名指しした質問で、種の名所でない候補(今年の様子のある公園など)に、聞かれた種の例年の時期の事実があるときの、その時期の文(2026-12-17) |
| `nature.facts[]` の `past_leaves` | イキモノビヨリが先の期間の質問で「時期を過ぎた紅葉」としてうしろへ下げた候補だけに `true`。並びのうしろに置く(外さない)。2026-12-17 |
| `nature.not_start` | 生きものが起点の案にしなかった候補の数(`no_flower_name`: 花の名前が資料に無い花の候補・`no_bird_record`: 観察の記録が資料に無い野鳥の候補(例年の時期の事実だけの候補も含む。2026-11-30 夜))。山・星に添える候補には残る |
| `rank_notes[].nature` | その山の名所(`mountain_site_ref` が同じ)の、対象の日の生きものの事実 `[E…]`(理由に書ける生きもの)。生きものの資料で、あるときだけ |
| `nature.flowers[]`(印 `[W001]`〜) | 山の花: `mountain_id`・`mountain`・`fact`(山の事実 `[Y…]`)・`date`・`month`・`area`・`flowers`(名前・花期・確からしさ・保護)・`more`・`publishers`・`caveats`。花暦が `ok` のときだけ |
| `nature.cards[]`(印 `[R001]`〜) | イキモノビヨリの知識カードの写し(`title`・`facts`・`source`・`url`・`confidence`・`months`)。コンシェル自身のカード `[K…]` とは別 |
| `nature.counts`・`missing`・`known_names` | 候補の数と外した理由ごとの数・イキモノビヨリの足りないもの(答えに写さない)・資料の名所の名前の全部(照合で、使っていない名所を見つけるため。並びは長い順 → 名前の順で、実行ごとに変わらない。2026-12-01 返事 8 イ) |
| `lines.nature_attribution` | 生きものの出典の決まった文(版と、使った名所・花暦の出典の名前 4 つまで)。番号は 2026-11-29 に足した文のあと。書き手はこの文を写し、送る文では `verify` が答えで使った名所・山の花の発信元だけに作り直す(2026-11-30 夜。`docs/answer-checks.md`「生きものの出典の文の置き直し」) |
| `plans[]` | 生きものが入ると、案の全部に `frames` が付く(山だけの質問でも)。山・星が起点の案の `adds` に `{"kind": "nature", "fact": "E…", "distance_km", "by": "mountain_site_ref" か "near"}` と `{"kind": "flowers", "fact": "W…"}`。生きものが起点の案(`main.kind: nature`)は、対象の日ごとに `concierge.nature.top_per_day` 件(対象が 2 つ以上なら対象ごとに順に) |
| `gaps` | `nature_unavailable`(「花・紅葉・野鳥の情報は今回使えませんでした。」)・`nature_no_subject`(ホタルなど、資料に対応する対象が無い語)・`nature_day_mismatch`(対象の日がイキモノビヨリの期間に無い。文は 2026-11-30 に「{日}の花・紅葉・野鳥の情報は、今回は手元にありません。」に変えた)。生きものの語があるときは、前の `no_creatures`・`no_stars_creatures`(「まだ使えません」)を出さない。2026-11-30 から、生きもの・星を聞かれていない質問でも出さない(生きものの語があるのにイキモノビヨリを読まなかったときだけ前のまま。決定 4 ウ) |
| `limits.nature_top_per_day`・`near_km` | 上の件数と、組み合わせの直線距離 |

## 2026-11-29 に足した項目(指示書 conversation-fixes-20261129 第 4 部)

決まった文の番号は、前からある文のあと(山の文 → 星の文 → ここ)に振る(前からある文の番号を変えないため)。

| 項目 | 中身 |
|---|---|
| `lines.data_time`(古くない予報のとき) | 結論のすぐあとの 1 行。「山の予報は {時点} 時点(約N時間前)のものです。」。星の予報も古くなければ 1 行に入れる(同じ日で古さの言い方も同じなら「山と星の予報は、{日} {時刻}・{時刻} 時点(…)のものです。」)。古さは `shelf.age_hours` を切り捨てた時間(1 時間に満たなければ「1時間以内」)。古い予報のとき(24 時間以上)は今までどおり |
| `lines.data_runs` | 古くない予報のときだけ。「山の予報のもとにしたモデルの回は、{モデルの回}です。」(答えの末尾、出典の前。下書きに無ければ `verify` が `coverage` のあとに置く) |
| `lines.star_data_time`(星の時点が `data_time` に入ったとき) | 「星の予報のもとにしたモデルの回は、…です。」(回が記録に無ければ「記録にありません。」)。**山と星のモデルの回が同じときは作らず**(`null`)、`data_runs` を「山と星の予報のもとにしたモデルの回は、…です。」にする(返事の反映2 2026-11-29) |
| `lines.coverage`(全部の山を調べたとき) | 「山は、ヤマビヨリの全76座を調べた予報です。」(「76 座のうち 76 座」と書かない) |
| `rank_notes`(印 `[C…]`。名指しの山どうしの差のあとの番号) | 日ごとに、その日の点数が 1 位の主役にできる山(同点なら全部)より順位が下の、主役にできる山 1 つずつ。`say` は「点数は{1 位の山}のほうが高い」。1 位がどれも主役にできない日は作らない |
| `when.cutoff`・`when.tonight` | 「今日」の境目(`docs/dates.md`)で今日を外したときだけ。`tonight` は星の夜にだけ残した今日 |
| `lines.when_notice` | 日曜の境目すぎの「今週末」を次の週末で答えるとき(`when.rule` が `next_weekend_after_cutoff`)だけ。「今週末の日中はもう終わるので、次の週末(12/5・12/6)で答えます。」(日付は `when.days`)。答えのいちばん最初の文。下書きに無くても、どこにあっても、`verify` が最初に 1 回だけ置く。書くときの決まりの最初に、そのことの決まりが入る(利用者の決定 2026-11-29) |
| 星の見どころ(`stars.highlights.facts[].slots`) | 時刻を、その夜の資料の星の地点(`stars.facts`。案に入る地点。`plan` で足した近くの地点も入れる)の晴れ間の時間帯を合わせた幅(いちばん早い始まり〜いちばん遅い終わり。間があいても 1 つの幅)に切りそろえた(利用者の決定 2026-11-29「ウ」)。晴れ間の時間帯のある地点が無い夜は、その夜の月の無い時間帯(`requested_nights[].window_start`〜`window_end`。基準の地点の値)。外でしか見えない対象・時間帯は入れない。最も高い時刻が外なら、最も高い時刻と高度を入れない |
| 星の見どころ(答えですすめる地点。返事の反映2 2026-11-29) | 資料の時刻は上のまま(資料の全部の地点の幅)。答えでは、すすめる星の地点の晴れ間の中だけを書く。資料の Markdown の見どころに、その夜の地点ごとに時刻が変わるとき「すすめる星の地点が [S…] のとき: 夜半の [H…] 土星は 22:00〜22:46 …」(変わり方が同じ地点はまとめる。晴れ間の外になる対象は「書かない(晴れ間の外)」)を出す。照らすのは `verify`(`docs/answer-checks.md`)。JSON は変えていない |
| 星の地点の短い名前(Markdown だけ。返事の反映2 2026-11-29) | 地点の事実に「2 回目からの短い名前: 丹沢湖」(市町村を外した名前)。名前が出力の地点の中で 1 つだけ・`verify.yaml` の `stars.bare_name_min` 以上・`bare_name_ok` でない・山の名前の形と重ならない地点だけ(`concierge/stars.py` の `short_names()`)。JSON は変えていない |
| 資料の Markdown の行き方 | 棚の `access` が「ロープウェイ/ゴンドラ」の山は「ケーブルカー・ロープウェイ等あり」と出す(ヤマビヨリの表示と同じ。棚の値・`facts[].access` は変えない) |

## 資料を作った版(`generator`。2026-12-03)

| 項目 | 中身 |
|---|---|
| `generator.name` | `biyori-concierge` |
| `generator.version` | コンシェルの版(`concierge/__init__.py` の `__version__`) |
| `generator.commit`・`generator.dirty` | このリポジトリの commit(40 桁)と、追跡中のファイルに未 commit の変更があるか。git の無い置き場・読めないとき・テストの中は `null` |
| `generator.generated_at` | 実際に作った時刻(パソコンの時計。`now` とは別。テストの中は `now`) |

- 形はイキモノビヨリの資料の `generator`(`ikimonobiyori/schemas/guide-brief.schema.json`)と同じ(ホシビヨリの出力は同じ 4 つの値 `version`・`commit`・`dirty`・`generated_at` を最上位に持つ)。
- 資料のいちばんあとに置き、資料の id の計算には入れない(同じ質問・同じ `now`・同じ棚なら同じ id)。項目を足すだけなので、資料の版は `biyori-brief/1` のまま(スキーマの互換性規則)。
- 資料の Markdown の先頭に「作った版(答えに書かない)」の 1 行。照合(`verify`)は見ない。答えに版を書かない。

## ダイジェスト(`digest`・`lines.digest_more`・`lines.digest_no_combo`。2026-12-04)

開いた質問(「今週末のおすすめは?」「週末どこに行こう」)の答えの形(山のベスト → 星空のベスト → 合わせるなら → 花・紅葉・野鳥 → 最後の 1 行)に使う事実の id。
**開いた質問のときだけ入る**(それ以外の資料は 1 バイトも変わらない)。開いた質問とみなすのは、山の語(`concierge.brief.mountain_interests`)と星の語があり、
`config.yaml` の `concierge.digest.open_nature_keys`(紅葉・花・野鳥。`AGENTS.md` §2 の「することを決めていない質問」に渡す 5 つの語の残り)が全部あり、名指しの山(`--mountain`)が無いとき(引数だけで決める。棚・星・生きものが使えるかでは変えない。山の棚が使えない回は入れない)。
事実そのものは足さない(今ある `facts`・`stars.facts`・`plans`・`nature.facts` の id を指すだけ。点数・順位はコンシェルで作らない)。

| 項目 | 中身 |
|---|---|
| `digest.best_max`・`combo_max`・`numbers_per_line` | 段の件数の上限(仮の値 3・2)と、山の段の 1 行に書いてよい予報の数字の数(仮の値 2)。`config.yaml` の `concierge.digest` |
| `digest.pick_rule` | 選び方。今は `per_day_round_robin` だけ(日・夜をまたいで 1 件ずつ) |
| `digest.star_order` | 星空のベストの並び(2026-12-07 に追加)。`clear_then_near`(今の既定。仮置き)/ `night_rank`(今までの並び)。`config.yaml` の `concierge.digest.star_order` |
| `digest.heads` | 段の見出し(山・星空・合わせるなら・花・紅葉・野鳥)。予報が古いときは「ベスト」と言い切らない見出し(`stale_heads`) |
| `digest.mountains` | 山のベスト `[Y…]`。主役の枠(`selected_by: top`。`main_key` の並び)から、日をまたいで 1 件ずつ(控えの文の `picks` と同じ選び方。順位は日ごとにしか無いので、日をまたいだ点数の比べ方を作らない)。同じ山は 1 回 |
| `digest.stars` | 星空のベスト `[S…]`。夜をまたいで 1 件ずつ。**山とは独立に選ぶ**(山の近くの地点に限らない)。同じ地点は 1 回。並びは `star_order` で: `clear_then_near` は、夜ごとの条件を通った地点の全部から、晴れ間の長さ(1 時間単位に切り捨て)の長い順 → 出発地からの直線距離の近い順 → 今までの並び。リフト要の地点は入れず(`skip_lift`)、選んだ地点から直線 20 km(`dedup_km`)以内の地点は夜が違っても入れない(どれも仮置き。`concierge.digest.star_clear_then_near`)。資料に無かった地点は `stars.facts` に `selected_by: digest` で足す(番号は前からある地点のあと)。`night_rank` は夜ごとの星の地点の上位(`selected_by: top`。ホシビヨリの順位 `rank` → その夜の中の順位 `night_rank` → 直線距離の並び) |
| `digest.combos` | 合わせるなら `P…`。一日の流れの案(`plans`)のうち、朝〜日中の山と夜の星の枠がそろう案を、案の並びのまま `combo_max` 件まで(同じ山・同じ地点は 1 回) |
| `digest.nature` | 花・紅葉・野鳥 `[E…]`。生きものが使えるときだけ、生きものが起点の候補(`selected_by: top`)の並びのまま `best_max` 件まで |
| `lines.digest_more` | 最後の 1 行「気になるものがあれば、山や地点の名前で聞いてください。詳しくお答えします。」(`concierge.digest.more`)。番号は前からある文のあと |
| `lines.digest_no_combo` | 星の部分があって、山と星がそろう案が無いときだけ。「今回は、同じ日に山と星空がそろう組み合わせはありません。」(`concierge.digest.no_combo`) |

- 「夜ごとの星の地点の上位」は、前から資料にあった(`stars.facts` の `selected_by: top`。夜ごとに `concierge.stars.top_per_night` 件)。`night_rank` のときに足したのは、その中から答えに出す id の一覧だけ。`clear_then_near` のときは、上位の外の地点を `selected_by: digest` で足すことがある(一日の流れの案・名指しの質問の選び方は変えない)。
- 星空のベストの 1 行には、出発地からの直線距離(地点の書いてよい表記「直線で約80km」)も書ける(2026-12-07)。
- 星の理由に書けるのは、晴れ間の時間帯・晴れ間の長さ・月の無い時間帯(と、晴れ間が終わる理由の決まった文)。暗さ(光害。ホシビヨリの `lp_index`)は資料に出していない(「出していない値」)ので書けない。
- 資料の Markdown に「ダイジェスト」の節(段ごとの id と名前)。書くときの決まりの最初の「答えの形」が、ダイジェストの形に替わる(ほかの決まりはそのまま)。
- 照らし方は `docs/answer-checks.md`「ダイジェストの答え」。

## 日どうしの比べ(`day_compare`・`lines.day_compare`・`limits.wet_mention_pct`。2026-12-07)

対象の日のうち予報のある日が 2 日以上の資料に入る(名指しの山・登録外の場所の質問、どの日にも主役にできる山が無いときは入れない。無い資料にはキーも入れない)。値と文は `config.yaml` の `concierge.brief.day_compare`(どれも仮置き 2026-12-07)。

| 項目 | 中身 |
|---|---|
| `day_compare.days[]` | 日ごとに `date`・`label`・`above`(基準点以上の座数)・`mains`(主役にできる山の数。枠の外も数える)・`frame`(主役の枠の山の数)・`rain`(主役の枠の山の雨天割合(活動時間)の `min`・`max`・`median`(小数 1 桁)と、書いてよい表記を並べた `say`。値の無い山があれば null)・`hazard_hard`(危険信号が警戒以上の座数。`hazard_counts` の全体の件数) |
| `day_compare.verdict`・`lead` | 判定: `only`(主役にできる山のある日が 1 日だけ → その日)/ `rain`(雨天割合の中央値のいちばん低い日と次の日の差が `rain_gap_points`(仮置き 15)ポイント以上 → 低い日)/ `even`(どちらでもない。`lead` は null) |
| `day_compare.text`・`line` | コードが作った決まった文と、その印。文は `lines.day_compare` にも入る(番号は前からある文のあと、いちばん最後) |
| (2026-12-16) | `even` でも、すすめられる山が 0 座の日があれば、文は「{その日}は、すすめられる山がありません。」(`day_compare.some_none`)になる。「大きな差はありません」とは書かない。判定の値は変えていない |
| `limits.wet_mention_pct` | 山をすすめる行(予報の数字を書いた行)に雨天割合の数字を必ず書く境目(仮置き 20 %。`concierge.brief.wet_mention_pct`。消すと決まりなし)。資料の Markdown では、主役にできる山のうち境目以上の山に「雨天割合を書く山」と出る |

- 雨天割合の範囲の言い方は、各山の書いてよい表記の約の形をそのまま並べる(「約19 %〜約33 %」。最小と最大の約の数が同じなら 1 つ)。自分で丸めた数は作らない。
- ダイジェストの山のベスト(`digest.mountains`)は、`lead` の日の山から並べる(ほかの日の順はそのまま。`lead` が無ければ今までどおり日付の早い日から)。
- 資料の Markdown に「日どうしの比べ」の節(日ごとの数字と判定)。書くときの決まりに、写す場所と雨の決まりが入る。照らし方は `docs/answer-checks.md`「日どうしの比べと雨」。

## 山の座標(`facts[].lat`・`lon`。2026-12-07)

- 山の事実に、棚の山の一覧(`mountains.json`)の緯度・経度をそのまま入れた。答えの地図(`python -X utf8 -m concierge map`。`docs/answer-map.md`)が使う。答えには書かない(書いてよい表記に入れていない)。
- それより前の資料には無い(地図では「地図に出せない場所」になる)。
- 置き場の `last_answer.json` に、`verify` が合格・控えの文のときの、すすめた事実の id(`picks`)を足した(地図が読む。Stop フックは読まない)。

## 登録外の場所(`point`。`brief --point` のときだけ。2026-12-04)

棚の 76 座・星の地点に無い場所(キャンプ場など)を、ヤマビヨリの診断モード(登録外の山の入口 `--name`・`--lat`・`--lon`・`--elevation`・`--json-out`)で 1 回取り直して作る資料。
棚の代わりに、その場所だけの「1 座の棚」を作り、その場所を名指しした質問として今の作り方に通す(`concierge/livepoint.py`)。**`--point` の無い資料は 1 バイトも変わらない。**

| 項目 | 中身 |
|---|---|
| `point.id` | `p001`(事実の `mountain_id`・`mountain_index` もこの ID。76 座の `m001`〜 と重ならない。スキーマの山の ID の形を `^(m\|p)\d{3}$` に広げた) |
| `point.name`・`lat`・`lon`・`elevation_m` | 渡された場所の名前・緯度・経度・標高(m。分からなければ null)。コンシェルは推測しない |
| `point.source`・`elevation_source` | 緯度・経度の出典(`--point-source`。無ければ「会話で示された値」)・標高の出典(`--point-elevation-source`。無ければ緯度・経度と同じ) |
| `point.distance_km` | 出発地からの直線距離 |
| `point.action` | `fetch`(取り直した・取り直そうとした)/ `cached`(24 時間以内の控えを使った)/ `no_elevation`(標高が無いので呼んでいない)/ `out_of_range`(直線 250km より遠いので呼んでいない)/ `stars_only`(夜空だけを聞かれたので呼んでいない) |
| `point.fetched_at`・`reused`・`elapsed_s` | 取り直した時刻・控えを使ったか・取り直しにかかった秒(子プロセスの実時間) |
| `point.problem` | 取り直せなかった理由(`timeout`・`exit_N`・`schema`・`no_days`・`not_found`・`no_elevation`・`under_test` など)。成功なら null |
| `point.problem_kind`・`problem_detail` | 終了コードが 0 でなかったときだけ(2026-12-17): 理由の種類(`registered` 登録済みの名前だった・`network` 通信の失敗・`rate_limit` 利用の上限・`unknown` 終了コード 2 で種類が分からない)と、ヤマビヨリが出した文の最後の 1〜2 行。**`problem_detail` は作業用で、Markdown にも答えにも出さない**(答えの理由は `config.yaml` の `concierge.livepoint.problems` の言い方) |
| `point.registered_id` | 棚に無いが、手元のヤマビヨリに登録済みの山の ID(`m077` など。そのときだけ入る。2026-12-17) |
| `point.yamabiyori_version`・`generated` | ヤマビヨリの版(`.claude-plugin/plugin.json`)と、ヤマビヨリの出力の作った時刻 |

- 決まった文は、今のキーのまま、登録外の場所の文になる(この資料だけ): `lines.data_time`(「◯◯の予報は、… にヤマビヨリの診断モードで取り直したもの(…)です。」)・
  `lines.coverage`(**座標の出典の文**「◯◯の緯度・経度は、(出典)で調べました。標高は…mで、(出典)です。」。今の検査で必ず要る文なので、答えに必ず出る)・
  `lines.attribution`(「…ヤマビヨリ (版) が指定の地点と標高に合わせて計算した値です。」)。モデルの回の文(`data_runs`)は無い(診断モードの出力にモデルの回が無いため)。
- **棚に無いが、手元のヤマビヨリに登録済みの山(2026-12-17)**: ヤマビヨリの山の一覧(`collect.yamabiyori.load_mountains`。読むだけ)に名前があれば、`--mountain <山の ID>` で呼ぶ
  (登録外の入口は、登録済みの名前を断るため)。座標・標高・地域は一覧の値(渡された値は使わない。`--point "山の名前"` だけでもよい)。`lines.coverage` は null(座標の出典の文を書かない)、
  `lines.attribution` は棚の山と同じ「山頂の標高に合わせて計算した値です。」。資料の ID は `p001` のまま。棚にある山は、今までどおり取り直さない。
- 足りないもの: `point_failed`(「◯◯の予報は、取り直せませんでした(理由)。」)・`point_out_of_range`・`point_no_stars`(「この場所の夜空の予報は、まだ取り直せません。」)。
  1 座だけの棚では意味の無い文(名指しの山の足りないもの・「基準の 70 点以上の山がありませんでした」)は入れない。答えには必ず写す(`verify` の `point_gap_missing`)。
- 1 座だけの棚では、事実の順位(`rank`・`rank_ties`)は null にし、「1位」の書いてよい表記も外す。危険信号の件数の「警戒以上の山が多い日」(`many`)にもしない。
- 事実(`facts`)は、ヤマビヨリの出力の `days[]` を、棚の取り込み(`collect.yamabiyori`)と同じ値の名前・危険信号の形にしたもの。点数・危険信号はヤマビヨリの値のまま(コンシェルで作らない)。
- 星・生きもの・ダイジェストは入らない(名指しの場所の質問なので)。
- 取り直した結果は、データ置き場の `livepoints/<場所のキー>.json`(`biyori-livepoint/1`。棚ではない)。同じ名前・緯度・経度・標高で `collect.stale_after_hours`(24 時間)以内なら、それを使う。失敗した結果は残さない。
