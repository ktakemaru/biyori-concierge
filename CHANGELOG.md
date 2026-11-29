# 変更履歴

## 未公開(段階 4: 生きものを足す。2026-11-30 第 3 部。ブランチ `feature/stage4-nature`)

- 生きものの興味の語(紅葉・花・野の花・野鳥など)を渡した質問で、`brief` がイキモノビヨリの `ask brief` を呼び(`config.local.yaml` の `ikimonobiyori.path`。時間の上限は `config.yaml` の `concierge.nature.timeout_s`。仮の値)、その資料を読んで資料に生きものの部分 `nature`(名所 `[E…]`・山の花 `[W…]`・生きものの知識 `[R…]`)と決まった文 `lines.nature_attribution` を足した。イキモノビヨリが仕上げた文はつながない。点数は写さない。対応表は `docs/ikimonobiyori-mapping.md`。
- 案は 朝〜日中の山 → 日中の生き物 → 夜の星。山の名所(`mountain_site_ref` が同じ)か直線 20km 以内の名所を、山・星の案に 1 つ添える。生きものが起点の案を日ごとに 3 つまで(仮の値)。花暦が `ok` の山には、その月の花を添える(`no_data`・`preparing` には何も添えない)。
- `verify` に生きものの検査(`nature_*`。`docs/answer-checks.md`「生きものの答え」)。控えの文に生きものの行と出典の文。イキモノビヨリが無い・失敗しても止まらず、「花・紅葉・野鳥の情報は今回使えませんでした。」の 1 文。
- 生きものの語の無い質問の資料と答えは 1 バイトも変わらない(テストで確かめた)。見本の資料は、データ置き場の写しを通信なしで読んで作った(`tests/fixtures/ikimono/`)。`brief` に、見本の資料を読む入口 `--ikimono-brief`・`--ikimono-wildflower-dir`(テスト・試し用)。
- `AGENTS.md`(手順・予告の 1 行・時間の表)・スキル・`CLAUDE.md`・`README.md`・`docs/brief-fields.md`・`docs/answer-checks.md`・`docs/qa.md`(問い 15〜18)・開発指示書(6.4・12 章)。報告は `docs/stage4-report.md`。

## 未公開(小直し 2026-11-30 第 2 部。ブランチ `fix/tie-order-wind`)

- **同点の並びをヤマビヨリにそろえた**(利用者の決定 2026-11-30。11/29 の決めてほしいこと 11 のイ): 主役の枠・案・控えの文の並びを、点数 → 危険信号の軽さ → **稜線風速の弱さ(値の無い山は最後)** → 出発地からの直線距離 → 山の ID にした(`concierge/brief.py` の `main_key`)。見送りの枠の並び(`skip_key`)は変えていない。見本の棚の 10/17 は、同点 90.4 点の横岳(稜線風速 5.2 m/s)が八ヶ岳(5.4 m/s)より先になった(手本 `docs/answer-voice.md` 6 章の印を直した)。
- 資料の Markdown で、日中ピークの風速の「約の表記」に時刻(「8時、08時」)が混じっていたのを、「(時刻: 8時、08時)」として別に出すようにした。資料の JSON と照合は変えていない。
- 開発指示書の段階 5 の「26 時間を超えたら答えにも 1 文で」は、2026-11-25 の 24 時間の決定で済んでいることを確かめて、その旨を書いた。報告は `docs/stage4-report.md`。

## 未公開(答えの直し: 会話の直し 2026-11-29 第 4 部。ブランチ `fix/stage3-answer-polish`)

- **4 つのビヨリ共通の答え方の正本** `docs/wait-notice.md` 7 章(決まり 1〜4: 予告したら許可を待たずに実行・途中の実況を書かない・内部の事情を書かない・「今日」は 16:00(仮の値)まで)。6 章の表を 4 つのビヨリの今の状態にした。`AGENTS.md`・`CLAUDE.md`・`SKILL.md` に足りない分を短く足した。
- **「今日」の境目**(決まり 4): 日にちを言っていない質問(`--when 今週末`・既定)で 16:00 を過ぎたら、今日を外して明日から数える(日曜の 16:00 過ぎは来週末。今夜の星は残す)。境目は `config.yaml` の `concierge.dates.today_cutoff`(仮の値)。`concierge/dates.py` の `apply_today_cutoff()`。
- **結論のあとの 1 行**: 古くない予報の `data_time` を「山の予報は … 時点(約12時間前)のものです。」にした(星の時点も 1 行に入れる)。モデルの回は新しい決まった文 `data_runs`(答えの末尾、出典の前。書かなくても `verify` が `coverage` のあとに置く)。全部の山を調べたときの `coverage` は「全76座」。古い予報のとき(24 時間以上)の文・答え方は変えていない。
- **晴れ間が終わる理由**: すすめた星の地点に、月の出の時刻と輝面(ホシビヨリの `moon.illuminated_fraction`)、または「雲が広がる見込み」の決まった文 `star_window_ends`。`verify` が止める(`line_missing`)。
- **見どころ**: 時刻をその夜の月の無い時間帯に切りそろえ、外でしか見えない対象は資料に入れない。案ごとに書かず、夜ごとに 1 つの段落で 1 回(`highlight_repeated`・`highlight_in_plan`)。
- **点数が 1 位の山に触れる**: 1 位の山を 1 番目にしないときの印 `[C…]`(`rank_notes`)と検査 `rank_reason_missing`。
- 同じ山の名前は 2 回目から短く(書き方の決まりと控えの文)。資料の Markdown の行き方「ロープウェイ/ゴンドラ」を「ケーブルカー・ロープウェイ等あり」と出す(棚の値は変えない)。
- 控えの文・手本(`docs/answer-voice.md`)・検査の一覧(`docs/answer-checks.md`)・`docs/brief-fields.md`・`docs/dates.md` を合わせた。点数・予報の数字・候補の選び方・通信・計測フックは変えていない。報告は `docs/conversation-fixes-20261129-report.md`。
- **返事の反映(2026-11-29)**: 見どころの時刻は、その夜の資料の星の地点の晴れ間を合わせた幅に切りそろえる(決めてほしいこと 1 の「ウ」)。日曜 16:00 すぎの「今週末」を次の週末で答えるときは、`verify` が答えの最初に「今週末の日中はもう終わるので、次の週末(12/5・12/6)で答えます。」を置く(`lines.when_notice`)。ほかの項目は今のまま。報告は同じ文書の「返事の反映(2026-11-29)」。
- **返事の反映2(2026-11-29)**: 見どころの時刻は、答えですすめた星の地点の晴れ間を合わせた幅の中だけ(`verify` がすすめた地点で切りそろえ直して照らす。新しい検査 `highlight_outside_clear`。資料の Markdown に、地点ごとに変わる時刻)。星の地点の名前は 2 回目から短い名前でよい(「丹沢湖(山北町)」→「丹沢湖」)。近くに星の地点が無い山の文を「星を見るのに向いた場所が見つかっていません」に。山と星のモデルの回が同じなら末尾の 1 行(`data_runs`)にまとめる。報告は同じ文書の「返事の反映2(2026-11-29)」。
- **返事の反映3**: `docs/wait-notice.md` 7 章の決まり 2 に、照合に落ちたあと・確かめの段の前後も途中の文を書かないことと、2026-11-29 の確かめで出た悪い例(3 つのビヨリ)を足した。

## 未公開(段階 3 第 2 部 B: 一日の流れ。2026-11-25。ブランチ `feature/stage3-day-flow`)

- 星の興味の語を渡した質問(`--interest 星空` など)で、資料に星の部分 `stars`(地点と夜 `[S…]`・夜ごとの件数 `[T…]`)・星の決まった文 `lines.star_*`・一日の流れの枠 `plans[].frames` を足した(項目の追加だけ)。
  **星の語が無い質問・星の棚が無いときの山の答えは 1 バイトも変わらない**(星の語があって星の棚が無いときは、「星の予報は今回使えませんでした。」の 1 文が出る)。
- 案は日ごとに、時刻の順(朝〜日中の山 → 夜の星)。山には、同じ日の夜の、条件を通った直線 20km 以内の地点を 1 つ付ける(近くに無い山には付けない)。月の無い時間帯で調べていない夜の地点は使わない(利用者の決定 2026-11-25)。
- 夜は「28日(土)の夜」、0 時を過ぎた時刻は「翌2:30」。`verify` が照らす(`night_label`・`night_time` ほか。`docs/answer-checks.md`「星の答え」)。資料に無い地点・星の名前も止める。
- 控えの文(星の質問は一日の流れの順)・`status`(星の時点)・手本 3 つ(`docs/answer-voice.md` 7 章)。Stop フックは変えていない。

## 未公開(段階 3 第 2 部 A: 星の取得。2026-11-25。ブランチ `feature/stage3-collect-stars`)

- 星の取得 `collect/hoshibiyori.py`・`collect/run.py` の `run_hoshibiyori()`: ホシビヨリの `--json-out` を、星空・星座モード → 天の川モードの順に、計測フックつきで 2 回(14 夜ぶんの `--nights` つき)。
  2 つのモードは一緒に入れ替える(片方でも失敗したら、棚の星は前回のまま)。429 はホシビヨリの待つ回数(5 回)まで通す。対応表は `docs/hoshibiyori-mapping.md`。
- 提案 `proposals/hoshibiyori.json`(`biyori-proposal/1`)。1 件は「モード・地点・夜」。月の無い時間帯で条件を通った地点だけ。スコアの無いものは `null`。
- manifest の `agents.hoshibiyori` に、モードごとの記録 `modes`(通信の回数・秒・取得セル)を足した(項目の追加だけ。山だけの回の出力は変わらない)。
- `collect.yml`: `agents=hoshibiyori`・`both` が動く形にした。ホシビヨリの main を別の venv で使う。天文暦と、薄明・月の時刻の計算結果だけを `actions/cache` で持ち越す。cron・停止スイッチ・権限・publish の作り・定期実行の既定(山だけ)は変えていない。
- 上限は実測から仮置き(`config.yaml`): 通信 870 回、1 モード 1500 秒、合計 2300 秒。許可ホストに `ssd.jpl.nasa.gov`(天文暦)を足した。

## 未公開(言い回しと古い予報。2026-11-25。ブランチ `feature/stale-forecast-wording`)

- 答えに「主役の候補」を出さない。書いてよい言い方を「おすすめの候補の中で」に変え、`verify` が「主役の候補」「主役の枠」を内部の言葉として止める(テストの文言も合わせて直した)。
- 山を 2 座以上名指しした質問で、76 座すべての予報がそろっているときは「ヤマビヨリの 76 座すべての予報がそろっています。」と短く書く。一部しか取れていないときは今までどおり。
- 名指しの山の、日中ピークの風速の差 `named_gaps`(印 `[C…]`)を資料に足した。差が `concierge.brief.small_wind_diff_ms`(仮の値 0.5 m/s)以下なら「差はわずか」と書ける(`gap_unmarked`・`gap_mismatch`)。
- **古い予報のときの答え方(利用者の決定 2026-11-25)**: 最初の文は予報の時点と古さ、「おすすめします」と言い切らず「古い予報では○○が候補です」、最後に新しくする方法の文 `refresh`(`docs/manual-collect.md`)。`verify`(`stale_first`・`stale_assertion`・`stale_refresh_last`)と Stop フックが止める。境目は `collect.stale_after_hours`(24 時間。12 → 18 → 24 と変えた。定期の起動が遅れて、回のあいだが 18 時間を超えた例が 2 回あったため)。
- 生の雲量が 0 % の山(資料の `cloud_clear`)は、補正後の数字(18.6 % など)を書かず「雲はほとんど無い予報です」と言葉で書く。`verify`(`cloud_number`・`cloud_assertion`・`cloud_mismatch`)と Stop フックが止める。控えの文も同じ(利用者の決定 2026-11-25)。
- 山の質問の予告を「手元にある予報を読みます。1 分ほどかかります。」に変えた(棚を読むだけで、新しい予報は取らないため。時間は実測の値のまま)。
- 名指しで比べる答えで、番号が 1 座だけに付くのを止める(`number_lone`)。控えの文も、番号は 2 つ以上のときだけ。
- **山を名指しした質問は、名指しの山の比較で答える(利用者の決定 2026-11-25)**: 名指しの山を主役にし、名指しでない山は並べない(例外の 1 文だけ)。`verify`(`named_missing`・`named_other`)と Stop フックが止め、控えの文も同じ形にした(`concierge/named.py`)。名指ししない質問の答え方・資料の項目・点数や危険信号の計算は変えていない。

## 未公開(段階 3 の前の準備。2026-11-24。ブランチ `feature/stage3-prep`)

- 危険信号の注記を、`verify` が送る文を作るときに正しい位置(最後の危険信号の文・件数の文のあと、足りないものの文の前)に 1 回だけ置く。書き忘れれば足し、2 回あれば 1 回にする。
  危険信号の決まった文がなければ出さない。検査 `hazard_note_missing` はやめた。
- 見送りの山のまとめの文 `lines.skips`(日ごとに 1 つ。項目の追加だけ)を資料に足した。手本・控えの文の見送りは、山ごとの危険信号の文の代わりにまとめの文を使う。おすすめの山の危険信号の文は今までどおり必ず要る。
  答えの並びは「結論 → いつ時点か → おすすめ → 見送る山 → 注記 → 足りないもの → 帰属」。見送りを聞かれたら、見送る山を先に書く。
- 照合: 山の名前を並べた「A・B・C は、どれも…」を、並べた山の全部の事実と合えば通す。「判断できないので」「判断できず」などを通す。
  危険信号の文の割合・ぼかした言い方(ほとんど・半分以上・ほかの山も など)を止める(`hazard_vague`)。
- 長い作業の前の予告の決まり(4 つのビヨリ共通)の正本 `docs/wait-notice.md` と、コンシェルの表(`AGENTS.md` §6)。山の質問では、最初のコマンドの前に「予報を確かめます。1 分ほどかかります。」の 1 行だけを伝えてよい。
- ファイルを読む前にも作業の説明を書かないことを、`CLAUDE.md`・`AGENTS.md`・`SKILL.md` に書いた。開発指示書 6.3 の案の並びを今のコードに合わせた。
  報告は `docs/stage3-prep-report.md`。

## 未公開(段階 2 の小さな直し。2026-11-24。ブランチ `feature/stage2-polish`)

- **資料 `biyori-brief/1` の項目の名前と意味が変わった(版は `/1` のまま)**: `rank` を「その日の順位(同点は同じ順位)」にし、`day_rank` をやめ、`day_rank_ties` を `rank_ties` にした。
  並び順は `facts` の順で表す。前の形の資料を `verify` に渡すと「資料を作り直してください」と出て止まる(終了コード 2。書き直しの回数は数えない)。
- 見送りの枠の並びを、危険の段階の重い順 → 点数 → 近い順 → 山の ID にした。控えの文の見送りも同じ並び(日をまたぐ)。
- 日ごとの危険信号の件数の事実 `hazard_counts`(印 `[N1]`〜)を足した。照合 `hazard_universal_unmarked`・`hazard_universal_mismatch`(「どれも・全部」)・
  `hazard_count_unmarked`・`hazard_count_mismatch`(山の数)。
- 見送りの文の「点数がいちばん高い」にも比べる文の検査を当てた(`compare.score_skip` を空にした)。
- 種類を書かずに段階だけを言う文(「危険信号が警戒まで出ています」)を、印の事実のいちばん重い段階と照らす(合っていれば通す)。
- 「山頂雲量(予報そのまま)」と CAPE の数字を答えに出さない(資料の値・書いてよい表記・危険信号の文から外した)。
- 危険信号の注記の位置(最後の危険信号の文のすぐあとか、足りないものの文の前に 1 回)と、コマンドを呼ぶ合間にも作業の説明を書かないことを、手順と手本に足した。
  報告は `docs/stage2-polish-report.md`。

## 未公開(段階 2 の仕上げ: Stop フック。2026-11-23。ブランチ `feature/stage2-stop-hook`)

- Claude Code の Stop フックを作った(`.claude/settings.json`・`.claude/hooks/stop_check.py`・`concierge/stop_hook.py`・`concierge/data/stop_hook.yaml`・`docs/stop-hook.md`)。
  この回に `concierge brief` を使ったのに、`verify` を通していない・最後のメッセージが `verify` の文と違うときに止める(同じ回で 2 回まで)。
  開発の作業の回は止めない。`BIYORI_CONCIERGE_STOP_HOOK=off` で切る。`verify` は出した最後の文を置き場の `last_answer.json` に残す。

## 未公開(段階 2 の仕上げ。2026-11-23)

- 資料の候補の選び方を、日ごとの「主役の枠」(主役にできる山だけ 8 座)と「見送りの枠」(危険信号が警戒・危険の山 3 座。仮置き)にした。
  `main_ok_min`(枠の外から足す処理)はやめた。並びは 点数 → 危険信号の軽さ → 出発地からの直線距離 → 山の ID。案(`plans`)・控えの文も同じ並び。
- その日の順位を、同点は同じ順位にした(`day_rank`・`day_rank_ties`。表記は「1位(同点 5 座)」)。今までの `rank` は並び順の番号として残した。
- 危険信号の注記を、山ごとの文から外して決まった文 1 つ(`lines.hazard_note`)にした。照合 `hazard_note_missing`。
- 答えに出る名前「雲量(較正後)」を「雲量」にした。
- 照合: 足りないものの印 `[G…]` だけでは種類 C の語を通さない。比べる文(いちばん・最も)を、比べた結果の事実 `[C…]` と順位に照らす
  (`comparison_unmarked`・`comparison_mismatch`・`comparison_tied`・`comparison_scope`・`rank_tie_hidden`)。
- 資料のスキーマを `concierge/schemas/` から `schemas/` に移した(版は `/1` のまま。項目を足した)。
- 取得の側: 429 がどの上限(1 日・1 時間・1 分)だったかを、計測フックの記録の本文の先頭から決めて、種類ごとの回数 `http_429_kinds` を
  回ごとの記録・run.json・manifest・`logs/requests.json` に足した(スキーマは項目の追加だけ。本文は棚に載せない)。まとめの「429」の行にも出す。
- 文書の直し(開発指示書の「H1」2 か所、`collect/__init__.py` の説明、README の置き場の文字化け)。報告は `docs/stage2-finish-report.md`。

## 未公開(段階 2: 山だけで、質問から答えまで通す。2026-11-22)

- 答える側 `concierge/` を作った: `sync`(`git fetch origin data` → 検査してから置き場に写す。失敗しても止めない)・`status`・
  `brief`(資料 `biyori-brief/1`。事実と書いてよい表記・決まった文・組み合わせ・知識カードの仕組み・足りないもの・書くときの決まり)・
  `verify`(検査の一覧は `docs/answer-checks.md`。書き直し 2 回まで、3 回目は控えの文)。日付の規則は hub から写して足した(`docs/dates.md`)。
- 手順の文書: `AGENTS.md`(正本)・`CLAUDE.md`・`.claude/skills/biyori-concierge/SKILL.md`・`docs/answer-voice.md`(書き方の手本)・`docs/brief-fields.md`。
- 試験問題 `docs/qa.md`(10 問と採点の表)。
- 見本の棚 `tests/fixtures/shelf/`(`tests/make_shelf_fixture.py` で今の `collect/` から作る)と、答える側のテスト。
- 仮置きの値: `config.yaml` の `concierge.brief`(上位の件数 8・主役にできる山を足す数 3・距離の丸め)と `concierge/data/verify.yaml` の語の一覧。
- 通しの試し(本物の棚で 10 問)で直したもの: 上位の枠が危険信号「警戒・危険」の山で埋まるときに主役にできる山を足す、
  「点数がいちばん高い○○は見送る」を止めない、安全の言い切りは知識カードの印だけで通す(`safety_assertion`)、印の後ろの空白を残さない。
- `collect.yml`: 定期実行で取るビヨリを変数 `BIYORI_COLLECT_AGENTS`(`yamabiyori` / `hoshibiyori` / `both`。未設定・それ以外は `yamabiyori`)で選ぶ。
  停止スイッチ・手動実行・publish の条件は変えていない。報告は `docs/stage2-report.md`。

## 未公開(段階 2 の前の見直し。2026-11-22)

- 計測フックが 429 を決まった回数まで通すようにした(D11。ブランチ `feature/hook-tolerate-429`)。新しい環境変数 `BIYORI_HTTP_429_MAX_TOTAL`
  (1〜10。未設定なら今までどおり 1 回で即中止)。ヤマビヨリには `config.yaml` の `http_429_max_total: 5`(ヤマビヨリの `MINUTELY_RETRY_MAX = 5`)を渡す。
  メタデータの取得と診断には渡さない(今までどおり)。取得の側の判定: 429 があった回は、フックに止められず・終了コード 0・出力が正しく・
  全部の山がそろったときだけ成功。それ以外は `rate_limited` で、取り直しの回を始めない。429 の回数(`http_429`・`http_429_tolerated`)を
  run.json・manifest(`attempts[]` にも)・`logs/requests.json` に足した(スキーマは項目の追加だけ。版は上げない)。
  まとめの「429」の行を「429: yamabiyori 2 回(待って取り直し、全座そろった)」のように回数と結果が分かる文にした。テスト `tests/test_rate_limit.py` を足した。
- 指示書を改訂(2026-11-22)。答えの形を「資料 → AI が書く → 照合」に(D8・D9)、山の ID は `MOUNTAINS` の `id` を読む(D10)、
  429 の扱いをそろえる(D11)、目標「専門家の AI 化」の 5 条件(D12)。6 章(`brief`・`verify`、資料 `biyori-brief/1`)・7 章(済んだもの・これから)・
  8 章(段階 2 の受け入れ条件)・10 章(U8〜U10)を直し、12 章(改訂の記録)を足した。作業指示は `docs/revise-20261122-instructions.md`。
- 山の ID を、並び順(`m{i + 1:03d}`)で作らず、ヤマビヨリの `MOUNTAINS` の `id` から読むようにした(D10)。`id` が無い・形が違う・重なっているときは
  `mountains_unreadable`(子プロセスを起動する前)。ヤマビヨリの `--json-out` の行に `id` があれば `id` で山を引き、無い・`null` の行だけ名前と標高で引く。
  `id` で引いた山の名前が行と違えば、提案にせず警告にする。提案の `id`・`site_ref`・`mountain_id` の形は変えていない。
  テストの見本の `MOUNTAINS` に、ヤマビヨリ `fdadece`(1.10.1)と同じ `id` を足した(座標などは `b018355` のまま)。テスト `tests/test_mountain_ids.py` を足した。

## 未公開(段階 1)

- リポジトリの骨組み(MIT、`config.yaml`、`config.local.example.yaml`、`schemas/`、`collect/`、`tests/`)。
- 計測フック(biyori-hub から写し)とテスト。
- 棚のスキーマ `biyori-shelf/1`(manifest)・`biyori-collect-run/1`・`biyori-request-log/1`・`biyori-mountains/1`。
- 山の取得(ヤマビヨリ `--json-out` を計測フックつきで実行)と、共通の形 `biyori-proposal/1` への変換。
- 予報の回(気象庁 MSM・ECMWF)を Open-Meteo のメタデータで取得の前後に記録。
- `collect.yml`(collect / publish の 2 ジョブ。定期実行は停止スイッチで止めたまま)、`tests.yml`。
- (段階 1 の追加の修正)meta.json の読み取りに失敗したモデルだけ、5 秒(仮置き)あけて 1 回だけ読み直す(計測フックの下のまま。4xx/5xx は読み直さない)。
  手動実行 2 回で 8 回中 3 回失敗し、same_before_after が None になったため。失敗の原因は未確認。
- (段階 1 の追加の修正)失敗の種類(例外の名前)を `logs/requests.json` の `by_error` と、取得の結果の表示(Summary・`collect run` の出力)に出す。
- (段階 1 の追加の修正)`yama_limit` の全 76 座は `all` と入れる方式にした(初期値 3 はそのまま)。空・`all` 以外の文字・0 以下は通信の前にエラーで止める。
  定期実行は `all` を渡す。手動実行で欄を空にしても 3 座で動いたため(GitHub が初期値を入れ直したためかは未確認)。
- (段階 1 の追加の修正)ヤマビヨリの explore.json の `pool_size`・`fetched` を確かめ、run.json・manifest に `coverage`(何座のうち何座)を入れ、
  Summary と `collect run` の出力に「76座のうち60座」の形で出す。全座そろわない回は `ok` でなく新しい状態 `incomplete`(理由 `partial_fetch`)。
  `pool_size`・`fetched` が無い・おかしい出力は `unexpected_output`。そろわない回を棚に載せるかは未決(暫定は載せる。`docs/collect-run4-analysis.md` 6 章)。
- 手動実行 collect #4(全 76 座。60 座だけ取れた)の記録の調べ `docs/collect-run4-analysis.md`。
- (段階 1 の追加の修正)全座そろわない回も棚に載せる(利用者の決定 A。状態 `incomplete` と `coverage`)。指示書 4 章・5.2・6.2(`lines.coverage`: 76 座のうち何座を調べたかを必ず言う)を直した。
- (段階 1 の追加の修正)ヤマビヨリの取り直し: `fetched` < `pool_size` なら同じコマンドをもう一度実行する(1 回目を含めて最大 3 回)。
  通信の上限(仮置き 450)と時間の上限(仮置き 4500 秒)は全部の回の合計。回ごとの通信の回数・`fetched` を run.json・manifest(`attempts`)・Summary に出す。
  2 回目以降の通信が多すぎれば「キャッシュが効いていない疑い」と出す。2 回目以降の 429 は即中止(rate_limited)。
- 診断のワークフロー `diagnose.yml`(手動実行だけ): api.open-meteo.com の IP アドレスごとに meta.json(jma_msm)を 10 回ずつ取り、
  成功・失敗の数・失敗した段階(TCP・TLS・応答待ちなど)・所要時間を Summary の表に出す。計測フックつき。ヤマビヨリは実行しない。
- 診断に比べ方を足した: IP ごとに「新しい接続」30 回と「接続の使い回し」30 回(切れたら張り直し、その回数と失敗を記録)を交互に行い、
  方式ごとの成功・失敗・失敗した段階・接続を張った回と張らなかった回の失敗を Summary に並べる。上限は仮置きで 300 回・1800 秒、ジョブは 40 分。
- (段階 1 の追加の修正)`collect.yml` の手動実行に `yamabiyori_ref`(ヤマビヨリのブランチか commit。初期値 `main`。定期実行は常に `main`)を足した。
  使った ref と commit を run.json・Summary・manifest に出す。main 以外の ref で取った回は棚に載せない(publish ジョブは skipped、`collect prepare` も止まる)。
  入力はヤマビヨリを取り出す前に `collect check-inputs` で検査する。診断 2 回目(新しい接続 60 回中 11 回失敗・使い回し 0 回)を受けて、使い回しを入れたヤマビヨリの版を試すため。
- `docs/collect-run4-analysis.md` に診断 2 回目の結果、`docs/stage1-report.md` を今の状態に合わせて書き直した。
- 段階 1 を締めた。ヤマビヨリ 1.9.1(接続の使い回し)の main で、全 76 座・失敗 0 件・約 137 秒、data ブランチに棚を公開(実行 B)。
  `docs/collect-run4-analysis.md` 9 章に実行 A・B と collect #4 の比較と、公開された棚の検査(すべてのスキーマに通った)を書いた。
  接続の開始が止まる根本の原因は未確認のまま。上限の値(通信 450・時間 4500 秒・ジョブ 90 分)の見直し案は `docs/stage1-report.md` に書き、値はまだ変えていない。
- 上限の値を利用者の決定に合わせた: ヤマビヨリの時間の上限を、1 回ごと(`timeout_s` 3600 → 2700 秒)・全部の回の合計(`total_timeout_s` 4500 → 2700 秒)とも 2700 秒に。
  通信の上限は 450 のまま、`timeout-minutes` は 90 のまま、バックテストとの間隔は 30 分のまま(仮置き)。
  指示書 5.2 の通信の上限の考え方を「1 回目の実測に、取り直しの分の余裕を足した値」に直した。
