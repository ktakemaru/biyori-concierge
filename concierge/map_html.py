"""動かせる答えの地図(2026-12-07 夜の自動運転 第8部。docs/answer-map.md の「動かせる地図」)。
python -X utf8 -m concierge map --brief <id> --html [--out <ファイル>] → 1 つで完結した HTML(外のファイル・フォント・地図サービス・スクリプトを読まない。通信しない)。

置くのは、資料(briefs/<id>.json)と手元の棚の値だけ(AI が場所や数字を足さない)。
- 表示する場所の 4 段階: 1 すすめた場所 / 2 資料にあるほかの候補 / 3 行ける山を全部(棚。足切り以上・距離の範囲)と生きものの候補(資料の nature.map_pool)/ 4 星の主な地点を全部(棚の requested_nights[].sites の主な地点で条件を通ったもの)。
- 時間帯のボタン: 答えに入っている種類で決める(2026-12-16)。山・生きものだけ = 日ごと、星だけ = 夜ごと、どちらもある = 昼と夜。「全部」は無い。最初はおすすめの 1 位の時間帯。
- 夜の雲: 棚の requested_nights[].cloud_all(ホシビヨリ 2026-12-07 の新しい欄)を 0.25 度のマスで平均して 3 段階。無ければ雲を出さない。
  既定では出さない(config.yaml の concierge.map.html.show_cloud。利用者の決定 2026-12-08: 昼に雲が無く夜だけ雲が出るのは違和感がある)。
- 冬の通行止め(第1部のカード): closed の地点はどの段階にも出さない。partial・unknown は押したときの文に注意を入れる。
動かない SVG(concierge/map.py の render)は変えない。"""
import json
import math
from datetime import date
from html import escape as hesc
from pathlib import Path

from . import closures as CL
from . import map as M
from . import nature as NT
from . import star_access as SA
from . import stars as ST
from .common import config

W, H_MAP = 380, 416                       # 図(枠と輪と雲とマーク)の大きさ。枠は x 10〜370、y 8〜408.2(付録A)
FX0, FX1, FY0, FY1 = 10, 370, 8, 408.2
LON0, LAT0 = 137.2, 37.75                 # 見本の枠: 経度 137.2〜140.9、北の端 37.75
K0 = (FX1 - FX0) / (140.9 - 137.2)        # 経度 1 度の幅(枠の幅 ÷ 3.7 度)
CELL = 0.25                               # 雲のマスの大きさ(度。ホシビヨリの ECMWF の格子と同じ切り方)
R_TIER = {1: 10, 2: 6.5, 3: 5.5, 4: 5}    # マークの半径(付録A)
TWO_ROWS_OVER = 7                         # ボタンがこれより多ければ 2 段に並べる(横に流さない。本人の決定 2026-12-15)
HIT_R = 11                                # 小さいマークの当たりの丸(押しやすさ)
COAST = "#8F8C7E"
CLOUD = "#7C8FB0"
HATCH = "#5F5E5A"
RIM = {"注意": "#EF9F27", "警戒": "#D9482B", "危険": "#D9482B"}
KIND_CODE = {"mountain": "m", "stars": "s", "autumn_leaves": "l", "flowers": "f", "birds": "b"}
WD = "月火水木金土日"
TIER_TEXT = {1: "答えですすめた場所だけ", 2: "資料にあるほかの候補も", 3: "行ける山を全部(対象の日に点数が基準以上で、出発地から直線 {km}km まで)",
             "3n": "生きものの候補も(出発地から直線 {km}km まで)", "3mn": "行ける山(対象の日に点数が基準以上)と生きものの候補を全部(出発地から直線 {km}km まで)",
             4: "星の主な地点も全部(その夜に条件を通った地点。出発地から直線 {km}km まで)"}


def _hc(c=None):
    """地図(HTML)の設定(config.yaml の concierge.map.html。仮置き)。"""
    mc = (((c or config()).get("concierge") or {}).get("map") or {}).get("html") or {}
    return {"cloud_many_pct": mc.get("cloud_many_pct", 60), "rings_km": mc.get("rings_km", [100, 200]), "start_tier": mc.get("start_tier", 3),
            "pad_deg": mc.get("pad_deg", 0.1), "show_cloud": bool(mc.get("show_cloud", False))}


class Frame:
    """位置の計算(map.Frame と同じ式。経度 1 度の幅 × 111.0/90.4 が緯度 1 度)。枠に入らない場所があるときだけ広げる。"""

    def __init__(self, pts, pad):
        self.k, self.lon0, self.lat0 = K0, LON0, LAT0
        self.expanded = bool(pts) and not all(self.inside(lat, lon, 6) for lat, lon in pts)
        if self.expanded:
            lon1, lat1 = LON0 + (FX1 - FX0) / K0, LAT0 - (FY1 - FY0) / (K0 * M.ASPECT)
            a = min(min(p[1] for p in pts) - pad, LON0)
            b = max(max(p[1] for p in pts) + pad, lon1)
            s = min(min(p[0] for p in pts) - pad, lat1)
            n = max(max(p[0] for p in pts) + pad, LAT0)
            self.k = min((FX1 - FX0) / (b - a), (FY1 - FY0) / ((n - s) * M.ASPECT))
            cx, cy = (a + b) / 2, (s + n) / 2
            self.lon0 = cx - (FX1 - FX0) / (2 * self.k)
            self.lat0 = cy + (FY1 - FY0) / (2 * self.k * M.ASPECT)

    def xy(self, lat, lon):
        return FX0 + (lon - self.lon0) * self.k, FY0 + (self.lat0 - lat) * self.k * M.ASPECT

    def inside(self, lat, lon, m=0):
        x, y = self.xy(lat, lon)
        return FX0 + m <= x <= FX1 - m and FY0 + m <= y <= FY1 - m

    def bounds(self):
        return self.lon0, self.lon0 + (FX1 - FX0) / self.k, self.lat0 - (FY1 - FY0) / (self.k * M.ASPECT), self.lat0

    def km_px(self):
        return self.k / 90.4


def _f(v):
    return f"{v:.1f}"


def _md(ds):
    d = date.fromisoformat(ds)
    return f"{d.month}月{d.day}日({WD[d.weekday()]})"


def _wd(ds):
    return WD[date.fromisoformat(ds).weekday()]


def kinds_in(brief, ids=None):
    """答えに入っている種類 → {"mountain", "stars", "nature"} の一部(2026-12-16)。資料の中身だけで決める(質問の文は読み直さない)。
    星・生きもの = 資料にその部分がある(聞かれたときだけ入る)。山 = 山の興味の語か名指しの山があるとき、または星も生きものも無いとき
    (星だけ・生きものだけの質問の資料にも、組み合わせ用の山の事実は入っている)。答えですすめた場所(ids)の種類は、いつも入れる(見えなくしない)。"""
    f = brief.get("filters") or {}
    out = {k for k in ("stars", "nature") if brief.get(k)}
    if f.get("interest_resolved") or f.get("mountains") or not out:
        out.add("mountain")
    return out | {{"Y": "mountain", "S": "stars", "E": "nature"}[i[0]] for i in ids or [] if i[:1] in ("Y", "S", "E")}


def slot_keys(brief, ids=None):
    """対象の日 → 時間帯のボタン [(key, ボタンの名前)]。昼(山・生きもの)だけの答えは日ごと「土曜」、星だけは夜ごと「土曜の夜」、
    どちらもある答えは「土曜の昼」「土曜の夜」。同じ曜日が 2 回ある長い期間は「19日(土)」の形(2026-12-16)。"""
    kinds = kinds_in(brief, ids)
    day, night = bool(kinds & {"mountain", "nature"}), "stars" in kinds
    days = [(d["date"], d.get("weekday") or _wd(d["date"])) for d in (brief.get("when") or {}).get("days") or []]
    twice = len({w for _, w in days}) < len(days)
    out = []
    for ds, w in days:
        name = f"{date.fromisoformat(ds).day}日({w})" if twice else f"{w}曜"
        if day:
            out.append((f"{ds}:day", name + ("の昼" if night else "")))
        if night:
            out.append((f"{ds}:night", name + "の夜"))
    return out


def first_slot(slots, ps, ids):
    """最初に開くボタン: おすすめの 1 位(ids の先頭から見て、地図に置けた最初の場所)がある時間帯。無ければ最初のボタン。"""
    for i in ids or []:
        for p in ps:
            if i in p["by_id"]:
                return next((k for k, _ in slots if k in p["by_id"][i]), slots[0][0])
    return slots[0][0] if slots else ""


def load_cities(path=None):
    p = Path(path) if path else M.HERE / "cities.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [x for x in d.get("cities") or [] if isinstance(x.get("lat"), (int, float)) and isinstance(x.get("lon"), (int, float))]


# ---- 場所を集める ----

def _winter_note(cards, ptype, pid, d, c):
    dec, k, pl = CL.lookup(cards, ptype, pid, date.fromisoformat(d), c)
    if dec == "closed":
        return "closed"
    if dec == "partial":
        return pl.get("caution") or k["text"]
    if dec == "unknown":
        return ((c.get("concierge") or {}).get("winter") or {}).get("unknown_text")
    return None


def _fact_info(fid, f):
    """資料の事実 → (時間帯の key, 押したときの文)。"""
    if fid.startswith("Y"):
        hz = f.get("hazard_level")
        from .brief import num
        return f"{f['date']}:day", f"{_md(f['date'])} {num(f['score'])}点・危険信号 {hz or 'なし'}", hz
    if fid.startswith("S"):
        hrs = next((s for s in f.get("say") or [] if s.startswith("約") and s.endswith("時間")), None)
        return f"{f['date']}:night", f"{_md(f['date'])}の夜" + (f" 晴れ間 {hrs.replace(' ', '')}" if hrs else ""), None
    txt = f.get("phrase") or f.get("outlook") or f.get("state") or ""
    return "day", (txt or "今年の現況・時期の目安は資料のとおり"), None


def collect(brief, ids, shelf_dir=None, c=None, cards=None):
    """→ (場所のリスト, 数え)。場所: {key, tier, kind, name, label, lat, lon, slots: {slot: 文}, hz: {slot: 段階}, note}。
    同じ場所が複数の段階に当たるときは、小さい段階に 1 回だけ。closed の地点は出さない。"""
    from . import brief as B
    c = c or config()
    cards = CL.load() if cards is None else cards
    org = brief["origin"]
    max_km = (brief.get("limits") or {}).get("max_straight_line_km") or 250
    days = [d["date"] for d in (brief.get("when") or {}).get("days") or []]
    Y = {f["id"]: f for f in brief.get("facts") or []}
    S = {f["id"]: f for f in (brief.get("stars") or {}).get("facts") or []}
    E = {f["id"]: f for f in (brief.get("nature") or {}).get("facts") or []}
    picks = [i for i in dict.fromkeys(ids or []) if i in Y or i in S or i in E]
    places = {}

    def key_of(fid, f):
        if fid.startswith("Y"):
            return ("Y", f["mountain_id"])
        if fid.startswith("S"):
            return ("S", f["site_id"])
        return ("E", f.get("place_id") or f["name"])

    def add(key, tier, kind, name, lat, lon, slot, text, hz=None, base=None, note=None, fid=None):
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            return False
        p = places.get(key)
        if p is None:
            p = places[key] = {"key": key, "tier": tier, "kind": kind, "name": name, "base": base or name, "lat": float(lat), "lon": float(lon),
                               "slots": {}, "hz": {}, "notes": [], "ids": [], "by_id": {}, "st": {}}
        elif tier < p["tier"]:
            p["tier"] = tier
        p["st"][slot] = min(tier, p["st"].get(slot, tier))           # その時間帯での段階(土曜にすすめた山が、日曜はただの候補、のことがある)
        if slot and slot not in p["slots"]:
            p["slots"][slot] = text
            if hz:
                p["hz"][slot] = hz
        if note and note not in p["notes"]:
            p["notes"].append(note)
        if fid and fid not in p["ids"]:
            p["ids"].append(fid)
        if fid in E and tier == 1 and NT.has_current(E[fid]):
            p["current"] = True                                       # 今年の現況のある生きものの名所(★ の判定。2026-12-16)
            p["current_date"] = max(filter(None, (p.get("current_date"), NT.latest_current(E[fid]))), default=None)
        if fid:
            p["by_id"].setdefault(fid, []).append(slot)
        return True

    no_coord = []
    short = {}
    if brief.get("stars"):
        from . import stars as ST
        short = ST.short_names(brief)
    for tier, fids in ((1, picks), (2, [i for i in list(Y) + list(S) + list(E) if i not in picks])):
        for fid in fids:
            f = Y.get(fid) or S.get(fid) or E.get(fid)
            kind = M._kind(fid, f)
            slot, text, hz = _fact_info(fid, f)
            note = None
            if fid.startswith("Y"):
                note = _winter_note(cards, "mountain", f["mountain_id"], f["date"], c)
                base = f["name"].split("(")[0]
            elif fid.startswith("S"):
                note = _winter_note(cards, "site", f["site_id"], f["date"], c)
                base = short.get(f["site_id"], f["name"])
            else:
                base = f["name"]
                if tier > 1 and NT.off_season(f):                  # 例年の時期の外の種の名所は、すすめたときだけ出す(2026-12-16)
                    continue
            if note == "closed":
                continue
            slots = [slot] if slot != "day" else [f"{d}:day" for d in days]
            ok = True
            for s_ in slots:
                ok = add(key_of(fid, f), tier, kind, f["name"], f.get("lat"), f.get("lon"), s_, text, hz, base, note, fid) and ok
            if not ok and tier == 1 and f["name"] not in no_coord:
                no_coord.append(f["name"])
    # 段階 3: 行ける山を全部(棚の山の予報。対象の日に点数が基準以上・距離の範囲・冬の通行止めで閉じていない)
    sd = Path(shelf_dir) if shelf_dir else None
    mountains, props = _shelf_mountains(sd)
    for d in days:
        for mt in mountains:
            p = props.get((d, mt["id"]))
            if p is None:
                continue
            sc = ((p.get("suitability") or {}).get("score") or {}).get("value")
            if sc is None or sc < B.GO_THRESHOLD or B.distance_km(org["lat"], org["lon"], mt["lat"], mt["lon"]) > max_km:
                continue
            note = _winter_note(cards, "mountain", mt["id"], d, c)
            if note == "closed":
                continue
            worst = max((B.LEVEL_RANK.get(h["level"], 0) for h in B._hazards(p)), default=0)
            lv = {0: None, 1: "注意", 2: "警戒", 3: "危険"}.get(worst)
            add(("Y", mt["id"]), 3, "mountain", mt["name"], mt["lat"], mt["lon"], f"{d}:day",
                f"{_md(d)} {B.num(sc)}点・危険信号 {lv or 'なし'}", lv, mt["name"].split("(")[0], note)
    # 段階 3: 生きものの候補(資料の nature.map_pool。答えですすめた場所・資料の事実の場所は、上で小さい段階に入っている)
    for f in (brief.get("nature") or {}).get("map_pool") or []:
        for d in days:
            add(("E", f.get("place_id") or f["name"]), 3, f["subject"], f["name"], f.get("lat"), f.get("lon"), f"{d}:day",
                f.get("line") or "今年の様子は資料にありません")
    # 段階 4: 星の主な地点(棚の requested_nights[].sites の主な地点で、条件を通ったもの)
    stars, index = _shelf_stars(sd)
    stars = SA.apply(stars, SA.climbing(brief.get("question"), c), c)[0]      # 登山が必要な地点は、登山を前提にした質問のときだけ(2026-12-16)
    rn = {r["night_date"]: r for r in (stars or {}).get("requested_nights") or []}
    for d in days:
        r = rn.get(d)
        for s in (r or {}).get("sites") or []:
            if not s.get("is_primary") or s.get("status") != "passed" or not s.get("site_id"):
                continue
            si = index.get(s["site_id"])
            if not si or B.distance_km(org["lat"], org["lon"], si["lat"], si["lon"]) > max_km:
                continue
            note = _winter_note(cards, "site", s["site_id"], d, c)
            if note == "closed":
                continue
            hrs = s.get("clear_hours")
            add(("S", s["site_id"]), 4, "stars", s.get("site_name") or si.get("name"), si["lat"], si["lon"], f"{d}:night",
                f"{_md(d)}の夜" + (f" 晴れ間 約{B.num(round(hrs, 1))}時間" if isinstance(hrs, (int, float)) else ""), None, None, note)
    out = sorted(places.values(), key=lambda p: (p["tier"], p["kind"], p["name"]))
    for p in out:
        if p["kind"] in ("mountain", "stars"):
            ds = sorted({s.split(":")[0] for s in p["slots"] if p["tier"] > 1 or p["st"][s] == 1})      # すすめた場所の名前には、すすめた日だけ
            ws = "".join(_wd(x) for x in ds)
            p["label"] = p["base"] + (f"({ws}{'の夜' if p['kind'] == 'stars' else ''})" if ws else "")
        else:
            p["label"] = p["base"]
    return out, {"no_coord": no_coord, "stars": stars, "rn": rn, "index": index}


def _shelf_mountains(base):
    from .common import read_json
    if base is None:
        return [], {}
    ms = (read_json(Path(base) / "yamabiyori" / "mountains.json") or {}).get("mountains") or []
    props = {}
    for p in (read_json(Path(base) / "proposals" / "yamabiyori.json") or {}).get("proposals") or []:
        mid = ((p.get("place") or {}).get("site_ref") or "").replace("yamabiyori:", "")
        props[((p.get("time_window") or {}).get("start") or "")[:10], mid] = p
    return ms, props


def _shelf_stars(base):
    from .common import read_json
    if base is None:
        return {}, {}
    st = read_json(Path(base) / "hoshibiyori" / "stars.json") or {}
    index = {s["site_id"]: s for s in st.get("site_index") or [] if s.get("site_id") and isinstance(s.get("lat"), (int, float))}
    return st, index


# ---- 夜の雲 ----

def cloud_cells(stars, index, night, fr, many_pct):
    """→ (マスのリスト [(x, y, w, h, 段階 0/1/2 か None = 地点が無い)], 予報の種類) か (None, None)(棚に cloud_all が無い)。"""
    r = next((x for x in (stars or {}).get("requested_nights") or [] if x.get("night_date") == night), None)
    if not r or not isinstance(r.get("cloud_all"), dict):
        return None, None
    low = ((stars or {}).get("thresholds") or {}).get("cloud_obstruction_threshold_pct", 30)
    acc = {}
    for sid, v in r["cloud_all"].items():
        s = index.get(sid)
        if s is None or not isinstance(v, (int, float)):
            continue
        k = (math.floor(s["lat"] / CELL), math.floor(s["lon"] / CELL))
        acc.setdefault(k, []).append(float(v))
    lon_a, lon_b, lat_a, lat_b = fr.bounds()
    out = []
    for j in range(math.floor(lat_a / CELL), math.floor(lat_b / CELL) + 1):
        for i in range(math.floor(lon_a / CELL), math.floor(lon_b / CELL) + 1):
            x0, y1 = fr.xy(j * CELL, i * CELL)
            x1, y0 = fr.xy((j + 1) * CELL, (i + 1) * CELL)
            vs = acc.get((j, i))
            lv = None if not vs else (0 if sum(vs) / len(vs) < low else 1 if sum(vs) / len(vs) < many_pct else 2)
            out.append((x0, y0, x1 - x0, y1 - y0, lv))
    return out, r.get("forecast_regime")


# ---- HTML ----

def _mark_svg(kind, r, rims=None):
    """rims: {時間帯の key: 危険信号の段階}。縁は時間帯ごとに描き、選んだ時間帯のものだけを出す(2026-12-16)。"""
    s = r / 12.0
    inner = M.MARKS[kind]
    rim_svg = "".join(f'<circle class="rm" data-slot="{k}" r="{12 + 1.2 / s:.1f}" fill="none" stroke="{RIM[v]}" stroke-width="{2 / s:.2f}"/>'
                      for k, v in sorted((rims or {}).items()))
    return f'<g transform="scale({s:.3f})">{inner}{rim_svg}</g>'


def render_html(brief, ids, shelf_dir=None, c=None, land=None, cities=None, cards=None, photos=None):
    """→ (HTML の文字列, 情報 {counts, slots, cloud, marks})。同じ資料・同じ棚なら同じ出力。
    photos(place_photos.fetch の戻り値 {場所の ID か名前: [写真]}。2026-12-17): すすめた場所の写真が 1 枚でもあるときだけ、地図の下にカードを出す。
    1 枚も無ければ、今までと同じ出力。"""
    c = c or config()
    hc = _hc(c)
    land = M.load_land() if land is None else land
    cities = load_cities() if cities is None else cities
    ps, extra = collect(brief, ids, shelf_dir, c, cards)
    slots = slot_keys(brief, ids)
    keys = {k for k, _ in slots}
    if kinds_in(brief, ids) == {"nature"}:                         # 生きものだけを聞いた質問: 山と星のマークを置かない(本人の決定 2026-12-16)
        ps = [p for p in ps if p["kind"] not in ("mountain", "stars")]
    ps = [p for p in ps if keys & set(p["slots"])]                  # 出すボタンの無い種類(星だけの答えの山など)は置かない
    org = brief["origin"]
    max_km = (brief.get("limits") or {}).get("max_straight_line_km") or 250
    fr = Frame([(p["lat"], p["lon"]) for p in ps if p["tier"] <= 2] + [(org["lat"], org["lon"])], hc["pad_deg"])
    lon_a, lon_b, lat_a, lat_b = fr.bounds()
    if land is not None:
        bx = land["bbox"]
        if not (bx[0] <= lon_a and lon_b <= bx[2] and bx[1] <= lat_a and lat_b <= bx[3]):
            land = None
    ox, oy = fr.xy(org["lat"], org["lon"])
    pos1 = [list(fr.xy(p["lat"], p["lon"])) for p in ps if p["tier"] == 1]
    r1 = R_TIER[1]                                                  # この図(幅 380)の枠に収める(2026-12-08。map.spread の既定は幅 680 の図の枠)
    M.spread(pos1, [[ox, oy]], 20, bounds=(FX0 + r1, FX1 - r1, FY0 + r1, FY1 - r1))
    k1 = 0
    for p in ps:
        p["x"], p["y"] = fr.xy(p["lat"], p["lon"])
        if p["tier"] == 1:
            p["x"], p["y"] = pos1[k1]
            k1 += 1
    ps = [p for p in ps if FX0 <= p["x"] <= FX1 and FY0 <= p["y"] <= FY1]
    counts = {t: sum(1 for p in ps if p["tier"] <= t) for t in (1, 2, 3, 4)}
    shots = [(p, photos[p["key"][1]]) for p in ps if p["tier"] == 1 and p["key"][0] == "E" and (photos or {}).get(p["key"][1])]
    for p in ps if shots else []:
        p["card"] = next((i for i, (q, _) in enumerate(shots) if q is p), -1)
    svg = [f'<svg id="bm" viewBox="0 0 {W} {H_MAP}" width="100%" role="{"group" if shots else "img"}" style="touch-action:manipulation;display:block" font-family="sans-serif">',
           f'<title>{M.NAME}</title>',
           f'<defs><clipPath id="fc"><rect x="{FX0}" y="{FY0}" width="{FX1 - FX0}" height="{_f(FY1 - FY0)}" rx="8"/></clipPath>'
           f'<pattern id="hx" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
           f'<line x1="0" y1="0" x2="0" y2="6" stroke="{HATCH}" stroke-opacity="0.45" stroke-width="0.9"/></pattern></defs>',
           f'<g clip-path="url(#fc)"><rect x="{FX0}" y="{FY0}" width="{FX1 - FX0}" height="{_f(FY1 - FY0)}" fill="{M.SEA if land else "#FFFFFF"}"/>']
    land_d = ""
    if land is not None:
        mfr = _MapFrameAdapter(fr)
        land_d = " ".join(M._land_paths(land, mfr))
        svg.append(f'<path d="{land_d}" fill="{M.LAND}" stroke="{COAST}" stroke-width="0.7"/>')
    cloud_any, regimes = False, {}
    for key, _ in slots:
        if not hc["show_cloud"] or not key.endswith(":night"):
            continue
        cells, regime = cloud_cells(extra["stars"], extra["index"], key.split(":")[0], fr, hc["cloud_many_pct"])
        if cells is None:
            continue
        cloud_any = True
        regimes[key] = regime
        g = [f'<g class="cl" data-slot="{key}" style="display:none">']
        for x, y, w, h, lv in cells:
            if lv is None:
                g.append(f'<rect x="{_f(x)}" y="{_f(y)}" width="{_f(w + 0.4)}" height="{_f(h + 0.4)}" fill="url(#hx)"/>')
            elif lv:
                g.append(f'<rect x="{_f(x)}" y="{_f(y)}" width="{_f(w + 0.4)}" height="{_f(h + 0.4)}" fill="{CLOUD}" fill-opacity="{0.34 if lv == 1 else 0.66}"/>')
        g.append("</g>")
        svg += g
    if land_d and cloud_any:                                       # 海岸線を雲の上にもう一度
        svg.append(f'<path d="{land_d}" fill="none" stroke="{COAST}" stroke-width="0.7"/>')
    for km in hc["rings_km"]:
        r = km * fr.km_px()
        svg.append(f'<circle cx="{_f(ox)}" cy="{_f(oy)}" r="{_f(r)}" fill="none" stroke="{M.RING}" stroke-width="0.8" stroke-dasharray="4 4"/>')
        svg.append(f'<text x="{_f(ox + r * 0.71 + 3)}" y="{_f(oy - r * 0.71 - 3)}" font-size="10" fill="{M.INK}">{km}km</text>')
    boxes = [(p["x"] - R_TIER[p["tier"]], p["y"] - R_TIER[p["tier"]], p["x"] + R_TIER[p["tier"]], p["y"] + R_TIER[p["tier"]]) for p in ps]
    for ct in cities:                                              # 都市の点(マークと重なる都市は出さない)
        x, y = fr.xy(ct["lat"], ct["lon"])
        if not (FX0 + 4 <= x <= FX1 - 4 and FY0 + 4 <= y <= FY1 - 4):
            continue
        if any(M._overlap((x - 3, y - 3, x + 3 + M.text_w(ct["name"], 10), y + 3), b) for b in boxes) or math.hypot(x - ox, y - oy) < 10:
            continue
        svg.append(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="2" fill="{M.INK}"/><text x="{_f(x + 4)}" y="{_f(y - 3)}" font-size="10" fill="{M.INK}">{hesc(ct["name"])}</text>')
    by_id = {i: p for p in ps for i in p["ids"]}
    for tier in (4, 3, 2):                                         # 重なる順: 段階 4 → 3 → 2 → 線 → 段階 1 → 出発地 → ラベル
        g = [f'<g id="g{tier}">']
        for p in [q for q in ps if q["tier"] == tier]:
            g.append(_mark_g(p))
        g.append("</g>")
        svg += g
    for y_, s_ in M.pairs(brief, ids or []):
        a, b = by_id.get(y_), by_id.get(s_)
        if a and b and a is not b:
            sl = " ".join(sorted(set(_picked(a)) | set(_picked(b))))
            svg.append(f'<line class="pr" data-slots="{sl}" x1="{_f(a["x"])}" y1="{_f(a["y"])}" x2="{_f(b["x"])}" y2="{_f(b["y"])}" stroke="{M.INK}" stroke-width="1.5"/>')
    svg.append('<g id="g1">' + "".join(_mark_g(p) for p in ps if p["tier"] == 1) + "</g>")
    svg.append(f'<g transform="translate({_f(ox)},{_f(oy)})">{M.MARKS["origin"]}</g>')
    lab_marks = [{"x": p["x"], "y": p["y"], "label": p["label"], "box": boxes[i]} for i, p in enumerate(ps) if p["tier"] == 1]
    lab_marks.append({"x": ox, "y": oy, "label": f"{org['name']}(出発地)", "box": (ox - 7, oy - 7, ox + 7, oy + 7)})
    lab_pos = _labels(lab_marks, [b for i, b in enumerate(boxes) if ps[i]["tier"] == 1] + [(ox - 7, oy - 7, ox + 7, oy + 7)])
    t1 = [p for p in ps if p["tier"] == 1]
    for i, (m, (x, y, anc)) in enumerate(zip(lab_marks, lab_pos)):
        sl = " ".join(_picked(t1[i])) if i < len(t1) else "*"
        svg.append(f'<text class="lb" data-slots="{sl}" x="{_f(x)}" y="{_f(y)}" text-anchor="{anc}">{hesc(m["label"])}</text>')
    svg.append("</g>")
    svg.append(f'<rect x="{FX0}" y="{FY0}" width="{FX1 - FX0}" height="{_f(FY1 - FY0)}" rx="8" fill="none" stroke="{M.INK}" stroke-width="1"/>')
    svg.append("</svg>")
    none_lines = _empty_lines(slots, ps, extra, kinds_in(brief, ids), brief)
    html = _page(brief, svg, slots, counts, hc, max_km, cloud_any, regimes, none_lines, extra, ps, first_slot(slots, ps, ids), shots)
    info = {"counts": counts, "slots": [k for k, _ in slots], "names": [n for _, n in slots], "first": first_slot(slots, ps, ids),
            "starred": _starred(slots, ps), "empty": none_lines, "cloud": cloud_any, "expanded": fr.expanded,
            "marks": [{"tier": p["tier"], "kind": p["kind"], "name": p["name"], "slots": sorted(p["slots"])} for p in ps],
            "no_coord": extra["no_coord"], **({"photos": [p["name"] for p, _ in shots]} if shots else {})}
    return html, info


class _MapFrameAdapter:
    def __init__(self, fr):
        self.fr = fr

    def xy(self, lat, lon):
        return self.fr.xy(lat, lon)


def _labels(marks, boxes):
    """ラベルの位置(map.place_labels と同じ考え方。11 px。枠は付録A の枠)。"""
    placed, out = [], []
    px = 11
    for m in marks:
        w, h = M.text_w(m["label"], px), px * 1.2
        x, y = m["x"], m["y"]
        cands = [(x + 13, y + px * 0.35, "start", (x + 13, y - h / 2, x + 13 + w, y + h / 2)),
                 (x - 13, y + px * 0.35, "end", (x - 13 - w, y - h / 2, x - 13, y + h / 2)),
                 (x, y - 14, "middle", (x - w / 2, y - 14 - h * 0.8, x + w / 2, y - 14 + h * 0.2)),
                 (x, y + 14 + px * 0.8, "middle", (x - w / 2, y + 14, x + w / 2, y + 14 + h))]
        pick = cands[0]
        for cd in cands:
            b = cd[3]
            if FX0 <= b[0] and b[2] <= FX1 and FY0 <= b[1] and b[3] <= FY1 and not any(M._overlap(b, o) for o in placed + [o for o in boxes if o != m["box"]]):
                pick = cd
                break
        placed.append(pick[3])
        out.append(pick[:3])
    return out


def _picked(p):
    """すすめた時間帯(段階 1)の key。"""
    return sorted(k for k, t in p["st"].items() if t == 1)


def _mark_g(p):
    """マーク 1 つ。すすめた場所(段階 1)は、すすめた時間帯では大きく、ほかの時間帯ではその時間帯の段階の小さいマークで出す(data-pick・data-low)。"""
    r = R_TIER[p["tier"]]
    slots = sorted(p["slots"])
    info = "・".join(p["slots"][s] for s in slots)
    if p["notes"]:
        info += "。" + " ".join(p["notes"])
    hit = f'<circle r="{HIT_R}" fill="#FFFFFF" fill-opacity="0"/>' if r < HIT_R else ""
    rims = " ".join(f'{s}={p["hz"][s]}' for s in slots if p["hz"].get(s))
    rest = [t for t in p["st"].values() if t > 1]
    rz = p["hz"] if p["kind"] == "mountain" else None
    body = _mark_svg(p["kind"], r, rz)
    more = ""
    if p["tier"] == 1 and rest:
        low = min(rest)
        body = f'<g class="big">{body}</g><g class="low"><circle r="{HIT_R}" fill="#FFFFFF" fill-opacity="0"/>{_mark_svg(p["kind"], R_TIER[low], rz)}</g>'
        more = f' data-pick="{" ".join(_picked(p))}" data-low="{low}"'
    if "card" in p:                                                # 写真のカードがある地図だけ(2026-12-17): 押したときのカードの番号と一言(同じ文は 1 回)
        more += f' data-card="{p["card"]}" data-w="{hesc("・".join(dict.fromkeys(p["slots"][s] for s in slots)) + ("。" + " ".join(p["notes"]) if p["notes"] else ""))}"'
        if p["tier"] == 1:                                         # キーボードで押せるのは、すすめた場所のマーク
            more += f' tabindex="0" role="button" aria-label="{hesc(p["name"])}"'
    return (f'<g class="mk" data-kind="{p["kind"]}" data-tier="{p["tier"]}"{more} data-slots="{" ".join(slots)}" data-n="{hesc(p["name"])}" data-i="{hesc(info)}" data-rim="{hesc(rims)}" '
            f'transform="translate({_f(p["x"])},{_f(p["y"])})">{hit}{body}</g>')


def _picked_slots(slots, ps, kinds=None):
    """おすすめ(段階 1)がある時間帯の key。kinds(マークの種類)を渡すと、その種類だけを見る。"""
    return [k for k, _ in slots if any(p["st"].get(k) == 1 and (kinds is None or p["kind"] in kinds) for p in ps)]


def _starred(slots, ps):
    """ボタンに ★ を付ける時間帯の key: 山・星のおすすめがあるか、今年の現況のある生きものの名所をすすめた時間帯(本人の決定 2026-12-16)。
    今年の現況の無い(例年の時期だけの)生きものの名所は日を選ばないので、それだけの日には付けない。現況が、その日から見て
    nature.STAR_STALE_DAYS 日以上前のものだけの日にも付けない(本人の決定 2026-12-17)。"""
    def fresh(p, k):
        d = p.get("current_date")
        return bool(p.get("current")) and (d is None or (date.fromisoformat(k[:10]) - date.fromisoformat(d)).days < NT.STAR_STALE_DAYS)
    return [k for k, _ in slots if any(p["st"].get(k) == 1 and (p["kind"] in ("mountain", "stars") or fresh(p, k)) for p in ps)]


def _no_mountain_reason(brief, ds):
    """その日にすすめられる山が無い理由の 1 文(資料にある値から 1 つだけ選ぶ。本人の決定 2026-12-16)。主役にできる山がある日・分からないときは空。"""
    from .brief import GO_THRESHOLD, num
    go = num(GO_THRESHOLD)
    lab = next((d.get("label") for d in (brief.get("when") or {}).get("days") or [] if d["date"] == ds), None)
    facts = [f for f in brief.get("facts") or [] if f["date"] == ds]
    if any(f["main_ok"] for f in facts):
        return ""
    for g in brief.get("gaps") or []:
        if lab and lab in (g.get("say") or []):
            if g["kind"] == "day_not_in_forecast":
                return "山の予報が、この日にはまだありません。"
            if g["kind"] == "no_mountain_above":
                return f"{go}点以上の山がありません。"
    n = next((x for x in brief.get("hazard_counts") or [] if x["date"] == ds), None)
    if not n or not n["above"]:
        return ""
    if n["all"]["total"]:
        names = [h["label"] for f in facts if "hazard_hard" in f["main_ng"] for h in f["hazards"] if h["level"] in ("警戒", "危険")]
        top = sorted(set(names), key=lambda x: (-names.count(x), x))[:1]
        return f"{go}点以上の山はありますが、危険信号{f'({top[0]}など)' if top else ''}があるためすすめていません。"
    return f"{go}点以上の山はありますが、点数のほかのくわしい値が無いためすすめていません。"


def _empty_lines(slots, ps, extra, kinds=("mountain",), brief=None):
    """時間帯ごとに、おすすめ(段階 1)が無いときの 1 行(文は本人の決定 2026-12-15)。夜は棚の counts の理由を添える。"""
    out = {}
    star = _picked_slots(slots, ps)
    mt = _picked_slots(slots, ps, ("mountain",))
    for key, _ in slots:
        night = key.endswith(":night")
        why = _no_mountain_reason(brief, key.split(":")[0]) if brief and not night and "mountain" in kinds and key not in mt else ""
        if key in star:
            if why:                                            # 生きものの名所だけをすすめた日: 山が無い理由を出す(小さい山のマークと並ぶため)
                out[key] = f"この日はすすめられる山がありません。{why}"
            continue
        line = "この夜はすすめられる場所がありません。" if night else f"この日はすすめられる{'場所' if 'nature' in kinds else '山'}がありません。{why}"
        if key.endswith(":night"):
            r = extra["rn"].get(key.split(":")[0])
            a = ((r or {}).get("counts") or {}).get("all") or {}
            if a.get("total") and a.get("passed") == 0:
                line = f"この夜はすすめられる場所がありません({ST.zero_reason(a)})。"
        out[key] = line
    return out


CARD_CSS = (".cards{border:1px solid #D8D5C8;border-radius:10px;padding:10px;margin:8px 0}.cards h2{font-size:15px;margin:0 0 2px}.cards p{margin:0 0 6px}"
            ".shots{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;gap:8px}.shots figure{flex:0 0 100%;min-width:0;margin:0;scroll-snap-align:start}"
            ".shots.many figure{flex-basis:88%}.shots img{display:block;width:100%;max-height:60vh;object-fit:contain;background:#E7EBE8;border-radius:8px}"
            ".shots figcaption{font-size:11px;color:#5F5E5A;overflow-wrap:anywhere;margin-top:3px}[hidden]{display:none!important}"
            "#bm .mk:focus{outline:none}#bm .mk:focus-visible circle{stroke:#EF9F27;stroke-width:3px}")
CARD_JS = ("function card(g){const n=g.dataset.card;document.getElementById('cn').textContent=g.dataset.n;document.getElementById('cw').textContent=g.dataset.w;"
           "document.querySelectorAll('.shots').forEach(x=>{x.hidden=x.dataset.card!==n;x.scrollLeft=0;});document.getElementById('cx').hidden=n!=='-1';}"
           "document.getElementById('bm').addEventListener('click',e=>{const g=e.target.closest('.mk');if(g)card(g);});"
           "document.getElementById('bm').addEventListener('keydown',e=>{const g=e.target.closest('.mk');if(g&&(e.key==='Enter'||e.key===' ')){e.preventDefault();card(g);}});")
INFO_JS = "document.getElementById('bm').addEventListener('click',e=>{const g=e.target.closest('.mk');if(g)document.getElementById('info').textContent=g.dataset.n+' — '+g.dataset.i;});"


def _cards(shots):
    """地図の下の写真のカード(2026-12-17)。押したマークの名前・一言・写真。写真は 1 枚なら横幅いっぱい、複数なら横に送る。"""
    out = ['<div class="cards" aria-live="polite"><h2 id="cn">大きいマークを押すと、写真が出ます</h2><p id="cw" class="sub">小さいマークを押すと、名前と予報や時期が出ます。</p>',
           '<p id="cx" class="sub" hidden>この地点の写真はまだありません。</p>']
    for i, (p, xs) in enumerate(shots):
        out.append(f'<div class="shots{" many" if len(xs) > 1 else ""}" data-card="{i}" hidden>' + "".join(
            f'<figure><img src="{hesc(x["data_uri"])}" alt="{hesc(p["name"])}の写真"><figcaption>{hesc(x["mark"]) + "。" if x.get("mark") else ""}'
            f'写真: {hesc(x["author"])}({hesc(x["license"])})<a href="{hesc(x["page"])}" target="_blank" rel="noopener">Wikimedia Commons</a></figcaption></figure>' for x in xs) + "</div>")
    return "".join(out) + "</div>"


def _page(brief, svg, slots, counts, hc, max_km, cloud_any, regimes, none_lines, extra, ps, first, shots=()):
    org = brief["origin"]
    css = ("body{margin:0;padding:8px;font-family:sans-serif;color:#2C2C2A;max-width:420px}"
           ".lb{paint-order:stroke;stroke:#fff;stroke-width:3px;stroke-linejoin:round;fill:#2C2C2A;font-size:11px}"
           "#bm .mk{cursor:pointer}p,div,fieldset{font-size:13px}.sub{color:#5F5E5A}"
           "fieldset{border:0;padding:0;margin:8px 0 4px;min-width:0}label{white-space:nowrap}"
           "#sl{display:flex;flex-wrap:wrap;gap:6px}#sl.two{display:grid;gap:4px}#sl div{position:relative}"
           "#sl input{position:absolute;opacity:0;margin:0}"
           "#sl label{display:block;box-sizing:border-box;height:100%;padding:6px 8px;border:1px solid #8F8C7E;border-radius:8px;background:#fff;text-align:center;cursor:pointer}"
           "#sl.two label{padding:5px 1px;font-size:11px;white-space:normal}"
           "#sl input:checked+label{background:#2C2C2A;color:#fff;border-color:#2C2C2A}#sl input:focus-visible+label{outline:2px solid #EF9F27;outline-offset:1px}") + (CARD_CSS if shots else "")
    star = _starred(slots, ps)
    radios = "".join(f'<div><input type="radio" name="sl" id="sl{i}" value="{k}"{" checked" if k == first else ""}><label for="sl{i}">{hesc(n)}{" ★" if k in star else ""}</label></div>'
                     for i, (k, n) in enumerate(slots))
    two = len(slots) > TWO_ROWS_OVER                                # 多いときは 2 段(昼と夜があるときは、上の段が昼・下の段が夜)
    both = any(k.endswith(":day") for k, _ in slots) and any(k.endswith(":night") for k, _ in slots)
    grid = (f' class="two" style="grid-template-columns:repeat({(len(slots) + 1) // 2},minmax(0,1fr))'
            + (";grid-template-rows:auto auto;grid-auto-flow:column" if both else "") + '"') if two else ""
    by_slot = {k: [0] + [sum(1 for p in ps if p["st"].get(k, 9) <= t) for t in (1, 2, 3, 4)] for k, _ in slots}
    low = ((extra["stars"] or {}).get("thresholds") or {}).get("cloud_obstruction_threshold_pct", 30)
    tiers_txt = {t: TIER_TEXT[t].format(km=max_km) for t in TIER_TEXT}
    if any(p["tier"] == 3 and p["key"][0] == "E" for p in ps):
        tiers_txt[3] = tiers_txt["3mn" if any(p["tier"] == 3 and p["key"][0] == "Y" for p in ps) else "3n"]
    swatch = lambda fill, op: f'<svg width="14" height="14" style="vertical-align:-2px"><rect width="14" height="14" fill="{fill}" fill-opacity="{op}" stroke="#5F5E5A" stroke-width="0.5"/></svg>'   # noqa: E731
    hatch = ('<svg width="14" height="14" style="vertical-align:-2px"><defs><pattern id="hx2" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
             f'<line x1="0" y1="0" x2="0" y2="6" stroke="{HATCH}" stroke-opacity="0.45" stroke-width="0.9"/></pattern></defs><rect width="14" height="14" fill="url(#hx2)" stroke="#5F5E5A" stroke-width="0.5"/></svg>')
    cloud_legend = (f'<div id="clg" class="sub" style="display:none">'
                    f'<span>{swatch("#FFFFFF", 0)} 少ない({_num(low)} % 未満)</span> '
                    f'<span>{swatch(CLOUD, 0.34)} 半分ほど</span> <span>{swatch(CLOUD, 0.66)} 多い({hc["cloud_many_pct"]} % 以上) = 星は見えにくい</span> '
                    f'<span>{hatch} 分からない(地点の無いマス)</span>'
                    f'<br>色は夜のあいだの平均(0.25 度のマスごと)。星のマークは、晴れ間が 1 時間以上ある地点。<span id="rg"></span></div>')
    no_cloud = '' if (cloud_any or not hc["show_cloud"]) else '<p id="ncl" class="sub" style="display:none">雲の値が棚に無いため、雲は出していません。</p>'
    only_nature = not any(k.endswith(":night") for k, _ in slots) and not any(p["kind"] in ("mountain", "stars") for p in ps) and bool(brief.get("nature"))
    legend_marks = "".join(f'<span><svg width="18" height="18" viewBox="-13 -13 26 26" style="vertical-align:-4px">{M.MARKS[k]}</svg> {n}</span> '
                           for k, n in M.LEGEND if not only_nature or k not in ("mountain", "stars"))
    rims = (f'<span><svg width="18" height="18" viewBox="-14 -14 28 28" style="vertical-align:-4px">{M.MARKS["mountain"]}<circle r="13" fill="none" stroke="{RIM["注意"]}" stroke-width="2"/></svg> 注意</span> '
            f'<span><svg width="18" height="18" viewBox="-14 -14 28 28" style="vertical-align:-4px">{M.MARKS["mountain"]}<circle r="13" fill="none" stroke="{RIM["警戒"]}" stroke-width="2"/></svg> 警戒</span>')
    if only_nature:
        rims = ""
    shelf = brief.get("shelf") or {}
    star_t = (brief.get("stars") or {}).get("data_time")
    times = []
    if shelf.get("data_time"):
        times.append(f"山 {_dt(shelf['data_time'])}")
    if star_t:
        times.append(f"星 {_dt(star_t)}")
    has_stars = any(p["kind"] == "stars" for p in ps)
    attr = ("出典: 山 = ヤマビヨリ、" + ("星と雲" if cloud_any else "星") + " = ホシビヨリ(どちらも Open-Meteo の予報。Weather data by Open-Meteo.com(CC BY 4.0))、"
            "花・紅葉・野鳥 = イキモノビヨリ、海岸線と都市 = Natural Earth。" + ("星の地点は © OpenStreetMap contributors(ODbL)。" if has_stars else ""))
    if only_nature:
        attr = "出典: 花・紅葉・野鳥 = イキモノビヨリ、海岸線と都市 = Natural Earth。"
    data = {"counts": by_slot, "tiers": ["", tiers_txt[1], tiers_txt[2], tiers_txt[3], tiers_txt[4]],
            "empty": none_lines, "cloud": cloud_any, "regimes": {k: v for k, v in regimes.items()}, "start": hc["start_tier"]}
    js = ("const D=" + json.dumps(data, ensure_ascii=False, sort_keys=True) + ";"
          "let tier=D.start,slot=" + json.dumps(first) + ";"
          "function show(){document.querySelectorAll('#bm .mk').forEach(g=>{const s=g.dataset.slots.split(' '),pk=!g.dataset.pick||g.dataset.pick.split(' ').indexOf(slot)>=0,t=pk?+g.dataset.tier:+g.dataset.low;"
          "g.querySelectorAll('.big').forEach(x=>{x.style.display=pk?'':'none';});g.querySelectorAll('.low').forEach(x=>{x.style.display=pk?'none':'';});"
          "g.style.display=(t<=tier&&s.indexOf(slot)>=0)?'':'none';});"
          "document.querySelectorAll('#bm .lb,#bm .pr').forEach(g=>{const s=g.dataset.slots;g.style.display=(s==='*'||s.split(' ').indexOf(slot)>=0)?'':'none';});"
          "document.querySelectorAll('#bm .rm').forEach(g=>{g.style.display=(g.dataset.slot===slot)?'':'none';});"
          "const night=slot.endsWith(':night');document.querySelectorAll('#bm .cl').forEach(g=>{g.style.display=(night&&g.dataset.slot===slot)?'':'none';});"
          "const c=document.getElementById('clg');if(c){c.style.display=(night&&D.cloud)?'':'none';}"
          "const n=document.getElementById('ncl');if(n){n.style.display=night?'':'none';}"
          "const r=document.getElementById('rg');if(r){r.textContent=(D.regimes[slot]==='ECMWF')?' この夜の雲の予報は粗い(目安)。':'';}"
          "document.getElementById('emp').textContent=D.empty[slot]||'';"
          "document.getElementById('lvn').textContent=(D.counts[slot]||[])[tier]+' か所';document.getElementById('lvd').textContent=D.tiers[tier];}"
          "document.getElementById('lv').addEventListener('input',e=>{tier=+e.target.value;show();});"
          "document.querySelectorAll('input[name=\"sl\"]').forEach(x=>x.addEventListener('change',e=>{slot=e.target.value;show();}));"
          + (CARD_JS if shots else INFO_JS) +
          "try{const H=new URLSearchParams(location.hash.slice(1));if(H.get('t')){tier=Math.min(4,Math.max(1,+H.get('t')||D.start));document.getElementById('lv').value=tier;}"
          "if(H.get('s')){const r=[...document.querySelectorAll('input[name=\"sl\"]')].find(x=>x.value===H.get('s'));if(r){r.checked=true;slot=r.value;}}}catch(e){}"
          "show();")
    title = f"{M.NAME}({brief.get('question') or ''})"
    parts = ["<!DOCTYPE html>", '<html lang="ja"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             f"<title>{hesc(title)}</title><style>{css}</style></head><body>",
             '<p id="emp" style="min-height:1em;margin:0 0 4px"></p>',
             "\n".join(svg),
             _cards(shots) if shots else "",
             f'<fieldset><legend class="sub">日と時間帯(★ はおすすめがある{"夜" if not any(k.endswith(":day") for k, _ in slots) else "日" if not both else "時間帯"})</legend><div id="sl"{grid}>{radios}</div></fieldset>',
             cloud_legend, no_cloud,
             f'<div style="display:flex;align-items:center;gap:10px;margin:8px 0 2px"><label for="lv" class="sub">表示する場所</label>'
             f'<input type="range" id="lv" min="1" max="4" step="1" value="{hc["start_tier"]}" style="flex:1"><span id="lvn"></span></div>',
             '<p id="lvd" class="sub" style="margin:0 0 6px"></p>',
             "" if shots else '<p id="info" style="min-height:2.6em;margin:0 0 6px">マークを押すと、名前と予報や時期が出ます。</p>',
             f'<div class="sub" style="display:flex;flex-wrap:wrap;gap:4px 10px">{legend_marks}{rims}</div>',
             f'<p class="sub" style="font-size:12px">◎ 出発地({hesc(org["name"])})。点線の輪は出発地から {"km・".join(str(k) for k in hc["rings_km"])}km。'
             + ('' if only_nature else '太い線は、同じ日に合わせる山と星。') + '大きいマーク(名前つき)は答えですすめた場所、小さいマークはほかの候補。'
             + ('' if only_nature else '山のマークの縁の色は危険信号。') + '</p>',
             (f'<p class="sub" style="font-size:12px">地図に出せない場所: {hesc("・".join(extra["no_coord"]))}</p>' if extra["no_coord"] else ""),
             '<p class="sub" style="font-size:12px">' + ("" if only_nature else f'予報の時点: {hesc("・".join(times))}。') + f'{hesc(attr)}</p>',
             '<p class="sub" style="font-size:12px">' + ("位置と雲は目安です。" if cloud_any else "位置は目安です。") + '</p>',
             f"<script>{js}</script>", "</body></html>"]
    return "\n".join(x for x in parts if x) + "\n"


def _num(v):
    from .brief import num
    return num(v)


def _dt(s):
    try:
        from datetime import datetime
        d = datetime.fromisoformat(s)
        return f"{d.month}月{d.day}日 {d.hour}:{d.minute:02d}"
    except (ValueError, TypeError):
        return str(s)
