"""段階 4: イキモノビヨリの資料の取り込み(開発指示書 6.4。対応表は docs/ikimonobiyori-mapping.md)。

- 呼び出し(fetch)は CLI の層(concierge/__main__.py)だけが使う。brief.build() は、ここで読んだもの(nature)を引数で受け取るだけで、
  自分では子プロセスを呼ばない(テストは見本の JSON を読む入口 load_sample を使う)。
- イキモノビヨリが仕上げた文(fallback.text)は使わない。点数(score・breakdown)は資料に入れない(山・星の点数と尺度が違う)。
- どこかで失敗しても止めない: problem に理由を入れて返し、資料は山・星だけで作る(足りないもの nature_unavailable)。"""
import json
import os
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

SCHEMA_IN = "ikimonobiyori-guide-brief/1"
WF_SCHEMA = "ikimono-wildflower/1"
# 興味の語(schemas/biyori-vocabulary.yaml の key)→ イキモノビヨリの候補の subject
SUBJECT_OF = {"autumn_leaves": "autumn_leaves", "flowers": "flowers", "wildflowers": "flowers", "higanbana": "flowers",
              "sunflower": "flowers", "cherry_blossom": "flowers", "birds": "birds", "wintering_birds": "birds"}
NATURE_KEYS = tuple(SUBJECT_OF) + ("fireflies", "bioluminescence")      # イキモノビヨリの語(ホタル・発光生物は資料に対応する subject が無い)
SUBJECT_LABEL = {"autumn_leaves": "紅葉", "flowers": "花", "birds": "野鳥"}
EVIDENCE_KINDS = ("current", "typical", "event", "safety")
UNAVAILABLE = "花・紅葉・野鳥の情報は今回使えませんでした。"
NO_SUBJECT = "「{labels}」の情報は、イキモノビヨリの資料にありません。"
UNKNOWN_OUTLOOKS = ("見込みは不明",)   # 見込みの語として地図に出さないもの
MAP_LINE_MAX = 30                       # 地図の小さいマークの 1 行に入れる現況の長さ(字。仮の値。資料を大きくしない)
DAY_MISMATCH = "{days}の花・紅葉・野鳥の情報は、今回は手元にありません。"      # 2026-11-30: 「資料」は内部の言葉(internal_word)に当たるため言い換えた


def keys_of(interest_keys):
    """興味の語(正式な key)のうち、イキモノビヨリの語。"""
    return [k for k in interest_keys or [] if k in NATURE_KEYS]


# ---------------------------------------------------------------- 呼び出し(CLI の層だけ)
def _read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8")), None
    except (OSError, ValueError) as e:
        return None, f"read_failed: {type(e).__name__}"


def _check(doc):
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA_IN:
        return f"schema: {(doc or {}).get('schema') if isinstance(doc, dict) else type(doc).__name__}"
    if not isinstance(doc.get("candidates"), list) or not isinstance(doc.get("facts"), list):
        return "schema: candidates/facts"
    return None


def load_sample(brief_path, wildflower_dir=None):
    """見本の JSON を読む入口(テスト・試し用。子プロセスを呼ばない)。花暦は wildflower_dir の mNNN-M.json(無ければ None)。"""
    doc, err = _read_json(brief_path)
    err = err or _check(doc)
    wf_dir = Path(wildflower_dir) if wildflower_dir else None

    def wildflower(site, month):
        if wf_dir is None:
            return None
        d, e = _read_json(wf_dir / f"{site}-{month}.json")
        return d if not e and isinstance(d, dict) and d.get("schema") == WF_SCHEMA else None
    return {"brief": None if err else doc, "problem": err, "wildflower": wildflower, "source": "sample"}


def _run(argv, cwd, timeout):
    return subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", timeout=timeout,
                          env=dict(os.environ, PYTHONUTF8="1"))


OLD_VERSION_RE = re.compile(r"unrecognized arguments:.*--origin")       # 引数 --origin を受けない古いイキモノビヨリ(argparse の終了コード 2)
NOT_IN_TABLE = "は出発地の表にありません"                                  # イキモノビヨリの出発地の表に無い名前(終了コード 2。0.4.0 の予定の版から)


def origin_arg(org, c):
    """イキモノビヨリに --origin で渡す出発地の名前(2026-12-01。提案 I4)→ (名前 or None, 渡さない理由 or None)。
    コンシェルの出発地がイキモノビヨリの既定(東京 = 東京駅。2026-12-14 から。以前は横浜)と同じなら渡さない(今までと同じ呼び方・同じ資料)。
    座標で渡された出発地(「35.68,139.77」)も、その名前(緯度,経度)のまま渡す(2026-12-01 返事 9 イ。イキモノビヨリが「緯度,経度」を受ける)。
    座標を受けない版のイキモノビヨリは「表にありません」で終了コード 2 を返すので、fetch が今までの呼び方に戻す(理由 not_in_table)。"""
    if org is None or org["name"] == c["concierge"]["nature"]["ikimono_default_origin"]:
        return None, None
    return org["name"], None


def brief_argv(py, question, now_iso, origin=None):
    """ask brief の呼び出しの引数(本番では --no-refresh を付けない。読み直しはイキモノビヨリ自身の動き)。"""
    return [py, "-X", "utf8", "-m", "ikimonobiyori.ask", "brief", question, "--now", now_iso] + (["--origin", origin] if origin else [])


def fetch(question, now_iso, c, run=_run, origin=None):
    """本番の入口: config(config.local.yaml を重ねたもの)の ikimonobiyori.path で ask brief を 1 回呼ぶ。
    標準出力は 3 行(id・JSON のパス・Markdown のパス)なので、2 行目の JSON を読む。花暦は呼ばれたときに 1 回ずつ(同じ山・月は 1 回)。
    origin(コンシェルの出発地。2026-12-01): イキモノビヨリの既定と違えば --origin で渡す。古い版で引数を受けない・表に無い名前のときは、
    今までの呼び方(質問の文のまま)でもう 1 回呼ぶ(座標のある候補だけ select が距離を計算し直す)。通った道は戻り値の origin_call
    (既定の出発地のときは項目ごと無い)。"""
    nc = c["concierge"]["nature"]
    name, why = origin_arg(origin, c)
    call = None if name is None and why is None else {"origin": origin["name"], "path": "argument" if name else "question_only", "reason": why}
    path = Path(((c.get("ikimonobiyori") or {}).get("path")) or "C:/ikimonobiyori")
    cache = {}

    def none_wf(site, month):
        return None
    if not (path / "ikimonobiyori").is_dir():
        return _with_call({"brief": None, "problem": "not_found", "wildflower": none_wf, "source": str(path)}, call)
    if os.environ.get("BIYORI_UNDER_TEST") == "1":            # テストの中では子プロセスを呼ばない(見本の入口 load_sample を使う)
        return _with_call({"brief": None, "problem": "under_test", "wildflower": none_wf, "source": str(path)}, call)
    py = sys.executable
    try:
        r = run(brief_argv(py, question, now_iso, name), path, nc["timeout_s"])
        if name and r.returncode == 2:
            back = "old_version" if OLD_VERSION_RE.search(r.stderr or "") else "not_in_table" if NOT_IN_TABLE in (r.stderr or "") else None
            if back:                                       # 今までの動きに戻る(ほかの失敗は今までどおり失敗)
                call = dict(call, path="question_only", reason=back)
                r = run(brief_argv(py, question, now_iso), path, nc["timeout_s"])
    except subprocess.TimeoutExpired:
        return _with_call({"brief": None, "problem": "timeout", "wildflower": none_wf, "source": str(path)}, call)
    except OSError as e:
        return _with_call({"brief": None, "problem": f"run_failed: {type(e).__name__}", "wildflower": none_wf, "source": str(path)}, call)
    lines = (r.stdout or "").strip().splitlines()
    if r.returncode != 0 or len(lines) < 2:
        return _with_call({"brief": None, "problem": f"exit_{r.returncode}", "wildflower": none_wf, "source": str(path)}, call)
    doc, err = _read_json(lines[1].strip())
    err = err or _check(doc)

    def wildflower(site, month):
        if (site, month) not in cache:
            cache[(site, month)] = None
            try:
                w = run([py, "-X", "utf8", "-m", "ikimonobiyori.guide", "wildflower", "--site", site, "--month", str(month), "--json"],
                        path, nc["wildflower_timeout_s"])
                d = json.loads(w.stdout) if w.returncode == 0 else None
                cache[(site, month)] = d if isinstance(d, dict) and d.get("schema") == WF_SCHEMA else None
            except (subprocess.TimeoutExpired, OSError, ValueError):
                pass
        return cache[(site, month)]
    return _with_call({"brief": None if err else doc, "problem": err, "wildflower": wildflower, "source": str(path)}, call)


def _with_call(out, call):
    """出発地をどう渡したか(既定の出発地のときは何も足さない)。"""
    if call:
        out["origin_call"] = call
    return out


# ---------------------------------------------------------------- 資料
def _days_of(periods):
    out = set()
    for p in periods or []:
        try:
            a, b = date.fromisoformat(p[0]), date.fromisoformat(p[-1])
        except (ValueError, TypeError, IndexError):
            continue
        while a <= b:
            out.add(a)
            a += timedelta(days=1)
    return out


def _md(iso_day):
    try:
        d = date.fromisoformat(str(iso_day)[:10])
    except ValueError:
        return []
    return [f"{d.month}月{d.day}日", f"{d.month}/{d.day}"]


def _base(name):
    return name.split("(")[0].strip()


QUOTE_RE = re.compile(r"「(.+?)」")
POINT_STATE_RE = re.compile(r"時点[:：]\s*(.+?)。?$")


def state_text(e):
    """事実の文の状態の部分(段で分かれた状態を 1 つの語にまとめない)。施設の発信の「…と発信しています」は括弧の中、
    「○○発信、11/27時点: …」は「時点:」のあと。取れなければ None(推測しない)。"""
    t = e.get("content") or ""
    m = QUOTE_RE.search(t) or POINT_STATE_RE.search(t)
    return m.group(1).strip() if m else None


def _evidence(ib, name):
    out = []
    for f in ib.get("facts") or []:
        pl = f.get("place") or ""
        if f.get("kind") in EVIDENCE_KINDS and pl and (pl == name or _base(pl) == _base(name)):
            out.append({"source_fact": f.get("id"), "kind": f.get("kind"), "content": f.get("content"), "source": f.get("source"),
                        "source_class": f.get("source_class"), "url": f.get("url"), "observed": f.get("observed"),
                        "stale_days": (f.get("fields") or {}).get("stale_days"),
                        "part": (f.get("fields") or {}).get("part") or None})      # 名所の中の場所(温室など。2026-12-07 夜 第4部)
    return out


def this_year(iso_day, first):
    """3-4: 現況の日付が、対象の日(first)より 1 年以上前でないか(今年の現況かどうかの区切り。仮の値ではない)。"""
    try:
        d = date.fromisoformat(str(iso_day)[:10])
    except ValueError:
        return False
    if first is None:
        return True
    try:
        limit = first.replace(year=first.year - 1)
    except ValueError:                                     # 2/29
        limit = first.replace(year=first.year - 1, day=28)
    return d > limit


def _newer_current(cand, ev, first):
    """3-1: 同じ名所の今年の現況の事実のうち、候補の current_date より新しい公式の発表(いちばん新しいもの)。無ければ None。
    状態の部分が文から取れない事実は使わない。"""
    cd = cand.get("current_date")
    if not cd:
        return None
    hits = [e for e in ev if e["kind"] == "current" and e.get("observed") and str(e["observed"])[:10] > str(cd)[:10]
            and e.get("source_class") == "official" and this_year(e["observed"], first) and state_text(e)]
    hits.sort(key=lambda e: str(e["observed"]), reverse=True)
    return hits[0] if hits else None


_PART_DAY = {"上旬": (1, 10), "初旬": (1, 10), "中旬": (11, 20), "下旬": (21, 31), None: (1, 31)}
_SEASON_RE = re.compile(r"(\d{1,2})月?(上旬|中旬|下旬|初旬)?(?:頃|ごろ)?\s*[〜～~]\s*(\d{1,2})月(上旬|中旬|下旬|初旬)?")


_MONTH_RE = re.compile(r"\s*(\d{1,2})月(上旬|中旬|下旬|初旬)?(?:頃|ごろ)?\s*(?:\([^)]*\))?\s*")


def season_spans(text):
    """例年の時期の文(「1月中旬〜3月下旬」「11〜2月」、文の全部が「2月」「2月中旬ごろ」)→ [((月, 日), (月, 日))]。読めない文(「冬」など)は空(推測しない)。"""
    out = []
    text = str(text or "")
    one = _MONTH_RE.fullmatch(text)
    for m1, p1, m2, p2 in ([one.groups() * 2] if one else _SEASON_RE.findall(text)):
        a, b = int(m1), int(m2)
        if 1 <= a <= 12 and 1 <= b <= 12:
            out.append(((a, _PART_DAY[p1 or None][0]), (b, _PART_DAY[p2 or None][1])))
    return out


def in_season(text, days):
    """対象の日のどれかが例年の時期に入るか → True / False。時期の文が読めなければ None。年をまたぐ時期(12月〜2月)も読む。"""
    spans = season_spans(text)
    if not spans or not days:
        return None
    md = [(d.month, d.day) for d in days]
    return any((a <= x <= b) if a <= b else (x >= a or x <= b) for a, b in spans for x in md)


_PEAK_RE = re.compile(r"[(（]数が多い[^)）]*[)）]")             # 「3月上旬頃まで(数が多いのは1月下旬〜2月上旬)」の括弧は時期の全部ではない
_TYPICAL_RE = re.compile(r"の例年の時期\s*([^((]+)")


def season_texts(cand, ev):
    """種の名所の例年の時期の文の一覧: 候補の時期と、同じ名所・同じ種の例年の目安の事実の時期(冬桜の桜山公園は、秋〜冬と春の 2 つ)。"""
    out = [re.sub(r"^例年は?", "", cand["season"])] if cand.get("season") else []
    sp = cand.get("theme")
    for e in ev:
        m = _TYPICAL_RE.search(e.get("content") or "") if e["kind"] == "typical" and sp else None
        if m and f"{sp}の例年の時期" in e["content"] and not any(m.group(1).strip() in x for x in out):
            out.append(m.group(1).strip())
    return out


def species_season(cand, ev, days):
    """→ (時期の文(2 つ以上は「・」でつなぐ), 対象の日が例年の時期に入るか)。どれかに入れば True、読める文が 1 つも無ければ None。"""
    texts = season_texts(cand, ev)
    got = [in_season(_PEAK_RE.sub("", t), days) for t in texts]
    return "・".join(texts) or None, True if True in got else None if None in got or not got else False


def asked_species(cand, ib):
    """種類を名指しした質問の印(イキモノビヨリの資料の、聞かれた種の名所 basis: species)→ 種の名前の一覧。質問の文は読み直さない(2026-12-17)。
    場所を名指しした質問で、その場所の記録から入った候補(例年の時期の項目 season が無い)は、種の質問の印に数えない。"""
    if cand.get("basis") != "species" or not cand.get("theme") or ("season" not in cand and ib.get("route") != "species_dated"):
        return []
    return cand["theme"].split("・")


def more_places(nd, top, c):
    """種類を名指しした質問で、名所の数の上限で載せられなかった名所 → {"places": [{name, season}], "rest": 残りの数} or None(2026-12-17)。
    名前を出すのは、例年の時期の文がある名所だけ(並びのまま more_places_max か所まで)。時期の分からない名所は、残りの数にだけ数える。"""
    if sum(f["selected_by"] is not None for f in nd["pool"]) < top:
        return None
    shown = {_base(f["name"]) for f in nd["pool"] if f["selected_by"]}        # 載せた名所と括弧の前が同じ名前(「手賀沼(…の周辺)」と「手賀沼」)は、ほかの名所に数えない
    left = [f for f in nd["pool"] if f["selected_by"] is None and _base(f["name"]) not in shown and (f.get("basis") == "species" or f.get("species_season"))]
    named = [(f["name"], _PEAK_RE.sub("", f.get("season") or f.get("species_season") or "").strip()) for f in left]
    named = [{"name": n, "season": s} for n, s in named if s][:c["concierge"]["nature"]["more_places_max"]]
    return {"places": named, "rest": len(left) - len(named)} if named else None


def more_line(more):
    """載せられなかった名所の決まった文(lines.nature_more)。"""
    return ("ほかに、" + "・".join(f"{x['name']}(例年{x['season']})" for x in more["places"])
            + (f"、ほか {more['rest']} か所" if more["rest"] else "") + "もあります。")


def unrecorded(ib, pool):
    """名指しの場所のうち、今年の記録が無いもの → 名前の一覧(イキモノビヨリの資料の asked_place の this_year: false。2026-12-17)。質問の文は読み直さない。
    こちらの候補に今年の日付つきの記録(観察の記録・花の名前と状態・状態の語)があるものは数えない。"""
    out = []
    for p in ib.get("asked_place") or []:
        names = {p.get("name"), *(x.get("name") for x in p.get("candidates") or [])}
        seen = any(f["name"] in names and (f["bird_records"] or f["flower_names"] or f["certainty"] in ("official_current", "current")) for f in pool)
        if p.get("name") and p.get("this_year") is False and not seen and p["name"] not in out:
            out.append(p["name"])
    return out


def unrecorded_line(names):
    """名指しの場所に今年の記録が無いことの決まった文(lines.nature_no_record)。"""
    return "・".join(names) + "の今年の記録を確認できていません。"


def lowered(f):
    """2026-12-16(仮置き): 並びを下げる種の名所か。例年の時期の外で、今年の様子(現況の日付・花の名前と状態・鳥の観察の記録)も無いもの。
    外さない(「例年は○月ごろ」と時期を添えて言えるように残す)。時期の文が読めない名所は下げない(推測しない)。"""
    return bool(f.get("past_leaves")) or _off(f)


def _off(f):
    """lowered のうち、例年の時期の外のもの(SEASON_RULE の相手)。past_leaves は、イキモノビヨリが先の期間の質問で下げた、時期を過ぎた紅葉。"""
    return off_season(f) == "out_of_season" and not f.get("flower_names") and not f.get("bird_records")


def has_current(f):
    """今年の現況のある名所か(日付のある今年の様子・花の名前と状態・鳥の観察の記録のどれか)。"""
    return bool((f.get("current_date") and f.get("current_state") and f["current_state"] not in UNKNOWN_STATES) or f.get("flower_names") or f.get("bird_records"))


# 地図の ★ に数える現況の新しさ(日)。その日から見てこの日数以上前の現況だけの日には ★ を付けない(本人の決定 2026-12-17)
STAR_STALE_DAYS = 8


def latest_current(f):
    """今年の現況(has_current と同じ 3 つ)のいちばん新しい日付(YYYY-MM-DD)。日付が無ければ None。"""
    ds = [str(x["date"])[:10] for x in (f.get("flower_names") or []) + (f.get("bird_records") or []) if x.get("date")]
    if f.get("current_date") and f.get("current_state") and f["current_state"] not in UNKNOWN_STATES:
        ds.append(str(f["current_date"])[:10])
    return max(ds, default=None)


def map_line(f):
    """地図の小さいマークを押したときの 1 行: 今年の様子 → 見込み → 例年の時期 の順に、あるものを 1 つ。無ければ None。"""
    st = f.get("current_state")
    if st and st not in UNKNOWN_STATES and f.get("current_date"):
        st = st if len(st) <= MAP_LINE_MAX else st[:MAP_LINE_MAX - 1] + "…"
        return f"{st}({_md(f['current_date'])[1]}時点)"
    if f.get("outlook") and f["outlook"] not in UNKNOWN_OUTLOOKS:
        return f.get("phrase") or f["outlook"]
    return f"例年の時期は{f['season']}" if f.get("season") else None


def off_season(f):
    """例年の時期の外(か、時期の文が読めない)種の名所で、今年の現況も無いもの → "out_of_season" / "season_unknown"。当たらなければ None。"""
    if f.get("basis") != "species" or f.get("current_date") or f.get("in_season"):
        return None
    return "season_unknown" if f.get("in_season") is None else "out_of_season"


def map_pool(nd):
    """地図の小さいマークにする候補(答えに使った事実を除く)→ ([{name, subject, place_id, lat, lon, line}], 数え)。
    座標の無い候補は飛ばす。種の名所(basis: species)は、今年の現況が無く、例年の時期の外か時期が読めないものを入れない(2026-12-16。本人の決定)。"""
    used = {id(f) for f in nd["facts"]}
    out, n = [], {"shown": 0, "no_coords": 0, "out_of_season": 0, "season_unknown": 0}
    for f in nd["pool"]:
        if id(f) in used:
            continue
        why = off_season(f)
        if why:
            n[why] += 1
            continue
        if not all(isinstance(f.get(k), (int, float)) for k in ("lat", "lon")):
            n["no_coords"] += 1
            continue
        row = {"name": f["name"], "subject": f["subject"], "place_id": f.get("place_id"), "lat": f["lat"], "lon": f["lon"], "line": map_line(f)}
        out.append({k: v for k, v in row.items() if v is not None})
    n["shown"] = len(out)
    return out, n


FLOWER_NAME = r"[一-龥ァ-ヴー]{1,12}"


def short_state(state, st_re, not_now=()):
    """状態が 1 つの文(「…を誇る立寒椿が見頃です」)のとき、状態の語だけにする(→「見頃」)。文のまま使うと、元の文の比べる言葉
    (「花の国一番」)まで答えに入り、「見頃ですでした」と崩れる(2026-12-17)。not_now の語がある文(まだ先・過ぎたの意味)と、ほかの形の文は、文末の「です」だけを外す。"""
    m = re.search(rf"(?:が|は)({st_re})です$", state)
    if m and not any(w in state for w in not_now):
        return m.group(1)
    return re.sub(r"です$", "", state) or state


def flower_names(ev, states, labels, first, stop=(), not_now=()):
    """3-3: 花の名所の事実の文から、花の名前と状態(と時点)。→ [{name, state, date, fact, source}](新しい順・同じ名前は 1 回)。
    形は 3 つだけ(推測で広げない): 「サザンカ: 開花中(11/27時点…)」・「見ごろの植物: サザンカ・秋バラ」(labels の見出し)・
    「皇帝ダリアは満開」「曙が開花」。状態は states の語を含むものだけ。日付は事実の観察の日(候補の「状態不明」の日付は使わない)。"""
    out = []
    st_re = "|".join(re.escape(w) for w in sorted(states, key=len, reverse=True))
    for e in ev:
        if e["kind"] != "current" or not e.get("observed") or not this_year(e["observed"], first):
            continue
        body = re.sub(r"[(（][^()（）]*時点[^()（）]*[)）]", "", e.get("content") or "").strip()
        body = body.split(": ", 1)[1].strip() if ": " in body else body              # 名所の名前の見出しを外す
        found = []
        for lab in labels:
            m = re.match(rf"{re.escape(lab)}[:：]\s*(.+?)。?$", body)
            st = next((w for w in states if w in lab), None)
            if m and st:
                found += [(n.strip(), st) for n in re.split(r"[・、,]", m.group(1)) if n.strip()]
        if not found:
            m = re.match(rf"({FLOWER_NAME})[:：]\s*([^()（）。:：]*?(?:{st_re})[^()（）。:：]*)。?$", body)
            if m:
                found.append((m.group(1), short_state(m.group(2).strip(), st_re, not_now)))
        if not found:
            found += [(m.group(1), m.group(2)) for m in re.finditer(rf"({FLOWER_NAME})(?:は|が)({st_re})", body)]
        for n, st in found:
            if n in labels or n in stop or any(w in n for w in states):
                continue
            out.append({"name": n, "state": st, "date": str(e["observed"])[:10], "fact": e["source_fact"], "source": e.get("source"),
                        "part": e.get("part")})
    seen, uniq = set(), []
    for x in sorted(out, key=lambda x: x["date"], reverse=True):
        if x["name"] not in seen:
            seen.add(x["name"])
            uniq.append(x)
    return uniq


UNKNOWN_STATES = ("状態不明",)          # 状態の語として扱わない現況(イキモノビヨリの「状態不明」)
TIME_PAREN_RE = re.compile(r"[(（]\d{1,2}/\d{1,2}時点")
BIRD_NAME_RE = re.compile(r"^[ァ-ヴー]{2,12}$")


def bird_records(ev, first, skip=()):
    """A(2026-11-30 夜): 野鳥の名所の、観察の記録(今年の日付つきの現況の事実)→ [{date, source, fact, count, names, text}](新しい順)。
    「状態不明」「記載なし」(skip)の事実は記録にしない。種の数は「39種」の形、鳥の名前は種の数のあとの括弧の中の片仮名の名前だけ
    (括弧が閉じていない=途中で切れた並びは、最後の名前を使わない)。text は事実の文から名所の見出しと時点の括弧を外したもの。推測で広げない。"""
    out = []
    for e in ev:
        if e["kind"] != "current" or not e.get("observed") or not this_year(e["observed"], first):
            continue
        t = e.get("content") or ""
        if any(w in t for w in skip):
            continue
        ms = list(TIME_PAREN_RE.finditer(t))
        body = (t[:ms[-1].start()] if ms else t).strip()
        body = body.split(": ", 1)[1].strip() if ": " in body else body
        body = body.rstrip("。").strip()
        if not body:
            continue
        m = re.search(r"(\d+)\s*種", body)
        names = []
        if m:
            rest = body[m.end():]
            k = min([i for i in (rest.find("("), rest.find("（")) if i >= 0] or [-1])
            if k >= 0:
                inner = rest[k + 1:]
                closed = re.search(r"[)）]", inner)
                items = re.split(r"[・、]", inner[:closed.start()] if closed else inner)
                if not closed:
                    items = items[:-1]                     # 途中で切れた最後の名前は使わない
                names = [x.strip() for x in items if BIRD_NAME_RE.match(x.strip())]
        out.append({"date": str(e["observed"])[:10], "source": e.get("source"), "fact": e["source_fact"],
                    "count": int(m.group(1)) if m else None, "names": names, "text": body})
    out.sort(key=lambda x: (x["date"], len(x["text"])), reverse=True)      # 同じ日なら長い文(切れていない文)を先に
    return out


def _certainty(cand, ev):
    if cand.get("current_state") and cand.get("current_date") and cand["current_state"] not in UNKNOWN_STATES:
        cur = [e for e in ev if e["kind"] == "current" and e["observed"] == cand["current_date"]]
        if any(e["source_class"] == "official" for e in cur):
            return "official_current"
        return "current"
    if any(e["kind"] == "typical" for e in ev):
        return "typical"
    return "none"


def _current_source(cand, ev):
    cur = [e for e in ev if e["kind"] == "current" and e["observed"] == cand.get("current_date") and e.get("source")]
    cur.sort(key=lambda e: e["source_class"] != "official")
    return cur[0]["source"] if cur else None


def select(nat, keys, target_days, org, c, B):
    """→ 生きものの部分(id なし)と、足りないものの文 [(kind, text, say)]。"""
    nc = c["concierge"]["nature"]
    gaps = []
    if nat is None:
        return None, gaps
    ib = nat.get("brief")
    if ib is None:
        gaps.append(("nature_unavailable", UNAVAILABLE, []))
        return {"available": False, "problem": nat.get("problem") or "unavailable", "facts": [], "cards": [], "flowers": [],
                "pool": [], "known_names": [], "days": [], **({"origin_call": nat["origin_call"]} if nat.get("origin_call") else {})}, gaps
    want = list(dict.fromkeys(SUBJECT_OF[k] for k in keys if k in SUBJECT_OF))
    vocab = B._vocab()["interests"]
    nosub = [k for k in keys if k not in SUBJECT_OF]
    if nosub:
        gaps.append(("nature_no_subject", NO_SUBJECT.format(labels="・".join(vocab[k]["label"] for k in nosub)), []))
    covered = _days_of((ib.get("dates") or {}).get("periods"))
    days = [d for d in target_days if d in covered]
    miss = [d for d in target_days if d not in covered]
    if miss and want:
        labs = "・".join(B.md_label(d) for d in miss)
        gaps.append(("nature_day_mismatch", DAY_MISMATCH.format(days=labs), [B.md_label(d) for d in miss]))
    first = min(target_days) if target_days else None
    NV = _nature_words()
    same_origin = (ib.get("origin") or "") == org["name"]
    max_km = c["origin"]["max_straight_line_km"]
    pool, excluded, seen = [], {}, set()
    known, asked = [], []
    for cand in ib.get("candidates") or []:
        name = cand.get("name")
        if not name:
            continue
        known.append(name)
        sub = cand.get("subject")
        why = None
        if sub is None:
            why = "no_subject"
        elif sub not in want:
            why = "other_subject"
        km = cand.get("distance_km") if same_origin else None
        if why is None and not same_origin:
            if cand.get("lat") is None or cand.get("lon") is None:
                why = "no_coords_for_origin"
            else:
                km = B.distance_km(org["lat"], org["lon"], cand["lat"], cand["lon"])
        if why is None and km is not None and km > max_km:
            why = "out_of_range"
        if why is None and (sub, name) in seen:
            why = "duplicate"
        if why:
            excluded[why] = excluded.get(why, 0) + 1
            continue
        seen.add((sub, name))
        asked += asked_species(cand, ib)
        ev = _evidence(ib, name)
        cand = dict(cand)
        old_date = None
        if cand.get("current_date") and not this_year(cand["current_date"], first):     # 3-4: 1 年以上前の日付は現況として数えない
            old_date = str(cand["current_date"])[:10]
            cand["current_state"], cand["current_date"] = None, None
        ev = [e for e in ev if not (e["kind"] == "current" and e.get("observed") and not this_year(e["observed"], first))]
        newer = _newer_current(cand, ev, first)
        before = None
        if newer:                                          # 3-1: 新しい公式の現況を、答えに使う現況にする(段で分かれた状態は文のまま)
            before = {"state": cand.get("current_state"), "date": cand.get("current_date"), "source": _current_source(cand, ev)}
            cand["current_state"], cand["current_date"] = state_text(newer), str(newer["observed"])[:10]
            ev = [newer] + [e for e in ev if e is not newer]
        outlook_dropped = dropped_why = None
        if newer and cand.get("outlook"):                  # 返事 2 ア: 見込みは前の現況から作られたもの。新しい発表と食い違うので資料から外す
            outlook_dropped, dropped_why, cand["outlook"] = cand["outlook"], "newer", None
        if sub == "birds" and cand.get("outlook"):         # A(2026-11-30 夜): 野鳥には「見頃」の見込みを使わない(観察の記録で書く)
            outlook_dropped, dropped_why, cand["outlook"] = cand["outlook"], "birds", None
        br = bird_records(ev, first, NV.get("not_bird_record") or []) if sub == "birds" else []
        cert = _certainty(cand, ev)
        dsay = None
        if km is not None:
            dsay = (cand.get("distance_text") if same_origin and cand.get("distance_text") else B.distance_say(km, c))
        if newer:
            stale = [newer["stale_days"]] if newer.get("stale_days") else []
        else:
            stale = [e["stale_days"] for e in ev if e["kind"] == "current" and e.get("stale_days")]
        src = newer["source"] if newer else _current_source(cand, ev)
        fl = flower_names(ev, NV["states"], NV.get("flower_list_labels") or [], first, NV.get("not_flower_names") or [], NV.get("not_now_words") or []) if sub == "flowers" else []
        say = [name, _base(name), SUBJECT_LABEL[sub]]
        if dsay:
            say += [dsay, dsay.replace("直線で", "")]
        for x in (cand.get("prefecture"), cand.get("city"), cand.get("current_state"), cand.get("outlook"), src):
            if x:
                say.append(x)
        if cand.get("current_date") and cand.get("current_state") not in UNKNOWN_STATES:      # 3-3: 「状態不明」の日付は時点として書かせない
            say += _md(cand["current_date"]) + [f"{m}時点" for m in _md(cand["current_date"])]
        if before and before.get("date"):
            say += _md(before["date"]) + [f"{m}時点" for m in _md(before["date"])] + ([before["state"]] if before.get("state") else [])
        for x in fl:
            say += [x["name"], x["state"]] + _md(x["date"]) + [f"{m}時点" for m in _md(x["date"])] + ([x["part"]] if x.get("part") else [])
        season = inside = None
        if cand.get("basis") == "species":
            season, inside = species_season(cand, ev, days)
            if season:                                         # 例年の時期は、時期の文のまま「例年は…」と書ける
                say += [season, f"例年は{season}"] + season_texts(cand, ev)
        if cand.get("outlook") and cand.get("phrase"):        # 古い記録を弱める言い方(イキモノビヨリの phrase。2026-12-07 夜 第4部)
            say.append(cand["phrase"])
        sources = list(dict.fromkeys(e["source"] for e in sorted(ev, key=lambda e: e["source_class"] != "official") if e.get("source")))
        pool.append({"id": None, "kind": "nature_place", "subject": sub, "subject_label": SUBJECT_LABEL[sub], "name": name,
                     "rank": cand.get("rank"), "place_id": cand.get("place_id"), "lat": cand.get("lat"), "lon": cand.get("lon"),
                     "coord_precision": cand.get("coord_precision"), "mountain_site_ref": cand.get("mountain_site_ref"),
                     "prefecture": cand.get("prefecture"), "city": cand.get("city"),
                     "distance_km": None if km is None else round(km, 1), "distance_say": dsay,
                     "outlook": cand.get("outlook"), "phrase": cand.get("phrase") if cand.get("outlook") else None,
                     "current_state": cand.get("current_state"), "current_date": cand.get("current_date"),
                     "current_source": src, "certainty": cert, "stale_days": max(stale) if stale else None,
                     "current_from": "fact" if newer else ("candidate" if cand.get("current_state") else None),
                     "current_fact": newer["source_fact"] if newer else None, "current_before": before, "outlook_dropped": outlook_dropped,
                     "outlook_dropped_why": dropped_why, "bird_records": br,
                     "old_current_date": old_date, "flower_names": fl,
                     "sources": sources, "evidence": ev, "say": list(dict.fromkeys(say)),
                     "say_more": [e["content"] for e in ev if e.get("content")], "selected_by": None,
                     **({"basis": "species", "species": cand.get("theme"), "season": season, "in_season": inside} if cand.get("basis") == "species" else {}),
                     **({"past_leaves": True} if cand.get("out_of_season") and cand.get("basis") == "current" else {}), "dates": [d.isoformat() for d in days]})
    asked = list(dict.fromkeys(asked))
    for f in pool if asked else []:                        # 種の名所でない候補(今年の様子のある公園など)も、聞かれた種の例年の時期の事実があれば時期を持たせる
        texts = [t for sp in asked for t in season_texts({"theme": sp}, f["evidence"])] if f.get("basis") != "species" else []
        if texts:
            f["species_season"] = "・".join(dict.fromkeys(texts))
            f["say"] += [x for x in [f["species_season"], f"例年は{f['species_season']}"] if x not in f["say"]]
    order = {s: i for i, s in enumerate(want)}
    pool.sort(key=lambda f: (order[f["subject"]], lowered(f), f["rank"] is None, f["rank"] or 0, f["distance_km"] is None, f["distance_km"] or 0, f["name"]))
    none_yet = unrecorded(ib, pool)
    return {"available": True, "problem": None, "generator": ib.get("generator"), "source_brief": ib.get("id"), "now": ib.get("now"),
            **({"origin_call": dict(nat["origin_call"], ikimono_origin=ib.get("origin"), ikimono_origin_source=ib.get("origin_source"))}
               if nat.get("origin_call") else {}),
            "origin": ib.get("origin"), "periods": (ib.get("dates") or {}).get("periods"), "subjects": want,
            "refresh": {k: (ib.get("auto_refresh") or {}).get(k) for k in ("requests", "refused", "elapsed_s")} if ib.get("auto_refresh") else None,
            "missing": list(ib.get("missing") or []), "excluded": excluded, "pool": pool, "known_names": sorted(set(known), key=lambda n: (-len(n), n)),      # 長い順 → 名前の順(実行ごとに並びが変わらない。2026-12-01 返事 8 イ)
            "facts": [], "cards": [], "flowers": [], "days": [d.isoformat() for d in days], **({"asked_species": asked} if asked else {}), **({"no_record": none_yet} if none_yet else {}), "_cards": ib.get("cards") or [],
            "_nc": nc}, gaps


def _nature_words():
    from .common import verify_rules
    return verify_rules()["nature"]


def _near(f, lat, lon, B, near_km):
    if f["lat"] is None or f["lon"] is None or lat is None or lon is None:
        return None
    km = B.distance_km(lat, lon, f["lat"], f["lon"])
    return km if km <= near_km else None


def for_mountain(nd, mid, lat, lon, B, c):
    """山の近くの生きものの候補 → (事実, 直線距離 or None, 結びつき)。mountain_site_ref が同じなら距離によらず。無ければ None。"""
    hits = []
    others = {n for m, x in (nd.get("_mnames") or {}).items() if m != mid for n in (x, _base(x))}
    for f in nd["pool"]:
        if f["mountain_site_ref"] == f"yamabiyori:{mid}":
            hits.append((0, f, _near(f, lat, lon, B, 10 ** 9), "mountain_site_ref"))
        elif other_mountain(f, others):
            continue                                       # 3-2: 別の山の名所は、同じ日に回れないので「近く」に添えない
        else:
            km = _near(f, lat, lon, B, c["combo"]["near_km"])
            if km is not None:
                hits.append((1, f, km, "near"))
    hits.sort(key=lambda x: (x[0], lowered(x[1]), x[1]["rank"] is None, x[1]["rank"] or 0, x[2] if x[2] is not None else 0, x[1]["name"]))
    return (hits[0][1], hits[0][2], hits[0][3]) if hits else None


def other_mountain(f, others):
    """3-2: 別の山の名所か(mountain_site_ref が別の山を指す・名前(括弧の前)がヤマビヨリの別の山の名前と同じ)。"""
    ref = f.get("mountain_site_ref") or ""
    return ref.startswith("yamabiyori:") or f["name"] in others or _base(f["name"]) in others


def for_star(nd, s, B, c, mid=None):
    """星の地点から combo.near_km 以内の候補 → (事実, 直線距離, "near") or None。返事 3 イ: 案に昼の山(mid)があるときは、
    for_mountain と同じに別の山の名所を外す(その山自身の名所は残す。距離の決まりは星の地点のまま)。"""
    hits = []
    others = {n for m, x in (nd.get("_mnames") or {}).items() if m != mid for n in (x, _base(x))} if mid else set()
    for f in nd["pool"]:
        if mid and f["mountain_site_ref"] != f"yamabiyori:{mid}" and other_mountain(f, others):
            continue
        km = _near(f, s.get("lat"), s.get("lon"), B, c["combo"]["near_km"])
        if km is not None:
            hits.append((lowered(f), f["rank"] is None, f["rank"] or 0, km, f["name"], f))
    hits.sort(key=lambda x: x[:5])
    return (hits[0][5], hits[0][3], "near") if hits else None


def flowers_for(nd, nat, facts, c):
    """主役の枠・名指しの山の、その月の花(花暦の status が ok のときだけ)→ 花の事実(id なし)。同じ山・月は 1 回だけ引く。"""
    nc = c["concierge"]["nature"]
    out, done = [], {}
    for f in facts:
        if f.get("kind") != "mountain_day" or f.get("selected_by") not in ("top", "named", "star"):
            continue
        month = int(f["date"][5:7])
        key = (f["mountain_id"], month)
        if key not in done:
            done[key] = nat["wildflower"](f["mountain_id"], month)
        wf = done[key]
        if not wf or wf.get("status") != "ok" or not wf.get("flowers"):
            continue
        fl = wf["flowers"][:nc["flowers_max"]]
        pubs = list(dict.fromkeys(s.get("publisher") for x in fl for s in x.get("sources") or [] if s.get("publisher")))
        names = [x["name"] for x in fl if x.get("name")]
        say = names + [f"{month}月", wf.get("area") or ""] + [x.get("bloom") or "" for x in fl] + pubs
        out.append({"id": None, "kind": "mountain_flowers", "mountain_id": f["mountain_id"], "mountain": f["name"], "fact": f["id"],
                    "date": f["date"], "month": month, "area": wf.get("area"), "status": wf["status"],
                    "flowers": [{"name": x.get("name"), "bloom": x.get("bloom"), "grade_label": x.get("grade_label"),
                                 "protected": x.get("protected")} for x in fl],
                    "more": max(0, len(wf["flowers"]) - len(fl)), "publishers": pubs, "caveats": list(wf.get("caveats") or []),
                    "say": [s for s in dict.fromkeys(say) if s]})
    return out


def cards_for(nd, mountain_names, c):
    """選んだ名所・山の名前に結びつくカードと、一般の話のカード(cards_max 枚まで)。カードに月(months)があれば、対象の日の月のものだけ。"""
    names = {f["name"] for f in nd["facts"]} | {_base(f["name"]) for f in nd["facts"]} | {_base(n) for n in mountain_names}
    out = []
    for k in nd.pop("_cards"):
        where = f"{k.get('place') or ''} {k.get('where') or ''}"
        months = {int(d[5:7]) for d in nd["days"]}
        if k.get("months") and months and not months & set(k["months"]):
            continue
        if any(n and n in where for n in names) or k.get("link") == "一般の話(テーマ)":
            out.append({"id": None, "source_card": k.get("id"), "title": k.get("title"), "place": k.get("place"), "where": k.get("where"),
                        "facts": list(k.get("facts") or []), "months": k.get("months"), "confidence": k.get("confidence"),
                        "source": k.get("source"), "url": k.get("url"), "source_class": k.get("source_class")})
        if len(out) >= c["concierge"]["nature"]["cards_max"]:
            break
    return out


def attribution(nd, used=None):
    """生きものの出典の決まった文。used(送る文に出た印 [E…]・[W…]・[R…] の id。C 2026-11-30 夜)を渡すと、その名所・山の花の発信元だけ
    (並びと数(1 つの事実から 2 つ・全部で 4 つまで)は資料の文と同じ作り方)。名所・山の花を使わず知識 [R…] だけのときは、その知識の出典。"""
    v = (nd.get("generator") or {}).get("version") or "(版は不明)"
    keep = None if used is None else set(used)
    srcs = []
    for f in nd["facts"]:
        if keep is None or f["id"] in keep:
            srcs += f["sources"][:2]
    for w in nd["flowers"]:
        if keep is None or w["id"] in keep:
            srcs += w["publishers"][:2]
    if keep is not None and not srcs:
        srcs = [k["source"] for k in nd.get("cards") or [] if k["id"] in keep and k.get("source")]
    srcs = list(dict.fromkeys(srcs))
    srcs = [s for s in srcs if not any(s != t and s in t for t in srcs)][:4]      # P3(2026-12-01): 片方がもう片方を含む名前は長いほうだけ。上限はまとめたあとの数
    return (f"花・紅葉・野鳥の情報は、イキモノビヨリ {v} が集めた" + ("、" + "・".join(srcs) + "などの" if srcs else "") + "発表と例年の目安です。")


RULES = [
    "花・紅葉・野鳥の名所・状態・日付・距離を書いた文の終わりに、生きものの事実の印 [E…] を付ける。名所の名前は資料の名前のまま。資料に無い名所・状態・日付を書かない。",
    "今年の現況は、日付と発信元を付けて「11月27日時点、○○の発表では散り始めでした」のように書く。対象の日(今週末など)の状態として「見頃です」と言い切らない(「見頃の見込みです」「見頃を過ぎているかもしれません」は書いてよい)。現況の無い名所は「例年は…」「…の見込み」とだけ書く。",
    "山の花は、花の事実 [W…] にある花の名前だけを「例年この時期に咲く花」として書く。花暦の無い山には書かない。",
    "今年の現況に「いちばん新しい発表」があれば、それを時点つきで先に書く(段で分かれた状態は 1 つの語にまとめず、事実の文のまま。例: 11月27日時点の高尾ビジターセンターの発表では、麓・中腹・山頂・もみじ台が散り始め、ケーブルカー沿線が7割です)。その前の発表は、書くなら「その前の…」として後に。新しい発表があるのに「その後の発表は確かめられていません」と書かない。",
    "花の名所に「花の名前」があれば、花の名前と状態と時点で書く(例: 11月27日時点で、サザンカが開花中でした)。「○○の花は見頃」と名前なしで書かない。",
    "生きものの知識は、知識の事実 [R…] にあることだけを印つきで書く(種の見分け方・特徴は特に)。",
    "イキモノビヨリの順位や点数を書かない。山の点数・星の順位と比べない。",
    "生きものの印を 1 つでも使ったら、生きものの出典の決まった文 [L…](nature_attribution)を出典の段にそのまま写す。",
    "一日の流れの枠は 朝〜日中の山 → 日中の生き物 → 夜の星 の順。生きものは、資料の案(枠 day_nature)にある組だけを山・星と組み合わせる。",
]
BIRD_RULE = ("野鳥の名所は、資料の「観察の記録」の時点・発信元・種の数・鳥の名前で書く(例: 11月27日時点の東京港野鳥公園 レンジャーブログの発表では、"
             "レンジャーが39種を確認していました)。野鳥には「見頃」「見ごろ」を書かない(紅葉・花の言い方。見込みは資料から外してある)。"
             "観察の記録の無い野鳥の名所は、名前と距離だけを書く。")
SEASON_RULE = ("「例年の時期の外」と付いた名所は、「○○は例年は1月中旬〜3月中旬です」のように、時期を添えて書く。今見られる・見頃・見頃の見込みとは書かない。"
               "聞かれた花・鳥の時期がまだ先のときは、先に「今はまだ例年の時期の前です」と書いてから、時期と名所を書く。"
               "今年の様子のある名所・例年の時期の中の名所があれば、そちらを先に書く。")
NO_MOUNTAIN_RULE = ("答えに山を 1 つも書かない(山の事実の印 [Y…] も山の名前も無い)ときは、山の決まった文(予報の時点 data_time・調べた座数・モデルの回・"
                    "何日先の文・気象データの出典 attribution・新しくする方法)を書かない(古い予報のときに data_time を最初に置く決まりも当てはまらない)。"
                    "山を 1 つでも書いたら、今までどおり全部写す。")


MORE_RULE = ("候補が多くて載せられなかった名所は、決まった文「ほかに、…もあります。」(nature_more)をそのまま 1 行写して添える(名所を書き終えたあと、出典の段の前)。"
             "自分の言葉で名所や時期を足さない。載せた名所だけを数えて「ほかの 2 か所は」のように、候補がそれで全部に読める書き方をしない。")
NO_RECORD_RULE = ("聞かれた場所に今年の記録が無いときは、決まった文「…の今年の記録を確認できていません。」(nature_no_record)を、名所の文より先にそのまま写す。"
                  "別の場所を足すなら、そのあとに、聞かれた場所とは別の場所だと分かるように分けて書く。")


def rules_for(nd):
    """生きものの資料の書くときの決まり(野鳥のときは野鳥の 1 行を足す。A 2026-11-30 夜)。"""
    return RULES + ([BIRD_RULE] if "birds" in (nd.get("subjects") or []) else []) + ([SEASON_RULE] if any(_off(f) for f in nd["facts"]) else []) + ([MORE_RULE] if nd.get("more") else []) + ([NO_RECORD_RULE] if nd.get("no_record") else []) + [NO_MOUNTAIN_RULE]


DROPPED_SAY = {"newer": "見込みなし(前の現況からの見込みのため外した)",
               "birds": "見込みなし(野鳥には「見頃」の見込みを使わないため外した。観察の記録で書く)"}
CERT_SAY = {"official_current": "公式で確認(日付つき)", "current": "紹介サイトなどの現況(日付つき)", "typical": "例年の目安", "none": "名前と距離だけ"}


def render_md(b):
    """資料の Markdown の生きものの部分。"""
    nd = b["nature"]
    out = ["", "## 生きもの(花・紅葉・野鳥。イキモノビヨリの資料から)", ""]
    if not nd["available"]:
        return out + [f"(今回は使えませんでした。理由: {nd['problem']})"]
    g = nd.get("generator") or {}
    out.append(f"- もと: イキモノビヨリ {g.get('version')}(commit {g.get('commit') or '不明'})の資料 {nd.get('source_brief')}。対象の日 {'・'.join(nd['days']) or 'なし'}。"
               f"出発地 {nd.get('origin')}。候補 {nd['counts']['pool']} 件のうち {nd['counts']['used']} 件を使った(外した理由ごとの件数 {nd['counts']['excluded']})")
    if nd.get("refresh"):
        out.append(f"- 現況の読み直し(イキモノビヨリ自身の動き): 通信 {nd['refresh'].get('requests')} 件" + (f"・読み直さなかった理由 {nd['refresh']['refused']}" if nd["refresh"].get("refused") else ""))
    out += ["", "### 名所 [E…](順位と点数は書かない。山・星の点数と比べない)", ""]
    for f in nd["facts"]:
        if f.get("current_from") == "fact":                # 3-1: 新しい発表を先に、候補の現況は「その前の発表」として後に
            bf = f.get("current_before") or {}
            cur = (f"今年の現況(いちばん新しい発表)「{f['current_state']}」({f['current_date']}" + (f"・{f['current_source']}" if f["current_source"] else "")
                   + f"・{f.get('current_fact')})。段で分かれた状態は 1 つの語にまとめず、この文のまま時点つきで書く"
                   + (f"。その前の発表「{bf.get('state')}」({bf.get('date')}" + (f"・{bf['source']}" if bf.get("source") else "") + ")" if bf.get("state") else ""))
        else:
            cur = (f"今年の現況「{f['current_state']}」({f['current_date'] or '日付なし'}" + (f"・{f['current_source']}" if f["current_source"] else "") + ")"
                   if f["current_state"] else "今年の現況なし")
        if f.get("old_current_date"):                      # 3-4
            cur += f"(古い日付({f['old_current_date']})のため現況として数えない)"
        stale = f"。現況は対象の日より {f['stale_days']} 日以上前(古い。時点を書くか見込みで書く)" if f["stale_days"] else ""
        coord = ("座標なし(山・星の地点との近さは測れない)" if f["lat"] is None else
                 f"座標の細かさ {f['coord_precision'] or '不明'}" + ("(5〜7km ずれうる)" if f["coord_precision"] == "area_10km" else ""))
        drop = DROPPED_SAY.get(f.get("outlook_dropped_why") or "newer") if f.get("outlook_dropped") else None
        ph = f"({f['phrase']}。見込みを書くときは、この言い方も添える)" if f.get("phrase") and not drop else ""
        out.append(f"- [{f['id']}] {f['subject_label']}・{f['name']}({f['prefecture'] or ''}{f['city'] or ''}・{f['distance_say'] or '距離なし'})。"
                   + (f"{drop}・" if drop else f"見込み「{f['outlook'] or 'なし'}」{ph}・") + f"{cur}{stale}。確かさ: {CERT_SAY[f['certainty']]}。{coord}"
                   + (f"。山の名所({f['mountain_site_ref']})" if f["mountain_site_ref"] else ""))
        out.append(f"  - 書いてよい表記: {' / '.join(f['say'])}")
        if f.get("season"):
            out.append(f"  - {f.get('species') or ''}の例年の時期: {f['season']}" + {False: "(対象の日は例年の時期の外。「例年は…」と時期を添えて書き、今見られるとは書かない)",
                                                                                True: "(対象の日は例年の時期の中)"}.get(f.get("in_season"), ""))
        if f.get("species_season"):
            out.append(f"  - {'・'.join(nd['asked_species'])}の例年の時期: {f['species_season']}(上の今年の現況・見込みは、ほかの花・鳥のものかもしれない。事実の文に{'・'.join(nd['asked_species'])}の名前が無ければ、例年の時期だけを書く)")
        if f["subject"] == "birds":                        # A: 野鳥は観察の記録で書く
            if f.get("bird_records"):
                out.append("  - 観察の記録(野鳥は、この記録の時点・発信元・種の数・鳥の名前で書く。「見頃」と書かない): "
                           + " / ".join(f"{r['date']}・{r['source'] or '発信元なし'}" + (f"・{r['count']}種" if r["count"] else "")
                                        + (f"・{'・'.join(r['names'])}" if r["names"] else "") + f"({r['fact']})「{r['text']}」" for r in f["bird_records"]))
            else:
                out.append("  - 観察の記録なし(今年の様子は書けない。名前と距離だけ)")
        if f.get("flower_names"):                          # 3-3: 花の候補は花の名前で書く
            out.append("  - 花の名前(この名前で書く。「○○の花は…」と名前なしで書かない): "
                       + "・".join(f"{x['name']}({x['state']}・{x['date']}時点・{x['fact']}" + (f"・場所: {x['part']}。この場所の名前も書く" if x.get("part") else "") + ")"
                                   for x in f["flower_names"]))
        for e in f["evidence"]:
            out.append(f"  - 事実({e['kind']}・{e['source'] or '出典なし'}{'・公式' if e['source_class'] == 'official' else ''}): {e['content']}")
    if nd["flowers"]:
        out += ["", "### 山の花 [W…](花ごよみ。その月に例年見られる花)", ""]
        for w in nd["flowers"]:
            names = "・".join(f"{x['name']}({x['bloom']})" for x in w["flowers"])
            out.append(f"- [{w['id']}] {w['mountain']}({w['fact']}・{w['month']}月・{w['area']}): {names}" + (f" ほか {w['more']} 種" if w["more"] else "")
                       + f"。出典: {'・'.join(w['publishers'])}")
            for x in w["caveats"]:
                out.append(f"  - 注意: {x}")
    if nd["cards"]:
        out += ["", "### 生きものの知識 [R…](書けるのはこの文だけ)", ""]
        for k in nd["cards"]:
            out.append(f"- [{k['id']}] {k['title']}(出典: {k['source']}): " + " / ".join(k["facts"]))
    adds = [(p["id"], p["date"], p["main"]["fact"], a) for p in b["plans"] for a in p["adds"] if a["kind"] in ("nature", "flowers")]
    starts = [(p["id"], p["date"], p["main"]["fact"]) for p in b["plans"] if p["main"]["kind"] == "nature"]
    if adds or starts:
        out += ["", "### 案に入った生きもの(枠 日中(生き物))", ""]
        out += [f"- {pid}: {d} {m} に {a['fact']}" + (f"(直線約{a['distance_km']}km・{'山の名所' if a.get('by') == 'mountain_site_ref' else '近く'})" if a["kind"] == "nature" and a.get("distance_km") is not None else "")
                for pid, d, m, a in adds]
        out += [f"- {pid}: {d} 生きものが起点 {m}" for pid, d, m in starts]
    if (nd.get("not_start") or {}).get("no_flower_name"):
        out += ["", f"- 花の名前が資料に無い花の候補 {nd['not_start']['no_flower_name']} 件は、生きものが起点の案にしていない(山・星に添える候補には残す)"]
    if (nd.get("not_start") or {}).get("no_bird_record"):
        out += ["", f"- 観察の記録が資料に無い野鳥の候補 {nd['not_start']['no_bird_record']} 件は、生きものが起点の案にしていない(山・星に添える候補には残す)"]
    if nd.get("missing"):
        out += ["", "### イキモノビヨリの足りないもの(答えに写さない)", ""] + [f"- {x}" for x in nd["missing"]]
    return out
