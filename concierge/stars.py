"""星(ホシビヨリ)の事実と、一日の流れの案(段階 3 第 2 部)。決定論・通信なし。対応表は docs/hoshibiyori-mapping.md。

星の項目は「星の興味の語を渡された質問」で「星の棚が使える」ときだけ資料に入る(stars_wanted・load)。それ以外の資料は 1 バイトも変わらない。
- 星の事実 [S…] = 「地点と夜」。星の件数 [T…] = 夜ごとの状態と件数。山の印([Y…]・[N…]・[C…])とは別の字。
- 夜の日付は、夜の始まりの日(ホシビヨリの night_date)。「11月28日(土)の夜」と書く(利用者の決定 2026-11-25)。
- 夜の枠に書いてよいのは、晴れ間の時間帯・月の無い時間帯・どちらのモードか。
- どの星が見えるか(段階 3 見どころ): ホシビヨリの出力に highlights があるとき(新しい出力)だけ、見どころの事実 [H…](夜と対象)と
  流星群の事実 [M…] を作る。星の地点が付く夜だけ(地点が無いのに名前だけ書かない。仮置き)。座標を照らしていない対象は事実にしない。
  highlights の無い出力(1.2.0)の資料は、段階 3 と 1 バイトも変わらない(新しい項目は、あるときだけ入れる)。"""
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from collect.hoshibiyori import ranks

from . import shelf as S
from . import star_access as SA
from .common import JST, WEEKDAY_JA, md_label
from .texts import data_time_label, runs_text, time_with_age

# 星の質問とみなす興味の語(schemas/biyori-vocabulary.yaml の note が hoshibiyori の語)
INTERESTS = ("stars", "milky_way", "astrophotography")
REASON_JA = {"cloud_filter": "雲", "light_pollution_filter": "光害", "direction_filter": "方角"}      # ホシビヨリの画面の語
NOT_EXAMINED = "その夜の雲の予報は今回調べられていません。"
FRAMES = (("day_mountain", "朝〜日中(山)", "mountain"), ("day_nature", "日中(生き物)", "nature"), ("night_stars", "夜(星)", "stars"))
LINE_KEYS = ("star_data_time", "star_mode", "star_regime", "star_attribution")      # 決まった文の並び(山の文の番号のあとに続ける)
NEW_LINE_KEYS = ("star_attribution_plain", "star_basis")      # 新しい出力のときだけ入る決まった文(無い資料には、キーも入れない)
# OSM 由来の地点の出どころ(ホシビヨリのスキーマ site_index[].origin の説明: viewpoint は OpenStreetMap の展望データ(ODbL)由来、
# curated+viewpoint は OSM の地点と統合した主軸の地点)。origin の無い地点は OSM 由来とみなす(安全側)
OSM_ORIGINS = ("viewpoint", "curated+viewpoint")
ZHR_NOTE = "例年の目安(理想の条件での1時間あたりの出現数。その年の予報ではない)"      # ホシビヨリの highlights.showers[].zhr_note と同じ文
ATTR_OSM = "地点は © OpenStreetMap contributors(ODbL)、"
SLOTS = (("evening", "宵"), ("midnight", "夜半"), ("dawn", "明け方"))      # ホシビヨリの highlights の時間帯(スキーマの enum)
EVENING_END = (22, 0)      # 宵の終わり(ホシビヨリの highlights の「宵」の枠の終わり 22:00。晴れ間が終わる理由の文の言い方だけに使う)
NOT_VISIBLE_SAY = "今の時期は見えない"
MODE_FEW = "天の川モードの候補が少ないため、"      # 天の川を聞かれたのに、星空・星座モードの結果で答えるとき
MODE_TEXT = {"stars": "星は、星空・星座モード(銀河中心の高度・地形を条件にしない)で調べた結果です。",
             "milkyway": "星は、天の川モード(対象は天の川銀河中心)で調べた結果です。"}


def wanted(interest_keys):
    return any(k in INTERESTS for k in interest_keys)


# ---------------------------------------------------------------- 表記
def night_label(d):
    return f"{md_label(d)}の夜"


def night_says(d):
    """書いてよい夜の表記: 「11月28日(土)の夜」「28日(土)の夜」。"""
    return [night_label(d), f"{d.day}日({WEEKDAY_JA[d.weekday()]})の夜"]


def clock(iso, night):
    """ISO の時刻 → 「18:40」「翌4:50」(夜の始まりの日の次の日なら「翌」。分より下は切り捨て = ホシビヨリの画面と同じ)。"""
    t = datetime.fromisoformat(iso).astimezone(JST)
    return f"{'翌' if t.date() > night else ''}{t.hour}:{t.minute:02d}"


def hours_say(h):
    """時間 → 書いてよい表記(0.1 刻み。ホシビヨリの画面の「N.N時間」と同じ刻み。丸めたら「約」を付ける)。"""
    d = Decimal(str(h))
    r = d.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    s = format(r.normalize(), "f")
    return f"{s} 時間" if r == d else f"約{s} 時間"


def _alt_say(a):
    """最大高度(度)→ 書いてよい表記(整数に丸めて「約」を付ける)。"""
    r = Decimal(str(a)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return [f"高度約{r}度", f"約{r}度"]


def _hours_screen(h):
    """夜ごとの文の時間(画面の「10.9時間」と同じ 0.1 刻み)。"""
    return format(Decimal(str(h)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP), "f")


# ---------------------------------------------------------------- 材料
def choose_mode(natives):
    """どちらのモードの結果を使うか → (モード, 理由)。ホシビヨリと同じ決まり(explore_hoshibiyori.py: 天の川モードの候補
    len(finals) + len(outlooks) が milkyway_few_results より少なければ、星空・星座モードをすすめる)。config.yaml concierge.stars.mode_rule(仮置き)。"""
    n = natives["milkyway"]
    total, few = len(n["finals"]) + len(n["outlooks"]), n["thresholds"]["milkyway_few_results"]
    return ("stars", "milkyway_few") if total < few else ("milkyway", "milkyway_enough")


def _site_fact(s, night, site, d, rank, origin, B, c):
    km = B.distance_km(origin["lat"], origin["lon"], site["lat"], site["lon"])
    ng = []
    if night["window_kind"] != "moon_free":
        ng.append("moon")
    if s["status"] != "passed":
        ng.append("not_examined" if s["status"] == "not_examined" else "not_passed")
    values = []
    for key, name, a, b in (("clear_window", "晴れ間の時間帯", s["clear_start"], s["clear_end"]),
                            ("moon_free_window", "月の無い時間帯", s["window_start"], s["window_end"])):
        if a and b and (key != "moon_free_window" or night["window_kind"] == "moon_free"):
            values.append({"key": key, "name": name, "value": [a, b], "unit": None, "say": [f"{clock(a, d)}〜{clock(b, d)}", clock(a, d), clock(b, d)]})
    if s["clear_hours"]:
        values.append({"key": "clear_hours", "name": "晴れ間の長さ", "value": s["clear_hours"], "unit": "時間", "say": [hours_say(s["clear_hours"])]})
    dist = B.distance_say(km, c)
    say = [site["label"], *night_says(d), *B.day_says(d), dist, dist.replace("直線で", "")]
    for v in values:
        say += v["say"]
    out = {"id": None, "kind": "star_night", "site_id": site["site_id"], "name": site["label"], "group": site["group"], "date": d.isoformat(),
           "weekday": WEEKDAY_JA[d.weekday()], "label": night_label(d), "status": s["status"], "reasons": [REASON_JA[r] for r in s["reasons"]],
           "regime": night["forecast_regime"], "rank": rank, "requires_lift_access": site["requires_lift_access"],
           "lat": site["lat"], "lon": site["lon"], "distance_km": round(km, 1), "distance_say": dist, "main_ok": not ng, "main_ng": ng,
           "selected_by": None, "values": values, "near": [], "say": list(dict.fromkeys(say))}
    end = window_end_cause(s, night)
    if end:                                     # 晴れ間の時間帯が終わる理由(2026-11-29。理由が分からなければ入れない)
        out["window_end"] = end
    if "night_rank" in s:                       # その夜の中の順位(新しい出力だけ。無い出力の資料は 1 バイトも変えない)。答えに書かない(rank と同じ)
        out["night_rank"] = s["night_rank"]
    if "list_rank" in s:                        # ホシビヨリの答えの一覧の順(近場の枠つき。2026-12-18 本人の決定 10 番)。無い棚の資料は 1 バイトも変えない。答えに書かない
        out["list_rank"] = s["list_rank"]
    if "origin" in site:                        # 地点の出どころ(新しい出力だけ。ODbL の表示に使う)
        out["origin"] = site["origin"]
    return out


def window_end_cause(s, night):
    """地点の晴れ間の時間帯が終わる理由 → {cause: moon / cloud, at: 終わる時刻, illuminated_pct: 月の輝面(%。moon のときだけ)} か None。
    - cloud: 晴れ間が、月の無い時間帯より先に終わる(その先は雲の条件を通らない)。
    - moon: 晴れ間が月の無い時間帯の終わりまで続き、その夜の月の無い時間帯が、月の出(ホシビヨリの moon.up_intervals の始まり)で終わる。
      輝面はホシビヨリの moon.illuminated_fraction(その夜の値)。無ければ理由を作らない(自分で計算しない)。
    - 明け方まで続く晴れ間(月の出で終わらない)は None。時刻は地点の値(晴れ間の時間帯の終わりと同じ)。"""
    ce, we = s.get("clear_end"), s.get("window_end")
    if not ce or not we or night.get("window_kind") != "moon_free":
        return None
    if datetime.fromisoformat(ce) < datetime.fromisoformat(we):
        return {"cause": "cloud", "at": ce}
    moon = night.get("moon") or {}
    starts = {iv.get("start") for iv in moon.get("up_intervals") or []}
    frac = moon.get("illuminated_fraction")
    if night.get("window_end") in starts and night.get("window_end") != night.get("dark_end") and isinstance(frac, (int, float)):
        pct = int(Decimal(str(frac * 100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return {"cause": "moon", "at": we, "illuminated_pct": pct}
    return None


def window_end_line(f):
    """晴れ間が終わる理由の決まった文(星の事実 1 つに 1 つ)。宵(22:00 まで)に終わるなら「宵のうちが狙い目」。"""
    w, d = f["window_end"], date.fromisoformat(f["date"])
    at = clock(w["at"], d)
    head = f"{night_says(d)[1]}の{f['name']}は、"
    if w["cause"] == "cloud":
        return f"{head}{at} ごろから雲が広がる見込みです。"
    t = datetime.fromisoformat(w["at"]).astimezone(JST)
    when = "宵のうちが狙い目です" if t.date() == d and (t.hour, t.minute) <= EVENING_END else "それまでが狙い目です"
    return f"{head}{at} ごろに月(輝面{w['illuminated_pct']}%)が出るので、{when}。"


def site_key(f, km, list_order=True):
    """地点の並び: 主軸の地点を先 → ホシビヨリの候補の夜の順位 rank(無ければあと)→ その夜の中の順位 night_rank(rank が無い地点だけ効く。
    無ければあと)→ 直線距離の近い順 → site_id。night_rank の無い出力(1.2.0)では、今までの並びと同じ(docs/hoshibiyori-mapping.md 2.1)。
    登山が必要な地点は、登山を前提にした質問のときだけ候補に入るので、そのときは先に出す(2026-12-16)。
    候補の夜で rank がある地点は rank を先に使う(ホシビヨリの画面と同じ並び。MSM の夜の 2 つの並びの食い違いは rank が勝つ。仮置き)。
    棚に list_rank(ホシビヨリの答えの一覧の順。近場の枠つき)がある地点は、それを rank より先に使う(2026-12-18 本人の決定 10 番。ホシビヨリ単体の
    答えと同じ順にする)。list_rank の無い地点(一覧の外・欄の無い古い棚)は、そのあとに今までの並び。欄の無い棚では、今までの並びと同じ。
    list_order=False は list_rank を使わない今までの並び(「合わせるなら」の山の近くの星を選ぶとき。指示書で変えないとされた)。"""
    nr, lr = f.get("night_rank"), (f.get("list_rank") if list_order else None)
    return (f.get("access") != SA.MOUNTAINEERING, f["group"] != "primary", lr is None, lr or 0,
            f["rank"] is None, f["rank"] or 0, nr is None, nr or 0, km, f["site_id"])


def dark_total(a):
    """夜の件数(counts.all)→ 暗い空の候補の数(光害の条件を通る地点)。光害は地点ごとに決まった値で、どの夜も、雲を調べていない地点にも
    判定が付く(ホシビヨリの evaluate_site)。だから全部の地点から引けば足りる(本人の決定 2026-12-15: 夜ごとの理由に光害を書かない)。"""
    return a["total"] - (a["failed_reasons"].get("light_pollution_filter") or 0)


def zero_split(a):
    """条件を通った地点が 0 の夜の、暗い空の候補の内訳 → ([(理由の語, 地点の数)](多い順。0 は入れない), 調べていない地点の数)。
    1 つの地点は 1 回だけ数える: 月明かり = その地点に月の無い時間帯が無く、雲を見ていない地点(no_window_at_site)なので、雲とは重ならない。
    方角(天の川モードだけ)と雲は棚の件数では重なりが分からないので、雲を調べた地点の全部が雲で落ちた夜は雲だけ、それ以外は方角で落ちた地点を
    方角に、残りを雲に数える。"""
    moon = (a.get("not_examined_reasons") or {}).get("no_window_at_site") or 0
    failed = dark_total(a) - a["passed"] - a["not_examined"]
    way = 0 if a["failed_reasons"].get("cloud_filter") == a["cloud_examined"] else min(a["failed_reasons"].get("direction_filter") or 0, failed)
    parts = [(w, k) for w, k in (("雲", failed - way), ("月明かり", moon), ("天の川の方角", way)) if k > 0]
    return sorted(parts, key=lambda x: -x[1]), a["not_examined"] - moon


def zero_reason(a):
    """条件を通った地点が 0 の夜の理由(「〜は、」に続ける。文の終わりの「。」は付けない)。その夜の天気と暦で変わるものだけを書く。"""
    n = dark_total(a)
    if n <= 0:
        return "暗い空の候補が、調べた範囲にありません"
    parts, rest = zero_split(a)
    if not parts:                               # 落ちた理由が 1 つも分からない(全部が調べ残し)。数を作らない
        return f"暗い空の候補 {n} 地点の雲の予報を、今回は調べられていません"
    if len(parts) == 1 and parts[0][1] == n:
        return f"暗い空の候補 {n} 地点のすべてが{parts[0][0]}で条件を通りませんでした"
    text = f"暗い空の候補 {n} 地点のうち、" + "・".join(f"{w}で {k} 地点" for w, k in parts) + "が条件を通りませんでした"
    return text + (f"(調べていない地点は {rest} 地点)" if rest else "")


def _night_fact(d, night, in_range, max_km, origin_name, min_hours, B):
    """夜ごとの状態と件数 [T…]。state: passed / moon(月の無い時間帯で調べていない)/ none_passed(調べたが 250km 以内に通った地点が無い)/ not_examined。"""
    out = {"id": None, "kind": "star_count", "date": d.isoformat(), "weekday": WEEKDAY_JA[d.weekday()], "label": night_label(d), "regime": None,
           "in_range": in_range, "passed": None, "total": None, "line": None}
    lab = night_label(d)
    if night is None or night["window_kind"] == "none" or not night["counts"]:
        return dict(out, state="not_examined", say=[])
    a = night["counts"]["all"]
    moon = (a.get("not_examined_reasons") or {}).get("no_window_at_site") or 0      # その地点に月の無い時間帯が無い(暦の理由。調べ残しではない)
    if a["cloud_examined"] == 0 and not (moon and moon == dark_total(a)):
        return dict(out, state="not_examined", say=[])
    out.update(regime=night["forecast_regime"], passed=a["passed"], total=a["total"])
    if night["window_kind"] != "moon_free":
        dark = (datetime.fromisoformat(night["dark_end"]) - datetime.fromisoformat(night["dark_start"])).total_seconds() / 3600
        up = _hours_screen(night["moon"]["up_hours"])
        why = "月の無い時間帯が無いため" if not night["moon_free_hours"] else f"月の無い時間帯が {B.num(min_hours)} 時間より短いため"
        out["line"] = f"{lab}は、暗い時間帯 {_hours_screen(dark)} 時間のうち月が出ているのが {up} 時間(基準地点の目安)で、{why}、星は今回は見送りとしています。"
        return dict(out, state="moon", in_range=None, say=[f"暗い時間帯 {_hours_screen(dark)} 時間", f"月が出ているのは {up} 時間"])
    say = [f"出発地({origin_name})から直線 {max_km}km 以内で条件を通った地点は {in_range} 地点", f"条件を通った地点は {in_range} 地点",
           f"暗い空の候補 {dark_total(a)} 地点のうち条件を通った地点は {a['passed']} 地点"]
    if a["not_examined"] - moon:
        say.append(f"調べていない地点は {a['not_examined'] - moon} 地点")
    if in_range:
        return dict(out, state="passed", say=say)
    if a["passed"]:
        out["line"] = f"{lab}は、条件を通った地点が、出発地({origin_name})から直線 {max_km}km 以内にありません。"
    else:
        out["line"] = f"{lab}は、{zero_reason(a)}。"
    return dict(out, state="none_passed", say=say)


def not_examined_runs(counts):
    """雲の予報を調べていない夜 → 日付の続く夜ごとのまとまり [[t, …], …](間の夜を調べていれば分ける)。"""
    out = []
    for t in sorted((t for t in counts if t["state"] == "not_examined"), key=lambda t: t["date"]):
        if out and (date.fromisoformat(t["date"]) - date.fromisoformat(out[-1][-1]["date"])).days == 1:
            out[-1].append(t)
        else:
            out.append([t])
    return out


def not_examined_text(ts):
    """まとまり 1 つの文。1 夜だけなら今までの文のまま。2 夜以上は「12月30日〜1月4日の夜は、雲の予報をまだ調べていません。」。"""
    if len(ts) == 1:
        return f"{ts[0]['label']}は、{NOT_EXAMINED}"
    a, b = (date.fromisoformat(t["date"]) for t in (ts[0], ts[-1]))
    return f"{a.month}月{a.day}日〜{b.month}月{b.day}日の夜は、雲の予報をまだ調べていません。"


def is_osm(f):
    """星の地点の事実が OSM 由来か(ODbL の表示が要るか)。origin の無い地点は OSM 由来とみなす。"""
    return f.get("origin") is None or f["origin"] in OSM_ORIGINS


def objects_index(hl):
    """見どころの全部の夜の名前(見える対象・組の名前・見えない対象・流星群)→ (名前の一覧, 座標を照らしていない対象の名前)。
    事実にない名前を書いた答えを止めるため。名前はホシビヨリの出力にあるものだけ(自分の知識で足さない)。"""
    names, unver, ok = set(), set(), set()
    for bn in (hl.get("by_night") or {}).values():
        for slot in (bn or {}).get("slots") or []:
            for it in slot["items"]:
                if it["type"] != "planets":
                    names.add(it["name"])
                for m in it["members"]:
                    names.add(m["name"])
                    (unver if m["coordinates_unverified"] else ok).add(m["name"])
        for x in (bn or {}).get("not_visible") or []:
            names.add(x["name"])
            (unver if x["coordinates_unverified"] else ok).add(x["name"])
    for sh in hl.get("showers") or []:
        names.add(sh["name"])
    for day in (hl.get("calendar") or {}).values():
        names |= {sh["name"] for sh in (day or {}).get("showers") or []}
    return sorted(names, key=lambda n: (-len(n), n)), sorted(unver - ok)


def clip(a, b, window):
    """時間帯 [a, b](ISO)を window(ISO の組。None なら切らない)に切りそろえる → (始まり, 終わり) か None(重ならない)。"""
    if not window:
        return a, b
    a2 = max(a, window[0], key=datetime.fromisoformat)
    b2 = min(b, window[1], key=datetime.fromisoformat)
    return (a2, b2) if datetime.fromisoformat(a2) < datetime.fromisoformat(b2) else None


def highlight_facts(hl, d, window=None):
    """その夜の見どころ → (見える対象・見えない対象の事実, 流星群の事実, 座標を照らしていない対象の数)。夜の by_night が null・無いときは None。
    1 件は「夜と対象」(members[] の 1 つ。2 つ以上の時間帯に出る対象は 1 件にまとめ、時間帯ごとの時刻を持つ。並びはホシビヨリの並び)。
    時刻は時間帯の中で高度 min_alt_deg 以上の最初と最後(時間帯で切られている。出・入りの時刻ではない)。
    window(ISO の組。_highlights が決める: その夜にすすめる星の地点の晴れ間を合わせた幅。無ければ、その夜の月の無い時間帯)があれば、
    時刻をその中に切りそろえ、外でしか見えない対象・時間帯は入れない
    (2026-11-29。晴れ間の外の見どころを書かないため。最も高い時刻が外なら、最も高い時刻と高度は入れない)。"""
    ds = d.isoformat()
    bn = (hl.get("by_night") or {}).get(ds)
    if not bn:
        return None
    base = {"id": None, "date": ds, "weekday": WEEKDAY_JA[d.weekday()], "label": night_label(d)}
    vis, unver = {}, 0
    for slot in bn["slots"]:
        n = 0
        for it in slot["items"]:
            for m in it["members"]:
                if m["coordinates_unverified"]:
                    unver += 1
                    continue
                if not (m["start"] and m["end"]):
                    continue
                cut = clip(m["start"], m["end"], window)
                if cut is None:
                    continue
                pt, pa = m["peak_time"], m.get("peak_alt")
                if pt and window and not _inside(pt, cut):
                    pt, pa = None, None
                f = vis.setdefault(m["id"], dict(base, kind="star_highlight", object_id=m["id"], name=m["name"], object_kind=m["kind"], slots=[]))
                f["slots"].append(_slot(slot["key"], slot["label"], n, cut, pt, pa, d))
                n += 1
    facts = list(vis.values())
    for x in bn.get("not_visible") or []:
        if x["coordinates_unverified"]:
            unver += 1
            continue
        facts.append(dict(base, kind="star_hidden", object_id=(x.get("ids") or [None])[0], name=x["name"], object_kind=None, slots=[]))
    for f in facts:
        f["say"] = _fact_say(f, d)
    return facts, shower_facts(hl, d), unver


# 「活動期間中」と書くのは、極大の夜の前後この夜数まで(本人の決定 2026-12-17。ホシビヨリの METEOR_TEXT_NIGHTS と同じ)
SHOWER_ACTIVE_NIGHTS = 3


def _says_active(x):
    """その夜に「活動期間中」と書いてよいか: 出典のある活動の期間の中で、極大の夜の前後 SHOWER_ACTIVE_NIGHTS 夜まで。
    期間だけで決めていたころの棚(active_text が期間の全部の夜にある)でも同じに判断する。"""
    n = x.get("nights_from_peak")
    return bool(x.get("active")) and n is not None and abs(n) <= SHOWER_ACTIVE_NIGHTS


def _calendar_rows(hl, ds):
    """その夜の流星群 → [(流星群の値, 段階)]。段階: peak(極大の夜)/ active(活動の期間の中で、極大の前後 3 夜まで。出典のある期間だけ)/
    near(極大の前後の夜で、期間が分からない)。
    暦(highlights.calendar。ホシビヨリ 2026-12-16 の新しい欄)があれば暦から、無ければ今までどおり showers の極大の夜だけ。"""
    base = {x["id"]: x for x in hl.get("showers") or []}
    rows = ((hl.get("calendar") or {}).get(ds) or {}).get("showers") or []
    cal = {x["id"]: x for x in rows}                              # 極大の夜にも、活動の期間の事実(active)を暦から足す
    out = [(dict(x, **{k: v for k, v in cal.get(x["id"], {}).items() if k.startswith("active")}), "peak")
           for x in base.values() if x.get("night_date") == ds]
    have = {x["id"] for x, _ in out}
    for x in rows:
        if x["id"] in have:
            continue
        kind = "peak" if x.get("nights_from_peak") == 0 else "active" if _says_active(x) else "near" if x.get("active") is None else None
        if kind is None:                                          # 期間の外の夜(active が偽)と、極大から 4 夜以上離れた夜は書かない
            continue
        out.append((dict({k: base.get(x["id"], {}).get(k) for k in ("zhr_note", "radiant_min_alt_deg")}, **x), kind))
    return out


def _phase(sh, kind):
    """流星群の段階の言い方(コードが作る)。"""
    if kind == "peak":
        return "極大の夜"
    if kind == "active":
        return sh["active_text"][len(sh["name"]) + 1:] if (sh.get("active_text") or "").startswith(sh["name"] + "の") else "活動期間中"
    n, p = sh["nights_from_peak"], datetime.fromisoformat(sh["peak_time"]).astimezone(JST)
    return f"極大({p.month}月{p.day}日)の{abs(n)}日{'前' if n < 0 else 'あと'}の夜"


def _moon_say(hl, ds, sh, d):
    """その夜の月の事実(基準地点の目安)→ 「月が出ているのは翌4:00〜翌5:22(輝面15%)」。値が無ければ空。"""
    m = ((hl.get("calendar") or {}).get(ds) or {}).get("moon") or {}
    up, frac = m.get("up_intervals"), m.get("illuminated_fraction")
    if up is None and sh.get("night_date") == ds:
        up, frac = sh.get("moon_up_intervals"), sh.get("moon_illuminated_fraction")
    if up is None or not isinstance(frac, (int, float)):
        return ""
    if not up:
        return "暗い時間帯に月は出ていません"
    pct = int(Decimal(str(frac * 100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return f"月が出ているのは{'・'.join(clock(x['start'], d) + '〜' + clock(x['end'], d) for x in up)}(輝面{pct}%)"


def shower_facts(hl, d):
    """その夜の流星群の事実 [M…]。星の地点・雲によらない暦の事実なので、地点の無い夜にも作る(2026-12-16 本人の決定)。"""
    ds = d.isoformat()
    base = {"id": None, "date": ds, "weekday": WEEKDAY_JA[d.weekday()], "label": night_label(d)}
    showers = []
    for sh, kind in _calendar_rows(hl, ds):
        say = [sh["name"], *night_says(d), night_label(d)]
        if sh.get("peak_time"):
            pt = datetime.fromisoformat(sh["peak_time"]).astimezone(JST)
            say += [f"{md_label(pt.date())}", f"{md_label(pt.date())} {clock(sh['peak_time'], pt.date())}"]
        if sh.get("radiant_start") and sh.get("radiant_end"):
            say += [f"{clock(sh['radiant_start'], d)}〜{clock(sh['radiant_end'], d)}", clock(sh["radiant_start"], d), clock(sh["radiant_end"], d)]
        if sh.get("radiant_min_alt_deg") is not None:
            say.append(f"高度{B_num(sh['radiant_min_alt_deg'])}度")
        if sh.get("zhr") is not None:
            say += [f"1時間あたり{B_num(sh['zhr'])}", B_num(sh["zhr"])]
        phase = _phase(sh, kind)
        note = sh.get("zhr_note") or ZHR_NOTE
        showers.append(dict(base, kind="star_shower", object_id=sh["id"], name=sh["name"], zhr=sh.get("zhr"), peak_time=sh.get("peak_time"),
                            radiant_start=sh.get("radiant_start"), radiant_end=sh.get("radiant_end"), **_phase_fields(sh, kind, phase, hl),
                            moon_text=_moon_say(hl, ds, sh, d),
                            line_text=f"{sh['name']}の出現数は、{note}です。{sh['caveat'].rstrip('。')}。", say=list(dict.fromkeys(say + [phase]))))
    return showers


def _phase_fields(sh, kind, phase, hl):
    """暦のある出力だけに足す項目(無い出力の資料の形は変えない)。active = 活動の期間の事実があり、その夜が期間の中か。"""
    if "calendar" not in hl:
        return {}
    return {"phase": phase, "phase_kind": kind, "active": bool(sh.get("active")), "active_source": sh.get("active_source")}


def calendar_lines(counts, showers):
    """星の地点が無い夜の、流星群と月の決まった文(star_calendar)→ [{text, fact(M の事実そのもの), dates}]。
    極大の夜は 1 夜に 1 つ。活動の期間の中の夜が続くときは、流星群ごとに 1 つにまとめる。"""
    st = {t["date"]: t for t in counts}
    out, runs = [], {}
    for f in showers:
        t = st.get(f["date"])
        if t is None or t["state"] == "passed":
            continue
        if f.get("phase_kind", "peak") == "peak":
            d = date.fromisoformat(f["date"])
            p = datetime.fromisoformat(f["peak_time"]).astimezone(JST)
            why = {"not_examined": "雲の予報をまだ調べていませんが", "moon": "月明かりで星は見送りの夜ですが"}.get(
                t["state"], "雲ですすめられる場所がありませんが" if "すべてが雲で" in (t["line"] or "") else "すすめられる場所がありませんが")
            more = [f"放射点が高く出ているのは{clock(f['radiant_start'], d)}〜{clock(f['radiant_end'], d)}"] if f["radiant_start"] and f["radiant_end"] else []
            more += [f["moon_text"]] if f["moon_text"] else []
            text = f"{f['label']}は、{why}、{f['name']}の極大({md_label(p.date())} {clock(f['peak_time'], p.date())})の夜です。"
            out.append({"text": text + (f"{'、'.join(more)}{'' if more[-1].endswith('ません') else 'です'}(基準地点の目安)。" if more else ""),
                        "fact": f, "dates": [f["date"]]})
            continue
        rs = runs.setdefault((f["object_id"], f["phase_kind"] if f["phase_kind"] == "active" else f["date"]), [])
        if rs and (date.fromisoformat(f["date"]) - date.fromisoformat(rs[-1][-1]["date"])).days == 1:
            rs[-1].append(f)
        else:
            rs.append([f])
    for rs in runs.values():
        for fs in rs:
            a, b = (date.fromisoformat(x["date"]) for x in (fs[0], fs[-1]))
            lab = fs[0]["label"] if len(fs) == 1 else f"{a.month}月{a.day}日〜{b.month}月{b.day}日の夜"
            out.append({"text": f"{lab}は、{fs[0]['name']}の{fs[0]['phase']}です。", "fact": fs[0], "dates": [x["date"] for x in fs]})
    return sorted(out, key=lambda x: x["dates"][0])


def peak_lines(star_doc, lines, digest):
    """答えに必ず入れる、流星群の極大の夜の 1 行(1 日だけの質問でも。2026-12-17) → [{text, fact, dates}]。極大の夜が期間に入らなければ空(本人の決定 2026-12-17)。
    ダイジェストでは極大の夜ごと。ほかの答えでは、同じ夜の流星群と月の文(star_calendar)が無いときだけ(あるときはその文を必須にする。stars_verify)。"""
    have = set() if digest else {x["fact"] for x in lines.get("star_calendar") or []}
    out = []
    for f in (star_doc.get("highlights") or {}).get("showers") or []:
        if f.get("phase_kind", "peak") != "peak" or not f.get("peak_time") or f["id"] in have:
            continue
        p = datetime.fromisoformat(f["peak_time"]).astimezone(JST)
        out.append({"text": f"{f['label']}は、{f['name']}の極大({md_label(p.date())} {clock(f['peak_time'], p.date())})の夜です。", "fact": f["id"], "dates": [f["date"]]})
    return out


def sky_facts(hl, counts, facts):
    """月と惑星の事実(棚の highlights.calendar の moon_conjunctions・planets。ホシビヨリ 2026-12-17 の新しい欄。無い棚では空)→
    [{date, label, state, near: [{name, time, separation_deg, alt_deg}], planets: [{name, start, end}]}](どちらかがある夜だけ)。
    - 星の地点がある夜: 月との接近と、見える惑星(時刻は、その夜の地点の晴れ間を合わせた幅の中だけ。見どころと同じ決まり)。
    - 雲の予報を調べていない夜: 月との接近だけ。条件を通った地点が無い夜・月で見送りの夜は書かない。
    座標を照らしていない対象(coordinates_unverified)は事実にしない。"""
    out = []
    for t in counts:
        g = (hl.get("calendar") or {}).get(t["date"]) or {}
        if t["state"] not in ("passed", "not_examined") or "moon_conjunctions" not in g:
            continue
        near = [{"name": x["name"], "time": x["closest_time"], "separation_deg": x["separation_deg"], "alt_deg": x["alt_deg"]}
                for x in g["moon_conjunctions"] if not x["coordinates_unverified"]]
        span = clear_span(facts, t["date"]) if t["state"] == "passed" else None
        planets = [{"name": p["name"], "start": cut[0], "end": cut[1]} for p in g.get("planets") or []
                   for cut in [clip(p["start"], p["end"], span) if span else None] if cut]
        if near or planets:
            out.append({"date": t["date"], "label": t["label"], "state": t["state"], "near": near, "planets": sorted(planets, key=lambda p: datetime.fromisoformat(p["start"]))})
    return out


def sky_lines(star_doc, days, digest):
    """月との接近・見える惑星の決まった文(夜ごとに 1 行)→ [{text, dates}]。ダイジェストには書かない(星や惑星の詳しい話を書かない決まり)。
    見える惑星は、聞かれた日が days 日以内のときだけ(長い期間では、月との接近のある夜だけ)。"""
    sky = [] if digest else (star_doc.get("highlights") or {}).get("sky") or []
    short = len(star_doc["counts"]) <= days
    out = []
    for f in sky:
        d, parts = date.fromisoformat(f["date"]), []
        for x in f["near"]:
            deg = Decimal(str(x["separation_deg"])).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            parts.append(f"{clock(x['time'], d)} ごろに{x['name']}(高さ{int(x['alt_deg'])}度)へ約{deg}度")
        text = ""
        if parts:
            text = f"{f['label']}は、月が、{'、'.join(parts)}まで近づきます。"
        if f["planets"] and short:
            ps = "・".join(f"{p['name']}({clock(p['start'], d)}〜{clock(p['end'], d)})" for p in f["planets"])
            text += f"高さ20度以上に見える惑星は、{ps}です。" if text else f"{f['label']}に高さ20度以上に見える惑星は、{ps}です。"
        if text:
            why = "雲の予報はまだ調べていません。" if f["state"] == "not_examined" else "近づく時刻の雲は見ていません。" if parts else ""
            out.append({"text": text + why, "dates": [f["date"]]})
    return out


def _inside(t, span):
    return datetime.fromisoformat(span[0]) <= datetime.fromisoformat(t) <= datetime.fromisoformat(span[1])


def _slot(key, label, order, cut, peak_time, peak_alt, d):
    """見どころの時間帯 1 つ(切りそろえたあとの時刻 cut)と、その書いてよい表記。"""
    say = [f"{clock(cut[0], d)}〜{clock(cut[1], d)}", clock(cut[0], d), clock(cut[1], d)]
    if peak_time:
        say.append(clock(peak_time, d))
    if peak_alt is not None:
        say += _alt_say(peak_alt)
    return {"key": key, "label": label, "order": order, "start": cut[0], "end": cut[1], "peak_time": peak_time, "peak_alt": peak_alt, "say": say}


def _fact_say(f, d):
    say = [f["name"], *night_says(d), f["label"]] + ([sl["label"] for sl in f["slots"]] if f["kind"] == "star_highlight" else [NOT_VISIBLE_SAY])
    return list(dict.fromkeys(say + [y for sl in f["slots"] for y in sl["say"]]))


def recut(hfacts, sites):
    """見どころの事実(資料の形)を、夜ごとに、sites(星の地点の事実。答えですすめた地点)の晴れ間を合わせた幅(clear_span)に
    切りそろえ直した写し → list(元の dict は変えない。返事の反映2 2026-11-29: 見どころは答えですすめた地点の晴れ間の中だけ)。
    資料の時刻は資料の全地点の幅で切ってあり、すすめた地点は資料の地点なので、資料の時刻をさらに切れば足りる。
    その夜にすすめた地点が無ければ、その夜の事実はそのまま。切りそろえて時間帯が 1 つも残らない対象は slots を空にし、outside を付ける(書けない)。"""
    spans, out = {}, []
    for f in hfacts:
        ds = f["date"]
        if ds not in spans:
            spans[ds] = clear_span(sites, ds)
        span = spans[ds]
        if f["kind"] != "star_highlight" or span is None:
            out.append(f)
            continue
        d = date.fromisoformat(ds)
        slots = []
        for sl in f["slots"]:
            cut = clip(sl["start"], sl["end"], span)
            if cut is None:
                continue
            pt, pa = sl["peak_time"], sl["peak_alt"]
            if pt and not _inside(pt, cut):
                pt, pa = None, None
            slots.append(_slot(sl["key"], sl["label"], sl["order"], cut, pt, pa, d))
        g = dict(f, slots=slots) | ({"outside": True} if not slots else {})
        g["say"] = _fact_say(g, d)
        out.append(g)
    return out


def span_say(sites, ds):
    """その夜(ds)の、すすめた地点の晴れ間(直し方の文に使う)→ 「丹沢湖(山北町) 18:01〜22:46」の並び。"""
    return "・".join(f"{f['name']} {v['say'][0]}" for f in sites if f["date"] == ds for v in f["values"] if v["key"] == "clear_window")


def short_names(brief):
    """星の地点の、2 回目から使ってよい短い名前(市町村を外した名前。「丹沢湖(山北町)」→「丹沢湖」)→ {site_id: 短い名前}(返事の反映2 2026-11-29)。
    資料・verify・控えの文で同じ決まり: 名前が出力の地点の中で 1 つだけ・短すぎない(bare_name_min 以上)・ふつうの語(bare_name_ok)でない・
    山の名前(76 座の名前の形)と重ならない地点だけ。それ以外は今までどおり、いつも市町村つきで書く。"""
    from .common import verify_rules
    R = verify_rules()["stars"]
    idx = brief["stars"]["index"]
    forms = set()
    for m in brief.get("mountain_index") or []:
        n = m["name"]
        forms |= {n, n.split("(")[0]}
        if "(" in n and n.endswith(")"):
            forms.add(n[n.find("(") + 1:-1])
    forms.discard("")
    cnt = {}
    for x in idx:
        cnt[x["name"]] = cnt.get(x["name"], 0) + 1
    out = {}
    for x in idx:
        n = x["name"]
        if (n == x["label"] or cnt[n] > 1 or len(n) < R["bare_name_min"] or n in R["bare_name_ok"]
                or any(n in m or m in n for m in forms)):
            continue
        out[x["id"]] = n
    return out


def B_num(v):
    """数 → 表記(整数なら小数点なし)。"""
    d = Decimal(str(v))
    return format(d.normalize(), "f") if d != d.to_integral() else str(int(d))


def clear_span(facts, ds):
    """その夜(ds)の資料の星の地点(案に入る地点)の晴れ間の時間帯を合わせた幅 → (いちばん早い始まり, いちばん遅い終わり)。
    晴れ間の時間帯のある地点が無ければ None。(利用者の決定 2026-11-29「ウ」。間があいても 1 つの幅にする)"""
    ws = [v["value"] for f in facts if f["date"] == ds for v in f["values"] if v["key"] == "clear_window"]
    if not ws:
        return None
    return min((a for a, _ in ws), key=datetime.fromisoformat), max((b for _, b in ws), key=datetime.fromisoformat)


def _highlights(n, target, pool, nights=None, facts=()):
    """出力の highlights から、星の地点が付く夜の見どころの事実を作る。highlights の無い出力(1.2.0)なら None。
    時刻は、その夜の資料の星の地点(facts。案に入る地点)の晴れ間の時間帯を合わせた幅に切りそろえる(highlight_facts。利用者の決定 2026-11-29)。
    晴れ間の時間帯のある地点が無い夜は、今までどおり、その夜の月の無い時間帯(requested_nights の window_start〜window_end)。"""
    hl = n.get("highlights")
    if not isinstance(hl, dict):
        return None
    names, unver = objects_index(hl)
    out = {"basis": (hl.get("basis") or {}).get("text"), "facts": [], "showers": [], "objects": names, "unverified": unver,
           "unverified_count": 0, "null_nights": []}
    for d in target:
        if not pool.get(d.isoformat()):                  # 星の地点が付かない夜には、見どころを作らない(仮置き)。流星群(暦の事実)だけは作る(2026-12-16)
            out["showers"] += shower_facts(hl, d)
            continue
        nt = (nights or {}).get(d.isoformat()) or {}
        win = (nt["window_start"], nt["window_end"]) if nt.get("window_kind") == "moon_free" and nt.get("window_start") and nt.get("window_end") else None
        r = highlight_facts(hl, d, clear_span(facts, d.isoformat()) or win)
        if r is None:
            out["null_nights"].append(night_label(d))
            continue
        out["facts"] += r[0]
        out["showers"] += r[1]
        out["unverified_count"] += r[2]
    return out


def build(sh, target, origin, now, c, B, interests=(), winter=None, climbing=False):
    """星の部分 → dict(id はまだ無い)。sh は shelf.load_stars の結果(ok)。地点の候補は night_pool に全部、資料に入れるのは facts。
    winter: (冬の通行止めのカード, 外した地点を足すリスト)。closed の地点は候補にしない(2026-12-07 夜 第1部)。"""
    from . import closures as CL
    wcards, wclosed = winter if winter else ([], [])      # climbing: 登山を前提にした質問か(star_access。2026-12-16)
    sc = c["concierge"]["stars"]
    max_km = c["origin"]["max_straight_line_km"]
    mode, why = choose_mode(sh["natives"])
    n, access = SA.apply(sh["natives"][mode], climbing, c)
    sites = {x["site_id"]: x for x in n["site_index"] if x["site_id"] is not None}
    rk = ranks(n)
    nights = {r["night_date"]: r for r in n.get("requested_nights") or []}
    pool, counts, facts = {}, [], []
    for d in target:
        ds = d.isoformat()
        night = nights.get(ds)
        cands = []
        for s in (night or {}).get("sites") or []:
            if s["site_id"] in sites and wcards:
                wdec, wk, wpl = CL.lookup(wcards, "site", s["site_id"], d, c)
                if wdec == "closed":
                    st = sites[s["site_id"]]
                    cand = (s["status"] == "passed" and night["window_kind"] == "moon_free"
                            and B.distance_km(origin["lat"], origin["lon"], st["lat"], st["lon"]) <= max_km)
                    wclosed.append({"type": "site", "id": s["site_id"], "name": st["label"], "forms": list(dict.fromkeys([st["label"], st["name"]])),
                                    "date": d, "candidate": cand, "card": wk, "place": wpl})
                    continue
            if s["status"] != "passed" or s["site_id"] not in sites or night["window_kind"] != "moon_free":      # site_id の無い地点は使わない
                continue
            f = _site_fact(s, night, sites[s["site_id"]], d, (rk.get((ds, s["site_id"])) or (None,))[0], origin, B, c)
            if access.get(s["site_id"]) == SA.MOUNTAINEERING:
                f["access"] = SA.MOUNTAINEERING
                f["say"].append(SA.NOTE)
                wn = SA.winter_note(s, d)                          # 冬山の注意(2026-12-17)。決まった文(star_lifts)に続けて出す
                if wn:
                    f["winter_note"] = wn
                hn = SA.hut_note(d)                                # 冬の山小屋の注意(12〜3 月。2026-12-17 N4)
                if hn:
                    f["hut_note"] = hn
            sn = s.get("site_note") or sites[s["site_id"]].get("site_note")      # 地点の注意の文(棚にあるときだけ。2026-12-17)
            if sn:
                f["site_note"] = sn.rstrip("。")
            if f["distance_km"] <= max_km:
                cands.append(f)
        cands.sort(key=lambda f: site_key(f, f["distance_km"]))
        pool[ds] = cands
        for f in cands[:sc["top_per_night"]]:
            f["selected_by"] = "top"
        facts += cands[:sc["top_per_night"]]
        counts.append(_night_fact(d, night, len(cands), max_km, origin["name"], n["thresholds"]["min_clear_window_hours"], B))
    hl = _highlights(n, target, pool, nights, facts)      # 案に入る地点がそろったら、cut_highlights で作り直す(brief.py。plan のあと)
    e = sh["entry"]
    age = S.age_hours(e, now)
    stale = age is not None and age >= c["collect"]["stale_after_hours"]
    lines = {"star_data_time": (f"星の予報は {data_time_label(e)} 時点のもので、{int(age)} 時間前の古い予報です({runs_text(e.get('model_runs'))})。" if stale
                                else f"星の予報は {time_with_age(e, age)}のものです({runs_text(e.get('model_runs'))})。"),
             "star_mode": (MODE_FEW if mode == "stars" and "milky_way" in interests else "") + MODE_TEXT[mode],
             "star_attribution": (f"星の気象データ: Weather data by Open-Meteo.com(CC BY 4.0)。雲量はホシビヨリ {e.get('version')} が加工した値です。"
                                  "地形は国土地理院 地理院タイル(標高タイル)を加工して作成、光害は NASA Black Marble VNP46A4、"
                                  "地点は © OpenStreetMap contributors(ODbL)、天体位置は JPL DE421 暦(Skyfield経由)です。")}
    ec = [x["label"] for x in counts if x["regime"] == "ECMWF" and x["state"] != "not_examined"]
    if ec:
        lines["star_regime"] = f"{'・'.join(ec)}は、ECMWF の予報だけの夜で、雲量は目安です。"
    if sc.get("odbl_by_origin") and any("origin" in x for x in n["site_index"]):      # 地点の出どころがある出力: ODbL の無い帰属の文も用意する
        lines["star_attribution_plain"] = lines["star_attribution"].replace(ATTR_OSM, "")             # (OSM 由来の地点を使わない答え用)
    _basis_line(lines, hl)
    extra = {"hl": hl, "hl_src": (n, target, pool, nights), "hl_native": n["highlights"]} if hl is not None else {}
    return extra | {"mode": mode, "mode_reason": why, "data_time": e.get("data_time"), "age_hours": age, "stale": stale, "version": e.get("version"),
            "model_runs": e.get("model_runs"),
            "status": e.get("status"), "facts": facts, "counts": counts, "lines": lines, "pool": pool,
            "index": [{"id": x["site_id"], "label": x["label"], "name": x["name"]} for x in n["site_index"] if x["site_id"] is not None]}


def _basis_line(lines, hl):
    lines.pop("star_basis", None)
    if hl and (hl["facts"] or hl["showers"]) and hl["basis"]:
        lines["star_basis"] = f"見られる星や惑星と時刻は、{hl['basis']}です。"


def cut_highlights(star):
    """案に入る星の地点がそろったあと(plan の地点を star["facts"] に足したあと)に、見どころを、その夜の地点の晴れ間を合わせた幅で作り直す。
    見どころの無い出力(hl_src が無い)なら何もしない。"""
    src = star.pop("hl_src", None)
    if src is None:
        return
    star["hl"] = _highlights(*src, facts=star["facts"])
    _basis_line(star["lines"], star["hl"])


# ---------------------------------------------------------------- 一日の流れの案
def _attach(star, f, km, yfact, B, c):
    """地点の事実に、その山からの距離(書いてよい表記)を足す。"""
    if any(x["fact"] == yfact["id"] for x in star["near"]):
        return
    dist = B.distance_say(km, c)
    star["near"].append({"fact": yfact["id"], "mountain_id": yfact["mountain_id"], "name": yfact["name"], "distance_km": round(km, 1),
                         "say": [dist, dist.replace("直線で", "")]})


def _frames(y, s):
    return [{"slot": slot, "label": lab, "kind": kind, "fact": {"mountain": y, "stars": s}.get(kind)} for slot, lab, kind in FRAMES]


def _km(B, a_lat, a_lon, b):
    return B.distance_km(a_lat, a_lon, b["lat"], b["lon"])


def day_mountains(star, all_day, coords, B, c):
    """星の地点の近く(直線 combo.near_km 以内)の、同じ日に主役にできる山 → [(山の事実, 距離)](今の山の並び main_key)。"""
    near = c["combo"]["near_km"]
    out = []
    for f in sorted([f for f in all_day if f["main_ok"]], key=B.main_key):
        lat, lon = coords[f["mountain_id"]]
        km = _km(B, lat, lon, star)
        if km <= near:
            out.append((f, km))
    return out


def plan(stars, facts, all_by_day, coords, star_first, B, c):
    """→ (案のリスト(id なし。事実は id でなく事実そのもの), 資料に足す山の事実, 資料に足す星の事実)。
    並び: 日付 → 起点(興味の語に合うほうを先。仮置き)→ 山が起点は今の山の並び / 星が起点は地点の並び。山の点数と星の順位は比べない。"""
    near = c["combo"]["near_km"]
    add_m, add_s, plans = [], [], []
    have_s = {(f["date"], f["site_id"]): f for f in stars["facts"]}
    have_m = {(f["date"], f["mountain_id"]): f for f in facts}

    def put_s(f, by):
        k = (f["date"], f["site_id"])
        if k not in have_s:
            f["selected_by"] = by
            have_s[k] = f
            add_s.append(f)
        return have_s[k]

    for order, f in enumerate(sorted([f for f in facts if f["main_ok"]], key=lambda f: (f["date"], B.main_key(f)))):      # 山が起点の案
        lat, lon = coords[f["mountain_id"]]
        hits = sorted([(site_key(s, km, list_order=False), s, km) for s in stars["pool"].get(f["date"], []) for km in [_km(B, lat, lon, s)] if km <= near], key=lambda x: x[0])
        star = put_s(hits[0][1], "near") if hits else None
        plans.append({"date": f["date"], "kind": "mountain", "order": order, "y": f, "s": star, "km": hits[0][2] if hits else None,
                      "others": max(0, len(hits) - 1)})
    # 星が起点の案: 夜ごとの枠の地点と、その外で「近くに主役にできる山がある」地点の上位(昼の案を付けられるように。どちらも地点の並びのまま)
    near_m = {(s["date"], s["site_id"]): day_mountains(s, all_by_day.get(s["date"], []), coords, B, c) for ds in stars["pool"] for s in stars["pool"][ds]}
    starts = [s for s in stars["facts"] if s["selected_by"] == "top"]
    for ds, cands in stars["pool"].items():
        extra = [s for s in cands if s not in starts and near_m[(ds, s["site_id"])]]
        starts += [put_s(s, "top_with_mountain") for s in extra[:c["concierge"]["stars"]["with_mountain_per_night"]]]
    for order, s in enumerate(starts):
        ms = near_m[(s["date"], s["site_id"])]
        y = None
        if ms:
            y = ms[0][0]
            k = (y["date"], y["mountain_id"])
            if k not in have_m:
                y["selected_by"] = "star"
                have_m[k] = y
                add_m.append(y)
            y = have_m[k]
        plans.append({"date": s["date"], "kind": "stars", "order": order, "y": y, "s": s, "km": ms[0][1] if ms else None, "others": max(0, len(ms) - 1)})
    first = "stars" if star_first else "mountain"
    plans.sort(key=lambda p: (p["date"], p["kind"] != first, p["order"]))
    return plans, add_m, add_s


def finish(stars, plans, start_line, B, c):
    """id を振り、案を資料の形にする → (資料の stars, 決まった文のリスト, 案のリスト)。"""
    facts = sorted(stars["facts"], key=lambda f: (f["selected_by"] == "digest", f["date"], site_key(f, f["distance_km"])))      # ダイジェストで足した地点(2026-12-07 第2部)は番号をあとに(前からある地点の番号を変えない)
    for i, f in enumerate(facts, 1):
        f["id"] = f"S{i:03d}"
    for i, t in enumerate(stars["counts"], 1):
        t["id"] = f"T{i}"
    hl = stars.get("hl")
    if hl:
        for i, f in enumerate(hl["facts"], 1):
            f["id"] = f"H{i}"
        for i, f in enumerate(hl["showers"], 1):
            f["id"] = f"M{i}"
    out = []
    for i, p in enumerate(plans, 1):
        y, s = p["y"], p["s"]
        if y and s:
            _attach(s, s, p["km"], y, B, c)
        main, add = (y, s) if p["kind"] == "mountain" else (s, y)
        adds = []
        if add:
            adds = [{"kind": "stars" if add is s else "mountain", "fact": add["id"], "distance_km": round(p["km"], 1), "others": p["others"]}]
        frames = _frames(y["id"] if y else None, s["id"] if s else None)
        if hl and s:                                       # 夜の枠に、その夜の見どころを結ぶ(星の地点が付いた枠だけ)
            hs = [f["id"] for f in hl["facts"] if f["date"] == s["date"]]
            ms = [f["id"] for f in hl["showers"] if f["date"] == s["date"]]
            if hs or ms:
                frames[-1] |= {"highlights": hs, "showers": ms}
        out.append({"id": f"P{i}", "date": p["date"], "main": {"kind": p["kind"], "fact": main["id"]}, "adds": adds, "frames": frames})
    L = [{"key": k, "text": stars["lines"][k]} for k in LINE_KEYS + NEW_LINE_KEYS if k in stars["lines"]]
    L += [{"key": "star_lifts", "text": f"{f['label']}の{f['name']}はリフト要の地点で、運行は確かめていません。", "fact": f["id"]}
          for f in facts if f["requires_lift_access"]]
    L += mountaineering_lines([f for f in facts if f.get("access") == SA.MOUNTAINEERING])      # リフトの文と同じ扱い(書いたら必ず写す)
    L += [{"key": "star_lifts", "text": f"{f['label']}の{f['name']}は、{f['site_note']}。", "fact": f["id"]}      # 地点の注意(冬期の通行止めなど)。書いたら必ず写す
          for f in facts if f.get("site_note")]
    L += [{"key": "star_skips", "text": t["line"], "fact": t["id"], "date": t["date"]} for t in stars["counts"] if t["line"]]
    L += [{"key": "star_showers", "text": f["line_text"], "fact": f["id"]} for f in (hl or {}).get("showers") or []]
    L += [{"key": "star_calendar", "text": x["text"], "fact": x["fact"]["id"], "dates": x["dates"]} for x in calendar_lines(stars["counts"], (hl or {}).get("showers") or [])]
    L += [{"key": "star_window_ends", "text": window_end_line(f), "fact": f["id"]} for f in facts if f.get("window_end")]      # 2026-11-29(番号は前からある文のあと)
    for i, x in enumerate(L, start_line):
        x["id"] = f"L{i}"
    doc = {"mode": stars["mode"], "mode_reason": stars["mode_reason"], "data_time": stars["data_time"], "age_hours": stars["age_hours"],
           "stale": stars["stale"], "status": stars["status"], "version": stars["version"], "facts": facts, "counts": stars["counts"],
           "index": stars["index"]}
    if hl is not None:
        doc["highlights"] = {"basis": hl["basis"], "facts": hl["facts"], "showers": [{k: v for k, v in f.items() if k not in ("line_text", "moon_text")} for f in hl["showers"]],
                             "objects": hl["objects"], "unverified": hl["unverified"], "unverified_count": hl["unverified_count"],
                             "null_nights": hl["null_nights"]}
        sky = sky_facts(stars["hl_native"], stars["counts"], facts)
        if sky:                                            # 棚に新しい欄があるときだけ(無い資料の形は変えない)
            doc["highlights"]["sky"] = sky
    return doc, L, out


def mountaineering_lines(mts):
    """登山の地点の決まった文(key star_lifts)。地点ごとに「…は、登山が必要(一般向けではありません)。」。
    冬山・山小屋の注意(winter_note・hut_note)は、同じ夜・同じ文の地点のうち最初の地点の文にだけ続け、その文の facts に
    同じ夜・同じ注意の地点の事実をすべて入れる(どれかを書いたら、その文を写す)。2026-12-18 長時間の作業 L5(仮): 地点ごとに同じ注意が繰り返されていた。
    夜ごとに分けるのは、ほかの夜だけを書いた答えに、書いていない夜の地点の文を求めないため。同じ注意の地点が 1 つなら、今までと同じ文。"""
    note = lambda f: "".join(f"{f[k]}。" for k in ("winter_note", "hut_note") if f.get(k))      # noqa: E731
    first = {}
    for f in mts:
        if note(f):
            first.setdefault((f["date"], note(f)), []).append(f["id"])
    out = []
    for f in mts:
        ids = first.get((f["date"], note(f))) or []
        carrier = bool(ids) and ids[0] == f["id"]
        x = {"key": "star_lifts", "text": f"{f['label']}の{f['name']}は、{SA.NOTE}。" + (note(f) if carrier else ""), "fact": f["id"]}
        if carrier and len(ids) > 1:
            x["facts"] = list(ids)
        out.append(x)
    return out


def lines_out(L):
    out = {k: None for k in LINE_KEYS} | {"star_lifts": [], "star_skips": [], "star_window_ends": []}
    for x in L:
        item = ({"id": x["id"], "text": x["text"]} | ({"fact": x["fact"]} if x.get("fact") else {}) | ({"facts": x["facts"]} if x.get("facts") else {})
                | ({"dates": x["dates"]} if x.get("dates") else {}))
        if x["key"] in ("star_lifts", "star_skips", "star_showers", "star_calendar", "star_window_ends"):
            out.setdefault(x["key"], []).append(item)
        else:
            out[x["key"]] = item
    return out


def all_lines(brief):
    """資料の星の決まった文の全部(星の無い資料なら空)。"""
    L = brief["lines"]
    return ([L[k] for k in LINE_KEYS + NEW_LINE_KEYS if L.get(k)] + list(L.get("star_lifts") or []) + list(L.get("star_skips") or [])
            + list(L.get("star_showers") or []) + list(L.get("star_calendar") or []) + list(L.get("star_window_ends") or []) + ([L["star_lead_time"]] if L.get("star_lead_time") else [])
            + list(L.get("star_peak") or []) + list(L.get("star_sky") or []))


RULES = [
    "星の答えの形: 結論(1〜2文)→ 予報の時点の 1 行(data_time の [L…]。星の時点が入っていないときは、続けて星の時点 star_data_time)→ おすすめは案ごとに時刻の順(朝〜日中の山 → 夜の星 → 晴れ間が終わる理由の決まった文)→ 夜の見どころ(案のあと、空行で分けて夜ごとに 1 回)→ 先の予報(山の何日先・星の何日先)・ECMWF の夜・リフト要の決まった文 → 見送り → 注記 → 分からないこと → 調べた座数・モデルの回(星の時点の文がモデルの回だけのときは、それも)・モード → 出典(山と星)。分からないことから出典までは、答えの末尾の 1 つの段落にまとめる(空行で分けない。2026-12-01)。star_data_time に時点が入っているときは、時点とモードの文を結論のそばに置く(今までどおり)。",
    "案の枠の順番(朝〜日中 → 夜)を変えない。星が主役の質問でも、日中の山 → 夜の星の順に書く。1 つの案に山と星を無理にそろえない(星の付かない案には星を書かない)。",
    "星の地点・時刻・夜を書いた文の終わりに、星の事実の印 [S…] を付ける。地点の名前は、1 回目は「書いてよい表記」の形(市町村つき)で書き、2 回目からは資料の「2 回目からの短い名前」(「丹沢湖(山北町)」→「丹沢湖」)で書く(短い名前の無い地点は、いつも市町村つき。短い名前の文にも [S…] を付ける)。決まった文 [L…] の中の名前はそのまま写す。山の名前も書く文には [Y…] も付ける。",
    "星の夜は「11月28日(土)の夜」「28日(土)の夜」と書く([S…]・[T…] を付けた文には必ず入れる)。「28日から29日」「28〜29日」「28日深夜」と書かない。夜中の 0 時を過ぎた時刻は「翌2:30」と書く。",
    "夜に書けるのは、晴れ間の時間帯・晴れ間の長さ・月の無い時間帯・地点・距離・どちらのモードかだけ。どの星・星座・惑星・流星群が見えるかは書かない(資料に無い)。",
    "星の件数と「調べていない」「条件を通った地点が無い」は、星の件数 [T…] の「書いてよい言い方」か、星の見送りの決まった文 [L…] で書く。「調べていない」と「条件を通らなかった」を混ぜない。山の件数([N…])と星の件数([T…])を 1 つの文に書かない。",
    "山の点数と、星の順位・時間を比べない。星の地点どうしを「いちばん」「最も」で比べない。",
    "山から星の地点までの距離は、案にある組だけ「○○から直線で約○km」と書く([Y…] と [S…] の両方を付ける)。所要時間は書かない。",
    "近くに星の地点が無い山のことは、足りないもの [G…] の「直線 20km 以内に、星を見るのに向いた場所が見つかっていません」の文で書く(自分で言い切らない)。",
    "聞かれた夜の雲の予報が調べられていないとき(足りないもの [G…])は、その文を必ず写す。ECMWF の夜・リフト要の地点・星の何日先の文のある夜を書いたら、その決まった文を必ず写す(星の何日先の文は 2026-12-01)。",
    "[おすすめ] の行には、すすめた山 [Y…] と星 [S…] の id を書く。",
    "すすめた星の地点に「晴れ間が終わる理由」の決まった文 [L…] があれば、その地点の夜の文のすぐあとに必ず写す(月の出か、雲が広がる見込みか。理由を自分で書き足さない)。",
]


# 見どころの事実があるときの決まり(RULES の 5 つ目と入れ替え、最後に足す)
OBJECT_RULE_OLD = RULES[4]
OBJECT_RULE = ("夜に書けるのは、晴れ間の時間帯・晴れ間の長さ・月の無い時間帯・地点・距離・どちらのモードか、と、見どころの事実 [H…]・流星群の事実 [M…] に"
               "ある名前と時刻だけ。事実に無い星・星座・惑星・流星群の名前は書かない(組の名前・座標を照らしていない対象も書かない)。")
HL_RULES = [
    "見どころ [H…]・流星群 [M…] を書いた答えには、見どころの基準の決まった文 [L…](star_basis)を必ず 1 回、そのまま写す。流星群を書いたら、その流星群の決まった文(出現数の目安と注意)も必ず写す。出現数の数字は、その文なしで書かない。",
    "見どころの文には、夜の表記(「28日(土)の夜」)と、時間帯(宵・夜半・明け方)を書き、印 [H…] を付ける。「28日(土)の夜半」「28日(土)の明け方」とは書かない(「28日(土)の夜の明け方」「28日(土)の夜は、明け方に」と書く)。時刻は事実の時刻だけ(0 時を過ぎたら「翌」)。時刻は時間帯の中の目安で、出・入りの時刻ではない。",
    "見どころの文に、月・雲・晴れ間のことを混ぜない(それは星の地点の文 [S…] に、事実の値で書く)。",
    "「見えない」と書けるのは、「今の時期は見えない」の事実 [H…] の対象だけ。見どころに無い対象を「見えない」と書かない(時間帯ごとの上限と、短い時間しか見えない対象は入っていない)。",
    "見どころは、案ごとに書かない。案を書き終えたあとに空行を入れ、夜ごとに 1 つの段落で 1 回だけ書く(案が 2 つで夜の場所が違っても、同じ夜なら 1 回)。案(山の印 [Y…] のある文)の段落に混ぜない。時刻は、答えですすめる星の地点([おすすめ] の [S…])の晴れ間を合わせた幅の中だけ(verify がその幅で照らす)。資料の時刻は資料の全部の地点の幅で切ってあるので、すすめる地点で時刻が変わる夜は、資料の見どころの「すすめる星の地点が … のとき」の時刻で書く(「書かない」とある対象は書かない。2 つ以上の地点をすすめるときは、晴れ間を合わせた幅)。",
]


CALENDAR_RULE = ("星の地点が無い夜でも、流星群と月の決まった文 [L…](star_calendar)は写してよい(聞かれた日が 2 日以内のとき・流星群を聞かれたときは必ず写す。"
                 "ダイジェストには書かない)。極大の夜の 1 行 [L…](star_peak)があれば必ず写す(ダイジェストでも、段のあとに写す)。流星群が「活動している」「よく見える」と書けるのは、活動期間中の事実 [M…] のある夜だけ。「極大の夜」と書けるのは極大の夜だけ。")
SKY_RULE = ("月と惑星・すばるが近づく話と、見える惑星の時間帯は、決まった文 [L…](star_sky)だけで書く(聞かれた日が 2 日以内の星の答えでは必ず写す。長い期間の答えでは写してよい)。"
            "自分の文で「接近」「近づく」「並ぶ」と書かない。この文が無い夜には、月と惑星の接近のことを書かない。")
ODBL_RULE = ("星の帰属の文は 2 つある。OSM 由来の地点(資料に「OSM 由来の地点」とある地点)を 1 つでも書いた・すすめた答えは、ODbL のある文 [L…](star_attribution)を写す。"
             "OSM 由来の地点を書かない答えだけ、ODbL の無い文 [L…](star_attribution_plain)を写してよい。")


def rules(b_stars, plain=False):
    """資料の星の決まり。見どころの事実が無く、ODbL の無い帰属の文も無ければ RULES のまま(段階 3 と同じ)。"""
    h = b_stars.get("highlights")
    out = list(RULES)
    if h and (h["facts"] or h["showers"]):
        out = [OBJECT_RULE if r == OBJECT_RULE_OLD else r for r in RULES] + HL_RULES
    if h and h["showers"]:
        out.append(CALENDAR_RULE)
    if h and h.get("sky"):
        out.append(SKY_RULE)
    return out + ([ODBL_RULE] if plain else [])


def render_md(b):
    """資料の Markdown の星の部分。"""
    st = b["stars"]
    short = short_names(b)
    out = ["## 星(地点と夜)", "", f"- モード: {'星空・星座' if st['mode'] == 'stars' else '天の川'}(答えには、決まった文をそのまま写す)", ""]
    for t in st["counts"]:
        ja = {"passed": "条件を通った地点あり", "moon": "月の理由で見送り", "none_passed": "条件を通った地点なし", "not_examined": "調べていない"}[t["state"]]
        out.append(f"### [{t['id']}] {t['label']}: {ja}" + (f"(予報 {t['regime']})" if t["regime"] else ""))
        out.append("")
        if t["say"]:
            out.append(f"- 書いてよい言い方: {' / '.join(t['say'])}")
        for f in [f for f in st["facts"] if f["date"] == t["date"]]:
            out.append(f"- **[{f['id']}] {f['name']}**({'主軸' if f['group'] == 'primary' else '参考'}の地点・{f['distance_say']})"
                       + (f"・順位 {f['rank']}(書かない)" if f["rank"] else "")
                       + (f"・その夜の中の順位 {f['night_rank']}(書かない)" if f.get("night_rank") else "") + ("・リフト要" if f["requires_lift_access"] else "")
                       + (f"・{SA.NOTE}" if f.get("access") else "")
                       + ("・OSM 由来の地点(帰属は ODbL のある文)" if "origin" in f and is_osm(f) else ""))
            for v in f["values"]:
                out.append(f"  - {v['name']}: {v['say'][0]}")
            for x in f["near"]:
                out.append(f"  - {x['name']}({x['fact']})から{x['say'][0]}")
            out.append(f"  - 書いてよい表記: {' / '.join(f['say'])}")
            if f["site_id"] in short:
                out.append(f"  - 2 回目からの短い名前: {short[f['site_id']]}")
        out.append("")
    h = st.get("highlights")
    if h is not None:
        out += render_highlights(h, st["facts"])
    return out


def narrowed(h, sites, ds):
    """その夜の見どころの時刻が、すすめる地点で変わるとき → [(地点の並び, [(時間帯, 対象, 変わったあとの表記)])](返事の反映2 2026-11-29)。
    地点は、変わり方が同じものをまとめる。資料の時刻のままの地点は入れない。"""
    fs = [f for f in h["facts"] if f["date"] == ds and f["kind"] == "star_highlight"]
    groups = {}
    for s in [s for s in sites if s["date"] == ds]:
        diff = []
        for a, b in zip(fs, recut(fs, [s])):
            new = {sl["key"]: sl for sl in b["slots"]}
            for sl in a["slots"]:
                n = new.get(sl["key"])
                if n is None:
                    diff.append((sl["label"], a, "書かない(晴れ間の外)"))
                elif n["say"] != sl["say"]:
                    diff.append((sl["label"], a, n["say"][0]))
        if diff:
            key = tuple((x, f["id"], y) for x, f, y in diff)
            groups.setdefault(key, ([], diff))[0].append(s)
    return list(groups.values())


def render_highlights(h, sites=()):
    out = ["## 夜に見られる星や惑星(見どころ。星の地点が付く夜だけ)", ""]
    if h["basis"]:
        out.append(f"- 基準: {h['basis']}(答えには、決まった文 star_basis をそのまま写す)")
    if h["unverified_count"]:
        out.append(f"- 座標を照らしていない対象 {h['unverified_count']} 件は、事実にしていない(書かない): {'・'.join(h['unverified'])}")
    if h["null_nights"]:
        out.append(f"- 見どころの無い夜(暗い時間帯が無い・調べていない): {'・'.join(h['null_nights'])}")
    out.append("- 「見えない」と書けるのは「今の時期は見えない」の事実だけ。見どころに無い対象を見えないと書かない")
    out.append("")
    for ds in sorted({f["date"] for f in h["facts"] + h["showers"]}):
        fs = [f for f in h["facts"] if f["date"] == ds]
        lab = (fs or [f for f in h["showers"] if f["date"] == ds])[0]["label"]
        out += [f"### {lab}", ""]
        for key, ja in SLOTS:
            row = sorted([(sl["order"], f, sl) for f in fs for sl in f["slots"] if sl["key"] == key], key=lambda x: x[0])
            if row:
                out.append(f"- {ja}: " + "、".join(f"[{f['id']}] {f['name']}({sl['say'][0]}"
                                                   + (f"・最も高いのは {clock(sl['peak_time'], date.fromisoformat(ds))}・{sl['say'][-2]}" if sl["peak_time"] and sl["peak_alt"] is not None else "")
                                                   + ")" for _, f, sl in row))
        for ss, diff in narrowed(h, sites, ds):
            ids = "・".join(f"[{x['id']}]" for x in ss)
            out.append(f"- すすめる星の地点が {ids}{' のどれか 1 つ' if len(ss) > 1 else ''}のとき: " + "、".join(f"{ja}の [{f['id']}] {f['name']}は {say}" for ja, f, say in diff))
        hid = [f for f in fs if f["kind"] == "star_hidden"]
        if hid:
            out.append("- 今の時期は見えない: " + "、".join(f"[{f['id']}] {f['name']}" for f in hid))
        for f in [f for f in h["showers"] if f["date"] == ds]:
            out.append(f"- 流星群 [{f['id']}] {f['name']}: 書いてよい表記: {' / '.join(f['say'])}(決まった文の出現数の目安と注意を必ず写す)")
        out.append("")
    return out


def render_plans(b):
    facts = {f["id"]: f for f in b["facts"]} | {f["id"]: f for f in b["stars"]["facts"]} | {f["id"]: f for f in (b.get("nature") or {}).get("facts", [])}
    out = ["## 一日の流れの案(枠は時刻の順。順番を変えない)", ""]
    if not b["plans"]:
        return out + ["(なし。おすすめにできる山も星の地点もありません)"]
    for p in b["plans"]:
        parts = []
        for fr in p["frames"]:
            if fr["fact"]:
                parts.append(f"{fr['label']} {fr['fact']} {facts[fr['fact']]['name']}")
            elif fr["kind"] != "nature":
                parts.append(f"{fr['label']} なし")
        tail = f"(間は直線 {p['adds'][0]['distance_km']}km。ほかに近い候補 {p['adds'][0]['others']} 件)" if p["adds"] and "others" in p["adds"][0] else ""
        out.append(f"- {p['id']}: {p['date']}({ {'mountain': '山', 'stars': '星', 'nature': '生きもの'}[p['main']['kind']] }が起点) " + " → ".join(parts) + tail)
    return out
