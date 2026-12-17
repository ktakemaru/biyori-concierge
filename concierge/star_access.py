"""星の地点の「行き方」の区分(ホシビヨリの access)で、登山が必要な地点をふだんの候補から外す(利用者の決定 2026-12-16)。決定論・通信なし。

- mountaineering(登山が必要)は、登山を前提にした質問(config.yaml concierge.stars.access.climbing_words の語がある)のときだけ候補にする。
  候補にしたら「登山が必要(一般向けではありません)」の決まった文を付ける。excluded(星空の観察地として不自然)は、いつも外す。
- 区分の無い地点(null)は、今までどおり候補にする(推測しない)。
- 棚の写しにまだ区分の欄が無いときは、今までどおり読み、代わりに config の fallback_names の地点だけを登山の地点とみなす。
  棚に区分が載ったら fallback_names は使われなくなる(消してよい)。"""
MOUNTAINEERING, EXCLUDED = "mountaineering", "excluded"
NOTE = "登山が必要(一般向けではありません)"
# 登山の地点を出すときの冬山の注意(本人の決定 2026-12-17)。文と月はホシビヨリの site_access.py(WINTER_NOTE・WINTER_MONTHS)と同じ。
# 棚に winter_note の欄があればその値を使い、欄の無い古い棚のときだけここで決める。月は仮置き(ホシビヨリと同じ 11〜5 月)
WINTER_NOTE = "冬山です。雪山の装備と経験が無い場合は行かないでください"
WINTER_MONTHS = (11, 12, 1, 2, 3, 4, 5)
# 冬の山小屋の注意(本人の決定 2026-12-17。N4)。上の冬山の注意(装備と経験)に続ける。山小屋の営業そのものは答えない(材料が無い)。月は本人の指示(12〜3 月)
HUT_NOTE = "冬は山小屋が閉まっている所が多いため、営業と道の状況は、出かける前に確かめてください"
HUT_MONTHS = (12, 1, 2, 3)


def winter_note(s, d):
    """登山の地点 s(夜ごとの値)の、夜 d の冬山の注意(末尾の「。」なし)。要らなければ None。"""
    if "winter_note" in s:
        return (s["winter_note"] or "").rstrip("。") or None
    return WINTER_NOTE if d.month in WINTER_MONTHS else None


def hut_note(d):
    """登山の地点の、夜 d の山小屋の注意(末尾の「。」なし)。要らない月は None。"""
    return HUT_NOTE if d.month in HUT_MONTHS else None


def climbing(question, c):
    """登山を前提にした質問か(合図の言葉はホシビヨリの AGENTS.md と同じ)。"""
    return any(w in (question or "") for w in c["concierge"]["stars"]["access"]["climbing_words"])


def access_of(n, c):
    """ホシビヨリの出力 → {site_id: 区分}(区分のある地点だけ)。"""
    idx = [x for x in n.get("site_index") or [] if x.get("site_id") is not None]
    if any("access" in x for x in idx):
        return {x["site_id"]: x["access"] for x in idx if x.get("access")}
    names = c["concierge"]["stars"]["access"]["fallback_names"]
    return {x["site_id"]: MOUNTAINEERING for x in idx if (x.get("name") or x["label"]) in names or x["label"].split("(")[0] in names}


def _take(a, s, sign):
    """夜の件数(counts.all)から、地点 1 つを引く(sign=-1)・足す(+1)。件数と一覧を食い違わせないため。"""
    def bump(d, k):
        d[k] = max(0, (d.get(k) or 0) + sign)
    bump(a, "total")
    if s["status"] == "not_examined":
        bump(a, "not_examined")
        rs = a["not_examined_reasons"] = dict(a.get("not_examined_reasons") or {})
        if s.get("not_examined_reason") in rs:
            bump(rs, s["not_examined_reason"])
        return
    if s["status"] == "passed":
        bump(a, "passed")
        bump(a, "cloud_examined")
        return
    bump(a, "failed")
    bump(a, "cloud_examined")
    rs = a["failed_reasons"] = dict(a.get("failed_reasons") or {})
    for r in s.get("reasons") or []:
        bump(rs, r)


def apply(n, include, c):
    """ホシビヨリの出力 1 つ → (候補にしない地点を外した写し, {site_id: 区分})。元の出力は変えない。夜の雲(cloud_all)は全地点のまま。
    include=True(登山を前提にした質問)なら、棚の mountaineering_sites の地点を候補に戻す。"""
    acc = access_of(n, c)
    if not acc:
        return n, acc
    hide = {i for i, a in acc.items() if a == EXCLUDED or (a == MOUNTAINEERING and not include)}
    nights = []
    for r in n.get("requested_nights") or []:
        sites = r.get("sites") or []
        keep = [s for s in sites if s.get("site_id") not in hide]
        drop = [s for s in sites if s.get("site_id") in hide]
        have = {s.get("site_id") for s in keep}
        back = [s for s in r.get("mountaineering_sites") or [] if include and s.get("site_id") not in have | hide]
        if drop or back:
            r = dict(r, sites=keep + back)
            a = (r.get("counts") or {}).get("all")
            if a:
                a = dict(a)
                for s in drop:
                    _take(a, s, -1)
                for s in back:
                    _take(a, s, 1)
                r["counts"] = dict(r["counts"], all=a)
        nights.append(r)
    return dict(n, requested_nights=nights), acc
