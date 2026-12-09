"""答えの地図「週末レーダー」(2026-12-07。呼び名は 2026-12-08 の利用者の決定。docs/answer-map.md): 資料と、答えですすめた事実の id から、1 つで完結した SVG を作る。
置くのは、すすめた場所だけ(座標は資料にある値だけ。AI が場所を足さない)。背景は Natural Earth の陸地(concierge/data/map/land.json)。
県境・湖は描かない。見た目(位置の計算・色・マーク)は利用者の見本のとおり(docs/answer-map.md「見た目」)。通信しない。
答えの文(verify の出力)は変えない。"""
import json
import math
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from .common import config

NAME = "週末レーダー"   # 地図の呼び名(利用者の決定 2026-12-08。ヤマビヨリの地図は「登山レーダー」、ホシビヨリの地図は「星空レーダー」)
HERE = Path(__file__).resolve().parent / "data" / "map"
W = 680
FX0, FX1, FY0, FY1 = 60, 640, 40, 646          # 枠(角の丸み 8)
K0, LON0, LAT0 = 170.0, 137.25, 37.35         # 見本の位置の計算: x = 60 + (経度 − 137.25) × 170、y = 40 + (37.35 − 緯度) × 170 × 111.0 / 90.4
ASPECT = 111.0 / 90.4
MARK_R = 12                                    # マークの台の半径
H_BASE = 706                                   # 図の高さ(枠の下に凡例と出典の 2 行)。地図に出せない場所の行があれば 1 行ぶん足す
LINE_H = 18

SEA, LAND, LAND_EDGE = "#D6E8F5", "#F4F1E6", "#A9A79C"
RING, INK, TEXT = "#7A8FA6", "#5F5E5A", "#2C2C2A"

MARKS = {
    "mountain": ('<circle r="12" fill="#FFFFFF" stroke="#5F5E5A" stroke-width="1"/>'
                 '<path d="M-9,6 L-3,-7 L1,0 L4,-4 L9,6 Z" fill="#4E8A6A"/>'
                 '<path d="M-3,-7 L-1.4,-4.2 L-2.6,-5 L-3.4,-3.9 L-4.8,-3.1 Z" fill="#FFFFFF" stroke="#4E8A6A" stroke-width="0.4"/>'),
    "stars": ('<circle r="12" fill="#26215C" stroke="#26215C" stroke-width="1"/>'
              '<polygon points="0.0,-7.5 1.9,-2.6 7.1,-2.3 3.0,1.0 4.4,6.1 0.0,3.2 -4.4,6.1 -3.0,1.0 -7.1,-2.3 -1.9,-2.6" fill="#F6C945"/>'),
    "autumn_leaves": ('<circle r="12" fill="#FFFFFF" stroke="#5F5E5A" stroke-width="1"/>'
                      '<polygon points="0.0,3.5 -6.4,1.1 -3.5,-0.9 -6.5,-5.5 -1.5,-3.3 0.0,-9.5 1.5,-3.3 6.5,-5.5 3.5,-0.9 6.4,1.1" fill="#D9482B"/>'
                      '<line x1="0" y1="3.5" x2="0" y2="9" stroke="#8A3A1F" stroke-width="1.2" stroke-linecap="round"/>'),
    "flowers": ('<circle r="12" fill="#FFFFFF" stroke="#5F5E5A" stroke-width="1"/>'
                '<circle cx="0.0" cy="-4.6" r="3.2" fill="#E77FA3"/><circle cx="4.4" cy="-1.4" r="3.2" fill="#E77FA3"/>'
                '<circle cx="2.7" cy="3.7" r="3.2" fill="#E77FA3"/><circle cx="-2.7" cy="3.7" r="3.2" fill="#E77FA3"/>'
                '<circle cx="-4.4" cy="-1.4" r="3.2" fill="#E77FA3"/><circle r="2.4" fill="#F2C230"/>'),
    "birds": ('<circle r="12" fill="#FFFFFF" stroke="#5F5E5A" stroke-width="1"/>'
              '<polygon points="5.5,0 10,-3 8.5,2.5" fill="#6B7F99"/>'
              '<ellipse cx="0.5" cy="1.5" rx="6" ry="4" fill="#6B7F99"/>'
              '<circle cx="-4.5" cy="-3" r="2.8" fill="#6B7F99"/>'
              '<ellipse cx="1.5" cy="1" rx="3.5" ry="2" fill="#9DB0C7"/>'
              '<polygon points="-7,-3.6 -10,-2.7 -7,-1.8" fill="#EF9F27"/>'
              '<circle cx="-5.2" cy="-3.5" r="0.7" fill="#FFFFFF"/>'),
    "origin": '<circle r="6" fill="#FFFFFF" stroke="#2C2C2A" stroke-width="1.5"/><circle r="2.2" fill="#2C2C2A"/>',
}
FUJI = '<path d="M-7,4 L-2,-5 L2,-5 L7,4 Z" fill="#FFFFFF" stroke="#5F5E5A" stroke-width="0.8"/>'
LEGEND = (("mountain", "山"), ("stars", "星空"), ("autumn_leaves", "紅葉"), ("flowers", "花"), ("birds", "野鳥"))
WD = "月火水木金土日"

# 目印(出典は concierge/data/map/README.md「目印」)。出典を書けない目印(甲府・長野・静岡・前橋)は置かない(決めてほしいこと 2026-12-07)。
LANDMARKS = (
    {"name": "東京", "lat": 35.681, "lon": 139.767, "kind": "city"},          # ホシビヨリ generate_report.py の MAP_REF_POINTS(a198cdd)
    {"name": "名古屋", "lat": 35.170, "lon": 136.906, "kind": "city"},        # 同上(既定の枠の外。枠を広げたときだけ見える)
    {"name": "新潟", "lat": 37.902, "lon": 139.023, "kind": "city"},          # 同上(既定の枠の外)
    {"name": "富士山", "lat": 35.3606, "lon": 138.7274, "kind": "fuji"},     # ヤマビヨリ mountain_weather_core.py の MOUNTAINS m012(86c1777)
)


def _mc(c=None):
    """地図の設定(config.yaml の concierge.map。無い値は既定。どれも仮置き)。"""
    mc = ((c or config()).get("concierge") or {}).get("map") or {}
    return {"min_gap_px": mc.get("min_gap_px", 24), "rings_km": mc.get("rings_km", [100, 200]), "label_px": mc.get("label_px", 12),
            "pad_deg": mc.get("pad_deg", 0.15)}


class Frame:
    """位置の計算(見本の式)。既定の枠にマークが入らない場所があるときだけ、170 の所を小さくして全体が入るようにする(比 111.0 / 90.4 は変えない)。"""

    def __init__(self, pts, pad_deg):
        self.k, self.lon0, self.lat0 = K0, LON0, LAT0
        self.expanded = bool(pts) and not all(self._inside(lat, lon) for lat, lon in pts)
        if self.expanded:
            lon1, lat1 = LON0 + (FX1 - FX0) / K0, LAT0 - (FY1 - FY0) / (K0 * ASPECT)
            a = min(min(p[1] for p in pts) - pad_deg, LON0)
            b = max(max(p[1] for p in pts) + pad_deg, lon1)
            s = min(min(p[0] for p in pts) - pad_deg, lat1)
            n = max(max(p[0] for p in pts) + pad_deg, LAT0)
            self.k = min((FX1 - FX0) / (b - a), (FY1 - FY0) / ((n - s) * ASPECT))
            cx, cy = (a + b) / 2, (s + n) / 2
            self.lon0 = cx - (FX1 - FX0) / (2 * self.k)
            self.lat0 = cy + (FY1 - FY0) / (2 * self.k * ASPECT)

    def _inside(self, lat, lon):
        x, y = self.xy(lat, lon)
        return FX0 + MARK_R <= x <= FX1 - MARK_R and FY0 + MARK_R <= y <= FY1 - MARK_R

    def xy(self, lat, lon):
        return FX0 + (lon - self.lon0) * self.k, FY0 + (self.lat0 - lat) * self.k * ASPECT

    def km_px(self):
        return self.k / 90.4                    # 見本: 1 km ≒ 1.88 px(170 / 90.4)

    def bounds(self):
        """枠の範囲 → (経度の西, 経度の東, 緯度の南, 緯度の北)。"""
        return self.lon0, self.lon0 + (FX1 - FX0) / self.k, self.lat0 - (FY1 - FY0) / (self.k * ASPECT), self.lat0


def load_land(path=None):
    """陸地の形(land.json)。ファイルが無い・読めないときは None(背景なしの模式図にする)。"""
    p = Path(path) if path else HERE / "land.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("rings"), list) or not isinstance(d.get("bbox"), list):
        return None
    return d


def _kind(fid, f):
    """事実 → マークの種類。山 Y・星 S・生きもの E(対象の種類で、紅葉・花・野鳥。3 つのどれでもない種類は花)。"""
    if fid.startswith("Y"):
        return "mountain"
    if fid.startswith("S"):
        return "stars"
    sub = f.get("subject")
    return sub if sub in ("autumn_leaves", "flowers", "birds") else "flowers"


def _days(ds_list, night):
    ws = []
    for ds in sorted(set(ds_list)):
        w = WD[date.fromisoformat(ds).weekday()]
        if w not in ws:
            ws.append(w)
    return "(" + "・".join(ws) + ("の夜" if night else "") + ")"


def places(brief, ids):
    """すすめた事実の id → ([{ids, kind, name, label, lat, lon}], [座標の無い場所の名前], [種類の分からない名所の名前])。
    資料に無い id は使わない(足さない)。同じ場所(同じ山・同じ星の地点・同じ名所)を別の日にすすめたときは、マーク 1 つにまとめ、ラベルに日を並べる。"""
    from . import stars as ST
    Y = {f["id"]: f for f in brief.get("facts") or []}
    S = {f["id"]: f for f in (brief.get("stars") or {}).get("facts") or []}
    E = {f["id"]: f for f in (brief.get("nature") or {}).get("facts") or []}
    short = ST.short_names(brief) if brief.get("stars") else {}
    by_key, none, odd = {}, [], []
    for i in dict.fromkeys(ids):
        f = Y.get(i) or S.get(i) or E.get(i)
        if f is None:
            continue
        kind = _kind(i, f)
        if i.startswith("E") and f.get("subject") not in ("autumn_leaves", "flowers", "birds") and f["name"] not in odd:
            odd.append(f["name"])
        key = (kind[0] if i[0] != "E" else "E", f.get("mountain_id") or f.get("site_id") or f.get("place_id") or f["name"])
        lat, lon = f.get("lat"), f.get("lon")
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            if f["name"] not in none:
                none.append(f["name"])
            continue
        p = by_key.setdefault(key, {"ids": [], "kind": kind, "name": f["name"], "lat": float(lat), "lon": float(lon), "dates": []})
        p["ids"].append(i)
        if f.get("date"):
            p["dates"].append(f["date"])
        if kind == "mountain":
            p["base"] = f["name"].split("(")[0]
        elif kind == "stars":
            p["base"] = short.get(f["site_id"], f["name"])
        else:
            p["base"] = f["name"]
    out = []
    for p in by_key.values():
        p["label"] = p["base"] + (_days(p["dates"], p["kind"] == "stars") if p["kind"] in ("mountain", "stars") and p["dates"] else "")
        out.append(p)
    return out, none, odd


def pairs(brief, ids):
    """「合わせるなら」の山と星の組(線で結ぶ)。ダイジェストの資料は digest.combos、ほかは案(plans)のうち、山と星の両方をすすめた組。"""
    want = set(ids)
    plans = {p["id"]: p for p in brief.get("plans") or []}
    pick = (brief.get("digest") or {}).get("combos")
    src = [plans[p] for p in pick if p in plans] if pick is not None else list(plans.values())
    out = []
    for p in src:
        fr = {x["kind"]: x["fact"] for x in p.get("frames") or []}
        y, s = fr.get("mountain"), fr.get("stars")
        if y in want and s in want and (y, s) not in out:
            out.append((y, s))
    return out


def spread(pts, fixed, min_px, rounds=80, bounds=None):
    """マークの中心が min_px より近い組を、互いに離す向きにずらす(決まった順で何回か。同じ入力なら同じ結果)。枠の中に収める。
    pts: [[x, y] …](動かす)、fixed: [[x, y] …](出発地など、動かさない)。
    bounds: 収める枠 (x の小さい端, x の大きい端, y の小さい端, y の大きい端)。渡さなければ、動かない図(幅 680)の枠(今までどおり)。
    動かせる地図(幅 380。map_html.py)は、自分の枠を渡す(2026-12-08。渡さないと、幅 380 の図の西・北の端に近いマークが内側へずれ、
    東・南の端では枠の外へ出ても直らなかった)。"""
    lo_x, hi_x, lo_y, hi_y = bounds if bounds is not None else (FX0 + MARK_R, FX1 - MARK_R, FY0 + MARK_R, FY1 - MARK_R)
    for _ in range(rounds):
        moved = False
        allp = [(p, True) for p in pts] + [(p, False) for p in fixed]
        for i in range(len(allp)):
            for j in range(i + 1, len(allp)):
                (a, ma), (b, mb) = allp[i], allp[j]
                if not (ma or mb):
                    continue
                dx, dy = b[0] - a[0], b[1] - a[1]
                dist = math.hypot(dx, dy)
                if dist >= min_px - 1e-6:
                    continue
                if dist < 1e-6:                               # 同じ位置: 決まった向き(右下)に離す
                    dx, dy, dist = 1.0, 0.6, math.hypot(1.0, 0.6)
                push = (min_px - dist) / (2 if ma and mb else 1)
                ux, uy = dx / dist, dy / dist
                if ma:
                    a[0], a[1] = a[0] - ux * push, a[1] - uy * push
                if mb:
                    b[0], b[1] = b[0] + ux * push, b[1] + uy * push
                moved = True
        for p in pts:
            p[0], p[1] = min(max(p[0], lo_x), hi_x), min(max(p[1], lo_y), hi_y)
        if not moved:
            break
    return pts


def text_w(s, px):
    """ラベルの幅の目安(全角 1 字 = px、半角 = 0.6 px)。重なりの判定だけに使う。"""
    return sum(px if ord(ch) > 0x2E7F else px * 0.6 for ch in s)


def _overlap(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def place_labels(marks, px, obstacles):
    """ラベルを、右 → 左 → 上 → 下の順に、ほかのマーク・ラベルと重ならない所へ置く。どこも重なるときは右。
    marks: [{x, y, label, box}]。obstacles: マーク・目印の箱のリスト。→ [(x, y, anchor)]。"""
    placed, out = [], []
    for m in marks:
        w, h = text_w(m["label"], px), px * 1.2
        x, y = m["x"], m["y"]
        cands = [(x + 15, y + px * 0.35, "start", (x + 15, y - h / 2, x + 15 + w, y + h / 2)),
                 (x - 15, y + px * 0.35, "end", (x - 15 - w, y - h / 2, x - 15, y + h / 2)),
                 (x, y - 17, "middle", (x - w / 2, y - 17 - h * 0.8, x + w / 2, y - 17 + h * 0.2)),
                 (x, y + 17 + px * 0.8, "middle", (x - w / 2, y + 17, x + w / 2, y + 17 + h))]
        pick = cands[0]
        for c in cands:
            box = c[3]
            inside = FX0 <= box[0] and box[2] <= FX1 and FY0 <= box[1] and box[3] <= FY1
            if inside and not any(_overlap(box, o) for o in placed + [ob for ob in obstacles if ob is not m.get("box")]):
                pick = c
                break
        placed.append(pick[3])
        out.append(pick[:3])
    return out


def _f(v):
    return f"{v:.1f}"


def _land_paths(land, fr):
    """陸地の輪 → path の d(全部を描き、clipPath で枠に切り抜く)。"""
    out = []
    for ring in land["rings"]:
        pts = [fr.xy(lat, lon) for lon, lat in ring]
        if len(pts) >= 3:
            out.append("M" + " L".join(f"{_f(x)},{_f(y)}" for x, y in pts) + " Z")
    return out


def _text(x, y, s, anchor, px):
    """白いふちどりの文字と本文の文字を重ねる(paint-order は使わない)。"""
    a = f'x="{_f(x)}" y="{_f(y)}" text-anchor="{anchor}" font-size="{px}"'
    t = escape(s)
    return (f'<text {a} fill="#FFFFFF" stroke="#FFFFFF" stroke-width="3" stroke-linejoin="round">{t}</text>'
            f'<text {a} fill="{TEXT}">{t}</text>')


def render(brief, ids, land=None, landmarks=LANDMARKS, c=None):
    """→ (SVG の文字列, 情報 {marks, none, odd, expanded, background})。SVG は 1 つで完結(外のファイル・フォント・地図サービスを読み込まない)。"""
    mc = _mc(c)
    px = mc["label_px"]
    ps, none, odd = places(brief, ids)
    org = brief["origin"]
    fr = Frame([(p["lat"], p["lon"]) for p in ps] + [(org["lat"], org["lon"])], mc["pad_deg"])
    lon_a, lon_b, lat_a, lat_b = fr.bounds()
    if land is not None:
        bx = land["bbox"]                                   # [経度の西, 緯度の南, 経度の東, 緯度の北]
        if not (bx[0] <= lon_a and lon_b <= bx[2] and bx[1] <= lat_a and lat_b <= bx[3]):
            land = None                                     # 陸地のデータの範囲から外れる: 背景なしの模式図
    ox, oy = fr.xy(org["lat"], org["lon"])
    pos = [list(fr.xy(p["lat"], p["lon"])) for p in ps]
    orig = [tuple(x) for x in pos]
    spread(pos, [[ox, oy]], mc["min_gap_px"])
    for p, (x, y), o in zip(ps, pos, orig):
        p["x"], p["y"], p["ox"], p["oy"] = x, y, o[0], o[1]
    H = H_BASE + (LINE_H if none else 0)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
           f'aria-label="答えですすめた場所の大まかな位置" font-family="sans-serif">',
           f'<defs><clipPath id="frame"><rect x="{FX0}" y="{FY0}" width="{FX1 - FX0}" height="{FY1 - FY0}" rx="8"/></clipPath></defs>',
           f'<rect x="0" y="0" width="{W}" height="{H}" fill="#FFFFFF"/>',
           f'<g clip-path="url(#frame)"><rect x="{FX0}" y="{FY0}" width="{FX1 - FX0}" height="{FY1 - FY0}" fill="{SEA if land else "#FFFFFF"}"/>']
    if land is not None:
        out.append(f'<path d="{" ".join(_land_paths(land, fr))}" fill="{LAND}" stroke="{LAND_EDGE}" stroke-width="0.7"/>')
    for km in mc["rings_km"]:
        out.append(f'<circle cx="{_f(ox)}" cy="{_f(oy)}" r="{_f(km * fr.km_px())}" fill="none" stroke="{RING}" stroke-width="0.8" stroke-dasharray="4 4"/>')
    lm_boxes, lm_texts = [], []
    for lm in landmarks or ():
        x, y = fr.xy(lm["lat"], lm["lon"])
        if not (FX0 <= x <= FX1 and FY0 <= y <= FY1):
            continue
        if lm.get("kind") == "fuji":
            out.append(f'<g transform="translate({_f(x)},{_f(y)})">{FUJI}</g>')
        else:
            out.append(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="2.5" fill="{INK}"/>')
        lm_texts.append(_text(x + 6, y - 6, lm["name"], "start", 10))
        lm_boxes.append((x - 7, y - 7, x + 7, y + 7))
    at = {i: p for p in ps for i in p["ids"]}
    for y_, s_ in pairs(brief, ids):
        a, b = at.get(y_), at.get(s_)
        if a and b and a is not b:
            out.append(f'<line x1="{_f(a["x"])}" y1="{_f(a["y"])}" x2="{_f(b["x"])}" y2="{_f(b["y"])}" stroke="{INK}" stroke-width="1.5"/>')
    for p in ps:                                             # ずらしたマークは、元の位置から細い線を引く
        if math.hypot(p["x"] - p["ox"], p["y"] - p["oy"]) > 0.5:
            out.append(f'<line x1="{_f(p["ox"])}" y1="{_f(p["oy"])}" x2="{_f(p["x"])}" y2="{_f(p["y"])}" stroke="{INK}" stroke-width="0.6"/>'
                       f'<circle cx="{_f(p["ox"])}" cy="{_f(p["oy"])}" r="1.6" fill="{INK}"/>')
    out += lm_texts
    out.append(f'<g transform="translate({_f(ox)},{_f(oy)})">{MARKS["origin"]}</g>')
    for p in ps:
        out.append(f'<g class="mark" data-ids="{",".join(p["ids"])}" data-kind="{p["kind"]}" transform="translate({_f(p["x"])},{_f(p["y"])})">'
                   f'{MARKS[p["kind"]]}</g>')
    boxes = [(p["x"] - MARK_R, p["y"] - MARK_R, p["x"] + MARK_R, p["y"] + MARK_R) for p in ps] + [(ox - 7, oy - 7, ox + 7, oy + 7)] + lm_boxes
    labels = [{"x": p["x"], "y": p["y"], "label": p["label"], "box": boxes[i]} for i, p in enumerate(ps)]
    labels.append({"x": ox, "y": oy, "label": f"{org['name']}(出発地)", "box": boxes[len(ps)]})
    for m, (x, y, anc) in zip(labels, place_labels(labels, px, boxes)):
        out.append(_text(x, y, m["label"], anc, px))
    out.append("</g>")
    out.append(f'<rect x="{FX0}" y="{FY0}" width="{FX1 - FX0}" height="{FY1 - FY0}" rx="8" fill="none" stroke="{INK}" stroke-width="1"/>')
    out += _legend(land is not None, none)
    out.append("</svg>")
    info = {"marks": [{"ids": p["ids"], "kind": p["kind"], "label": p["label"], "x": round(p["x"], 1), "y": round(p["y"], 1)} for p in ps],
            "none": none, "odd": odd, "expanded": fr.expanded, "scale": fr.k, "background": land is not None}
    return "\n".join(out) + "\n", info


def _legend(has_land, none):
    y = FY1 + 22
    out, x = [], FX0
    for kind, name in LEGEND:
        out.append(f'<g transform="translate({x + 8},{y - 4}) scale(0.7)">{MARKS[kind]}</g>')
        out.append(f'<text x="{x + 20}" y="{y}" font-size="12" fill="{TEXT}">{name}</text>')
        x += 30 + text_w(name, 12)
    out.append(f'<line x1="{x}" y1="{y - 4}" x2="{x + 22}" y2="{y - 4}" stroke="{INK}" stroke-width="1.5"/>')
    out.append(f'<text x="{x + 28}" y="{y}" font-size="12" fill="{TEXT}">合わせるなら</text>')
    x += 40 + text_w("合わせるなら", 12)
    out.append(f'<g transform="translate({x + 6},{y - 4})">{MARKS["origin"]}</g>')
    out.append(f'<text x="{x + 16}" y="{y}" font-size="12" fill="{TEXT}">出発地</text>')
    src = "海岸線: Natural Earth。" if has_land else "背景の地図はありません(模式図)。"
    out.append(f'<text x="{FX0}" y="{y + 20}" font-size="11" fill="{INK}">{escape(src)}位置は緯度経度から置いた目安です。</text>')
    if none:
        out.append(f'<text x="{FX0}" y="{y + 20 + LINE_H}" font-size="11" fill="{INK}">{escape("地図に出せない場所: " + "・".join(none))}</text>')
    return out


def picks_for(brief_id, base, ids_arg=None):
    """すすめた事実の id。--ids があればそれ。無ければ置き場の last_answer.json の picks(その資料の答えのときだけ)。
    → (ids, なぜ使えないか)。"""
    if ids_arg:
        return [x.strip() for x in ids_arg.split(",") if x.strip()], None
    from .common import read_json
    from .verify import LAST_ANSWER
    last = read_json(Path(base) / LAST_ANSWER) or {}
    if last.get("brief") != brief_id:
        return None, f"最後に verify を通った答えは資料 {last.get('brief') or '(なし)'} のもので、{brief_id} ではありません。--ids で渡してください"
    if not isinstance(last.get("picks"), list):
        return None, "最後の答えに、すすめた事実の id(picks)がありません(前の形)。--ids で渡してください"
    return last["picks"], None
