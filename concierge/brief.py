"""brief: 質問のための資料(biyori-brief/1)を作る。決定論(同じ棚・同じ引数・同じ --now なら 1 バイトも変わらない)。

- 質問の文は解釈しない(そのまま残すだけ)。いつ・どこ・興味・名指しの山は、エージェントが引数で渡す。
- 候補の選び方は機械的(価値の判断はしない): 対象の日・直線 250km 以内・地域で絞り、日ごとに 2 つの枠で選ぶ。
  主役の枠 = 主役にできる山だけを、点数 → 危険信号の軽さ → 稜線風速 → 直線距離 → 山の ID の順に上位 brief.top_per_day 件。
  見送りの枠 = 基準点以上で危険信号が「警戒」「危険」の山を、危険の段階の重さ → 点数 → 直線距離 → 山の ID の順に上位 brief.skip_per_day 件。
  名指しの山は枠と別に必ず入れる。
- 答えに書いてよい事実を 1 件ずつ id つき(Y001〜・C1〜・N1〜・L1〜・K001〜・G1〜)で持ち、書いてよい表記(say)を付ける。
  丸めた表記はここで作ったものだけ(AI に丸めさせない)。
- 予報の値の名前と単位は docs/brief-fields.md の表のとおり(ヤマビヨリの README と画面の列名が出典)。"""
import hashlib
import json
import math
import re
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml

from collect.common import SCHEMAS
from collect.yamabiyori import GO_THRESHOLD, HAZARD_HARD, RELIABLE_UP_TO_DAYS

from . import dates as D
from . import shelf as S
from . import star_access as SA
from . import stars as ST
from . import nature as NT
from . import livepoint as LP
from . import closures as CL
from .common import DATA, JST, WEEKDAY_JA, brief_schema_errors, config, dump_json, iso, md_label, parse_iso, read_json, write_text, verify_rules
from .texts import age_say, coverage_counts, data_time_label, runs_line, runs_text, time_with_age

SCHEMA = "biyori-brief/1"
HAZARD_ORDER = ("thunder", "wind", "cold")
HAZARD_JA = {"thunder": "雷", "wind": "強風", "cold": "低体温症"}
LEVEL_RANK = {"注意": 1, "警戒": 2, "警戒以上": 2, "危険": 3}
# 予報の値(棚の提案の evidence[].metric)→ 名前と単位。出典は docs/brief-fields.md。名前の出典のない値は出さない。
VALUE_FIELDS = (
    # metric, 名前, 単位(答えに書く形), 丸めの刻み(約の表記), 出典の場所(短く)
    ("ridge_wind_ms", "稜線風速", "m/s", 1, "mountain_weather_mvp.py 表の列「稜線風速m/s」・README 探索モードの表"),
    ("day_peak_wind_ms", "行動時間帯のピークの風速", "m/s", 1, "README「スコアの仕組み」危険信号「稜線の強風(行動時間帯のピーク: 日の出の1時間前〜日没の30分後…)」(ヤマビヨリ fix/activity-peak-wording)"),
    ("cloud_pct", "雲量", "%", 1, "README 探索モード「雲量%(較正/生)」の左「採点に使う較正後の実効雲量」"),
    ("ridge_visibility", "視程(稜線)", "m", None, "mountain_weather_mvp.py 表の列「視程m(稜線)」"),
    ("precip_wet_pct", "雨天割合(活動時間)", "%", 1, "mountain_weather_mvp.py 表の列「雨天割合%(活動時間)」"),
    ("day_total_precip_mm", "降水量(全日)", "mm", 1, "mountain_weather_mvp.py 表の列「降水量mm(全日)」"),
    ("chill", "体感温度(稜線)", "℃", 1, "mountain_weather_mvp.py 表の列「体感温度℃(稜線)」"),
)
LINE_KEYS = ("data_time", "coverage", "lead_time", "attribution", "hazard_note", "refresh")      # 決まった文の並び(id の順)。危険信号の文はこのあと
VISIBILITY_GAP = "視程は空気の見通しの予報で、山頂から何が見えるか(展望)は、この予報からは判断できません。"      # 2026-12-01 返事 6 イ
TAIL_KEYS = ("data_runs", "when_notice")      # 星の文のあとに番号を振る決まった文(2026-11-29 に足した。前からある文の番号を変えないため)
WHEN_NOTICE_RULE = ("答えの最初の文は、決まった文 when_notice(今週末の日中が終わったので次の週末で答えること)。verify が答えのいちばん最初に 1 回だけ置くので、"
                    "下書きに書かなくてよい(書くなら一字一句そのまま。どこに書いても最初に直る)。結論はその次から書く。")


def when_notice(W):
    """日曜の境目(決まり 4)を過ぎた「今週末」を次の週末で答えるときの、答えの最初の文(利用者の決定 2026-11-29)。ほかのときは None。
    日付はコードで入れる(「12/5・12/6」。対象の日の全部)。"""
    if W.get("rule") != "next_weekend_after_cutoff":
        return None
    ds = "・".join(f"{d.month}/{d.day}" for d in (date.fromisoformat(x["date"]) for x in W["days"]))
    return f"今週末の日中はもう終わるので、次の週末({ds})で答えます。"
UNIT_OUT = {"degC": "℃"}
# 資料の Markdown に出す、山の行き方の表記(棚の値は変えない)。ヤマビヨリの access は乗り物の種類を分けていない
# (高尾山・大山もケーブルカーなのに「ロープウェイ/ゴンドラ」)ため、ヤマビヨリの表示(2026-11-29)と同じ言い方にする
ACCESS_SHOW = {"ロープウェイ/ゴンドラ": "ケーブルカー・ロープウェイ等あり"}
# 資料に出さない値。cloud_pct_raw・cape は、答えに出さないと利用者が決めた(2026-11-23。docs/brief-fields.md)
NOT_SHOWN = ("cloud_pct_raw", "cape", "precip_wet_hours", "precip_total_hours", "precip_msm_hours", "precip_moist_hours", "precip_prob_hours",
             "precip_total_mm", "day_peak_wind_hour")      # day_peak_wind_hour は行動時間帯のピークの風速の「時」として使う


def brief_dir(base):
    return Path(base) / "briefs"


def cards_dir():
    import os
    return Path(os.environ.get("BIYORI_CONCIERGE_CARDS_DIR") or (DATA / "cards"))


# ---- 数の表記 ----
def num(v):
    """12.80 → '12.8'、10.0 → '10'、-0.0 → '0'。"""
    d = Decimal(str(v)).normalize()
    s = format(d, "f")
    return "0" if s in ("-0", "") else s


def round_to(v, step):
    q = (Decimal(str(v)) / Decimal(step)).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * Decimal(step)
    return num(q)


def distance_km(lat1, lon1, lat2, lon2):
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def distance_say(km, c):
    """「直線で約○km」。10km 未満は 1km、それ以上は 5km の刻み(仮置き。config.yaml concierge.brief.distance)。"""
    dc = c["concierge"]["brief"]["distance"]
    step = dc["fine_step_km"] if km < dc["fine_below_km"] else dc["coarse_step_km"]
    r = round_to(km, step)
    if r == "0":
        r = num(step)
    return f"直線で約{r}km"


def day_says(d):
    wd = WEEKDAY_JA[d.weekday()]
    return [md_label(d), f"{d.month}月{d.day}日", f"{d.month}/{d.day}", f"{wd}曜", f"{wd}曜日", f"({wd})"]


# ---- 入力の解決 ----
def _vocab():
    return yaml.safe_load((SCHEMAS / "biyori-vocabulary.yaml").read_text(encoding="utf-8"))


def resolve_interests(words, c):
    """→ (正式な語のリスト, 山以外の語, 知らない語)。語は語彙の key か label。"""
    v = _vocab()["interests"]
    by_label = {x["label"]: k for k, x in v.items()}
    mountain = set(c["concierge"]["brief"]["mountain_interests"])
    ok, other, unknown = [], [], []
    for w in words or []:
        k = w if w in v else by_label.get(w)
        if k is None:
            unknown.append(w)
        elif k in mountain:
            ok.append(k)
        else:
            other.append(k)
    return ok, other, unknown


def resolve_origin(spec, c):
    o = c["origin"]["default"]
    if not spec or spec == o["name"]:
        return {"name": o["name"], "lat": o["lat"], "lon": o["lon"], "source": "config"}, None
    n = next((x for x in c["origin"].get("named") or [] if x["name"] == re.sub(r"駅$", "", spec.strip())), None)   # 名前で選べる出発地(東京・横浜。「東京駅」も東京)
    if n:
        return {"name": n["name"], "lat": n["lat"], "lon": n["lon"], "source": "config"}, None
    parts = [p.strip() for p in spec.replace("、", ",").split(",")]
    if len(parts) == 2:
        try:
            lat, lon = float(parts[0]), float(parts[1])
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return {"name": f"{num(lat)},{num(lon)}", "lat": lat, "lon": lon, "source": "argument"}, None
        except ValueError:
            pass
    return {"name": o["name"], "lat": o["lat"], "lon": o["lon"], "source": "config"}, spec


def _base_name(name):
    return name.split("(")[0].split("(")[0].strip()


def find_mountain(spec, mountains):
    s = (spec or "").strip()
    for m in mountains:
        if s == m["id"] or s == m["name"]:
            return m
    hits = [m for m in mountains if s and s in (_base_name(m["name"]), m["name"].split("(")[-1].rstrip(")"))]
    return hits[0] if len(hits) == 1 else None


# ---- 事実 ----
def _hazards(p):
    out = []
    for c in p.get("constraints") or []:
        if c.get("kind") != "hazard":
            continue
        if c.get("hazard") in HAZARD_JA:
            out.append({"kind": c["hazard"], "label": HAZARD_JA[c["hazard"]], "level": c.get("level")})
        elif c.get("level") in ("警戒以上", "注意"):              # 簡易行(70点未満): 種類は分からない
            out.append({"kind": None, "label": "危険信号", "level": c["level"]})
    out.sort(key=lambda h: (HAZARD_ORDER.index(h["kind"]) if h["kind"] in HAZARD_ORDER else 9))
    return out


CLOUD_CLEAR_SAY = "雲はほとんど無い予報"


def _cloud_clear(p):
    """生の雲量(ヤマビヨリの cloud_pct_raw)がちょうど 0 % か。値が棚に無ければ False(今までどおり補正後の数字を書く)。生の値そのものは資料に入れない。"""
    v = next((e.get("value") for e in p.get("evidence") or [] if e.get("metric") == "cloud_pct_raw"), None)
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0


def _values(p):
    ev = {e.get("metric"): e for e in p.get("evidence") or []}
    out = []
    for metric, name, unit, step, _src in VALUE_FIELDS:
        e = ev.get(metric)
        if not e or not isinstance(e.get("value"), (int, float)) or isinstance(e.get("value"), bool):
            continue
        v = e["value"]
        say = [f"{num(v)} {unit}"]
        if metric == "ridge_visibility":
            say.append(f"約{round_to(v / 1000, 1)} km")
        elif step:
            r = round_to(v, step)
            if r != num(v):
                say.append(f"約{r} {unit}")
        if metric == "cloud_pct" and _cloud_clear(p):        # 生の雲量が 0 %: 補正後の数字を書かず、言葉で書く(利用者の決定 2026-11-25)
            say = [CLOUD_CLEAR_SAY]
        item = {"key": metric, "name": name, "value": v, "unit": unit, "say": say}
        if metric == "day_peak_wind_ms" and isinstance((ev.get("day_peak_wind_hour") or {}).get("value"), int):
            h = ev["day_peak_wind_hour"]["value"]
            item["hour"] = h
            item["say"] = list(dict.fromkeys(item["say"] + [f"{h}時", f"{h:02d}時"]))
        out.append(item)
    return out


HAZARD_NOTE = "危険信号は、点数とは別に出る警告です。"      # 山ごとの危険信号の文には付けず、答えに 1 回入れる(verify が置く)


def _hazard_line(f):
    vals = {v["key"]: v for v in f["values"]}
    parts = []
    for h in f["hazards"]:
        if h["kind"] is None:
            continue
        if h["kind"] == "wind" and "day_peak_wind_ms" in vals:
            hr = vals["day_peak_wind_ms"].get("hour")
            parts.append(f"強風{h['level']}({str(hr) + '時に' if hr is not None else ''}{num(vals['day_peak_wind_ms']['value'])} m/s)")
        elif h["kind"] == "cold" and "chill" in vals:
            parts.append(f"低体温症{h['level']}(体感 {num(vals['chill']['value'])}℃)")
        else:
            parts.append(f"{h['label']}{h['level']}")
    head = f"{f['label']}の{f['name']}は"
    if parts:
        return f"{head}、危険信号が出ています: {'・'.join(parts)}。"
    lv = f["hazards"][0]["level"]
    return f"{head}、危険信号({lv}。種類は今回の予報に含まれていません)が出ています。"


def _skip_line(frame):
    """見送りの枠の山(1 日ぶん。枠の並びのまま)→ まとめの文。危険信号の中身(種類と段階の組)が同じ山どうしをまとめる。数字は入れない。"""
    groups = {}
    for f in frame:
        key = "・".join(h["level"] if h["kind"] is None else f"{h['label']}{h['level']}" for h in f["hazards"])
        groups.setdefault(key, []).append(f["name"])
    return f"{frame[0]['label']}は、" + "、".join(f"{'・'.join(names)}に{hz}" for hz, names in groups.items()) + "の危険信号が出ています。"


def ridge_wind(f):
    """その山・その日の稜線風速(m/s)。値が無ければ None(点数だけの山など)。"""
    return next((v["value"] for v in f.get("values") or [] if v["key"] == "ridge_wind_ms"), None)


def shown_score(f):
    """表示の桁(小数 1 桁)の点数。並び・順位・同点はこの値で決める(ヤマビヨリの report_data.py の shown_score と同じ round。
    利用者の決定 9・2026-11-30)。資料・答えに書く点数の値は棚の値のまま。"""
    return round(f["score"], 1)


def main_key(f):
    """主役の枠の並び: 点数(表示の桁 shown_score)の高い順 → 危険信号の軽い順(なし → 注意。同じ段階なら数の少ない順)→ 稜線風速の弱い順(値の無い山は最後)
    → 直線距離の近い順 → 山の ID の順。稜線の風まではヤマビヨリの並び(report_data.py の rank_key)にそろえる(利用者の決定 2026-11-30)。"""
    wind = ridge_wind(f)
    s = f.get("band_top")                          # 点数では差がつかない組の山は、組の 1 位の点数で並べる(2026-12-07 第4部。frame_band_points)
    return (-(s if s is not None else shown_score(f)), LEVEL_RANK.get(f["hazard_level"], 0), len(f["hazards"]),
            wind is None, 0.0 if wind is None else wind, f["distance_km"], f["mountain_id"])


def skip_key(f):
    """見送りの枠の並び: 危険の段階の重い順(危険 → 警戒。山のいちばん重い段階で比べ、同じならその段階の危険信号の数の多い順)
    → 点数の高い順 → 直線距離の近い順 → 山の ID の順。控えの文の見送りの並びも同じ。"""
    worst = LEVEL_RANK.get(f["hazard_level"], 0)
    n = sum(1 for h in f["hazards"] if LEVEL_RANK.get(h["level"], 0) == worst)
    return (-worst, -n, -f["score"], f["distance_km"], f["mountain_id"])


def _fact(p, mtn, origin, data_day, c, *, named, selected_by=None):
    d = date.fromisoformat(p["time_window"]["start"][:10])
    sc = p["suitability"]["score"]
    km = distance_km(origin["lat"], origin["lon"], mtn["lat"], mtn["lon"])
    score_only = not p.get("evidence")
    hz = _hazards(p)
    worst = max((LEVEL_RANK.get(h["level"], 0) for h in hz), default=0)
    lead = (d - data_day).days if data_day else None
    ng = []
    if sc["value"] < GO_THRESHOLD:
        ng.append("below_threshold")
    if any(h["level"] in HAZARD_HARD or h["level"] == "警戒以上" for h in hz):
        ng.append("hazard_hard")
    if score_only and "below_threshold" not in ng:
        ng.append("score_only")
    f = {"id": None, "kind": "mountain_day", "mountain_id": mtn["id"], "name": mtn["name"], "elevation_m": mtn["elevation_m"],
         "lat": mtn["lat"], "lon": mtn["lon"],                     # 答えの地図に置くため(2026-12-07。棚の山の一覧の値のまま)
         "region": mtn.get("region"), "access": mtn.get("access"), "date": d.isoformat(), "weekday": WEEKDAY_JA[d.weekday()],
         "label": md_label(d), "score": sc["value"], "threshold": GO_THRESHOLD,
         "rank": None, "rank_ties": None,
         "detail_level": "score_only" if score_only else "full", "hazards": hz,
         "hazard_level": {0: None, 1: "注意", 2: "警戒", 3: "危険"}[worst], "main_ok": not ng, "main_ng": ng,
         "distance_km": round(km, 1), "distance_say": distance_say(km, c), "lead_days": lead,
         "reliable": lead is not None and lead <= RELIABLE_UP_TO_DAYS, "named": named, "selected_by": selected_by,
         "cloud_clear": not score_only and _cloud_clear(p), "values": [] if score_only else _values(p)}
    say = [mtn["name"], f"{num(sc['value'])}点", f"基準の{num(GO_THRESHOLD)}点", f"{num(GO_THRESHOLD)}点",
           f"標高{num(mtn['elevation_m'])}m", f"{num(mtn['elevation_m'])}m", f["distance_say"], f["distance_say"].replace("直線で", "")]
    r = round_to(sc["value"], 1)
    if r != num(sc["value"]):
        say.append(f"約{r}点")
    if _base_name(mtn["name"]) != mtn["name"]:
        say.append(_base_name(mtn["name"]))
    if lead is not None:
        say.append(f"{lead}日先")
    say += day_says(d)
    for h in hz:
        say += [f"{h['label']}{h['level']}", f"{h['label']}:{h['level']}", f"{h['label']}の{h['level']}"]
    for v in f["values"]:
        say += v["say"]
    f["say"] = list(dict.fromkeys(say))
    return f


def rank_say(f):
    """その日の順位の書いてよい表記。同点があるときは、同点があると分かる形だけ。"""
    if not f["rank"]:
        return []
    if f["rank_ties"] > 1:
        return [f"{f['rank']}位(同点 {f['rank_ties']} 座)"]
    return [f"{f['rank']}位", f"{f['rank']}番目"]


def _set_ranks(above, band=0):
    """基準点以上の山(その日の全部)に、その日の順位 rank(同点は同じ順位)と、その順位の山の数 rank_ties を付け、main_key の順に並べる。
    band(frame_band_points。2026-12-07 第4部)が 0 より大きいとき、その日の 1 位の点数(表示の桁)から band 以内の山に band_top(1 位の点数)を付ける
    (main_key が組の中を点数で並べない)。順位 rank はヤマビヨリの順位のまま(変えない)。"""
    top = max((shown_score(f) for f in above), default=None)
    for f in above:
        f.pop("band_top", None)
        if band and band > 0 and top - shown_score(f) <= band + 1e-9:
            f["band_top"] = top                    # 組の外の山・band が 0 の資料には、この項目を入れない
    above.sort(key=main_key)
    for f in above:
        f["rank"] = 1 + sum(1 for g in above if shown_score(g) > shown_score(f))
        f["rank_ties"] = sum(1 for g in above if shown_score(g) == shown_score(f))
        f["say"] = list(dict.fromkeys(f["say"] + rank_say(f)))


def _comparisons(facts, origin):
    """日ごとに、主役の枠の山の中で「比べた結果」の事実を作る(稜線の風がいちばん弱い山・出発地からいちばん近い山だけ。仮置き)。
    枠の山が 2 座に満たない日、値のない山がある日、いちばんの山が 2 つ以上ある日は作らない(言い切れないため)。"""
    out = []
    for d in sorted({f["date"] for f in facts}):
        frame = [f for f in facts if f["date"] == d and f["selected_by"] == "top"]
        if len(frame) < 2:
            continue
        winds = {f["id"]: next((v["value"] for v in f["values"] if v["key"] == "ridge_wind_ms"), None) for f in frame}
        near = {f["id"]: f["distance_km"] for f in frame}
        kinds = (("ridge_wind_min", winds, ["おすすめの候補の中で稜線の風がいちばん弱い"]),
                 ("nearest", near, [f"おすすめの候補の中で{origin['name']}からいちばん近い", "おすすめの候補の中で出発地からいちばん近い"]))
        for kind, vals, say in kinds:
            if any(v is None for v in vals.values()):
                continue
            best = [f for f in frame if vals[f["id"]] == min(vals.values())]
            if len(best) != 1:
                continue
            f = best[0]
            out.append({"id": f"C{len(out) + 1}", "kind": kind, "date": d, "label": f["label"], "fact": f["id"],
                        "mountain_id": f["mountain_id"], "name": f["name"], "among": [x["id"] for x in frame], "say": say})
    return out


def _named_gaps(facts, c, start):
    """日ごとに、名指しの山の組(2 座ずつ)の、行動時間帯のピークの風速の差の事実を作る。値のない山がある組は作らない。
    差が config.yaml の small_wind_diff_ms(仮の値)以下の組だけ「差はわずか」と書いてよい。"""
    limit = Decimal(str(c["concierge"]["brief"]["small_wind_diff_ms"]))
    out = []
    for d in sorted({f["date"] for f in facts if f["named"]}):
        fs = [f for f in facts if f["date"] == d and f["named"]]
        winds = [(f, next((v["value"] for v in f["values"] if v["key"] == "day_peak_wind_ms"), None)) for f in fs]
        winds = [(f, v) for f, v in winds if v is not None]
        for i, (a, va) in enumerate(winds):
            for b, vb in winds[i + 1:]:
                diff = abs(Decimal(str(va)) - Decimal(str(vb)))
                small = diff <= limit
                wind_level = {x["kind"]: x["level"] for x in a["hazards"]}.get("wind"), {x["kind"]: x["level"] for x in b["hazards"]}.get("wind")
                out.append({"id": f"C{start + len(out) + 1}", "kind": "peak_wind_gap", "date": d, "label": a["label"], "fact": a["id"],
                            "mountain_id": a["mountain_id"], "mountains": [a["mountain_id"], b["mountain_id"]],
                            "name": f"{a['name']}・{b['name']}", "among": [a["id"], b["id"]], "diff": float(diff), "small": small,
                            "hazard_differs": wind_level[0] != wind_level[1],
                            "say": [f"行動時間帯のピークの風速の差は {num(diff)} m/s"] + (["差はわずか"] if small else [])})
    return out


def _rank_notes(facts, start):
    """日ごとに、点数が 1 位の山(主役にできる山。同点なら全部)より順位が下の、主役にできる山の事実 [C…](kind = rank_note。2026-11-29)。
    1 位の山を 1 番目の案にしないときは、この印を付けて、先に挙げる理由を 1 文で書く(理由は危険信号と風の数字だけ。数字は山の事実の印で照らす)。
    その日の 1 位がどれも主役にできない山(危険信号が警戒以上)なら作らない。"""
    out = []
    for d in sorted({f["date"] for f in facts}):
        mains = [f for f in facts if f["date"] == d and f["main_ok"] and f["rank"]]
        tops = [f for f in mains if f["rank"] == 1]
        if not tops:
            continue
        names = "・".join(t["name"] for t in tops)
        for f in mains:
            if f["rank"] == 1:
                continue
            say = list(dict.fromkeys([f"点数は{t['name']}のほうが高い" for t in tops] + [f"点数は{names}のほうが高い"]))
            out.append({"id": f"C{start + len(out) + 1}", "kind": "rank_note", "date": d, "label": f["label"], "fact": f["id"],
                        "mountain_id": f["mountain_id"], "mountains": [t["mountain_id"] for t in tops], "name": f["name"],
                        "among": [t["id"] for t in tops], "say": say})
    return out


def _rank_note_nature(notes, nd):
    """3-8: 点数が 1 位でない山の「点数が 1 位の山との違い」に、その山の名所(mountain_site_ref が同じ)の、対象の日の生きものの事実 [E…] を足す。
    理由として書けるのは、資料にその事実があるときだけ(無ければ項目を足さない。生きものを使わない資料は変わらない)。"""
    if not nd or not nd.get("available"):
        return
    for x in notes:
        hit = [f["id"] for f in nd["facts"] if f.get("mountain_site_ref") == f"yamabiyori:{x['mountain_id']}" and x["date"] in (f.get("dates") or [])]
        if hit:
            x["nature"] = hit


def _hazard_count(d, above, skip_frame):
    """その日の、基準点以上で危険信号が「警戒」「危険」の山の件数(山のいちばん重い段階で数える)。見送りの枠の山も枠の外の山も数えた全体 all と、枠の外だけの outside。
    書いてよい言い方は全体の件数だけ(枠の外の件数は書き手が見るだけ。答えに挙げた山の数は枠の数と同じとは限らないため)。"""
    def count(fs):
        w = sum(1 for f in fs if f["hazard_level"] == "警戒")
        g = sum(1 for f in fs if f["hazard_level"] == "危険")
        return {"total": w + g, "warning": w, "danger": g}
    hard = [f for f in above if "hazard_hard" in f["main_ng"]]
    inside = {f["mountain_id"] for f in skip_frame}
    a, out = count(hard), count([f for f in hard if f["mountain_id"] not in inside])
    return {"id": None, "kind": "hazard_count", "date": d.isoformat(), "label": md_label(d), "weekday": WEEKDAY_JA[d.weekday()],
            "above": len(above), "all": a, "outside": out,
            "say": [f"危険信号が警戒以上の山は {a['total']} 座", f"このうち危険は {a['danger']} 座", f"危険信号が危険の山は {a['danger']} 座",
                    f"危険信号が警戒の山は {a['warning']} 座", f"基準の{num(GO_THRESHOLD)}点以上の山は {len(above)} 座"]}


WINTER_VEHICLE = ("バス/車", "ロープウェイ/ゴンドラ")      # 乗り物で上がる山(棚の山の一覧の access。冬の文を付ける山。2026-12-07 夜 第1部)
WINTER_RULE = ("冬の通行止め(2026-12-07 夜): 資料の「冬の通行止め」で外した場所は、どこにも書かない(すすめない)。外したことは、その決まった文 [L…] を写して 1 行で書いてよい。"
               "決まった文の「対象」にある事実の印を 1 つでも使ったら、その決まった文を答えに 1 回写す(一部だけ・分からない・冬の道路の文)。verify が照らす。")


def _name_forms(name):
    """山の名前の書き方(「乗鞍岳(剣ヶ峰)」→ 乗鞍岳(剣ヶ峰)・乗鞍岳)。冬の通行止めで外した山を verify が見つけるため。"""
    return list(dict.fromkeys([name, name.split("(")[0]]))


def _load_cards(fact_mids):
    out = []
    d = cards_dir()
    if not d.is_dir():
        return out
    for p in sorted(d.glob("*.yaml")):
        try:
            k = yaml.safe_load(p.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError):
            continue
        if not isinstance(k, dict) or not all(k.get(x) for x in ("id", "targets", "text", "source", "checked")):
            continue
        mids = set((k.get("targets") or {}).get("mountains") or [])
        if mids & fact_mids:
            out.append({"card_id": str(k["id"]), "mountains": sorted(mids & fact_mids), "kinds": (k["targets"].get("kinds") or []),
                        "text": str(k["text"]).strip(), "source": {"name": k["source"].get("name"), "url": k["source"].get("url")},
                        "checked": str(k["checked"]), "say": [str(x) for x in (k.get("say") or [])]})
    out.sort(key=lambda x: x["card_id"])
    return out


def time_line(e, age, star=None):
    """結論のすぐあとに置く、予報の時点の 1 行(古さつき。2026-11-29)。star(星の部分。古くないときだけ)を渡すと、星の時点も 1 行に入れる。
    同じ日で古さの言い方も同じなら「山と星の予報は、11月28日(土) 11:12・11:18 時点(約12時間前)のものです。」。時刻は丸めない。"""
    if not star:
        return f"山の予報は {time_with_age(e, age)}のものです。"
    se = {"data_time": star["data_time"]}
    a, b = parse_iso(e["data_time"]).astimezone(JST), parse_iso(star["data_time"]).astimezone(JST)
    if a.date() == b.date() and age_say(age) == age_say(star["age_hours"]):
        tail = f"({age_say(age)})" if age_say(age) else ""
        return f"山と星の予報は、{md_label(a.date())} {a.hour}:{a.minute:02d}・{b.hour}:{b.minute:02d} 時点{tail}のものです。"
    return f"山の予報は {time_with_age(e, age)}、星の予報は {time_with_age(se, star['age_hours'])}のものです。"


REFRESH = ("新しい予報にするには、GitHub の Actions → collect → Run workflow を実行してください"
           "(入力の書き方は docs/manual-collect.md にあります)。")      # 古い予報のときだけ(利用者の決定 2026-11-25)

STALE_RULES = [
    "予報が古い。答えの最初の文は、決まった文 data_time を一字一句そのまま写す(古さが入っている)。結論はその次に書く。",
    "予報が古いので、「おすすめします」「いちばんのおすすめ」のように言い切らない。「古い予報では、○○が候補です」の形で書く。「行くなら」を使うときも「候補」と書く。「おすすめの候補の中で」(比べた結果の言い方)は書いてよい。",
    "答えの最後に、決まった文 refresh(新しくする方法)を写す(そのあとに書いてよいのは attribution だけ)。",
    "古さは、data_time の文のほかに「丸1日以上前の予報」のように言ってよい(data_time の印 [L…] を付ける。日数は、資料の予報の古さ(時間)を 24 で割った数まで)。予報の時点は、data_time の文で必ず書く。",
]

CLOUD_RULES = [
    "「雲はほとんど無い予報」とある山(雲の印の付いた山)では、雲量の数字(%・割)を書かない。「雲はほとんど無い予報です」のように言葉で書く(事実の印 [Y…] を付ける)。「快晴」「雲ひとつない」と言い切らない。",
    "雲の印の付いた山どうしを比べるときは、「どちらも雲はほとんど無い予報で、差がつきません」と書ける(両方の山の [Y…] を付ける)。印の無い山には「雲はほとんど無い」と書かず、今までどおり雲量の数字を書く。",
]

RULES = [
    "答えの形: 結論(1〜2文。いちばんのおすすめと理由)→ 予報の時点の 1 行(data_time の [L…] をそのまま。古さが入っている)→ おすすめ(行くなら)3 つまで(理由は数字で。注意)→ 見送る山(まとめの文と件数。見送り・危険を聞かれたときと、すすめた山に危険信号があるときだけ)→ 危険信号の注記 → 分からないこと → 調べた座数とモデルの回(coverage・data_runs の [L…]。書くときの決まりに data_time を最初に置くとあるときは、coverage は data_time のあとでよい)→ 出典([L…] をそのまま)。分からないこと・調べた座数・モデルの回・出典は、答えの末尾の 1 つの段落にまとめる(空行で分けない。決まった文は 1 行に 1 つ。2026-12-01)。見送りを聞かれたら、見送る山を先に、「行くなら」をあとに書く。",
    "数字・日付・曜日・山の名前・危険信号を書いた文の終わりに、根拠の事実の印 [Y…] を付ける。書いてよい表記は事実の「書いてよい表記」だけ(自分で丸めない)。",
    "決まった文 [L…] は一字一句そのまま写し、終わりに印を付ける。[L…] の印は、その決まった文を写した所にだけ付ける(自分の文に付けない。2026-12-01)。",
    "天気の語(晴れ・雲・風・雨・雪・霧・見通し など)を書く文には、必ず事実の印を付ける。",
    "山の難しさ・装備・積雪や凍結・ルート・所要時間は書かない。聞かれたら「足りないもの」[G…] を使って、「この予報からは判断できません」の形で書く([G…] の印だけでは通らない)。資料の「聞かれたこと」で難しさ・装備が「なし」の質問では、その足りないもの(「山の難しさ・必要な装備…は、この予報からは判断できません。」)を写さない(2026-12-01 返事 5 イ)。",
    "本文で同じことを書いた足りないもの(「日曜は基準の70点に届く山がありません」と書いたあとの「…基準の 70 点以上の山がありませんでした。」)は、末尾で繰り返さない(2026-12-01 返事 5 イ)。",
    "「いちばん」「最も」などで風・距離・点数を比べる文は、比べた結果 [C…] か、順位が 1 位の事実だけで書く。[C…] は「候補の中で」と書き、その山の事実の印 [Y…] も付ける。ほかの比べ方はしない(数字だけを書く)。",
    "「どれも」「全部」「すべて」「どの山も」と危険信号を 1 文に書かない(山の名前を並べて「A・B・C は、どれも強風危険」と書くのは、並べた山の全部に印を付け、全部に本当に当てはまるときだけよい)。日ごとの件数は、危険信号の件数 [N…] の「書いてよい言い方」で書く(資料に載っている山は枠の中だけなので、全部のことは件数でしか言えない)。",
    "「ほとんど」「大半」「半分以上」「多くの山」「ほかの山も」「高い山ほど」などの割合・ぼかした言い方と危険信号を 1 文に書かない。件数の文を写す。",
    "見送る山の危険信号は、日ごとの「見送りのまとめ」の決まった文を写して書く(続けて、件数の文)。山ごとの危険信号の文は、風速・体感の数字を書きたい山だけ。おすすめにした山の危険信号の文は、まとめの文があっても必ず要る。見送りのまとめと件数の文を書くのは、資料の「聞かれたこと」で見送り・危険が「あり」の質問と、すすめた山に危険信号があるときだけ(2026-12-01 返事 5 イ)。それ以外の答えでも、山を書く答えで、危険信号の件数に「警戒以上の山が多い日」とある日は、まとめの文は書かずに、その日の件数の文だけを日付を付けて書く(例「12月5日(土)は、危険信号が警戒以上の山は 41 座です。[N1]」)。",
    "危険信号の注記の決まった文は、verify が正しい位置(最後の危険信号の文・件数の文のあと。足りないものの文の前)に 1 回だけ置く。下書きに書かなくてよい(書いても 1 回に直る)。",
    "名指しの山どうしの差(資料の「名指しの山どうしの差」[C…])に「差はわずか」とあるときは、危険信号の有無が分かれていても「差はわずかです」と書ける(その [C…] と両方の山の [Y…] の印を付ける)。「差はわずか」は、この印があるときだけ書く。",
    "2 座以上を名指しで比べる答えでは、番号を付けるなら並べる山の全部に付ける(1 座だけに「1.」「①」を付けない)。",
    "同点のある順位は「1位(同点 5 座)」のように、同点があると分かる形で書く。同点が多い日は点数を理由にせず、点数では差がつかないことを言ってから、危険信号・稜線風速・体感温度の数字で選ぶ(差が小さければ小さいと言う。2026-12-01)。",
    "おすすめは事実の「主役にできる」山だけ。危険信号のある山をすすめるときは、その危険信号の決まった文を必ず入れる。",
    "最後の行に [おすすめ] と、すすめた事実の id(なければ「なし」)を書く。",
    "質問・提案(「〜しますか」「〜しましょうか」「?」)、内部の言葉、作業の説明、英語のメモを書かない。宿や山小屋の名前を書かない。",
    "同じ山の名前は、2 回目から短い名前(書いてよい表記にある、かっこの無い形。「天上山(カチカチ山)」→「天上山」)で書く。決まった文 [L…] の中の名前はそのまま写す。",
    "点数が 1 位の山を 1 番目の案にしないときは、資料の「点数が 1 位の山との違い」の印 [C…] と両方の山の [Y…] を付けて、先に挙げる理由を 1 文で、山の行とは別の行に書く(相手の山は点数つき)。理由は危険信号と風の数字だけ(例: 1位の陣馬山(88点)とは点数の差が小さいため、危険信号の出ていない天上山を先に挙げています)。星の質問で、1 位の山の近くに星の地点が無いことが理由なら、その足りないもの [G…] の文を続けて写す(山の点数と星の話は 1 文に書かない)。",
]
OUTSIDE_PLANS_RULE = ("何日先の文(lead_time・星の何日先の文 star_lead_time)・ECMWF だけの夜の文(star_regime)は、すべての案にかかる注意なので、案の番号の行の中・続きの行に置かない。"
                      "案を書き終えたあとに空行を入れ、1 回だけ書く(verify が止める。2026-11-30 夜)。")
RANK_NATURE_RULE = ("「点数が 1 位の山との違い」に「理由に書ける生きもの」があれば、その山の名所に生きものの事実があることも理由にできる"
                    "(理由の文と同じ行の、すぐ次の文に、その事実を [E…] の印つきで書く。生きものの印の文に点数は書かない。例: 点数は陣馬山のほうが高いのですが、大山を先に挙げます。[C…][Y…][Y…]大山には大山寺・大山阿夫利神社下社の紅葉の名所があります。[E…][Y…])。")
PLAN_LAYOUT_RULES = [                     # P1・P2(利用者の決定 2026-12-01)。星・生きもののある資料だけ(山だけの資料は変えない)
    "一日の流れの案は、番号の行に続けて、枠ごとに 1 行ずつ書く(番号の行「1. 朝〜日中は、○○です。…[Y…]」→ 次の行「日中は、○○の紅葉が…[E…]」→ 次の行「夜は、…[S…][Y…]」)。"
    "番号の 1 行に 2 つ以上の枠(山・生きもの・星)の文を続けない(verify が止める)。危険信号・晴れ間が終わる理由の決まった文は、その枠の行のすぐ次の行に 1 行で写す。",
    "別の日の提案・生きものが起点の案(山の無い日に街の名所をすすめるなど)も、番号の付いた案として書く(例: 「3. 日曜は、山を歩かずに街の紅葉を見る選び方もあります。」→ 次の行「日中は、三溪園(…)です。[E…]…」)。"
    "判断の 1 文(「日曜は山より街の紅葉がよさそうです。」)は、その案のすぐ前か、その案の番号の行に置く。"
    "決まった文 [L…]・足りないものの文 [G…] は 1 行にそのまま写し、同じ行に、ほかの印の文を続けない(verify が止める)。",
]


DIGEST_FORM = "答えの形(開いた質問のダイジェスト。2026-12-04):"
DAY_COMPARE_RULE = "日どうしの比べの決まった文 [{id}] は、山を書く答えに必ず 1 回そのまま写す。{where}(2026-12-07)。"
DAY_COMPARE_WHERE = ("結論の文のすぐあと(最初の段落の中)に置く",
                     "開いた質問の答えでは予報の時点の行(data_time)の次の行に置く。山のベストは、この文ですすめた日の山から並べてある")
WET_RULE = ("山をすすめる行(山の事実の印 [Y…] だけが付き、予報の数字を書いた行)では、雨天割合(活動時間)が {pct} % 以上の山(資料の「雨天割合を書く山」)は、"
            "その行に雨天割合の数字(書いてよい表記)を必ず書く{more}(2026-12-07)。")
WET_MORE = "。ベストの 1 行の予報の数字は、雨天割合を入れて 2 個まで"


def digest_wanted(ints, star_keys, asked_nature, named_specs, c):
    """開いた質問(ダイジェストで答える質問)か。引数だけで決める(棚・星・生きものの資料が使えるかでは変えない)。
    山の語と星の語があり、config の digest.open_nature_keys の生きものの語が全部あり、名指しの山が無いとき。"""
    dc = c["concierge"].get("digest") or {}
    if not dc.get("enabled", True):
        return False
    need = set(dc.get("open_nature_keys") or [])
    return bool(ints) and bool(star_keys) and need <= set(asked_nature) and not named_specs


def _round_robin(groups, n, key):
    """日(夜)ごとの並び(groups: [[事実…] …] を日の順)から、日をまたいで 1 件ずつ順に n 件まで。key が同じもの(同じ山・同じ地点)は 1 回だけ。"""
    out, seen, i = [], set(), 0
    while len(out) < n and any(i < len(g) for g in groups):
        for g in groups:
            if i < len(g) and len(out) < n and key(g[i]) not in seen:
                seen.add(key(g[i]))
                out.append(g[i])
        i += 1
    return out


def _wet_value(f):
    """その山・その日の雨天割合(活動時間)の値の項目(values の 1 つ)。無ければ None。"""
    return next((v for v in f.get("values") or [] if v["key"] == "precip_wet_pct"), None)


def wet_must(f, pct):
    """2026-12-07 第1部: 山をすすめる行に雨天割合の数字を必ず書く山か(雨天割合 pct % 以上。仮置き)。pct が None なら決まりなし。"""
    v = _wet_value(f)
    return pct is not None and v is not None and v["value"] >= pct


def _rain_range_say(vals):
    """主役の枠の雨天割合の値の項目のリスト → 「約26 %〜約30 %」(書いてよい表記の約の形を並べるだけ。自分で丸めない)。
    最小と最大の約の表記の数が同じなら 1 つ(大きいほうの表記)。"""
    lo, hi = min(vals, key=lambda v: v["value"]), max(vals, key=lambda v: v["value"])
    a, b = lo["say"][-1], hi["say"][-1]
    if round_to(lo["value"], 1) == round_to(hi["value"], 1):
        return b
    return f"{a}〜{b}"


def _day_compare(facts, counts_, all_by_day, days_in_forecast, c):
    """2026-12-07 第1部: 対象の日が 2 日以上の資料の、日どうしの比べ(事実)と決まった文。日が 2 日に満たなければ None。
    日ごとに: 基準点以上の座数・主役にできる山の数・主役の枠の山の雨天割合(活動時間)の最小と最大と中央値・危険信号が警戒以上の座数。
    決まった文はコードが作る(判定の値は config.yaml の concierge.brief.day_compare。仮置き):
      主役にできる山のある日が 1 日だけ → その日をすすめる / 雨天割合の中央値のいちばん低い日と次の日の差が rain_gap_points 以上 → 低い日をすすめる /
      どちらでもない → 大きな差はない。"""
    dc = (c["concierge"]["brief"].get("day_compare") or {})
    if not dc.get("enabled", True) or len(days_in_forecast) < 2:
        return None
    cnt = {n["date"]: n for n in counts_}
    rows = []
    for d in days_in_forecast:
        ds = d.isoformat()
        frame = [f for f in facts if f["date"] == ds and f["selected_by"] == "top" and f["main_ok"]]
        vals = [_wet_value(f) for f in frame]
        rain = None
        if frame and all(v is not None for v in vals):
            xs = sorted(v["value"] for v in vals)
            mid = len(xs) // 2
            med = xs[mid] if len(xs) % 2 else (xs[mid - 1] + xs[mid]) / 2
            lo, hi = min(vals, key=lambda v: v["value"]), max(vals, key=lambda v: v["value"])
            rain = {"min": lo["value"], "max": hi["value"], "median": round(med, 1), "say": _rain_range_say(vals)}
        n = cnt.get(ds)
        rows.append({"date": ds, "label": md_label(d), "above": n["above"] if n else 0, "mains": len(all_by_day.get(ds) or []),
                     "frame": len(frame), "rain": rain, "hazard_hard": n["all"]["total"] if n else 0})
    labs = [r["label"] for r in rows]
    ok = [r for r in rows if r["mains"] > 0]
    if not ok:
        return None                                   # どの日にもすすめられる山が無い(足りないもの・見送りの文で言う)
    verdict, lead, text = "even", None, None
    if len(ok) == 1:
        lead = ok[0]
        none = "・".join(r["label"] for r in rows if r is not lead)
        verdict = "only"
        text = dc["only"].format(lead=lead["label"], none=none)
    elif all(r["rain"] for r in ok):
        srt = sorted(ok, key=lambda r: r["rain"]["median"])
        if srt[1]["rain"]["median"] - srt[0]["rain"]["median"] >= dc["rain_gap_points"]:
            lead = srt[0]
            verdict = "rain"
            parts = "、".join(f"{r['label']}が {r['rain']['say']}" for r in rows if r["rain"])
            text = dc["rain"].format(lead=lead["label"], parts=parts)
    if text is None and len(ok) < len(rows) and dc.get("some_none"):      # すすめられる山が 0 座の日があれば「大きな差はありません」と書かない(2026-12-16)
        text = dc["some_none"].format(none="・".join(r["label"] for r in rows if r["mains"] == 0))
    if text is None:
        text = dc["even"].format(days="と".join(labs) if len(labs) == 2 else "・".join(labs))
    return {"days": rows, "verdict": verdict, "lead": lead["date"] if lead else None,
            "rain_gap_points": dc["rain_gap_points"], "text": text}


def star_digest_key(f):
    """星空のベストの clear_then_near の並び(2026-12-07 第2部): 晴れ間の長さ(1 時間単位に切り捨て)の長い順 → 出発地からの直線距離の近い順
    → 今までの並び(ST.site_key)。晴れ間の長さの無い地点は 0 時間。"""
    h = next((v["value"] for v in f["values"] if v["key"] == "clear_hours"), None) or 0
    return (-int(h), f["distance_km"], ST.site_key(f, f["distance_km"]))


def digest_star_picks(star, c):
    """星空のベスト(star_order が clear_then_near のとき。2026-12-07 第2部)。ST.finish の前に呼ぶ(id はまだ無い)。
    夜ごとの、条件を通った地点の全部(star["pool"])から、リフト要の地点を外し(skip_lift)、star_digest_key の並びで、
    夜をまたいで 1 件ずつ best_max 件まで。同じ地点と、選んだ地点から直線 dedup_km 以内の地点は飛ばす(夜が違っても)。
    資料に無い地点は selected_by digest で star["facts"] に足す(番号はあと)。→ 選んだ事実のリスト。night_rank のときは None(今までの選び方)。"""
    dc = c["concierge"]["digest"]
    if dc.get("star_order", "night_rank") != "clear_then_near":
        return None
    so = dc.get("star_clear_then_near") or {}
    groups = [sorted([f for f in star["pool"][ds] if f["main_ok"] and not (so.get("skip_lift", True) and f["requires_lift_access"])],
                     key=star_digest_key) for ds in sorted(star["pool"])]
    out, at, n = [], [0] * len(groups), dc["best_max"]

    def ok(f):
        return not any(x["site_id"] == f["site_id"] or distance_km(f["lat"], f["lon"], x["lat"], x["lon"]) <= so.get("dedup_km", 20) for x in out)
    while len(out) < n and any(at[k] < len(g) for k, g in enumerate(groups)):
        for k, g in enumerate(groups):
            while at[k] < len(g) and not ok(g[at[k]]):
                at[k] += 1
            if at[k] < len(g) and len(out) < n:
                out.append(g[at[k]])
                at[k] += 1
    have = {id(f) for f in star["facts"]}
    for f in out:
        if id(f) not in have:
            f["selected_by"] = "digest"
            star["facts"].append(f)
    return out


def _digest(facts, star_doc, plans, nature_doc, stale, c, lead=None, star_picks=None):
    """ダイジェストの答えに使う事実の id(資料の digest)。どれも資料の今の並びから選ぶだけ(コンシェルで点数を作らない)。
    山のベスト: 主役の枠(selected_by top。main_key の並び)から、日をまたいで 1 件ずつ(fallback.picks と同じ選び方。順位は日ごとにしか無いため)。
    星空のベスト: star_order が night_rank なら、夜ごとの星の地点の上位(selected_by top。ホシビヨリの順位 → その夜の中の順位 → 距離の並び)から、
    夜をまたいで 1 件ずつ。clear_then_near(2026-12-07 第2部)なら digest_star_picks で選んだもの(star_picks)。どちらも山とは独立に選ぶ。
    合わせるなら: 一日の流れの案のうち、朝〜日中の山と夜の星がそろう案(案の並びのまま。同じ山・同じ地点は 1 回)。
    花・紅葉・野鳥: 生きものが使えるときだけ、生きものが起点の候補(selected_by top)の並びのまま。"""
    dc = c["concierge"]["digest"]
    n = dc["best_max"]
    days = sorted({f["date"] for f in facts})
    if lead in days:                       # 2026-12-07 第1部: 日どうしの比べですすめた日の山から始める(ほかの日の順はそのまま)
        days = [lead] + [d for d in days if d != lead]
    mtn = _round_robin([[f for f in facts if f["date"] == d and f["selected_by"] == "top" and f["main_ok"]] for d in days], n, lambda f: f["mountain_id"])
    sfs = (star_doc or {}).get("facts") or []
    nights = sorted({f["date"] for f in sfs})
    stars = (star_picks if star_picks is not None else
             _round_robin([[f for f in sfs if f["date"] == d and f["selected_by"] == "top" and f["main_ok"]] for d in nights], n, lambda f: f["site_id"]))
    combos, used = [], set()
    for p in plans:
        fr = {x["kind"]: x["fact"] for x in p.get("frames") or []}
        if not (fr.get("mountain") and fr.get("stars")) or len(combos) >= dc["combo_max"]:
            continue
        if {fr["mountain"], fr["stars"]} & used:
            continue
        used |= {fr["mountain"], fr["stars"]}
        combos.append(p["id"])
    nat = []
    if nature_doc and nature_doc.get("available"):
        nat = [f["id"] for f in nature_doc["facts"] if f["selected_by"] == "top"][:n]
    return {"best_max": n, "combo_max": dc["combo_max"], "numbers_per_line": dc["numbers_per_line"],
            "pick_rule": "per_day_round_robin", "star_order": "clear_then_near" if star_picks is not None else "night_rank",
            "heads": dict(dc["stale_heads"] if stale else dc["heads"]),
            "mountains": [f["id"] for f in mtn], "stars": [f["id"] for f in stars], "combos": combos, "nature": nat}


def digest_rules(dg, lines_out):
    """ダイジェストの答えの書くときの決まり(答えの形を、ダイジェストの形に替える)。"""
    h = dg["heads"]
    more, none = lines_out.get("digest_more"), lines_out.get("digest_no_combo")
    out = [
        f"{DIGEST_FORM} 結論の 1 文(印なしで、ダイジェストで答えること)→ 予報の時点の 1 行(data_time の [L…])→ 段の見出し「{h['mountains']}」の行 → 山を 1 件 1 行で "
        f"{dg['best_max']} 件まで → 見出し「{h['stars']}」の行 → 星の地点を 1 件 1 行で {dg['best_max']} 件まで → 見出し「{h['combos']}」の行 → 一日の流れの案を {dg['combo_max']} 件まで"
        + (f"(そろう案が無いときは、見出しの次の行に決まった文 [{none['id']}] を写す)" if none else "")
        + (f" → 生きものの見出し「{h['nature']}」の行 → 名所を 1 件 1 行で {dg['best_max']} 件まで" if dg["nature"] else "")
        + f" → 決まった文 [{more['id']}](気になるものを聞いてもらう 1 行)→ 先の予報・ECMWF の夜などの決まった文 → 注記 → 分からないこと〜出典(末尾の 1 つの段落。今までどおり)。"
        "見出しは、その文字列だけを 1 行に書く(前後に記号を付けない)。",
        f"「{h['mountains']}」に書けるのは、資料のダイジェストの山({'・'.join(dg['mountains']) or 'なし'})だけ。1 件 1 行: 日・山の名前・理由を短く(予報の数字は "
        f"{dg['numbers_per_line']} 個まで。点数・順位は数えない)・危険信号があればその語。危険信号のある山をすすめたら、その危険信号の決まった文を次の行に写す(今までどおり)。",
        f"「{h['stars']}」に書けるのは、資料のダイジェストの星の地点({'・'.join(dg['stars']) or 'なし'})だけ。山とは独立に選んである(山の近くでなくてよい)。"
        "1 件 1 行: 夜(「6日(土)の夜」)・地点の名前・理由を短く(晴れ間の時間帯か月の無い時間帯)。出発地からの直線距離(「直線で約45km」。その地点の書いてよい表記)も書いてよい。すすめた地点の晴れ間が終わる理由の決まった文は、次の行に写す(今までどおり)。暗さ(光害)の値は資料に無いので書かない。",
        f"「{h['combos']}」に書けるのは、資料のダイジェストの案({'・'.join(dg['combos']) or 'なし'})だけ。番号を付け、今までの一日の流れの案の書き方(枠ごとに 1 行)で書く。",
        "ダイジェストには詳しい話を書かない: 夜に見られる星や惑星(見どころ [H…]・流星群 [M…])・時間ごとの雲や風・展望は書かない。聞かれたら、山や地点の名前の質問として答える。",
    ]
    if dg["nature"]:
        out.append(f"「{h['nature']}」に書けるのは、資料のダイジェストの名所({'・'.join(dg['nature'])})だけ。1 件 1 行で、今までの生きものの書き方(時点と発信元・見込み)で書く。")
    return out


def _max_chars(c, digest):
    """答えの字数の上限。ダイジェストの答え(開いた質問)だけ concierge.digest.max_chars(利用者の決定 2。2026-12-07 夜 第3部)、ほかは answer.max_chars。"""
    if digest is not None:
        v = ((c.get("concierge") or {}).get("digest") or {}).get("max_chars")
        if v:
            return v
    return c["answer"]["max_chars"]


def _rule_after_picks(rules, rule):
    """2026-12-07 第1部の決まりを、山の決まり(RULES)の終わりのすぐあとに入れる(RULES・星・生きものの決まりの並びを変えない)。
    RULES の終わりが無ければ(名指しの山の決まりに替えた資料)、「最後の行に [おすすめ]…」の決まりのあと。どちらも無ければいちばんあと。"""
    k = next((i + 1 for i, r in enumerate(rules) if r == RULES[-1]), None)
    if k is None:
        k = next((i + 1 for i, r in enumerate(rules) if r.startswith("最後の行に [おすすめ]")), len(rules))
    while k < len(rules) and rules[k].startswith(("山をすすめる行(", "日どうしの比べの決まった文")):
        k += 1
    rules.insert(k, rule)


def _rules(named):
    """書くときの決まり。山を名指しした質問では、答えの形と、見送りのまとめの文の決まりを、名指しの決まりに替える。"""
    if not named:
        return RULES
    from .named import RULES as NAMED
    return NAMED + [r for r in RULES if not r.startswith(("答えの形:", "見送る山の危険信号は、"))]


def _nature_plans(nd, nat, plans, facts, star_doc, coords, ints, star_asked, c, n_lines):
    """生きもの(段階 4)を案に入れる → (案のリスト, 資料の nature, 生きものの出典の決まった文 or None)。
    山が起点の案: その山の名所(mountain_site_ref が同じ)か、山から直線 combo.near_km 以内の候補を 1 つ。星が起点の案: 星の地点から combo.near_km 以内。
    生きものが起点の案: 対象の日ごとに上位 nature.top_per_day 件(山・星の語もあれば、その日の山・星の案のあと)。並べる軸は時刻で、点数・順位は比べない。"""
    if not nd["available"]:
        return plans, {"available": False, "problem": nd["problem"], **({"origin_call": nd["origin_call"]} if nd.get("origin_call") else {})}, None
    byid = {f["id"]: f for f in facts} | {s["id"]: s for s in (star_doc or {}).get("facts", [])}
    days = set(nd["days"])
    used = []

    def use(f, by):
        if f["selected_by"] is None:
            f["selected_by"] = by
            used.append(f)
        return f
    out = []
    for p in plans:
        p = dict(p, adds=list(p["adds"]))
        if "frames" not in p:
            p["frames"] = ST._frames(p["main"]["fact"] if p["main"]["kind"] == "mountain" else None, None)
        hit = None
        if p["date"] in days and p["main"]["kind"] == "mountain":
            y = byid[p["main"]["fact"]]
            lat, lon = coords.get(y["mountain_id"], (None, None))
            hit = NT.for_mountain(nd, y["mountain_id"], lat, lon, sys.modules[__name__], c)
        elif p["date"] in days and p["main"]["kind"] == "stars":
            ym = next((byid[a["fact"]] for a in p["adds"] if a.get("kind") == "mountain" and a.get("fact") in byid), None)
            hit = NT.for_star(nd, byid[p["main"]["fact"]], sys.modules[__name__], c, ym["mountain_id"] if ym else None)
        if hit:
            f, km, how = hit
            use(f, "near_" + p["main"]["kind"])
            p["adds"].append({"kind": "nature", "fact": f, "distance_km": None if km is None else round(km, 1), "by": how})
            p["frames"] = [dict(x, fact=f) if x["slot"] == "day_nature" else x for x in p["frames"]]
        out.append(p)
    first = not ints and not star_asked                    # 生きものの語だけの質問: 生きものが起点の案を先に
    top = nd["_nc"]["top_species_question" if nd.get("asked_species") else "top_per_day"]      # 花・鳥の種類を名指しした質問だけ上限を広げる(2026-12-17)
    starts = []
    by_sub = {}
    no_name = no_record = 0
    for f in nd["pool"]:                                   # 対象が 2 つ以上のときは、対象ごとに順に 1 件ずつ(紅葉・花・野鳥 …)
        if f["subject"] == "flowers" and not f["flower_names"]:
            no_name += 1                                   # 3-3: 花の名前が資料に無い花の候補は、生きものが起点の案にしない(山・星に添えるのは残す)
            continue
        if f["subject"] == "birds" and not f.get("bird_records"):
            no_record += 1                                 # A(2026-11-30 夜): 観察の記録の無い野鳥の候補も同じ(例年の時期の事実だけの候補も含む)
            continue
        by_sub.setdefault(f["subject"], []).append(f)
    nd["not_start"] = ({"no_flower_name": no_name} if no_name else {}) | ({"no_bird_record": no_record} if no_record else {})
    picked, i = [], 0
    while len(picked) < top and any(i < len(v) for v in by_sub.values()):
        picked += [v[i] for v in by_sub.values() if i < len(v)][:top - len(picked)]
        i += 1
    for ds in sorted(days):
        for f in picked:
            use(f, "top")
            starts.append({"date": ds, "main": {"kind": "nature", "fact": f}, "adds": [],
                           "frames": [{"slot": s, "label": lab, "kind": k, "fact": f if s == "day_nature" else None} for s, lab, k in ST.FRAMES]})
    if first:                                              # 2026-12-16(仮置き): 生きものだけの質問で、聞かれた種の名所は、案が作れなくても「例年は○月ごろ」と言えるように事実に残す
        for f in [f for f in nd["pool"] if (f.get("species_season") or f.get("basis") == "species" and f.get("season")) and f["selected_by"] is None][:max(0, top - len(used))]:
            use(f, "season")
        more = NT.more_places(nd, top, c) if nd.get("asked_species") else None      # 上限で落ちた名所(「ほかに」の 1 行。2026-12-17)
        if more:
            nd["more"] = more
    allp = out + starts
    allp.sort(key=lambda p: (p["date"], (p["main"]["kind"] != "nature") if first else (p["main"]["kind"] == "nature")))
    nd["facts"] = sorted(used, key=lambda f: nd["pool"].index(f))
    for i, f in enumerate(nd["facts"], 1):
        f["id"] = f"E{i:03d}"
    if nd.get("no_record"):                                # 今年の記録が無い名指しの場所から、直線 combo.near_km 以内の名所(「近くでは」と書けるもの。2026-12-17)
        home = [f for f in nd["pool"] if f["name"] in nd["no_record"]]
        nd["no_record_near"] = [f["id"] for f in nd["facts"] if f not in home and any(NT._near(f, h["lat"], h["lon"], sys.modules[__name__], c["combo"]["near_km"]) is not None for h in home)]
    nd["flowers"] = NT.flowers_for(nd, nat, facts, c)
    for i, w in enumerate(nd["flowers"], 1):
        w["id"] = f"W{i:03d}"
    for p in allp:
        w = [x for x in nd["flowers"] if p["main"]["kind"] == "mountain" and x["fact"] == p["main"]["fact"]]
        p["adds"] += [{"kind": "flowers", "fact": x["id"]} for x in w]
    nd["cards"] = NT.cards_for(nd, [f["name"] for f in facts if f.get("kind") == "mountain_day"], c)
    for i, k in enumerate(nd["cards"], 1):
        k["id"] = f"R{i:03d}"
    final = []
    for i, p in enumerate(allp, 1):
        p = dict(p, id=f"P{i}")
        if isinstance(p["main"]["fact"], dict):
            p["main"] = {"kind": "nature", "fact": p["main"]["fact"]["id"]}
        p["adds"] = [dict(a, fact=a["fact"]["id"]) if isinstance(a["fact"], dict) else a for a in p["adds"]]
        p["frames"] = [dict(x, fact=x["fact"]["id"]) if isinstance(x["fact"], dict) else x for x in p["frames"]]
        final.append({"id": p["id"], "date": p["date"], "main": p["main"], "adds": p["adds"], "frames": p["frames"]})
    doc = {k: v for k, v in nd.items() if k not in ("pool", "_nc", "_mnames")}
    doc["map_pool"], nmap = NT.map_pool(nd)                # 地図の小さいマークだけに使う候補(答えに書ける事実ではない。2026-12-16)
    doc["counts"] = {"pool": len(nd["pool"]), "used": len(nd["facts"]), "excluded": nd["excluded"], "map_pool": nmap}
    line = NT.attribution(nd) if (nd["facts"] or nd["flowers"]) else None
    return final, doc, line


def _star_far(star, far, c):
    """星の何日先の文に入れる夜 → [(日付, 何日先)]。資料に入った星の地点の夜のうち、星の予報の時点の日から数えて
    concierge.stars.lead_time_after_days(仮の値)より先の夜。山の何日先の文(far)に入った日は除く(同じ日を 2 回言わない)。"""
    after = (c["concierge"]["stars"] or {}).get("lead_time_after_days")
    dt = parse_iso(star.get("data_time"))
    if after is None or dt is None:
        return []
    day0 = dt.astimezone(JST).date()
    out = []
    for ds in sorted({f["date"] for f in star["facts"]} - set(far)):
        n = (date.fromisoformat(ds) - day0).days
        if n > after:
            out.append((ds, n))
    return out


def build(*, question, when, region=None, interest=None, origin=None, mountains=None, now, base, nature=None, point=None):
    """→ 資料の dict(id つき)。nature: イキモノビヨリの資料を読んだもの(concierge.nature の fetch / load_sample の戻り値)。
    None なら生きものを使わない(段階 3 までと 1 バイトも同じ資料)。生きものの興味の語が無ければ、渡しても使わない。
    point: 登録外の場所(concierge.livepoint.prepare の戻り値。2026-12-04)。渡すと、棚の代わりにその場所だけの「1 座の棚」で、
    その場所を名指しした答えの資料を作る(星・生きものは使わない)。None なら今までと 1 バイトも同じ資料。"""
    c = config()
    bc = c["concierge"]["brief"]
    W = D.apply_today_cutoff(D.resolve(when, now.astimezone(JST).date()), now, (c["concierge"].get("dates") or {}).get("today_cutoff"))
    target = [date.fromisoformat(x["date"]) for x in W["days"]]
    star_target = ([date.fromisoformat(W["tonight"]["date"])] if W.get("tonight") else []) + target      # 今日を外したとき、今夜の星は候補にしてよい
    org, origin_unknown = resolve_origin(origin, c)
    ints, other_ints, unknown_ints = resolve_interests(interest, c)
    asked_nature = NT.keys_of(other_ints)                                     # 聞かれた生きものの語(開いた質問かを決める。2026-12-04)
    sh = S.load(base) if point is None else LP.virtual_shelf(point, now)            # 登録外の場所: 1 座だけの棚(2026-12-04)
    star_keys = [k for k in other_ints if k in ST.INTERESTS]                  # 星の興味の語(あるときだけ星の棚を読む)
    other_ints = [k for k in other_ints if k not in ST.INTERESTS]
    nat_keys = NT.keys_of(other_ints) if nature is not None else []          # 生きものの興味の語(段階 4。イキモノビヨリを読んだときだけ)
    other_ints = [k for k in other_ints if k not in nat_keys]
    ssh = S.load_stars(base) if star_keys and point is None else None          # 登録外の場所の夜空は、今回は取り直さない
    wcards = CL.load() if point is None else []                               # 冬の通行止めのカード(2026-12-07 夜 第1部。出典の欠けたカードは止める)
    wclosed = []                                                              # 外した地点(closed)
    star = (ST.build(ssh, star_target, org, now, c, sys.modules[__name__], star_keys, winter=(wcards, wclosed), climbing=SA.climbing(question, c))
            if ssh and ssh["ok"] else None)
    all_by_day, coords = {}, {}                                               # 日ごとの、その日の山の事実の全部(星の近くの山を探す)
    gaps, lines, facts = [], {}, []
    if when_notice(W):
        lines["when_notice"] = when_notice(W)
    excluded, counts_ = [], []
    examined = None                       # 調べた座数(警戒以上の山が多い日の境目に使う。2026-12-01 返事 5 イ)
    max_km = c["origin"]["max_straight_line_km"]

    def gap(kind, text, say=()):
        gaps.append({"id": None, "kind": kind, "text": text, "say": list(say)})

    shelf_info = {"available": sh["ok"], "problem": sh["problem"]}
    by_id_all = {x["id"]: x for x in (sh["mountains"] or {}).get("mountains", [])} if sh["ok"] else {}
    days_fc = []                                 # 予報のある対象の日(日どうしの比べ。2026-12-07 第1部)
    far, star_far = [], []                       # 山の何日先の文に入れた日 / 星の何日先の文に入れた夜(2026-12-01 返事 12 イ)
    named_specs = list(dict.fromkeys(mountains or [])) if point is None else [point["point"]["name"]]
    region_specs = list(dict.fromkeys(region or []))
    if sh["ok"]:
        e, m = sh["entry"], sh["manifest"]
        mlist = sh["mountains"]["mountains"]
        by_id = {x["id"]: x for x in mlist}
        regions = sorted({x["region"] for x in mlist if x.get("region")})
        regions_ok = [r for r in region_specs if r in regions]
        for r in region_specs:
            if r not in regions:
                gap("unknown_region", f"「{r}」という地域は、山の予報の地域({'・'.join(regions)})にありません。")
        dt = parse_iso(e.get("data_time"))
        data_day = dt.astimezone(JST).date() if dt else None
        age = S.age_hours(e, now)
        stale_h = c["collect"]["stale_after_hours"]
        stale = age is not None and age >= stale_h
        shelf_info.update(data_time=e.get("data_time"), status=e.get("status"), version=e.get("version"),
                          coverage=e.get("coverage"), model_runs=e.get("model_runs"), age_hours=age, stale=stale)
        lab = data_time_label(e)
        if stale:                                 # 古い予報: 今までどおり(最初の文。古さとモデルの回が入る。利用者の決定 2026-11-25)
            lines["data_time"] = (f"山の予報は {lab} 時点のもので、{int(age)} 時間前の古い予報です"
                                  f"({runs_text(e.get('model_runs'))})。")
        else:                                     # 結論のすぐあとの 1 行(時点と古さだけ)。モデルの回は data_runs(答えの末尾、出典の前)
            both = bool(star) and not star["stale"] and e.get("status") != "kept_previous"
            lines["data_time"] = time_line(e, age, star if both else None)
            lines["data_runs"] = runs_line("山の予報", e.get("model_runs"))
            if both and runs_line("", e.get("model_runs")) == runs_line("", star["model_runs"]):
                lines["data_runs"] = runs_line("山と星の予報", e.get("model_runs"))      # 山と星のモデルの回が同じなら 1 行に(返事の反映2 2026-11-29)
                star["lines"].pop("star_data_time")                                     # 星の時点は data_time、モデルの回は data_runs に入った
            elif both:                            # 星の時点もこの 1 行に入れたので、星の時点の文はモデルの回だけにする
                star["lines"]["star_data_time"] = runs_line("星の予報", star["model_runs"])
        if e.get("status") == "kept_previous":
            lines["data_time"] += "最新の取得がうまくいかなかったため、前の回の予報を使っています。"
        total, pool, fetched = coverage_counts(e)
        examined = fetched if fetched is not None else total
        if e.get("status") == "incomplete" or (pool is not None and fetched is not None and fetched < pool):
            lines["coverage"] = f"山は、ヤマビヨリの {total} 座のうち {fetched} 座だけを調べた予報です(調べられなかった山があります)。"
        elif fetched is not None and fetched == total and len({s for s in named_specs}) >= 2:      # 山を名指しで比べる質問で、全部そろっているとき(短く)
            lines["coverage"] = f"ヤマビヨリの {total} 座すべての予報がそろっています。"
        elif fetched is not None and fetched == total:      # 全部の山を調べたとき(「76 座のうち 76 座」と書かない。2026-11-29)
            lines["coverage"] = f"山は、ヤマビヨリの全{total}座を調べた予報です。"
        else:
            lines["coverage"] = f"山は、ヤマビヨリの {total} 座のうち {fetched} 座を調べた予報です。"
        if stale:
            lines["refresh"] = REFRESH
        lines["attribution"] = (f"気象データ: Weather data by Open-Meteo.com(CC BY 4.0)。元の予報は気象庁 MSM と ECMWF IFS で、"
                                f"ヤマビヨリ {e.get('version')} が山頂の標高に合わせて計算した値です。")
        props = sh["proposals"]["proposals"]
        by_day = {}
        for p in props:
            mid = ((p.get("place") or {}).get("site_ref") or "").replace("yamabiyori:", "")
            if mid not in by_id or not (p.get("suitability") or {}).get("score"):
                continue
            by_day.setdefault(p["time_window"]["start"][:10], {})[mid] = p
        # 名指しの山
        named = []
        for spec in named_specs:
            mt = find_mountain(spec, mlist)
            if mt is None:
                gap("named_not_in_list", f"「{spec}」は、ヤマビヨリの {len(mlist)} 座に入っていないため、山の予報がありません。",
                    [f"{len(mlist)}座"])
                continue
            km = distance_km(org["lat"], org["lon"], mt["lat"], mt["lon"])
            if mt["id"] in named:                                             # 同じ山を ID と名前で 2 回渡されたとき
                continue
            if km > max_km:
                gap("named_out_of_range", f"{mt['name']}は、出発地({org['name']})から直線 {max_km}km より遠いため、候補に入れていません。",
                    [f"{max_km}km", mt["name"]])
                continue
            named.append(mt["id"])
        no_day, days_fc = [], []
        for d in target:
            ds = d.isoformat()
            dayp = by_day.get(ds)
            if not dayp:
                no_day.append(d)
                continue
            days_fc.append(d)
            ex = {"out_of_range": 0, "region": 0, "no_forecast": 0, "below_threshold": 0, "score_only": 0,
                  "outside_top": 0, "outside_skip": 0}
            pool_ = []
            for mt in mlist:
                p = dayp.get(mt["id"])
                if p is None:
                    ex["no_forecast"] += 1
                    continue
                if distance_km(org["lat"], org["lon"], mt["lat"], mt["lon"]) > max_km:
                    ex["out_of_range"] += 1
                    continue
                if regions_ok and mt.get("region") not in regions_ok:
                    ex["region"] += 1
                    continue
                wdec, wk, wpl = CL.lookup(wcards, "mountain", mt["id"], d, c)
                if wdec == "closed":                  # 冬の通行止めで行けない山: どこにも出さない(2026-12-07 夜 第1部)
                    ex["winter_closed"] = ex.get("winter_closed", 0) + 1
                    wclosed.append({"type": "mountain", "id": mt["id"], "name": mt["name"], "forms": _name_forms(mt["name"]), "date": d,
                                    "candidate": (p["suitability"]["score"] or {}).get("value", 0) >= GO_THRESHOLD, "card": wk, "place": wpl})
                    continue
                pool_.append((mt, p))
            all_facts = [_fact(p, mt, org, data_day, c, named=mt["id"] in named) for mt, p in pool_]
            above = [f for f in all_facts if f["score"] >= GO_THRESHOLD]
            _set_ranks(above, bc.get("frame_band_points") or 0)                  # main_key の順に並ぶ(点数では差がつかない組は 2026-12-07 第4部)
            ex["below_threshold"] = len(pool_) - len(above)
            mains_ = [f for f in above if f["main_ok"]]
            all_by_day[ds] = mains_
            hard = sorted([f for f in above if "hazard_hard" in f["main_ng"]], key=skip_key)
            ex["score_only"] = len(above) - len(mains_) - len(hard)
            top, skip = mains_[:bc["top_per_day"]], hard[:bc["skip_per_day"]]
            for f in top:
                f["selected_by"] = "top"
            for f in skip:
                f["selected_by"] = "skip"
            if above:
                counts_.append(_hazard_count(d, above, skip))
            day_facts = top + skip
            out_top, out_skip = mains_[len(top):], hard[len(skip):]
            ex["outside_top"], ex["outside_skip"] = len(out_top), len(out_skip)
            by_mid = {f["mountain_id"]: f for f in all_facts}
            picked = {f["mountain_id"] for f in day_facts}
            for mid in named:
                if mid in picked:
                    continue
                p = dayp.get(mid)
                if p is None:
                    gap("named_no_forecast", f"{md_label(d)}の{by_id[mid]['name']}の予報はありません。", day_says(d)[:1] + [by_id[mid]["name"]])
                    continue
                f = by_mid.get(mid) or _fact(p, by_id[mid], org, data_day, c, named=True)      # 地域の外の名指しの山は順位なし
                f["selected_by"] = "named"
                day_facts.append(f)
            facts += day_facts
            if not above:
                gap("no_mountain_above", f"{md_label(d)}は、基準の {num(GO_THRESHOLD)} 点以上の山がありませんでした。",
                    [md_label(d), f"{num(GO_THRESHOLD)}点"])
            excluded.append({"date": ds, "counts": ex,
                             "outside_top_names": [f["name"] for f in out_top if f["mountain_id"] not in named],
                             "outside_skip_names": [f["name"] for f in out_skip if f["mountain_id"] not in named]})
        if no_day:
            labs = "・".join(md_label(d) for d in no_day)
            gap("day_not_in_forecast", f"{labs}の山の予報は、今回の予報の範囲にありません。", [md_label(d) for d in no_day])
        far = sorted({f["date"] for f in facts if f["lead_days"] is not None and f["lead_days"] > RELIABLE_UP_TO_DAYS})
        if far:
            parts = "、".join(f"{md_label(date.fromisoformat(x))}は {(date.fromisoformat(x) - data_day).days} 日先" for x in far)
            lines["lead_time"] = (f"{parts}の予報です。ヤマビヨリが山頂の値として信用してよいとしているのは "
                                  f"{RELIABLE_UP_TO_DAYS} 日先までなので、傾向として読んでください。")
    else:
        gap("shelf_unavailable", "山の予報は今回使えませんでした。")
        for spec in named_specs:
            gap("named_no_forecast", f"「{spec}」の山の予報は今回使えませんでした。")
    if origin_unknown:
        gap("unknown_origin", f"出発地「{origin_unknown}」の場所が分からないため、{org['name']}からの直線距離で答えます。", [org["name"]])
    gap("no_safety_info", "山の難しさ・必要な装備・積雪や凍結・ルートの状態・所要時間は、この予報からは判断できません。")
    if star_keys and star is None:
        gap("interest_not_mountain", "星の予報は今回使えませんでした。")
    for ts in ST.not_examined_runs((star or {}).get("counts") or []):         # 続く夜は 1 行にまとめる(2026-12-16 本人の決定)
        gap("star_not_examined", ST.not_examined_text(ts), [t["label"] for t in ts])
    hl_gap_at = len(gaps)                  # 見どころの足りないもの(no_star_objects)の位置。見どころは案のあとに作り直すので、文はそこで入れる
    if other_ints:
        v = _vocab()["interests"]
        gap("interest_not_mountain", f"「{'・'.join(v[k]['label'] for k in other_ints)}」の情報はまだ使えないため、今回は山の予報だけで答えます。")
    for w in unknown_ints:
        gap("unknown_interest", f"「{w}」に合わせて山を選ぶ情報はありません。")
    nd = None
    if nat_keys:                                     # 生きもの(段階 4): 使えなかったときは、その 1 文(nature_unavailable)
        nd, ngaps = NT.select(nature, nat_keys, target, org, c, sys.modules[__name__])
        for kind, text, say in ngaps:
            gap(kind, text, say)
    elif NT.keys_of(other_ints):                     # 生きものの語があるのにイキモノビヨリを読んでいない(テスト・CLI の外の呼び出し)だけ、前の 1 文のまま
        gap("no_creatures" if star_keys else "no_stars_creatures",
            "花・紅葉・野鳥の情報は、まだ使えません。" if star_keys else "星空と、花・紅葉・野鳥の情報は、まだ使えません。")
    # 生きもの・星を聞かれていない質問では「まだ使えません」を出さない(どちらも使えるようになったため。利用者の決定 4 ウ・2026-11-30)
    day_plans = []
    if star:
        coords = {m["id"]: (m["lat"], m["lon"]) for m in (sh["mountains"] or {}).get("mountains", [])}
        day_plans, add_m, add_s = ST.plan(star, facts, all_by_day, coords, not ints, sys.modules[__name__], c)
        star["facts"] += add_s
        ST.cut_highlights(star)                                               # 見どころは、案に入る地点の晴れ間を合わせた幅で(2026-11-29)
        hl, at = star.get("hl"), len(gaps)                                    # 見どころの事実が無いとき(古い版の出力・その夜が null)だけ
        if not hl or not hl["facts"]:
            gap("no_star_objects", "どの星や惑星が見えるかは、この予報に含まれていません。")
        elif hl["null_nights"]:
            gap("no_star_objects", f"{'・'.join(hl['null_nights'])}は、どの星や惑星が見えるかが、この予報に含まれていません。", hl["null_nights"])
        moved = gaps[at:]
        del gaps[at:]
        gaps[hl_gap_at:hl_gap_at] = moved
        facts = [f for ds in sorted({f["date"] for f in facts + add_m}) for f in [x for x in facts if x["date"] == ds] + [x for x in add_m if x["date"] == ds]]
        for t in star["counts"]:                                              # 夜の案を付けられなかった山(名指しの質問では名指しの山だけ)
            alone = [p["y"] for p in day_plans if p["date"] == t["date"] and p["kind"] == "mountain" and not p["s"] and (p["y"]["named"] or not named_specs)]
            if t["state"] == "passed" and alone:
                names = [f["name"] for f in alone]
                gap("star_none_near", f"{t['label']}は、{'・'.join(names)}から直線 {c['combo']['near_km']}km 以内に、星を見るのに向いた場所が見つかっていません。",
                    [t["label"], f"{c['combo']['near_km']}km"] + names)
        star_far = _star_far(star, far, c)                                    # 星の何日先の文(山の何日先の文に入った日は除く。2026-12-01 返事 12 イ)
        if star_far:
            lines["star_lead_time"] = "、".join(f"{md_label(date.fromisoformat(ds))}の夜は {n} 日先" for ds, n in star_far) + "の予報です。"
        for x in excluded:                                                    # 星の近くの山として資料に入れた山は、枠の外の名前から外す
            names = {f["name"] for f in add_m if f["date"] == x["date"]}
            x["outside_top_names"] = [n for n in x["outside_top_names"] if n not in names]
            x["counts"]["outside_top"] -= len(names)

    if sh["ok"] and facts:                        # 視程と展望の違い(2026-12-01 返事 6 イ)。番号を変えないよう、足りないものの最後に置く
        gap("visibility_not_view", VISIBILITY_GAP)
    if point is not None:                         # 登録外の場所: 決まった文(時点・座標の出典・出典)と足りないものを合わせる
        LP.adjust(point, lines, gaps, star_keys, org, now, c, gap)
        LP.unrank(facts)
        examined = None                           # 1 座だけの棚: 「警戒以上の山が多い日」の件数の文を出さない
    # id を振る
    for i, f in enumerate(facts, 1):
        f["id"] = f"Y{i:03d}"
    for i, g in enumerate(gaps, 1):
        g["id"] = f"G{i}"
    ao = c["concierge"]["brief"]["ask_only"]
    for i, n in enumerate(counts_, 1):
        n["id"] = f"N{i}"
        n["many"] = bool(examined) and n["all"]["total"] >= ao["many_hazard_ratio"] * examined      # 警戒以上の山が多い日(仮の値。返事 5 イ)
    ask_only = {"skip_asked": any(w in question for w in ao["skip_words"]), "safety_asked": any(w in question for w in ao["safety_words"]),
                "many_hazard_ratio": ao["many_hazard_ratio"], "examined": examined}
    cards = _load_cards({f["mountain_id"] for f in facts})
    for i, k in enumerate(cards, 1):
        k["id"] = f"K{i:03d}"
    comparisons = _comparisons(facts, org)
    named_gaps = _named_gaps(facts, c, len(comparisons))
    rank_notes = _rank_notes(facts, len(comparisons) + len(named_gaps))
    day_cmp = (_day_compare(facts, counts_, all_by_day, days_fc, c)
               if sh["ok"] and point is None and not named_specs else None)      # 日どうしの比べ(2026-12-07 第1部。名指し・登録外の場所の質問には出さない)
    L = []
    if any(f["hazards"] for f in facts):
        lines["hazard_note"] = HAZARD_NOTE
    for key in LINE_KEYS:
        if key in lines:
            L.append({"key": key, "fact": None, "text": lines[key]})
    for f in facts:
        if f["hazards"]:
            L.append({"key": "hazards", "fact": f["id"], "text": _hazard_line(f)})
    for ds in sorted({f["date"] for f in facts}):                  # 見送りのまとめの文(日ごとに 1 つ。番号は山ごとの文のあと)
        frame = [f for f in facts if f["date"] == ds and f["selected_by"] == "skip"]
        if frame:
            L.append({"key": "skips", "fact": None, "text": _skip_line(frame), "date": ds, "facts": [f["id"] for f in frame]})
    for i, l_ in enumerate(L, 1):
        l_["id"] = f"L{i}"
    lines_out = {key: None for key in LINE_KEYS} | {"hazards": [], "skips": []}
    for l_ in L:
        item = {"id": l_["id"], "text": l_["text"]} | ({"fact": l_["fact"]} if l_["fact"] else {})
        if l_["key"] == "hazards":
            lines_out["hazards"].append(item)
        elif l_["key"] == "skips":
            lines_out["skips"].append(item | {"date": l_["date"], "facts": l_["facts"]})
        else:
            lines_out[l_["key"]] = item
    star_doc = None
    star_picks = None
    if star and sh["ok"] and digest_wanted(ints, star_keys, asked_nature, named_specs, c):      # 星空のベストの地点(2026-12-07 第2部)。番号を振る前に足す
        star_picks = digest_star_picks(star, c)
    if star:
        star_doc, star_lines, plans = ST.finish(star, day_plans, len(L) + 1, sys.modules[__name__], c)
        lines_out |= ST.lines_out(star_lines)
    n = len(L) + (len(star_lines) if star else 0)          # 2026-11-29 に足した決まった文は、ここから番号を振る(前からある文の番号は変えない)
    for key in TAIL_KEYS:
        lines_out[key] = None
        if key in lines:
            n += 1
            lines_out[key] = {"id": f"L{n}", "text": lines[key]}
    mains = sorted([f for f in facts if f["main_ok"]], key=lambda f: (f["date"], main_key(f)))
    plans = plans if star else [{"id": f"P{i}", "date": f["date"], "main": {"kind": "mountain", "fact": f["id"]}, "adds": []}
             for i, f in enumerate(mains, 1)]
    nature_doc = None
    if nd is not None:                                                        # 生きもの(段階 4): 案に日中の生き物の枠を足す
        coords = {m["id"]: (m["lat"], m["lon"]) for m in (sh["mountains"] or {}).get("mountains", [])} if sh["ok"] else {}
        nd["_mnames"] = {m["id"]: m["name"] for m in (sh["mountains"] or {}).get("mountains", [])} if sh["ok"] else {}
        plans, nature_doc, n_line = _nature_plans(nd, nature, plans, facts, star_doc, coords, ints, bool(star_keys), c, n)
        _rank_note_nature(rank_notes, nature_doc)
        if n_line:
            n += 1
            lines_out["nature_attribution"] = {"id": f"L{n}", "text": n_line}
    digest = None
    if sh["ok"] and digest_wanted(ints, star_keys, asked_nature, named_specs, c):      # 開いた質問のダイジェスト(2026-12-04)。番号は前からある文のあと、星の何日先の文の前(星の何日先の文をいちばんあとにする決まりのまま)
        dc = c["concierge"]["digest"]
        digest = _digest(facts, star_doc, plans, nature_doc, bool(shelf_info.get("stale")), c, (day_cmp or {}).get("lead"), star_picks)
        n += 1
        lines_out["digest_more"] = {"id": f"L{n}", "text": dc["more"]}
        if star_doc and not digest["combos"]:
            n += 1
            lines_out["digest_no_combo"] = {"id": f"L{n}", "text": dc["no_combo"]}
    if day_cmp:                                   # 日どうしの比べの決まった文(2026-12-07 第1部)。前からある文の番号を変えないよう、あと(星の何日先の文はいちばんあとのまま)。無い資料にはキーも入れない
        n += 1
        lines_out["day_compare"] = {"id": f"L{n}", "text": day_cmp["text"]}
        day_cmp["line"] = f"L{n}"
    if "star_lead_time" in lines:                 # 星の何日先の文(2026-12-01 返事 12 イ)。前からある文の番号を変えないよう、いちばんあと(生きものの出典の文のあと)。無い資料にはキーも入れない
        n += 1
        lines_out["star_lead_time"] = {"id": f"L{n}", "text": lines["star_lead_time"], "dates": [ds for ds, _ in star_far]}
    wlines, wdoc = CL.winter_lines(facts, (star_doc or {}).get("facts") or [], wclosed, wcards, target, c,
                                   lambda mid: (by_id_all.get(mid) or {}).get("access") in WINTER_VEHICLE)
    if wlines or wdoc["closed"]:                  # 冬の通行止め(2026-12-07 夜 第1部)。前からある文の番号を変えないよう、星の何日先の文のさらにあと。無い資料にはキーも入れない
        lines_out["winter"] = []
        for x in wlines:
            n += 1
            lines_out["winter"].append({"id": f"L{n}", "text": x["text"], "key": x["key"], "facts": x["facts"]})
    peaks = ST.peak_lines(star_doc, lines_out, digest is not None) if star_doc else []
    if peaks:                                     # 流星群の極大の夜が、聞かれた日に入るときだけ、その 1 行(本人の決定 2026-12-17。1 日だけの質問でも: 同日、仮置き)。番号はいちばんあと
        lines_out["star_peak"] = []
        for x in peaks:
            n += 1
            lines_out["star_peak"].append({"id": f"L{n}"} | x)
    sky = ST.sky_lines(star_doc, verify_rules()["stars"]["skip_required_days"], digest is not None) if star_doc else []
    if sky:                                       # 月と惑星の接近・見える惑星(2026-12-17。棚に新しい欄があるときだけ)。番号はいちばんあと
        lines_out["star_sky"] = []
        for x in sky:
            n += 1
            lines_out["star_sky"].append({"id": f"L{n}"} | x)
    if (nature_doc or {}).get("more"):            # 上限で載せられなかった名所の 1 行(2026-12-17。種類を名指しした質問だけ)。番号はいちばんあと
        n += 1
        lines_out["nature_more"] = {"id": f"L{n}", "text": NT.more_line(nature_doc["more"])}
    if (nature_doc or {}).get("no_record"):       # 名指しの場所に今年の記録が無いことの 1 行(2026-12-17。本人の決定 D13)。番号はいちばんあと
        n += 1
        lines_out["nature_no_record"] = {"id": f"L{n}", "text": NT.unrecorded_line(nature_doc["no_record"])}
    doc = {"schema": SCHEMA, "id": None, "question": question, "now": iso(now),
           "when": {"spec": W["spec"], "rule": W["rule"], "days": W["days"], "today": W["today"]} | ({"cutoff": W["cutoff"], "tonight": W["tonight"]} if W.get("tonight") else {}),
           "origin": {"name": org["name"], "lat": org["lat"], "lon": org["lon"], "source": org["source"]},
           "filters": {"region": region_specs, "interest": list(interest or []), "interest_resolved": ints, "mountains": named_specs},
           "shelf": shelf_info, "facts": facts, "comparisons": comparisons, "named_gaps": named_gaps, "rank_notes": rank_notes, "hazard_counts": counts_, "ask_only": ask_only, "candidates": excluded, "lines": lines_out, "plans": plans,
           "cards": cards, "gaps": gaps, "rules": ([WHEN_NOTICE_RULE] if lines_out.get("when_notice") else []) + _rules(bool(sh["ok"] and named_specs)) + (CLOUD_RULES if any(f["cloud_clear"] for f in facts) else []) + (STALE_RULES if shelf_info.get("stale") else []) + ([OUTSIDE_PLANS_RULE] if star else []) + (ST.rules(star_doc, bool(lines_out.get("star_attribution_plain"))) if star else []),
           "mountain_index": [{"id": m["id"], "name": m["name"]} for m in (sh["mountains"] or {}).get("mountains", [])] if sh["ok"] else [],
           "limits": {"max_chars": _max_chars(c, digest), "reliable_up_to_days": RELIABLE_UP_TO_DAYS,
                      "top_per_day": bc["top_per_day"], "skip_per_day": bc["skip_per_day"], "max_straight_line_km": max_km}}
    if bc.get("wet_mention_pct") is not None and sh["ok"]:                     # 2026-12-07 第1部: 雨天割合を必ず書く境目(verify の wet_missing)
        doc["limits"]["wet_mention_pct"] = bc["wet_mention_pct"]
        _rule_after_picks(doc["rules"], WET_RULE.format(pct=num(bc["wet_mention_pct"]), more=WET_MORE if digest is not None else ""))
    if lines_out.get("winter") is not None:
        doc["winter"] = wdoc
        _rule_after_picks(doc["rules"], WINTER_RULE)                          # 星の決まりの前(星の決まりは最後のまま)
    if day_cmp:
        doc["day_compare"] = day_cmp
        _rule_after_picks(doc["rules"], DAY_COMPARE_RULE.format(id=day_cmp["line"], where=DAY_COMPARE_WHERE[digest is not None]))
    if star_doc:                                                              # 星の項目は、星が関わるときだけ(山だけの資料は 1 バイトも変えない)
        doc["stars"] = star_doc
        doc["limits"] |= {"star_top_per_night": c["concierge"]["stars"]["top_per_night"], "near_km": c["combo"]["near_km"]}
    if nature_doc is not None:                                                # 生きものの項目は、生きものの興味の語があるときだけ
        doc["nature"] = nature_doc
        doc["rules"] += (NT.rules_for(nature_doc) + ([RANK_NATURE_RULE] if any(x.get("nature") for x in rank_notes) else [])) if nature_doc["available"] else []
        doc["limits"] |= {"nature_top_per_day": c["concierge"]["nature"]["top_per_day"], "near_km": c["combo"]["near_km"]}
        if nature_doc.get("asked_species"):
            doc["limits"]["nature_top_species_question"] = c["concierge"]["nature"]["top_species_question"]
    if star:                                                                  # P1・P2(2026-12-01): 案は枠ごとに行を分ける・決まった文の行に続けない
        k = doc["rules"].index(OUTSIDE_PLANS_RULE) + 1                        # 星の資料は、案の外の文の決まりのすぐあと(星の決まりの前)
        doc["rules"][k:k] = PLAN_LAYOUT_RULES
    elif nature_doc is not None and nature_doc["available"]:
        doc["rules"] += PLAN_LAYOUT_RULES
    if not star:                                                              # D: 案の外の文の決まり(星の資料は星の決まりの前に入れた)。山だけの資料にも入れる(返事の反映 2026-12-01 決定 2 イ)
        doc["rules"].append(OUTSIDE_PLANS_RULE)
    if point is not None:
        doc["point"] = LP.section(point)
    if digest is not None:                                                    # 開いた質問: 答えの形をダイジェストの形に替える(ほかの決まりはそのまま。2026-12-04)
        doc["digest"] = digest
        rr = [r for r in doc["rules"] if not r.startswith(("答えの形:", "星の答えの形:"))]
        k = 1 if lines_out.get("when_notice") else 0
        doc["rules"] = rr[:k] + digest_rules(digest, lines_out) + rr[k:]
    h = hashlib.sha256(json.dumps(doc, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:8]
    doc["id"] = f"b{now.astimezone(JST).strftime('%Y%m%d-%H%M%S')}-{h}"
    doc["generator"] = generator_info(now)                                    # 2026-12-03: 資料を作った版。id の計算には入れない(いちばんあと)
    errs = brief_schema_errors(doc)
    if errs:
        raise RuntimeError("資料がスキーマに合わない(コードの不具合): " + "; ".join(errs[:5]))
    return doc


def save(doc, base):
    d = brief_dir(base)
    jp = write_text(d / f"{doc['id']}.json", dump_json(doc))
    mp = write_text(d / f"{doc['id']}.md", render_md(doc))
    st = d / f"{doc['id']}.verify.json"          # 同じ資料を作り直したら、書き直しの回数を数え直す
    if st.exists():
        st.unlink()
    return jp, mp


def is_current(doc):
    """今のコードで照らせる資料か。順位の意味を変える前(2026-11-23 まで。day_rank がある)の資料は、rank を読み違えるので使わない。"""
    return isinstance(doc, dict) and doc.get("schema") == SCHEMA and "hazard_counts" in doc and all("rank_ties" in f and "day_rank" not in f for f in doc.get("facts") or [])


def load(bid, base):
    if not bid or "/" in bid or "\\" in bid or ".." in bid:
        return None
    return read_json(brief_dir(base) / f"{bid}.json")


# ---- 人が読む Markdown ----
def _test_clock():
    """テストの中か(BIYORI_UNDER_TEST=1、またはテストの共通部品 tests/helpers.py だけが立てる BIYORI_CONCIERGE_TEST_CLOCK=1)。
    このときの generator は git を呼ばず、generated_at を now にする(同じ質問・同じ now の資料が同じになる)。"""
    import os
    return os.environ.get("BIYORI_UNDER_TEST") == "1" or os.environ.get("BIYORI_CONCIERGE_TEST_CLOCK") == "1"


def _git_state(run=None):
    """→ (commit 40 桁 か None, 追跡中のファイルに未 commit の変更があるか か None)。このリポジトリ(.git があり、その直下にこのパッケージがあるとき)だけを見る。
    git の無い置き場・読めないときは落ちずに (None, None)。テストの中(_test_clock)では run を渡したときだけ git を呼ぶ。"""
    import os
    import re
    import subprocess
    if run is None:
        if _test_clock():
            return None, None
        run = subprocess.run
    pkg = Path(__file__).resolve().parent
    timeout = config()["concierge"]["brief"].get("generator_git_timeout_s") or 5

    def git(*args):
        try:
            p = run(["git", "-C", str(pkg), "--no-optional-locks", *args], capture_output=True, text=True, encoding="utf-8", timeout=timeout)
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        return p.stdout if getattr(p, "returncode", 1) == 0 and isinstance(p.stdout, str) else None
    top = (git("rev-parse", "--show-toplevel") or "").strip()
    try:
        own = bool(top) and (Path(top).resolve() / pkg.name) == pkg
    except (OSError, ValueError):
        own = False
    if not own:
        return None, None
    head = (git("rev-parse", "HEAD") or "").strip()
    commit = head if re.fullmatch(r"[0-9a-f]{40}", head) else None
    st = git("status", "--porcelain", "--untracked-files=no")
    return commit, (None if st is None else bool(st.strip()))


def generator_info(now, run=None):
    """資料を作った版(2026-12-03): {name, version, commit, dirty, generated_at}。形はイキモノビヨリの資料の generator と同じ。
    generated_at は実際に作った時刻(パソコンの時計)。テストの中(_test_clock)では now(同じ質問・同じ now の資料が同じになるように)。"""
    from datetime import datetime as _dt
    from . import __version__
    commit, dirty = _git_state(run)
    t = now if _test_clock() else _dt.now(JST)
    return {"name": "biyori-concierge", "version": __version__, "commit": commit, "dirty": dirty, "generated_at": iso(t)}


def render_digest(b):
    """資料の Markdown の「ダイジェスト」の節(開いた質問だけ。2026-12-04)。"""
    dg, h = b["digest"], b["digest"]["heads"]
    names = {f["id"]: f"{f['label']}の{f['name']}" for f in b["facts"]}
    names |= {f["id"]: f"{f['label']}の{f['name']}" for f in (b.get("stars") or {}).get("facts") or []}
    names |= {f["id"]: f["name"] for f in (b.get("nature") or {}).get("facts") or []}
    plans = {p["id"]: p for p in b["plans"]}

    def plan_say(pid):
        fr = {x["kind"]: x["fact"] for x in plans[pid]["frames"]}
        return f"{pid}: {fr['mountain']}({names.get(fr['mountain'], '')})→ {fr['stars']}({names.get(fr['stars'], '')})"
    out = ["", f"## ダイジェスト(開いた質問。答えの形は「書くときの決まり」の最初。{dg['best_max']} 件までは仮の値)", "",
           f"- 見出し「{h['mountains']}」: " + (" / ".join(f"{i}({names[i]})" for i in dg["mountains"]) or "(なし)"),
           f"- 見出し「{h['stars']}」: " + (" / ".join(f"{i}({names[i]})" for i in dg["stars"]) or "(なし)"),
           f"- 見出し「{h['combos']}」: " + (" / ".join(plan_say(p) for p in dg["combos"]) or "(なし)")]
    if dg["nature"]:
        out.append(f"- 見出し「{h['nature']}」: " + " / ".join(f"{i}({names[i]})" for i in dg["nature"]))
    lead = (b.get("day_compare") or {}).get("lead")
    star_how = ("星は、夜ごとの条件を通った地点の全部から、晴れ間の長さ(1 時間単位に切り捨て)の長い順 → 出発地からの直線距離の近い順 → ホシビヨリの順位の並び"
                "(リフト要の地点は入れない。互いに近い地点は 1 件だけ)" if dg.get("star_order") == "clear_then_near" else "星はホシビヨリの順位の並び")
    out.append(f"- 選び方: 山は主役の枠の並び、{star_how}から、日(夜)をまたいで 1 件ずつ"
               + (f"(山は、日どうしの比べですすめた {lead} の山から)" if lead else "") + "。同じ山・同じ地点は 1 回。点数・順位はコンシェルで作らない")
    return out


def render_day_compare(b):
    """資料の Markdown の「日どうしの比べ」の節(2026-12-07 第1部)。数字は書き手が見るだけ(答えには決まった文を写す)。"""
    x = b["day_compare"]
    out = ["", f"## 日どうしの比べ(事実。答えには決まった文 [{x['line']}] だけを写す。判定の値は仮置き)", ""]
    for r in x["days"]:
        rain = (f"主役の枠 {r['frame']} 座の雨天割合 最小 {num(r['rain']['min'])} %・最大 {num(r['rain']['max'])} %・中央値 {num(r['rain']['median'])} %"
                if r["rain"] else "主役の枠の雨天割合 なし")
        out.append(f"- {r['label']}: 基準点以上 {r['above']} 座・主役にできる山 {r['mains']} 座・{rain}・危険信号が警戒以上 {r['hazard_hard']} 座")
    why = {"only": "主役にできる山のある日が 1 日だけ", "rain": f"雨天割合の中央値の差が {num(x['rain_gap_points'])} ポイント以上",
           "even": "大きな差なし"}[x["verdict"]]
    out.append(f"- 判定: {why}" + (f"(すすめる日 {x['lead']})" if x["lead"] else ""))
    return out


def render_winter(b):
    """冬の通行止め(2026-12-07 夜 第1部)の節。"""
    w = b["winter"]
    out = ["", "## 冬の通行止め(出典つきの知識カード。外した場所は候補に入っていない)", ""]
    seen = set()
    for x in w["closed"]:
        if (x["id"], x["candidate"]) in seen:
            continue
        seen.add((x["id"], x["candidate"]))
        out.append(f"- 外した: {x['name']}({x['date']}{'・条件を通っていた' if x['candidate'] else ''})— {x['road']}({x['source']['name']}、{x['checked']} 確認)")
    for k in w["cards"]:
        out.append(f"- カード {k['id']}: {k['text']}(出典: {k['source']['name']}、{k['checked']} 確認)")
    return out


def render_md(b):
    out = [f"# 資料 {b['id']}", "", "## 質問", "", f"> {b['question']}", "",
           f"- 今: {b['now']} / 対象の日: {'・'.join(d['label'] for d in b['when']['days'])}({b['when']['spec']})"
           + (f"。{b['when']['cutoff']} を過ぎたので今日は外した(星は今夜 {b['when']['tonight']['label']}の夜も見る)" if b["when"].get("tonight") else ""),
           f"- 出発地: {b['origin']['name']}(直線距離の基準)"]
    if b.get("generator"):                     # 2026-12-03: 作った版(記録だけ。答えに書かない)
        g = b["generator"]
        out.append(f"- 作った版(答えに書かない): {g['name']} {g['version']}(commit {(g.get('commit') or '不明')[:7]}{'・未 commit の変更あり' if g.get('dirty') else ''}・{g['generated_at']})")
    if b.get("ask_only"):
        ao = b["ask_only"]
        out.append(f"- 聞かれたこと(決まった文の出し方): 見送り・危険 {'あり' if ao['skip_asked'] else 'なし'} / 山の難しさ・装備 {'あり' if ao['safety_asked'] else 'なし'}"
                   "(なしなら、見送りのまとめ・件数の文と「山の難しさ…判断できません」を書かない。すすめた山に危険信号があるときと、警戒以上の山が多い日の件数の文は別)")
    if b["filters"]["region"] or b["filters"]["interest"] or b["filters"]["mountains"]:
        out.append(f"- 絞り込み: 地域 {b['filters']['region'] or 'なし'} / 興味 {b['filters']['interest'] or 'なし'} / 名指しの山 {b['filters']['mountains'] or 'なし'}")
    out += ["", "## 決まった文(一字一句そのまま写し、印を付ける)", ""]
    L = b["lines"]
    for key in LINE_KEYS:
        if L[key]:
            out.append(f"- [{L[key]['id']}]" + ("(危険信号の注記。危険信号の文を 1 つでも写すと、verify が正しい位置に 1 回だけ置く。下書きに書かなくてよい)" if key == "hazard_note" else "") + f" {L[key]['text']}")
    for h in L["hazards"]:
        out.append(f"- [{h['id']}](危険信号・{h['fact']}) {h['text']}")
    for x in L.get("skips") or []:
        out.append(f"- [{x['id']}](見送りのまとめ・{'・'.join(x['facts'])}。見送る山はこの文を写し、山ごとの危険信号の文は並べない) {x['text']}")
    if b.get("stars"):
        for x in ST.all_lines(b):
            note = {f["id"]: f["name"] for f in b["stars"]["facts"]}.get(x.get("fact"))
            kind = "月と惑星" if x in (L.get("star_sky") or []) else "流星群の極大の夜。必ず写す" if x in (L.get("star_peak") or []) else "流星群と月。星の地点が無い夜" if x in (L.get("star_calendar") or []) else "晴れ間が終わる理由" if x in (L.get("star_window_ends") or []) else SA.NOTE if SA.NOTE in x["text"] else "リフト要" if "リフト要" in x["text"] or not note else "地点の注意。書いたら必ず写す"
            if x.get("facts"):                         # 2026-12-18 L5(仮): 冬山の注意を 1 回だけ書いた文
                kind += f"。冬山の注意は {'・'.join(x['facts'])} の分をこの文だけに書く。どれかを書いたらこの文も写す"
            out.append(f"- [{x['id']}]" + (f"({kind}・{x['fact']})" if note or kind.startswith("流星群") else f"(星の見送り・{x['fact']})" if x.get("fact") else f"({kind})" if kind == "月と惑星" else "(星)") + f" {x['text']}")
    tail_note = {"data_runs": "モデルの回。答えの末尾、出典の前に、調べた座数の文に続けて書く。書かなくても verify が調べた座数の文のすぐあとに置く",
                 "when_notice": "答えの最初の文。書かなくても verify が答えのいちばん最初に置く"}
    for key in TAIL_KEYS:
        if L.get(key):
            out.append(f"- [{L[key]['id']}]({tail_note[key]}) {L[key]['text']}")
    if L.get("nature_attribution"):
        out.append(f"- [{L['nature_attribution']['id']}](生きものの出典。生きものの印を使ったら、出典の段に写す。送る文では verify が、答えで使った名所の発信元だけに直す) {L['nature_attribution']['text']}")
    for key, note in (("nature_no_record", "聞かれた場所に今年の記録が無い。名所の文より先に写す"),
                      ("nature_more", "載せられなかった名所。名所を書き終えたあと、出典の段の前に 1 行で写す"),
                      ("digest_more", "ダイジェストの最後の 1 行。段を書き終えたあと、末尾の段落の前に写す"),
                      ("digest_no_combo", "「合わせるなら」の見出しの次の行に写す(山と星がそろう案が無い)")):
        if L.get(key):
            out.append(f"- [{L[key]['id']}]({note}) {L[key]['text']}")
    if L.get("day_compare"):
        where = "予報の時点の行の次の行" if b.get("digest") else "結論の文のすぐあと"
        out.append(f"- [{L['day_compare']['id']}](日どうしの比べ。山を書く答えに必ず写す。{where}) {L['day_compare']['text']}")
    WNOTE = {"winter_closed": "冬の通行止めで外した場所。書くなら 1 行でこの文を写す。外した場所の名前をほかの文に書かない",
             "winter_partial": "一部だけ通行止め", "winter_unknown": "冬の道路が分からない", "winter_generic": "冬の道路"}
    for x in L.get("winter") or []:
        tgt = f"。対象 {'・'.join(x['facts'])} のどれかの印を使ったら、答えに 1 回必ず写す" if x["facts"] else ""
        out.append(f"- [{x['id']}]({WNOTE[x['key']]}{tgt}) {x['text']}")
    if b.get("day_compare"):
        out += render_day_compare(b)
    if b.get("digest"):
        out += render_digest(b)
    if b.get("winter"):
        out += render_winter(b)
    out += ["", "## 候補(日ごと)", "",
            "(書き手への注: 「雲量」は、ヤマビヨリが採点に使う実効雲量(較正後)の値。答えには「雲量」とだけ書く)",
            "(書き手への注: 風は点数に入らない。「稜線風速」は稜線帯(日の出の 1 時間後ごろ〜12 時)の平均で、体感温度のもと。強風の危険信号は「行動時間帯のピークの風速」(日の出の 1 時間前〜日没の 30 分後の、1 時間ごとの山頂風速の最大)から作られる)", ""]
    for day in b["when"]["days"]:
        fs = [f for f in b["facts"] if f["date"] == day["date"]]
        out.append(f"### {day['label']}")
        out.append("")
        if not fs:
            out += ["(候補なし)", ""]
        for f in fs:
            tag = "主役にできる" if f["main_ok"] else "主役にできない(" + "・".join(
                {"below_threshold": "基準点未満", "hazard_hard": "危険信号が警戒以上", "score_only": "点数だけ"}[x] for x in f["main_ng"]) + ")"
            hz = "・".join(f"{h['label']}{h['level']}" for h in f["hazards"]) or "なし"
            out.append(f"- **[{f['id']}] {f['name']}**({f['region']}・標高 {num(f['elevation_m'])}m・{ACCESS_SHOW.get(f['access'], f['access'])}・{f['distance_say']})"
                       f" {num(f['score'])} 点(基準 {num(f['threshold'])} 点){'・' + rank_say(f)[0] if f['rank'] else ''}"
                       f"・{f['lead_days']} 日先{'(信用してよい範囲の外)' if not f['reliable'] else ''}・{tag}"
                       + ("・名指し" if f["named"] else "") + ("・見送りの枠" if f["selected_by"] == "skip" else "")
                       + ("・星の地点の近く" if f["selected_by"] == "star" else "")
                       + ("・雨天割合を書く山" if f["main_ok"] and wet_must(f, b["limits"].get("wet_mention_pct")) else ""))
            out.append(f"  - 危険信号: {hz}")
            for v in f["values"]:
                if v["key"] == "cloud_pct" and f.get("cloud_clear"):
                    out.append(f"  - {v['name']}: {v['say'][0]}(雲の印あり。雲量の数字は書かない)")
                    continue
                hours = [s for s in v["say"] if v.get("hour") is not None and s in (f"{v['hour']}時", f"{v['hour']:02d}時")]
                approx = [s for s in v["say"][1:] if s not in hours]           # 約の表記は数値の言い方だけ(時刻は別に出す。表示だけ)
                out.append(f"  - {v['name']}: {v['say'][0]}" + (f"(約の表記: {'、'.join(approx)})" if approx else "")
                           + (f"(時刻: {'、'.join(hours)})" if hours else ""))
            out.append(f"  - 書いてよい表記: {' / '.join(f['say'])}")
        out.append("")
    if b["candidates"]:
        out += ["### 外した山(理由ごとの件数)", ""]
        for x in b["candidates"]:
            c = x["counts"]
            out.append(f"- {x['date']}: 範囲外 {c['out_of_range']}・地域の外 {c['region']}・予報なし {c['no_forecast']}・基準点未満 "
                       f"{c['below_threshold']}・点数だけ {c['score_only']}・主役の枠の外 {c['outside_top']}・見送りの枠の外 {c['outside_skip']}")
            for key, ja in (("outside_top_names", "主役の枠の外"), ("outside_skip_names", "見送りの枠の外")):
                if x[key]:
                    out.append(f"  - {ja}: {'、'.join(x[key])}")
        out.append("")
    if b["hazard_counts"]:
        out += ["### 危険信号の件数(日ごと。基準点以上の山の全部。枠の外の山も数えた数)", ""]
        for x in b["hazard_counts"]:
            a, o = x["all"], x["outside"]
            out.append(f"- [{x['id']}] {x['label']}: 基準点以上 {x['above']} 座のうち、警戒以上 {a['total']} 座(警戒 {a['warning']}・危険 {a['danger']})。"
                       f"見送りの枠の外 {o['total']} 座(警戒 {o['warning']}・危険 {o['danger']}。書き手が見るだけ)")
            out.append(f"  - 書いてよい言い方: {' / '.join(x['say'])}")
            if x.get("many"):
                out.append(f"  - 警戒以上の山が多い日(調べた座数の {num(b['ask_only']['many_hazard_ratio'] * 100)}% 以上。仮の値): 見送りのまとめを書かない答えでも、山を書く答えなら、この日の件数の文だけは日付を付けて書く(山を書かない星・生きものだけの答えには書かない)")
        out.append("")
    if b["comparisons"]:
        out += ["### 比べた結果(主役の枠の山の中)", ""]
        for x in b["comparisons"]:
            out.append(f"- [{x['id']}] {x['label']}・{x['name']}({x['fact']}): {' / '.join(x['say'])}")
        out.append("")
    if b.get("rank_notes"):
        out += ["### 点数が 1 位の山との違い(1 位の山を 1 番目の案にしないときは、この印を付けて理由を 1 文で、山の行とは別の行に。理由は危険信号と風の数字だけ"
                + ("。「理由に書ける生きもの」のある山は、その生きものの事実も)" if any(x.get("nature") for x in b["rank_notes"]) else ")"), ""]
        for x in b["rank_notes"]:
            out.append(f"- [{x['id']}] {x['label']}・{x['name']}({x['fact']})・1 位は {'・'.join(x['among'])}: {' / '.join(x['say'])}"
                       + (f"。理由に書ける生きもの: {x['name']}の名所の事実 {'・'.join(x['nature'])}(理由の文と同じ行の、すぐ次の文に、その印で書く。理由は危険信号と風の数字のほか、この生きものの事実も使える)" if x.get("nature") else ""))
        out.append("")
    if b.get("named_gaps"):
        out += ["### 名指しの山どうしの差(行動時間帯のピークの風速)", ""]
        for x in b["named_gaps"]:
            note = "。危険信号の強風の段階は違う" if x["hazard_differs"] else ""
            out.append(f"- [{x['id']}] {x['label']}・{x['name']}({'・'.join(x['among'])}): {' / '.join(x['say'])}{note}")
        out.append("")
    if b.get("stars"):
        out += ST.render_md(b) + ST.render_plans(b)
    else:
        out += ["## 組み合わせ(主役になれる案)", ""]
        out += [f"- {p['id']}: {p['date']} 主役 {p['main']['fact']}" for p in b["plans"]] or ["(なし。おすすめにできる山はありません)"]
    if b.get("nature"):
        out += NT.render_md(b)
    out += ["", "## 知識カード", ""]
    out += [f"- [{k['id']}] {k['text']}(出典: {k['source']['name']}、{k['checked']} 確認)" for k in b["cards"]] or ["(なし)"]
    out += ["", "## 足りないもの", ""]
    out += [f"- [{g['id']}] {g['text']}" for g in b["gaps"]]
    out += ["", "## 書くときの決まり", ""]
    out += [f"- {r}" for r in b["rules"]]
    out += [f"- 字数は {b['limits']['max_chars']} 字まで。"]
    return "\n".join(out) + "\n"
