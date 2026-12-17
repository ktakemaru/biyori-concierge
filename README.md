# ビヨリコンシェル(biyori-concierge)

ヤマビヨリ(山の天気)・ホシビヨリ(星空)・イキモノビヨリ(花・紅葉・野鳥)の 3 つを束ねて、
「今週末、何をするといい?」に 1 つのまとまった提案で答える窓口です。**版 0.3.0: 山・星・生き物(花・紅葉・野鳥)を 1 つの流れで答えられます**。個人利用・非商用。
出発地を言わなければ東京駅から測ります(ビヨリシリーズ共通の基準。`--origin 横浜` で横浜から)。生き物の情報は **イキモノビヨリ 0.6.0 以降と組み合わせて** 使ってください(0.5.0 以前のイキモノビヨリは既定の出発地が横浜なので、生き物の候補だけ横浜から測られます)。

## 仕組み(0.3.0)

- **取得の側**(`collect/`、GitHub Actions の `collect.yml`): ヤマビヨリ(`ktakemaru/yamabiyori` の main)を取り出して通常のコマンドで実行し、
  結果を `data` ブランチ(棚)に置きます。ホシビヨリ(`ktakemaru/hoshibiyori` の main)も別の venv で取り出し、`--json-out` を
  星空・星座モード → 天の川モードの順に 2 回(14 夜ぶんの `--nights` つき)実行します。2 つのモードは一緒に入れ替えます(片方でも失敗したら、棚の星は前回のまま)。
  Open-Meteo への通信はここだけで、計測フック(`collect/measure/`)で
  許可ホスト以外への送信を止め、回数を数え、4xx/5xx で即中止します。429 だけは、ヤマビヨリが 1 分の上限で待って取り直せるよう、
  1 回の実行で 5 回(ヤマビヨリの `MINUTELY_RETRY_MAX`)まで通します。429 があった回は、全部の山がそろったときだけ成功とし、
  そろわなければ取り直さずに棚を前回のままにします。どの上限(1 日・1 時間・1 分)の 429 だったかも、種類ごとの回数だけを記録します(`http_429_kinds`)。定期実行(日本時間 4:27 と 16:47)はリポジトリの変数 `BIYORI_COLLECT_SCHEDULE` が `on` のときだけ動きます。
  定期実行で取るビヨリは変数 `BIYORI_COLLECT_AGENTS`(`yamabiyori`・`hoshibiyori`・`both`)で選び、未設定・それ以外の値なら山だけです(変数の今の値はリポジトリの設定にあります)。
  手動実行(`workflow_dispatch`)では、取るビヨリを入力の `agents` で選びます。
  山の ID(`m001`〜)は、ヤマビヨリの `MOUNTAINS` の `id` をそのまま使います(並び順では作りません。`id` の無い古いヤマビヨリは読めないとして止まります)。
- **答える側**(`concierge/`): 棚を読むだけで、Open-Meteo には通信しません(通信は `sync` の `git fetch origin data` だけ)。
  「資料 → AI が書く → 照合」の形で答えます: コード(`brief`)が質問のための資料(確かめた事実・決まった文・足りないもの)を作り、
  エージェントが資料だけを見てガイドとして下書きを書き、コード(`verify`)が資料と照らしてから送ります。星の興味の語を渡した質問では、昼の山と夜の星を一日の流れにまとめます。
  花・紅葉・野鳥の興味の語を渡した質問では、`brief` が手元のイキモノビヨリ(`config.local.yaml` の `ikimonobiyori.path`。既定 `C:/ikimonobiyori`)の `ask brief` を呼び、その資料(候補・今年の現況と日付・出典・知識カード)を読んで、朝〜日中の山 → 日中の生き物 → 夜の星 の一日の流れにします。花暦のある山には、その月の花を添えます。イキモノビヨリが無い・失敗したときは、山・星だけで答えて、そのことを 1 文で書きます(対応表は `docs/ikimonobiyori-mapping.md`)。
  一日の流れは、昼の山 → 夜の星 → 見どころ の順です。星の時間帯が終わる理由(月の出の時刻と輝面、または雲が広がる見込み)を書き、
  見どころ(その夜に見られる星座・惑星など)の時刻は、答えですすめた星の地点の晴れ間の中だけを出します。
  結論のあとに、予報の時点と何時間前の予報かを 1 行で伝えます。24 時間より古い予報のときは「おすすめします」と言い切らず、「候補」と言います。
  日にちを言っていない質問に 16:00(仮の値)以降に答えるときは今日を外して明日から数え、日曜の 16:00 以降は、次の週末で答えると最初に断ります。
  資料の候補は日ごとに、主役にできる山の枠(8 座)と、点数は基準以上だが危険信号が「警戒」「危険」の見送りの枠(3 座)で選びます
  (並びは 点数 → 危険信号の軽さ → 稜線の風の弱さ → 出発地からの直線距離。稜線の風まではヤマビヨリの並びと同じ。`config.yaml`)。見送りの山の危険信号は、日ごとのまとめの文 1 つで書きます。危険信号の注記は `verify` が正しい位置に置きます。

## 最初の版でできること・やらないこと

- できること: 上の「仕組み」のとおり、棚(山・星)とイキモノビヨリの資料から、「今週末、何をするといい?」に一日の流れの提案で答えます。答えはコードが資料と照らしてから送ります(Claude Code では Stop フックでも強制)。
- やらないこと(開発指示書 `docs/biyori-concierge-instructions.md` の「初版でやらないこと」): 出先(スマホ)からの利用、木曜の自動提案、写真つきのページ、質問のときの追加取得(候補の数座だけ取り直す)、単体のビヨリが棚を読む近道、Codex での動作確認、新しいビヨリの追加、旅のしおり・チラシの形の出力(グラフィック)。旅のしおり・チラシは初版の次に作る予定です。

## 使い方(答える側)

手順と決まりの正本は `AGENTS.md`(Claude Code・Codex 共通)。Claude Code では、このフォルダで「今週末、登山に行くならどこ?」のように聞けば、
スキル `.claude/skills/biyori-concierge/` が `AGENTS.md` の手順で答えます。手で動かすときは:

```
python -X utf8 -m concierge sync                       # 棚(data ブランチ)と main の位置を取り込む。失敗しても前回の写しを使う。手元の main が古ければその旨を出す
python -X utf8 -m concierge status                     # 棚がいつ時点か・どの回か・何時間前か・何座のうち何座か
python -X utf8 -m concierge brief --question "今週末、登山に行くならどこ?" [--when 今週末|来週末|明日|YYYY-MM-DD|A..B] [--region 関東甲信] [--interest 星空] [--origin 横浜] [--mountain 大菩薩嶺]...
python -X utf8 -m concierge verify <下書きのファイル> --brief <資料の id>   # 合格なら送る文。不合格なら理由(2 回まで直せる。3 回目は控えの文)
```

- 置き場は `BIYORI_CONCIERGE_DATA_DIR`(未設定なら Windows は `%LOCALAPPDATA%\biyori-concierge`)。棚の写し・資料・照合の記録が入ります。リポジトリの中には書きません。
- Claude Code では、`verify` を通さない答え・`verify` の文に足し引きした答えを Stop フックで止めます(`docs/stop-hook.md`。切るときは環境変数 `BIYORI_CONCIERGE_STOP_HOOK=off`)。
- 長い作業の前の予告の決まり(4 つのビヨリ共通の正本)は `docs/wait-notice.md`、コンシェルの実測の表は `AGENTS.md` §6。
- 資料の形は `schemas/biyori-brief.schema.json`、予報の値の名前と出典は `docs/brief-fields.md`、検査の一覧は `docs/answer-checks.md`、書き方の手本は `docs/answer-voice.md`、日付の規則は `docs/dates.md`、試験問題は `docs/qa.md`。
- 4 つのビヨリに共通の開発方針(利用者が決めた 6 つ)は `docs/series-principles.md`。
- **週末レーダー**(答えの地図): 答えを Artifact・HTML にするときに、すすめた山・星空・生きものの場所を 1 枚の地図で見せます(`python -X utf8 -m concierge map --brief <資料の id> --html`。`docs/answer-map.md`)。

棚の形式は `schemas/biyori-shelf.schema.json`(manifest)ほか。対応表は `docs/yamabiyori-mapping.md`。

## テスト

```
python -m pip install -r requirements.txt
python -X utf8 -m unittest discover -s tests
```

テストはソケットを禁止して動き、実通信はしません。0.3.0 のあとの 2026-12-17 の時点で 923 件、GitHub の CI で Windows 約 5 分(309 秒)・Ubuntu 約 3 分(191 秒)(PR #45 の 1 回)。手元の Windows PC では、850 件のときに約 8 分(465 秒。2026-12-12)。

## 出典と利用条件

- 気象データ: Weather data by [Open-Meteo.com](https://open-meteo.com/)([CC BY 4.0](https://open-meteo.com/en/licence))。無料 API は非商用に限ります。
  元データは気象庁 MSM・ECMWF IFS。山頂標高の値はヤマビヨリが加工したものです。
- 棚に置くファイルの出典は `collect/ATTRIBUTION.md`(棚では `ATTRIBUTION.md`)。
- 星空(ホシビヨリの計算。表記はホシビヨリの README「データ出典と利用上の注意」と `collect/ATTRIBUTION.md` から写したもの):
  - 地形地平線: 出典：国土地理院 地理院タイル(標高タイル)を加工して作成。
  - 光害: NASA Black Marble VNP46A4(DOI [10.5067/VIIRS/VNP46A4.002](https://doi.org/10.5067/VIIRS/VNP46A4.002))。手法は Duriscoe et al. 2018(CC BY)。
  - 地点(名前・市町村・座標): © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)。地点のデータは [ODbL 1.0](https://opendatacommons.org/licenses/odbl/) の条件に従います。
  - 天体位置: JPL DE421 暦([Skyfield](https://rhodesmill.org/skyfield/) 経由。利用条件は未確認)。
- 生きもの(花・紅葉・野鳥): イキモノビヨリが集めた発信元(各公式サイト・公的資料・iNaturalist の観察記録の集計・気象庁 生物季節観測など)の事実を、イキモノビヨリの資料から使います。
  答えには、使った名所・山の花の発信元だけを出典の文として書きます(`verify` が作り直す。上限 4 つ)。データごとの条件はイキモノビヨリの README「データの出どころと利用条件」。

## ライセンス

MIT(`LICENSE`)。
