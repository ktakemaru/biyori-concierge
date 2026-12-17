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
        self.mentions = {}                                             # 3-1: 新しい発表のある名所 → 文に出た時点(new / old)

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


DATE_RE = re.compile(r"(\d{1,2})月(\d{1,2})日|(\d{1,2})/(\d{1,2})")


def _dates(t):
    return {(int(m.group(1) or m.group(3)), int(m.group(2) or m.group(4))) for m in DATE_RE.finditer(t)}


def _md_of(iso):
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (ValueError, TypeError):
        return None
    return (d.month, d.day)


def _newer_checks(X, t, es, ds, err):
    """3-1: 新しい発表のある名所。文に出た時点と「その後の発表は確かめられていません」の形を数える(止めるのは答え全体の検査)。
    → 時点を書いた文の状態の語を照らす文(新しい発表・その前の発表のどちらかの日付が文にあれば、その発表の文だけ)。無ければ None。"""
    allowed = []
    for f in es:
        if f.get("current_from") != "fact":
            continue
        new, old = _md_of(f["current_date"]), _md_of((f.get("current_before") or {}).get("date"))
        seen = X.nat.mentions.setdefault(f["id"], set())
        if new in ds:
            seen.add("new")
            allowed += [f["current_state"] or ""] + [e["content"] or "" for e in f["evidence"] if _md_of(e.get("observed")) == new]
        if old and old in ds:
            seen.add("old")
            allowed += [(f.get("current_before") or {}).get("state") or ""] + [e["content"] or "" for e in f["evidence"] if _md_of(e.get("observed")) == old]
        if "その後" in t and _has(t, ["確かめられ", "確認でき", "分かりません", "分かっていません"]):
            seen.add("later")
    return " ".join(allowed) if allowed else None


HEDGE_TAILS = ("の見込み", "見込み", "かもしれ", "でしょう", "と思われ", "予想", "はず")


def dropped_said(t, outlook):
    """E: 外した見込み(「見頃に向かう見込み」)と同じ言い方か。見込みの文そのまま、または「の見込み」を除いた部分(2 字以上)の
    すぐあとに見込みの言い方が続くとき(「見頃に向かうかもしれません」)だけ。「見頃を過ぎているかもしれません」のような別の判断は止めない。"""
    o = (outlook or "").strip()
    if not o:
        return False
    if o in t:
        return True
    stem = re.sub(r"の?見込み$", "", o)
    if len(stem) < 2 or stem == o:
        return False
    return any(t[m.end():].startswith(HEDGE_TAILS) for m in re.finditer(re.escape(stem), t))


def _target_words(X, NV):
    days = [date.fromisoformat(d["date"]) for d in X.b["when"]["days"]]
    return list(NV["target_words"]) + [f"{d.month}月{d.day}日" for d in days] + [f"{d.month}/{d.day}" for d in days]


def _only_publisher(n, s, es, N):
    """名前 n が、その文の事実の発信元としてだけ(「国営昭和記念公園の発表では」)出ているか。発信元と同じ名前の名所が資料の候補にあると、
    書いていない名所を書いたと数えていた(2026-12-17)。発信元の形のほかにも n が出ていれば、今までどおり名所として見る。"""
    norm, text = N.norm, N.norm(s["clean"])
    for k in N.known:                              # n を含む長い名所の名前(「国営昭和記念公園 かたらいのイチョウ並木」)は、その名所として見ている
        if n in k and k != n:
            text = text.replace(k, "")
    pubs = {norm(x) for f in es for x in [*(f.get("sources") or []), f.get("current_source"), *(e.get("source") for e in f.get("evidence") or [])] if x}
    pubs = [p for p in pubs if n in p]
    for p in sorted(pubs, key=len, reverse=True):
        text = text.replace(p + "の発表", "")
    return bool(pubs) and n not in text


MORE_RE = re.compile(r"ほかに.*例年.*(?:もあります|があります|も候補)")      # 「ほかに、○○(例年…)もあります」の形(決まった文 nature_more。2026-12-17)


def sentence_errors(X, s, t, found, ids, err):
    """1 文の検査。t は名所の名前を置き換えた文。"""
    N = X.nat
    NV = X.R["nature"]
    marks = [i for i in ids if X.ids[i][0] in ("E", "W", "R")]
    es = [X.ids[i][1] for i in ids if X.ids[i][0] == "E"]
    states = _has(t, NV["states"])
    for n in found:
        if _only_publisher(n, s, es, N):
            continue
        fid = N.selected.get(n)
        if fid is None:
            err("nature_place_not_in_brief", f"資料で使っていない名所「{n}」", "資料の生きものの事実 [E…] にある名所だけを書く")
        elif not fid & set(ids):
            err("nature_place_unmarked", f"名所「{n}」の事実の印がない", f"その名所の事実の印 [{sorted(fid)[0]}] を付ける")
    if not marks:
        if MORE_RE.search(t):                          # 決まった文そのままの行は、ここに来る前に置き換えてある。資料に無い名前・時期を足した文を止める
            err("nature_more_altered", "「ほかに、…もあります」の行が、資料の決まった文と違う", "決まった文(載せられなかった名所)を一字一句そのまま写す。無い資料では書かない")
        if states:                                     # 生きものの資料では、状態の語は名所の印つきでだけ書く(名所の名前の無い文も)
            err("nature_unmarked", f"印のない文に花・紅葉・野鳥の状態の語「{'・'.join(states[:3])}」", "状態は生きものの事実の印 [E…] を付けて書く")
        return
    if re.search(r"\d\s*点|点数|順位|\d+\s*位", t):
        err("nature_score", "生きものの名所の点数・順位を書いている", "イキモノビヨリの点数・順位は書かない(山・星の点数とも比べない)")
    ds = _dates(t)
    picked = _newer_checks(X, t, es, ds, err) if es else None
    birds = [f for f in es if f.get("subject") == "birds"]
    peak = _has(t, NV.get("bird_peak_words") or [])
    if birds and peak:                             # A(2026-11-30 夜): 野鳥に「見頃」の見込み・状態を使わない
        err("nature_bird_peak", f"野鳥の名所({birds[0]['name']})の文に「{peak[0]}」と書いている",
            "野鳥には「見頃」を書かない。資料の観察の記録(時点・発信元・種の数・鳥の名前)で書く(紅葉・花の名所とは文を分ける)")
    for f in es:                                   # E(2026-11-30 夜): 新しい発表を使った名所に、外した見込みと同じ言い方を書かない
        if f.get("current_from") == "fact" and f.get("outlook_dropped") and dropped_said(t, f["outlook_dropped"]):
            err("nature_outlook_dropped", f"{f['name']}の文に、前の現況からの見込み「{f['outlook_dropped']}」と同じ言い方を書いている",
                "資料の「いちばん新しい発表」の時点と状態で書く(見込みを書くなら、その発表から言えることだけ。例: 今週末は見頃を過ぎているかもしれません)")
    for f in es:                                   # 2026-12-07 夜 第4部: 温室などの場所(part)の花を、場所なしで書かない(イキモノビヨリの part_widened と同じ考え)
        miss = [x for x in f.get("flower_names") or [] if x.get("part") and x["name"] in s["clean"] and x["part"] not in s["clean"]]
        if miss:
            err("nature_part_missing", f"{f['name']}の{miss[0]['name']}は「{miss[0]['part']}」の記録なのに、その場所を書いていない",
                f"「{miss[0]['part']}の{miss[0]['name']}」のように場所を書く(屋外の花のように読ませない)")
        if f.get("phrase") and f.get("outlook") and f["outlook"] in s["clean"] and f["phrase"] not in s["clean"]:
            err("nature_phrase_missing", f"{f['name']}の見込み「{f['outlook']}」を、資料の言い方「{f['phrase']}」なしで書いている",
                f"見込みを書くときは「{f['phrase']}」も添える(古い記録からの見込みを言い切らない)")
    if not es or not states:
        return
    for f in es:                                   # 2026-12-17: 種の名所でない名所の現況・見込み(秋の花など)を、聞かれた種の状態として書かない
        sp = [x for x in X.b["nature"].get("asked_species") or [] if f.get("species_season") and x in s["clean"] and "例年" not in t]
        if sp and not any(sp[0] in (e["content"] or "") and _has(e["content"] or "", states) for e in f["evidence"] if e["kind"] == "current"):
            err("nature_species_state", f"{f['name']}の現況・見込みは{sp[0]}のものと確かめられないのに、{sp[0]}の状態として書いている",
                f"{sp[0]}のことは例年の時期(例年は{f['species_season']})だけを書く")
    unnamed = [f for f in es if f.get("flower_names") and not _has(s["clean"], [x["name"] for x in f["flower_names"]])]
    if unnamed:                                    # 3-3: 花の名前が資料にある花の名所を、名前なしで「…の花は見頃」と書かない
        err("nature_flower_unnamed", f"{unnamed[0]['name']}の花を、花の名前なしで書いている",
            f"資料の花の名前({'・'.join(x['name'] for x in unnamed[0]['flower_names'][:3])})と状態・時点で書く")
    point = _has(t, NV["point_words"])
    if point and picked is not None:               # 3-1: 新しい発表・その前の発表の日付を書いた文は、その発表の状態の語だけ
        allowed = picked
    elif point and any(f.get("current_from") == "fact" for f in es):   # 3-1: 日付の無い時点の文は、新しい発表の語だけ(古い発表を今の現況のように書かない)
        allowed = " ".join(" ".join([f.get("current_state") or ""] + ([e["content"] or "" for e in f["evidence"][:1]] if f.get("current_from") == "fact" else
                                    [e["content"] or "" for e in f["evidence"] if e["kind"] == "current"])) for f in es)
    elif point:                                    # 「○日時点では…でした」: 今年の現況の語だけ(見込み・例年の語を、時点の状態として書かない)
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
    for fid, seen in sorted(X.nat.mentions.items()):   # 3-1: その前の発表だけを書いて、新しい発表を書いていない
        if seen & {"old", "later"} and "new" not in seen:
            f = X.nat.facts[fid]
            err(None, "nature_newer_ignored", f"{f['name']}の {f['current_date']} の新しい発表を書かずに、その前の発表か「その後の発表は確かめられていません」を書いている",
                "資料の「いちばん新しい発表」を時点つきで先に書く")
    for pid in picks:
        x = X.ids.get(pid)
        if x and x[0] == "E" and pid not in X.nat.plan_ids:
            err(None, "pick_not_in_plans", f"{pid} が組み合わせの案にない", "資料の案にある生きものだけをすすめる")
