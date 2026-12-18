"""星の文の照合(verify から呼ぶ。資料に星の部分があるときだけ)。決定論・通信なし。検査のコード名は docs/answer-checks.md「星の答え」。
語の一覧は concierge/data/verify.yaml の stars(仮置き)。"""
import re
from datetime import date

from . import stars as ST
from .common import NL

SITE = "\ue003"             # 星の地点の名前の置き換え(山の名前の置き換えとは別の字)
OBJ = "\ue004"              # 書いてよい見どころの名前の置き換え
TIME = re.compile(r"(翌)?\s*(?<![\d.])(\d{1,2}):(\d{2})(?!\d)")


class Index:
    """資料の星の部分から作った索引(Ctx.star)。"""

    def __init__(self, brief, norm):
        st = brief["stars"]
        self.doc, self.norm = st, norm
        self.facts = {f["id"]: f for f in st["facts"]}
        self.counts = {t["id"]: t for t in st["counts"]}
        self.labels = sorted(((norm(x["label"]), x["id"]) for x in st["index"]), key=lambda x: -len(x[0]))
        self.names = sorted({norm(x["name"]) for x in st["index"]}, key=lambda x: -len(x))
        self.in_brief = {f["site_id"] for f in st["facts"]}
        h = st.get("highlights")                 # 見どころ(新しい出力だけ。無い資料では、今までどおり語の一覧だけで見る)
        self.hl = {f["id"]: f for f in (h["facts"] + h["showers"])} if h else {}
        self.objects = list(h["objects"]) if h else []
        self.unverified = set(h["unverified"]) if h else set()
        self.osm = {f["id"] for f in st["facts"] if ST.is_osm(f)}
        self.short = {norm(n): sid for sid, n in ST.short_names(brief).items()}      # 2 回目からの短い名前 → site_id(返事の反映2)
        self.seen = set()                        # 答えの中で、市町村つきの名前がもう出た地点(文の順に足す)
        self.rec = []                            # 答えですすめた星の地点(見どころの時刻を切りそろえる幅。narrow)

    def narrow(self, picks, marked):
        """見どころの時刻を、答えですすめた星の地点の晴れ間を合わせた幅に切りそろえ直す(返事の反映2 2026-11-29)→ 作り直した事実のリスト。
        すすめた地点 = [おすすめ] の [S…]。その夜に [おすすめ] の地点が無ければ、本文で印を付けた、その夜の地点。どちらも無い夜は資料のまま。
        資料の dict は変えない(控えの文の照合で、同じ資料を別のおすすめで照らすため)。"""
        rec = [self.facts[i] for i in dict.fromkeys(picks) if i in self.facts]
        nights = {f["date"] for f in rec}
        rec += [self.facts[i] for i in dict.fromkeys(marked) if i in self.facts and self.facts[i]["date"] not in nights]
        self.rec = rec
        new = ST.recut([f for f in self.hl.values() if f["kind"] != "star_shower"], rec)
        self.hl.update({f["id"]: f for f in new})
        return new

    def time_hint(self, ids):
        """見どころの文の時刻が合わないときの直し方に足す、切りそろえたあとの時刻(すすめた地点の晴れ間の中)。"""
        hs = [self.hl[i] for i in ids if i in self.hl and self.hl[i]["kind"] == "star_highlight"]
        sp = ST.span_say(self.rec, hs[0]["date"]) if hs else ""
        if not sp:
            return ""
        parts = [f"{sl['label']}の{f['name']} {sl['say'][0]}" for f in hs for sl in f["slots"]]
        outs = [f["name"] for f in hs if f.get("outside")]
        return (f"。見どころの時刻は、すすめた星の地点の晴れ間({sp})の中だけ: " + "、".join(parts)
                + (f"({'・'.join(outs)}は晴れ間の外なので書かない)" if outs else ""))

    def blank(self, t):
        """地点の名前(市町村つきと、2 回目からの短い名前)を取り除く(天気の語・山の名前の検査に掛けないため)。"""
        t = self.mask(t)[0]
        for n in sorted(self.short, key=len, reverse=True):
            t = t.replace(n, SITE)
        return t

    def mask(self, t):
        """地点の名前(市町村つき)を置き換える。→ (置き換えた文, 出てきた site_id の集合)。"""
        found = set()
        for n, sid in self.labels:
            if n in t:
                found.add(sid)
                t = t.replace(n, SITE)
        return t, found

    def texts(self, mid, kind, x, marked_y):
        """印の事実の、書いてよい表記(allowed に足す)。山からの距離は、その山の印もあるときだけ。"""
        if kind == "S":
            return x["say"] + [s for n in x["near"] if n["fact"] in marked_y for s in n["say"]]
        return x["say"] + ST.night_says(date.fromisoformat(x["date"])) + [x["label"]]      # T・H・M


def _has(t, words):
    return [w for w in words if w in t]


def is_star_sentence(t, ids, R):
    return any(i[0] in "STHM" for i in ids) or bool(_has(t, R["topic"]))


def sentence_errors(X, s, t, sites, ids, mk):
    """1 文の検査。t は地点の名前を置き換えたあとの文、sites は文にあった地点。mk(コード, 詳しく, 直し方) で足す。"""
    I, R = X.star, X.R["stars"]
    ss = [I.facts[i] for i in ids if i in I.facts]
    ts = [I.counts[i] for i in ids if i in I.counts]
    hs = [I.hl[i] for i in ids if i in I.hl]
    others = [X.ids[i] for i in ids if i in X.ids and X.ids[i][0] in "GL"]
    exempt = any(w in t for w in R["object_exempt"])
    I.seen |= sites
    star = is_star_sentence(t, ids, R) or bool(sites)
    if star:
        rest = X.mask_names(t)[0]
        for n in I.names:
            if len(n) >= R["bare_name_min"] and n in rest and n not in R["bare_name_ok"] and n not in X.question:
                rest = rest.replace(n, " ")
                if I.short.get(n) in I.seen:     # 2 回目からの短い名前(市町村つきの名前が前に出た地点だけ。返事の反映2)。地点として照らす
                    sites.add(I.short[n])
                    t = t.replace(n, SITE)
                    continue
                mk("site_label", f"星の地点「{n}」を、見分けられる形で書いていない",
                   "1 回目は「書いてよい表記」の形(市町村つき)で書く(短い名前は、資料に「2 回目からの短い名前」がある地点の 2 回目からだけ)")
    # 地点の名前
    for sid in sorted(sites - {f["site_id"] for f in ss}):
        if sid in I.in_brief:
            mk("site_unmarked", "印の事実にない星の地点を書いている", "その地点の事実の印 [S…] を付ける")
        else:
            mk("site_not_in_brief", "資料にない星の地点を書いている", "資料にある地点だけを書く")
    if star:
        for m in re.finditer(R["place_re"], rest):
            w = m.group(0)
            if w not in R["place_common"] and w not in X.question:
                mk("unknown_site", f"資料にない場所の名前らしい語「{w}」", "資料にある地点だけを書く")
    # 夜の表記
    for f in ss + ts + hs:
        if not any(n in t for n in ST.night_says(date.fromisoformat(f["date"]))):
            mk("night_label", f"星の夜の書き方「{ST.night_says(date.fromisoformat(f['date']))[1]}」がない",
               f"「{f['label']}」か「{ST.night_says(date.fromisoformat(f['date']))[1]}」と書く")
            break
    if star:
        t_free = t                                 # 続く夜をまとめた決まった文(「12月30日〜1月4日の夜は…」。2026-12-16)だけは、夜の幅を書いてよい
        for g in X.b["gaps"]:
            if g["kind"] == "star_not_examined":
                t_free = t_free.replace(g["text"], " ").replace(g["text"].rstrip("。"), " ")
        for rx in R["bad_night"]:
            m = re.search(rx, t_free)
            if m:
                right = (ss + ts + hs)[0]["label"] if ss + ts + hs else "28日(土)の夜"
                mk("night_label", f"星の夜を「{m.group(0)}」と書いている", f"夜の始まりの日で「{right}」と書く")
                break
    # 時刻と「翌」
    if ss or hs:
        ok = {(bool(m.group(1)), int(m.group(2)), int(m.group(3))) for f in ss + hs for x in f["say"] for m in TIME.finditer(x)}
        for m in TIME.finditer(t):
            k = (bool(m.group(1)), int(m.group(2)), int(m.group(3)))
            if k not in ok and (not k[0], k[1], k[2]) in ok:
                mk("night_time", f"時刻「{m.group(0).strip()}」の「翌」が{'余分' if k[0] else '無い'}",
                   f"「{'' if k[0] else '翌'}{k[1]}:{k[2]:02d}」と書く(夜中の 0 時を過ぎた時刻だけに「翌」を付ける)")
    # 状態・件数の言い方
    cond = _has(t, R["condition"])
    if cond and ids and not (ss or ts or others):
        mk("star_unmarked", f"星の条件の話「{cond[0]}」に、星の事実の印 [S…]・[T…] がない", "星の事実の印を付ける(山の印では書けない)")
    if cond and not ids:
        mk("star_unmarked", f"印のない文に、星の条件の話「{cond[0]}」", "星の事実の印を付けて書く")
    if ts and any(i[0] == "N" for i in ids) or (re.search(r"\d\s*地点", t) and re.search(r"\d\s*座", t)):
        mk("counts_mixed", "山の件数と星の件数を 1 つの文に書いている", "文を分ける")
    says_ne = bool(re.search(R["not_examined_re"], t))
    says_np = bool(re.search(R["not_passed_re"], t))
    for x in ts:
        if says_ne and x["state"] != "not_examined" and not any("調べていない" in y for y in x["say"]):
            mk("star_state", f"{x['label']}は調べてあるのに、調べていないと書いている", "星の件数 [T…] の言い方で書く")
        if says_np and x["state"] == "not_examined":
            mk("star_state", f"{x['label']}は調べていないのに、条件を通らなかったと書いている", "足りないもの [G…] の文で書く")
        if says_np and x["state"] == "passed":
            mk("star_state", f"{x['label']}は条件を通った地点があるのに、無いと書いている", "星の件数 [T…] の言い方で書く")
    if ss and (says_ne or says_np):
        mk("star_state", "条件を通った地点の文に、条件を通らなかった・調べていないと書いている", "条件を通った地点として書く")
    # 比べる文
    if (ss or ts) and _has(_cut(t, X.R["compare"]["ok"]), X.R["compare"]["superlatives"]):
        mk("star_superlative", "星の地点・夜を、最上級の語で比べている", "比べずに、時間帯と距離の数字だけを書く")
    if star and re.search(R["score_re"], t):
        mk("score_across_biyori", "山の点数と星の話を 1 文に書いている", "文を分け、山の点数と星を比べない")
    # 山からの距離
    tn = t
    for w, mid in X.names:
        tn = tn.replace(w, f"\x02{mid}\x03")
    for m in re.finditer(r"\x02(m\d{3})\x03から(?:の)?(?:直線(?:距離)?で?)?\s*(約\s*\d+\s*km)", tn):
        good = {I.norm(x).replace(" ", "").replace("直線で", "") for f in ss for n in f["near"] if n["mountain_id"] == m.group(1) for x in n["say"]}
        if ss and m.group(2).replace(" ", "") not in good:
            mk("star_distance", "山から星の地点までの距離が、案の組の距離と合わない", "星の事実にある「○○から直線で約○km」だけを書く")
    # 見えるもの: 書いてよいのは、印の見どころの事実 [H…]・[M…] にある名前だけ(同じ文に印があるとき)
    to = t
    for n in sorted({x["name"] for x in hs}, key=len, reverse=True):
        to = to.replace(I.norm(n), OBJ)
    if not exempt:
        fix = "見どころの事実 [H…]・[M…] にある名前だけを、その印を付けて書く" if I.hl else "どの星や惑星が見えるかは書かない"
        hit = next((n for n in I.objects if I.norm(n) in to), None)
        m = re.search(R["object_re"], to)
        if hit in I.unverified:
            mk("star_object", f"座標を照らしていない対象「{hit}」を書いている", "座標を照らしていない対象は、今回は書かない")
        elif hit:
            mk("star_object", f"印の見どころの事実にない名前「{hit}」", fix)
        elif m:
            mk("star_object", f"資料にない星・天体の名前「{m.group(0)}」", fix)
        elif "天の川" in to and not (I.doc["mode"] == "milkyway" and (ss or ts)):
            mk("star_object", "天の川のことを書いている(今回の星の結果は天の川モードではない、または星の印がない)", "天の川のことは書かない")
    near = re.search(R["sky_claim_re"], to)
    if near and not exempt and (hs or re.search(R["object_re"], t)):
        have = [x for x in X.b["lines"].get("star_sky") or [] if "近づきます" in x["text"]]
        mk("sky_claim", f"星や惑星の接近「{near.group(0)}」を、決まった文ではない文で書いている" + ("" if have else "(この資料に接近の事実が無い)"),
           f"決まった文 {'・'.join('[' + x['id'] + ']' for x in have)} をそのまま写す" if have else "接近のことは書かない")
    claim = re.search(R["shower_claim_re"], t)
    ms = [x for x in hs if x["kind"] == "star_shower"]
    if claim and not exempt and (ms or "流星" in t) and not any(x.get("active") for x in ms):
        mk("shower_claim", f"活動期間中と言える夜(極大の夜の前後 {ST.SHOWER_ACTIVE_NIGHTS} 夜まで)の事実が無いのに、流星群を「{claim.group(0)}」と書いている", "「極大の夜です」など、印の流星群の事実 [M…] の「書いてよい表記」だけを書く")
    if ms and "極大の夜" in t and not any("極大の夜" in x["say"] for x in ms):
        mk("shower_claim", "極大の夜ではない夜を、極大の夜と書いている", f"「{ms[0].get('phase')}」と書く")
    if hs:
        mixed = _has(to, R["highlight_mixed"])
        if mixed:
            mk("highlight_mixed", f"見どころの文に、月・雲・晴れ間の話「{mixed[0]}」を混ぜている", "見どころの文と、星の地点の文 [S…] を分ける")
        says_nv = bool(re.search(R["not_visible_re"], to))
        seen = [x for x in hs if x["kind"] == "star_highlight"]
        outside = [x for x in seen if x.get("outside")]
        if outside:
            mk("highlight_outside_clear", f"「{outside[0]['name']}」は、すすめた星の地点の晴れ間({ST.span_say(I.rec, outside[0]['date'])})の外でしか見えない",
               "すすめた地点の晴れ間の中で見える対象だけを書く(資料の見どころの「すすめる星の地点が … のとき」を見る)")
        hidden = [x for x in hs if x["kind"] == "star_hidden"]
        if says_nv and seen:
            mk("highlight_not_visible", f"見どころにある「{seen[0]['name']}」を、見えないと書いている", "「見えない」と書けるのは「今の時期は見えない」の事実だけ")
        if hidden and not says_nv:
            mk("highlight_hidden", f"「{hidden[0]['name']}」は今の時期は見えない対象", "「今の時期は見えない」と書く")
        # 時間帯(宵・夜半・明け方): 書いた時間帯は、印の対象のどれかの時間帯で、印の対象はどれも、書いた時間帯のどれかに入っている
        slots = [ja for _, ja in ST.SLOTS if ja in to]
        inside = [x for x in seen if not x.get("outside")]      # 晴れ間の外の対象は、上の highlight_outside_clear で止める
        if slots and inside:
            have = {sl["label"] for x in inside for sl in x["slots"]}
            bad = [ja for ja in slots if ja not in have]
            off = [x["name"] for x in inside if not {sl["label"] for sl in x["slots"]} & set(slots)]
            if bad or off:
                mk("highlight_slot", f"時間帯「{(bad or slots)[0]}」が、印の見どころの事実の時間帯と合わない" + (f"(「{off[0]}」)" if off else ""),
                   "事実の時間帯(宵・夜半・明け方)に入っている対象だけを、その時間帯に書く")
    elif I.objects and re.search(R["not_visible_re"], to) and not exempt and (_has(to, R["topic"]) or re.search(R["object_re"], to)):
        mk("highlight_not_visible", "見どころの事実の印が無い文で、見えないと書いている", "「見えない」と書けるのは「今の時期は見えない」の事実 [H…] だけ")
    return t


def _cut(s, words):
    for w in words:
        s = s.replace(w, " ")
    return s


def whole_errors(X, body, sents, present, picks, mre, mk, assert_words):
    """答え全体の検査: 必ず写す決まった文・おすすめ・時刻の順・古い星の言い切り。"""
    I, L = X.star, X.b["lines"]
    used = {i for s in sents for i in s["ids"]}
    for key in ("star_data_time", "star_mode"):
        if L[key] and L[key]["id"] not in present:
            mk(None, "line_missing", f"決まった文 {key}([{L[key]['id']}])がない", f"[{L[key]['id']}] の文をそのまま写す")
    a, plain = L["star_attribution"], L.get("star_attribution_plain")
    if a and a["id"] not in present:             # 地点の出どころがある資料: OSM 由来の地点を使わない答えは、ODbL の無い帰属の文でもよい
        osm = sorted(i for i in used | set(picks) if i in I.osm)
        if not plain or osm or plain["id"] not in present:
            why = f"(OSM 由来の地点 {', '.join(osm)} を書いている)" if plain and osm else ""
            mk(None, "line_missing", f"決まった文 star_attribution([{a['id']}])がない{why}", f"[{a['id']}] の文をそのまま写す")
    hl_used = [I.hl[i] for i in used if i in I.hl]
    if hl_used and L.get("star_basis") and L["star_basis"]["id"] not in present:
        mk(None, "line_missing", f"見どころを書いているのに、基準の文([{L['star_basis']['id']}])がない", f"[{L['star_basis']['id']}] の文をそのまま写す")
    for x in L.get("star_showers") or []:
        if x["fact"] in used and not any(y["id"] in present for y in L["star_showers"] if y["text"] == x["text"]):      # 同じ流星群の文は 1 回でよい
            mk(None, "line_missing", f"流星群を書いているのに、出現数の目安と注意の文([{x['id']}])がない", f"[{x['id']}] の文をそのまま写す")
    if not X.b.get("digest") and (len(X.b["when"]["days"]) <= X.R["stars"]["skip_required_days"] or "流星" in X.question):
        for x in L.get("star_calendar") or []:   # 星の地点が無い夜の流星群と月(2026-12-16)
            if x["id"] not in present:
                mk(None, "line_missing", f"流星群と月の文([{x['id']}])がない", f"[{x['id']}] の文をそのまま写す")
    elif not X.b.get("digest"):                  # 期間の答え: 極大の夜の文だけは必ず(2026-12-17)
        peak = {f["id"] for f in (I.doc.get("highlights") or {}).get("showers") or [] if f.get("phase_kind", "peak") == "peak"}
        for x in L.get("star_calendar") or []:
            if x["fact"] in peak and x["id"] not in present:
                mk(None, "line_missing", f"流星群の極大の夜の文([{x['id']}])がない", f"[{x['id']}] の文をそのまま写す")
    for x in L.get("star_peak") or []:
        if x["id"] not in present:
            mk(None, "line_missing", f"流星群の極大の夜の文([{x['id']}])がない", f"[{x['id']}] の文をそのまま写す")
    if len(X.b["when"]["days"]) <= X.R["stars"]["skip_required_days"]:
        for x in L.get("star_sky") or []:        # 月と惑星の接近・見える惑星(2026-12-17)
            if x["id"] not in present:
                mk(None, "line_missing", f"月と惑星の文([{x['id']}])がない", f"[{x['id']}] の文をそのまま写す")
    if any(f["kind"] != "star_shower" and f["date"] not in {p["date"] for p in X.b["plans"] for fr in p["frames"] if fr["kind"] == "stars" and fr["fact"]} for f in hl_used):
        mk(None, "highlight_without_site", "星の地点が付かない夜の見どころを書いている", "星の地点が付く夜の見どころだけを書く")
    ec = [x for i, x in list(I.facts.items()) + list(I.counts.items()) if i in used | set(picks) and x["regime"] == "ECMWF"]
    if ec and L["star_regime"] and L["star_regime"]["id"] not in present:
        mk(None, "line_missing", f"ECMWF の夜({ec[0]['label']})を書いているのに、確かさの文([{L['star_regime']['id']}])がない", f"[{L['star_regime']['id']}] の文をそのまま写す")
    sl = L.get("star_lead_time")                 # 星の何日先の文(2026-12-01 返事 12 イ): その夜の星の地点・件数を書いたら必ず写す
    far = [x for i, x in list(I.facts.items()) + list(I.counts.items()) if i in used | set(picks) and x["date"] in ((sl or {}).get("dates") or [])]
    if far and sl["id"] not in present:
        mk(None, "line_missing", f"{far[0]['label']}の星を書いているのに、何日先の予報かの文([{sl['id']}])がない", f"[{sl['id']}] の文をそのまま、案のあとに空行を入れて写す")
    for x in L["star_lifts"]:
        if set(x.get("facts") or [x["fact"]]) & (used | set(picks)) and x["id"] not in present:      # facts: 冬山の注意を 1 回だけ書いた文(2026-12-18 L5)
            what = ("登山が必要な", "その注意") if "登山が必要" in x["text"] else ("リフト要の", "運行") if "リフト要" in x["text"] else ("注意のある", "その注意")
            mk(None, "line_missing", f"{what[0]}地点を書いているのに、{what[1]}の文([{x['id']}])がない", f"[{x['id']}] の文をそのまま写す")
    for x in L.get("star_window_ends") or []:     # 晴れ間が終わる理由(2026-11-29): すすめた地点には必ず
        if x["fact"] in picks and x["id"] not in present:
            mk(None, "line_missing", f"すすめた星の地点の、晴れ間が終わる理由の文([{x['id']}])がない", f"[{x['id']}] の文をそのまま、その地点の夜の文のあとに写す")
    _highlight_place(X, body, sents, mk)
    for g in X.b["gaps"]:
        if g["kind"] == "star_not_examined" and g["text"] not in body:
            mk(None, "star_gap_missing", f"聞かれた夜の雲の予報が調べられていないことが書いていない([{g['id']}])", f"[{g['id']}] の文をそのまま写す")
    if len(X.b["when"]["days"]) <= X.R["stars"]["skip_required_days"]:
        for x in L["star_skips"]:
            if x["id"] not in present:
                mk(None, "line_missing", f"星の見送りの文([{x['id']}])がない", f"[{x['id']}] の文をそのまま写す")
    plan_facts = {p["main"]["fact"] for p in X.b["plans"]} | {a["fact"] for p in X.b["plans"] for a in p["adds"]}
    plan_facts |= set((X.b.get("digest") or {}).get("stars") or [])      # 星空のベストの地点(案とは別に選ぶ。2026-12-07 第2部)
    for pid in picks:
        f = I.facts.get(pid)
        if f and not f["main_ok"]:
            mk(None, "pick_not_allowed", f"{f['name']}({f['label']})はおすすめにできない地点", "条件を通った地点だけをすすめる")
        elif f and pid not in plan_facts:
            mk(None, "pick_not_in_plans", f"{pid} が一日の流れの案にない", "資料の案にある地点だけをすすめる")
    # 時刻の順(朝〜日中の山 → 夜の星): 1 行目(結論)を除いて、同じ行の中・案の組の中で、山が先
    lines = {}
    for s in sents:
        lines.setdefault(s["line"], []).append(s)
    nos = sorted(lines)
    first = next((n for n in nos if any(i[0] in "YS" for s in lines[n] for i in s["ids"])), None)
    for n in nos:
        if n == first:
            continue
        ys = [k for k, s in enumerate(lines[n]) if any(i[0] == "Y" for i in s["ids"])]
        st = [k for k, s in enumerate(lines[n]) if any(i in I.facts for i in s["ids"])]
        if ys and st and min(st) < min(ys):
            mk(lines[n][min(st)], "flow_order", "夜の星を、朝〜日中の山より先に書いている", "時刻の順(朝〜日中の山 → 夜の星)に書く")
    marks = [(n, i) for n in nos for s in lines[n] for i in s["ids"]]
    start = getattr(X, "digest_combo_line", None)      # ダイジェスト(2026-12-04): 組の順は「合わせるなら」の段の中だけで照らす(ベストの段は山と星を別々に並べるため)
    if start is not None:
        marks = [(n, i) for n, i in marks if n > start]
    pairs = {}                                   # すすめた星 → 案で組になる、すすめた山
    for p in X.b["plans"]:
        fr = {x["kind"]: x["fact"] for x in p["frames"]}
        if fr["mountain"] in picks and fr["stars"] in picks:
            pairs.setdefault(fr["stars"], []).append(fr["mountain"])
    for sfact, ys in pairs.items():
        at_y = [k for y in ys for k in [next((k for k, (_, i) in enumerate(marks) if i == y), None)] if k is not None]
        at_s = next((k for k, (n, i) in enumerate(marks) if i == sfact and n != first), None)      # 結論の行では、星を先に言ってよい
        if at_y and at_s is not None and at_s < min(at_y):
            mk(None, "flow_order", f"案({'・'.join(ys)} と {sfact})の夜の星を、朝〜日中の山より先に書いている", "時刻の順(朝〜日中の山 → 夜の星)に書く")
            break
    if I.doc["stale"]:
        for s in sents:
            if any(i in I.facts for i in s["ids"]) and _has(_cut(X.star.norm(s["clean"]), X.R["stale"]["ok"]), assert_words):
                mk(s, "stale_assertion", "星の予報が古いのに、言い切ってすすめている", "「古い予報では、○○が候補です」の形で書く")


def _highlight_place(X, body, sents, mk):
    """見どころ [H…]・[M…] は、夜ごとに 1 つの段落にまとめて 1 回だけ書き、案(山の印 [Y…] のある文)の段落に混ぜない(2026-11-29)。
    段落は空行で分ける。案が 2 つあって夜の場所が違っても、見どころは同じ夜なので 1 回。"""
    I = X.star
    para, n, prev = {}, 0, False
    for i, row in enumerate(body.split(NL), 1):
        if not row.strip():
            if prev:
                n += 1
            prev = False
            continue
        para[i] = n
        prev = True
    by_night, with_y = {}, set()
    for s in sents:
        p = para.get(s["line"])
        if any(i[0] == "Y" for i in s["ids"]):
            with_y.add(p)
        for i in s["ids"]:
            if i in I.hl:
                by_night.setdefault(I.hl[i]["date"], set()).add(p)
    for ds, ps in sorted(by_night.items()):
        lab = ST.night_label(date.fromisoformat(ds))
        if len(ps) > 1:
            mk(None, "highlight_repeated", f"{lab}の見どころを、2 か所以上に書いている", "見どころは夜ごとに 1 つの段落にまとめて 1 回だけ書く(案ごとに書かない)")
        elif ps & with_y:
            mk(None, "highlight_in_plan", f"{lab}の見どころを、案(朝〜日中の山と夜の地点)の段落の中に書いている",
               "案を書き終えたあとに空行を入れ、見どころは夜の段落として 1 回だけ書く")
