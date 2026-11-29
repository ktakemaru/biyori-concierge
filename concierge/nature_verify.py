"""段階 4: 生きものの文の照合(concierge verify から呼ぶ)。検査のコード名は docs/answer-checks.md「生きものの答え」。
考え方はイキモノビヨリの guide_verify.py(stale_as_target など)にそろえた(コードは import しない・写さない)。"""
import re
from datetime import date


class Index:
    def __init__(self, brief, norm):
        self.b = brief
        self.norm = norm
        nd = brief["nature"]
        self.facts = {f["id"]: f for f in nd["facts"]}
        self.flowers = {w["id"]: w for w in nd["flowers"]}
        self.cards = {k["id"]: k for k in nd["cards"]}
        mnames = set()
        for m in brief.get("mountain_index") or []:
            mnames |= {norm(m["name"]), norm(m["name"].split("(")[0])}
        self.mountain_names = mnames
        sel = {}
        for f in nd["facts"]:
            for n in {f["name"], f["name"].split("(")[0]}:
                if n and norm(n) not in mnames:
                    sel.setdefault(norm(n), set()).add(f["id"])
        self.selected = sel                                            # 名所の名前 → 事実の id(山と同じ名前は山として扱う)
        self.known = sorted({norm(n) for n in nd.get("known_names") or [] if n and norm(n) not in mnames} | set(sel), key=len, reverse=True)
        self.plan_ids = {p["main"]["fact"] for p in brief["plans"]} | {a["fact"] for p in brief["plans"] for a in p["adds"]}

    def texts(self, mid, kind, x):
        if kind == "E":
            return list(x["say"]) + list(x["say_more"])
        if kind == "W":
            return list(x["say"]) + [x["mountain"]]
        return [x["title"] or ""] + list(x["facts"])

    def mask(self, t):
        """名所の名前を置き換える(山の名前の検査より先)。→ (置き換えた文, 出てきた名前)。"""
        found = []
        for n in self.known:
            if n in t:
                found.append(n)
                t = t.replace(n, "〓")
        return t, found


def _has(t, words):
    return [w for w in words if w in t]


def _target_words(X, NV):
    days = [date.fromisoformat(d["date"]) for d in X.b["when"]["days"]]
    return list(NV["target_words"]) + [f"{d.month}月{d.day}日" for d in days] + [f"{d.month}/{d.day}" for d in days]


def sentence_errors(X, s, t, found, ids, err):
    """1 文の検査。t は名所の名前を置き換えた文。"""
    N = X.nat
    NV = X.R["nature"]
    marks = [i for i in ids if X.ids[i][0] in ("E", "W", "R")]
    es = [X.ids[i][1] for i in ids if X.ids[i][0] == "E"]
    states = _has(t, NV["states"])
    for n in found:
        fid = N.selected.get(n)
        if fid is None:
            err("nature_place_not_in_brief", f"資料で使っていない名所「{n}」", "資料の生きものの事実 [E…] にある名所だけを書く")
        elif not fid & set(ids):
            err("nature_place_unmarked", f"名所「{n}」の事実の印がない", f"その名所の事実の印 [{sorted(fid)[0]}] を付ける")
    if not marks:
        if states:                                     # 生きものの資料では、状態の語は名所の印つきでだけ書く(名所の名前の無い文も)
            err("nature_unmarked", f"印のない文に花・紅葉・野鳥の状態の語「{'・'.join(states[:3])}」", "状態は生きものの事実の印 [E…] を付けて書く")
        return
    if re.search(r"\d\s*点|点数|順位|\d+\s*位", t):
        err("nature_score", "生きものの名所の点数・順位を書いている", "イキモノビヨリの点数・順位は書かない(山・星の点数とも比べない)")
    if not es or not states:
        return
    point = _has(t, NV["point_words"])
    if point:                                      # 「○日時点では…でした」: 今年の現況の語だけ(見込み・例年の語を、時点の状態として書かない)
        allowed = " ".join(" ".join([f.get("current_state") or ""] + [e["content"] or "" for e in f["evidence"] if e["kind"] == "current"]) for f in es)
    else:
        allowed = " ".join(" ".join([f.get("current_state") or "", f.get("outlook") or ""] + list(f["say_more"])) for f in es)
    bad = [w for w in states if w not in allowed]
    if bad:
        err("nature_state_mismatch", f"状態の語「{'・'.join(bad[:3])}」が印の名所の現況・見込みにない" + ("(時点を書いた文は今年の現況の語だけ)" if point else ""),
            "印の事実にある状態の語だけを書く")
    hedge = _has(t, NV["hedge_words"])
    if hedge:
        return
    first = min(d["date"] for d in X.b["when"]["days"])
    old = [f for f in es if f.get("stale_days") or (f.get("current_date") and f["current_date"] < first)]
    if all(f["certainty"] in ("typical", "none") for f in es):
        err("nature_no_current_assert", "今年の現況の無い名所の状態を言い切っている",
            "「例年は…」「…の見込みです」と書く(今年の現況は確かめられていない)")
    elif old or _has(t, _target_words(X, NV)):      # 対象の日より前の現況は、対象の日の語が無くても言い切らない
        when = "・".join(sorted({f["current_date"] for f in es if f.get("current_date")}))
        err("nature_stale_as_now", f"{when or '前'}時点の現況を、対象の日の状態として言い切っている",
            "「11月6日時点では…でした」と時点を書くか、「…の見込みです」「…かもしれません」と見込みで書く")


def whole_errors(X, body, present, picks, mre, err):
    """答え全体の検査: 生きものの印を使ったら出典の決まった文。おすすめの生きものは案にあるものだけ。"""
    L = X.b["lines"]
    used = [m for m in mre.findall(body) if m in X.ids and X.ids[m][0] in ("E", "W", "R")]
    na = L.get("nature_attribution")
    if used and (not na or na["id"] not in present):
        err(None, "line_missing", f"生きものの出典の決まった文([{(na or {}).get('id', 'L…')}])がない", "生きものの出典の文をそのまま写す")
    for pid in picks:
        x = X.ids.get(pid)
        if x and x[0] == "E" and pid not in X.nat.plan_ids:
            err(None, "pick_not_in_plans", f"{pid} が組み合わせの案にない", "資料の案にある生きものだけをすすめる")
