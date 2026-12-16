"""金曜のフォローアップの変化点(試作。docs/biyori-tayori-design.md)。水曜の資料と金曜の資料(どちらも brief の JSON)から、
変化点と「行く・ずらす・見送る」のどれに当たるかを返す純粋な関数。通信・ファイルの読み書き・時計を使わない。まだどこからも呼ばれない。

代替案を出す条件は、本人の決定の 3 つだけ(2026-12-15):
  score_below_base … 金曜の点数が基準を下回る / hazard_hard … 金曜の危険信号が警戒以上 / good_day_swapped … 土日の良い日が入れ替わる
基準の点と警戒以上の段階は引数。既定は、今ある「すすめる」の境の値(collect.yamabiyori の GO_THRESHOLD・HAZARD_HARD)をそのまま使う。
「良い日」は資料の日どうしの比べ(day_compare の lead)をそのまま読む。新しい数は作らない。

3 つの条件から行く・ずらす・見送るを選ぶ決め方は仮(設計の文書の「未決」)。見るのは山だけで、星・生きものは not_judged に入れて返す。"""
from collect.yamabiyori import GO_THRESHOLD, HAZARD_HARD

GO, SHIFT, SKIP = "行く", "ずらす", "見送る"
MAX_ALTERNATIVES = 2                          # 本人の決定: 代替案は 1〜2 つ


def _mountains(doc):
    return [f for f in doc.get("facts") or [] if f.get("kind") == "mountain_day"]


def _index(doc):
    return {(f["mountain_id"], f["date"]): f for f in _mountains(doc)}


def _hazards(f):
    return {h.get("label") or h.get("kind"): h.get("level") for h in f.get("hazards") or []}


def _hard(f, hard):
    return f.get("hazard_level") in hard or "hazard_hard" in (f.get("main_ng") or [])


def _ok(f, base, hard):
    """すすめられる山か。既定の値なら、資料の main_ok と同じ。"""
    return f["score"] >= base and not _hard(f, hard) and "score_only" not in (f.get("main_ng") or [])


def _ref(f):
    return {"fact": f["id"], "mountain_id": f["mountain_id"], "name": f["name"], "date": f["date"], "label": f.get("label"),
            "score": f["score"], "hazard_level": f.get("hazard_level")}


def _good_day(doc):
    return (doc.get("day_compare") or {}).get("lead")


def _frame(doc, base, hard):
    """日ごとの主役の枠の山(資料の並びのまま)。"""
    out = {}
    for f in _mountains(doc):
        if f.get("selected_by") == "top" and _ok(f, base, hard):
            out.setdefault(f["date"], []).append(f)
    return out


def _dates(doc):
    return [d["date"] for d in (doc.get("when") or {}).get("days") or []]


def _alternatives(pick, index, frame, days, lead, base, hard, limit, used):
    """代替案: 同じ山の別の日 → 同じ日の別の山 → 別の日の別の山。良い日(lead)があれば、その日を先に見る。
    used は、水曜にすすめた山と、ほかの山の代替案に出した (山, 日)。同じ案を 2 回出さない。"""
    others = sorted((d for d in days if d != pick["date"]), key=lambda d: (d != lead, d))
    out = [index[k] for k in ((pick["mountain_id"], d) for d in others) if k in index and _ok(index[k], base, hard)]
    order = [lead] if lead else []
    for d in order + [d for d in [pick["date"], *others] if d not in order]:
        out += [f for f in frame.get(d) or [] if f["mountain_id"] != pick["mountain_id"] and (f["mountain_id"], d) not in used]
    return out[:limit]


def compare(wednesday, friday, picks, *, friday_named=None, base=GO_THRESHOLD, hard=HAZARD_HARD, max_alternatives=MAX_ALTERNATIVES):
    """wednesday・friday: 資料の JSON(dict)。picks: 水曜の答えの [おすすめ] の id(水曜の資料の id)。
    friday_named: 水曜にすすめた山を名指しした、金曜のもう 1 つの資料(任意)。ふつうの資料は枠の外・基準点未満の山の点数を持たないので、
    その分をここから補う(名指しの資料には日どうしの比べが無いため、ふつうの資料の代わりにはならない)。→ dict:
      items       … 水曜にすすめた山ごとの {wednesday, friday, score_change, hazard_changes, reasons, verdict, shift_to, alternatives}
                    金曜の資料にその山のその日が無いときは friday・verdict が None(確かめられない。「行く」にしない)
      day         … 良い日 {wednesday, friday, swapped}(None = 差が無い・比べていない)
      recommended … 日ごとの主役の枠の入れ替わり {date, entered, left}
      changed     … 代替案を出す条件に 1 つでも当たった山があるか(False なら「水曜の提案のままで大丈夫」の便り。確かめられない山があるときは None)
      data_time   … 使った棚の時刻 {wednesday, friday}
    対象の日が重ならない資料どうしは ValueError。"""
    days = _dates(friday)
    if not set(days) & set(_dates(wednesday)):
        raise ValueError("水曜と金曜の資料の対象の日が重なっていない")
    by_id = {f["id"]: f for f in _mountains(wednesday)}
    index = {**_index(friday_named or {}), **_index(friday)}
    frame_w, frame_f = _frame(wednesday, base, hard), _frame(friday, base, hard)
    lead_w, lead_f = _good_day(wednesday), _good_day(friday)
    swapped = bool(lead_w and lead_f and lead_w != lead_f)
    chosen = [by_id[p] for p in picks if p in by_id]
    used = {(f["mountain_id"], f["date"]) for f in chosen}
    items = []
    for w in chosen:
        f = index.get((w["mountain_id"], w["date"]))
        row = {"wednesday": _ref(w), "friday": None, "score_change": None, "hazard_changes": [], "reasons": [], "verdict": None,
               "shift_to": None, "alternatives": []}
        items.append(row)
        if f is None:
            row["reasons"].append("not_in_friday")
            continue
        row["friday"] = _ref(f)
        row["score_change"] = round(f["score"] - w["score"], 1)
        a, b = _hazards(w), _hazards(f)
        row["hazard_changes"] = [{"hazard": k, "wednesday": a.get(k), "friday": b.get(k)} for k in [*a, *(x for x in b if x not in a)]
                                 if a.get(k) != b.get(k)]
        if f["score"] < base:
            row["reasons"].append("score_below_base")
        if _hard(f, hard):
            row["reasons"].append("hazard_hard")
        bad = bool(row["reasons"])
        if swapped and w["date"] != lead_f:              # すすめた日が新しい良い日と同じなら、入れ替わりはこの山の不利にならない
            row["reasons"].append("good_day_swapped")
        if not row["reasons"]:
            row["verdict"] = GO
            continue
        alts = _alternatives(w, index, frame_f, days, lead_f, base, hard, max_alternatives, used)
        same = next((x for x in alts if x["mountain_id"] == w["mountain_id"]), None)
        if not bad and same and same["date"] != lead_f:
            same = None                                  # 日の入れ替わりだけなら、ずらす先は新しい良い日だけ
        row["verdict"] = SHIFT if same else SKIP if bad else GO
        row["shift_to"] = _ref(same) if same else None
        row["alternatives"] = [_ref(x) for x in alts]
        used |= {(x["mountain_id"], x["date"]) for x in alts}
    moved = []
    for d in days:
        was, now = frame_w.get(d) or [], frame_f.get(d) or []
        wi, ni = {f["mountain_id"] for f in was}, {f["mountain_id"] for f in now}
        if d in _dates(wednesday) and wi != ni:
            moved.append({"date": d, "entered": [_ref(f) for f in now if f["mountain_id"] not in wi],
                          "left": [_ref(f) for f in was if f["mountain_id"] not in ni]})
    hit = any(r["friday"] and r["reasons"] for r in items)
    unknown = any(r["friday"] is None for r in items)
    return {"items": items, "day": {"wednesday": lead_w, "friday": lead_f, "swapped": swapped}, "recommended": moved,
            "changed": True if hit else None if unknown or not items else False,
            "not_judged": [p for p in picks if p not in by_id],
            "base": base, "data_time": {"wednesday": (wednesday.get("shelf") or {}).get("data_time"),
                                        "friday": (friday.get("shelf") or {}).get("data_time")}}
