"""冬の通行止めの知識カード(2026-12-07 夜 第1部。利用者の決定 1「出典つきの知識カード」)。docs/winter-closure.md。

カードは concierge/data/cards/closures/*.yaml(1 枚 = 1 つの道路・乗り物の発表)。ふつうの知識カード(cards/*.yaml)とは別の置き場で、
資料の「知識カード」[K…] には入らない。通信しない。

- closed(車で行けない): 対象の日・夜がカードの期間に入る地点は、資料の候補から外す(どこにもすすめない)。
- partial(一部だけ): 外さない。すすめるときは、カードの注意の文(決まった文)を必ず添える。
- unknown(分からない): 外さない。すすめるときは、決まった文(config の concierge.winter.unknown_text)を添える。
- none(影響なし): 調べ済みの印。何もしない(カードの無い地点の冬の文も付けない)。
"""
import os
from datetime import date, datetime, time, timedelta
from pathlib import Path

import yaml

from .common import DATA, JST

DECISIONS = ("closed", "partial", "unknown", "none")
SEVERITY = {"closed": 3, "partial": 2, "unknown": 1, "none": 0}
TYPES = ("mountain", "site")
# 星の地点の注意の文(ホシビヨリの site_note)が、道路のことを言っているかを見分ける語
ROAD_WORDS = ("通行", "道路", "交通規制")


class CardError(ValueError):
    """出典の欠けたカード・形の違うカード(読み込みで止める。出典なしのカードを使わない)。"""


def closures_dir():
    """BIYORI_CONCIERGE_CLOSURES_DIR(テスト用)→ 無ければ BIYORI_CONCIERGE_CARDS_DIR の下の closures → 無ければ concierge/data/cards/closures。"""
    if os.environ.get("BIYORI_CONCIERGE_CLOSURES_DIR"):
        return Path(os.environ["BIYORI_CONCIERGE_CLOSURES_DIR"])
    if os.environ.get("BIYORI_CONCIERGE_CARDS_DIR"):
        return Path(os.environ["BIYORI_CONCIERGE_CARDS_DIR"]) / "closures"
    return DATA / "cards" / "closures"


def _dt(v, where):
    if v in (None, ""):
        return None
    try:
        x = datetime.fromisoformat(str(v))
    except ValueError:
        raise CardError(f"{where}: 日時「{v}」が読めない(YYYY-MM-DDTHH:MM で書く)")
    return x if x.tzinfo else x.replace(tzinfo=JST)


def check_card(k, where="card"):
    """→ 正規化したカード。欠けがあれば CardError。"""
    if not isinstance(k, dict):
        raise CardError(f"{where}: カードの形でない")
    for key in ("id", "road", "text", "checked"):
        if not str(k.get(key) or "").strip():
            raise CardError(f"{where}: {key} が空")
    src = k.get("source") or {}
    if not isinstance(src, dict) or not str(src.get("name") or "").strip() or not str(src.get("url") or "").strip():
        raise CardError(f"{where}: 出典(source.name・source.url)が空")
    try:
        date.fromisoformat(str(k["checked"]))
    except ValueError:
        raise CardError(f"{where}: checked「{k['checked']}」が日付でない")
    periods = k.get("periods")
    if periods is None:
        periods = [k.get("period") or {}]
    if not isinstance(periods, list) or not periods:
        raise CardError(f"{where}: periods の形が違う")
    ps = []
    for p in periods:
        p = p or {}
        s, e = _dt(p.get("start"), where), _dt(p.get("end"), where)
        if s and e and e <= s:
            raise CardError(f"{where}: 期間の終わりが始まりより前")
        ps.append({"start": s, "end": e})
    places = k.get("places")
    if not isinstance(places, list) or not places:
        raise CardError(f"{where}: places が空")
    out_places = []
    for pl in places:
        if not isinstance(pl, dict) or pl.get("type") not in TYPES or not pl.get("id") or not pl.get("name") or pl.get("decision") not in DECISIONS:
            raise CardError(f"{where}: places の行の形が違う({pl})")
        if pl["decision"] == "partial" and not str(pl.get("caution") or k.get("caution") or "").strip():
            raise CardError(f"{where}: partial の地点 {pl['id']} に注意の文(caution)が無い")
        out_places.append({"type": pl["type"], "id": str(pl["id"]), "name": str(pl["name"]), "decision": pl["decision"],
                           "caution": str(pl.get("caution") or k.get("caution") or "").strip() or None})
    return {"id": str(k["id"]), "road": str(k["road"]), "section": str(k.get("section") or ""), "periods": ps,
            "reason": str(k.get("reason") or "冬期通行止め"), "text": str(k["text"]).strip(),
            "source": {"name": str(src["name"]), "url": str(src["url"])}, "checked": str(k["checked"]), "places": out_places}


def load(d=None):
    """→ カードのリスト(id の順)。置き場が無ければ空。欠けのあるカードは CardError(止める)。"""
    d = Path(d) if d else closures_dir()
    if not d.is_dir():
        return []
    out = []
    for p in sorted(d.glob("*.yaml")):
        try:
            k = yaml.safe_load(p.read_text(encoding="utf-8"))
        except yaml.YAMLError as e:
            raise CardError(f"{p.name}: YAML が読めない({e})")
        out.append(check_card(k, p.name))
    ids = [k["id"] for k in out]
    if len(ids) != len(set(ids)):
        raise CardError("冬の通行止めのカードの id が重なっている")
    return sorted(out, key=lambda k: k["id"])


def _md(s):
    m, d = (int(x) for x in str(s).split("-"))
    return m, d


def season(d, c):
    """d を含む冬の期間(config の concierge.winter.season。仮置き)→ (始まり, 終わり) の datetime(終わりは含まない)。冬でなければ None。"""
    w = (c.get("concierge") or {}).get("winter") or {}
    sm, sd = _md(w.get("season_start", "11-01"))
    em, ed = _md(w.get("season_end", "04-30"))
    for y in (d.year - 1, d.year):
        s = date(y, sm, sd)
        e = date(y + 1, em, ed) + timedelta(days=1)
        if s <= d < e:
            return datetime.combine(s, time(0), JST), datetime.combine(e, time(0), JST)
    return None


def in_season(d, c):
    return season(d, c) is not None


def span(d, kind):
    """対象の時間の幅: 山(昼)はその日の 0:00〜翌 0:00、星(夜)はその日の 12:00〜翌日の 12:00(夜の始まりの日で数える)。"""
    if kind == "mountain":
        s = datetime.combine(d, time(0), JST)
        return s, s + timedelta(days=1)
    s = datetime.combine(d, time(12), JST)
    return s, s + timedelta(days=1)


def _period(p, d, c):
    """期間の始まり・終わりが無いときは、d を含む冬の期間で埋める(冬でなければ効かない)。"""
    s, e = p["start"], p["end"]
    if s and e:
        return s, e
    sea = season(d, c)
    if sea is None:
        return None
    return (s or sea[0]), (e or sea[1])


def applies(card, d, kind, c):
    """カードが、その日(山)・その夜(星)に効くか。期間と対象の時間の幅が少しでも重なれば効く。"""
    a, b = span(d, kind)
    for p in card["periods"]:
        pr = _period(p, d, c)
        if pr and pr[0] < b and a < pr[1]:
            return True
    return False


def lookup(cards, ptype, pid, d, c):
    """→ (decision, card, place)。効くカードの中でいちばん重い判断。無ければ (None, None, None)。"""
    best = (None, None, None)
    for k in cards:
        for pl in k["places"]:
            if pl["type"] != ptype or pl["id"] != pid:
                continue
            if not applies(k, d, ptype, c):
                continue
            if best[0] is None or SEVERITY[pl["decision"]] > SEVERITY[best[0]]:
                best = (pl["decision"], k, pl)
    return best


def has_card(cards, ptype, pid):
    return any(pl["type"] == ptype and pl["id"] == pid for k in cards for pl in k["places"])


def closed_line(names, reason):
    return f"{'・'.join(names)}は、{reason}のため外しました。"


def card_ref(k, pl):
    return {"card_id": k["id"], "road": k["road"], "source": k["source"], "checked": k["checked"], "decision": pl["decision"]}


def winter_lines(facts, star_facts, closed, cards, target, c, vehicle_access):
    """資料の冬の部分 → (lines, doc)。lines は番号の無い決まった文のリスト(key, text, facts)。
    facts: 山の事実(id つき)。star_facts: 星の地点の事実(id つき)。closed: 外した地点 [{type, id, name, date, card, place, candidate}]。
    vehicle_access: 乗り物で上がる山の access の値の集合。"""
    w = (c.get("concierge") or {}).get("winter") or {}
    lines, notes = [], {}
    groups = {}
    for x in closed:
        if x["candidate"]:
            groups.setdefault(x["card"]["reason"], [])
            if x["name"] not in groups[x["card"]["reason"]]:
                groups[x["card"]["reason"]].append(x["name"])
    for reason, names in groups.items():
        lines.append({"key": "winter_closed", "text": closed_line(names, reason), "facts": []})

    def note(f, ptype, pid, d):
        dec, k, pl = lookup(cards, ptype, pid, d, c)
        if dec == "partial":
            notes.setdefault(("partial", pl["caution"]), []).append(f["id"])
            f["winter"] = card_ref(k, pl)
        elif dec == "unknown":
            notes.setdefault(("unknown", w.get("unknown_text")), []).append(f["id"])
            f["winter"] = card_ref(k, pl)
        elif ptype == "site" and any(x in (f.get("site_note") or "") for x in ROAD_WORDS):
            return                                  # 道路の注意の文がその地点にあるとき、一般の冬の道路の文を重ねない(2026-12-17。仮置き)
        elif dec is None and in_season(d, c) and (ptype == "site" or vehicle_access(pid)) and not has_card(cards, ptype, pid):
            notes.setdefault(("generic", w.get("generic_text")), []).append(f["id"])
        elif dec == "none":
            f["winter"] = card_ref(k, pl)
    for f in facts:
        note(f, "mountain", f["mountain_id"], date.fromisoformat(f["date"]))
    for f in star_facts:
        note(f, "site", f["site_id"], date.fromisoformat(f["date"]))
    order = {"partial": 0, "unknown": 1, "generic": 2}
    for (kind, text), ids in sorted(notes.items(), key=lambda kv: (order[kv[0][0]], kv[1][0])):
        if text:
            lines.append({"key": f"winter_{kind}", "text": text, "facts": list(dict.fromkeys(ids))})
    doc = {"closed": [{"type": x["type"], "id": x["id"], "name": x["name"], "forms": x.get("forms") or [x["name"]], "date": x["date"].isoformat(),
                       "candidate": x["candidate"], **card_ref(x["card"], x["place"])} for x in closed],
           "cards": [{"id": k["id"], "road": k["road"], "text": k["text"], "source": k["source"], "checked": k["checked"]}
                     for k in cards if any(applies(k, d, t, c) for d in target for t in TYPES)]}
    return lines, doc
