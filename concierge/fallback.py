"""控えの文: 照合に 3 回通らなかったときに出す、資料だけから作る事実の文(飾らない)。
印つきの下書きとして組み立て、verify と同じ検査に通してから出す(テストで必ず通ることを確かめる)。
並びは指示書 6.5 の答えの形: 結論 → いつ時点(data_time・coverage)→ おすすめ 3 つまで(日ごとの上位。主役にできる山だけ)と事実
→ 注意(危険信号・先の予報)→ 見送り(名指しの山と、見送りの枠のまとめの文・件数)→ 危険信号の注記 → 足りないもの → 出典(attribution)。
見送りのまとめと件数の文は、見送り・危険を聞かれた質問か、すすめた山に危険信号があるときだけ(警戒以上の山が多い日は件数の文だけ)。
「山の難しさ…判断できません」は難しさ・装備を聞かれた質問だけ(資料の ask_only。2026-12-01 返事 5 イ)。"""
import re
from datetime import date

from . import named as N
from . import stars as ST
from . import nature as NT
from .brief import CLOUD_CLEAR_SAY, LEVEL_RANK, main_key, skip_key, wet_must
from .common import NL
from .texts import RUNS_MARK

MAX_PICKS = 3
MAX_SKIP_DAYS = 2      # 見送りのまとめの文を書く日の数の上限。仮置き
MAX_NAMED_BLOCKS = 6    # 山を名指しした答えで書く、山と日の組の数の目安(超える日は省き、そのことを書く)。仮置き
MAX_NAMED_SKIP = 4      # 名指しの山の見送りの文の数の上限(長い範囲で名指しが多いとき)。仮置き
HL_PER_SLOT_SHORT = 2   # 字数の上限を超えるときの、見どころの 1 つの時間帯あたりの件数(段階 3 見どころの指示書 6 章。仮置き)
SHORT_PICKS = 2         # それでも字数の上限を超えるときの、一日の流れの案の数(2026-11-29。仮置き)


def picks(brief):
    """日ごとの上位(組み合わせ plans の並び = 主役の枠の並び)から、主役にできる山を日をまたいで順に 3 つまで。"""
    facts = {f["id"]: f for f in brief["facts"]}
    by_day = {}
    for p in brief["plans"]:
        if p["main"]["kind"] == "nature":           # 生きものが起点の案は、生きものの行(nature_lines)で書く
            continue
        by_day.setdefault(p["date"], []).append(facts[p["main"]["fact"]])
    for v in by_day.values():                       # 名指しで地域の外(順位なし)の山は、その日の順位つきの山のあと
        v.sort(key=lambda f: f["rank"] is None)
    out, i = [], 0
    days = sorted(by_day)
    while len(out) < MAX_PICKS and any(i < len(by_day[d]) for d in days):
        for d in days:
            if i < len(by_day[d]) and len(out) < MAX_PICKS:
                out.append(by_day[d][i])
        i += 1
    return out


class Namer:
    """山の名前: 答えの中で 1 回目は資料の名前(「天上山(カチカチ山)」)、2 回目からは短い名前(「天上山」。資料の書いてよい表記にある形)。2026-11-29。"""

    def __init__(self):
        self.seen = set()

    def __call__(self, f):
        from .brief import _base_name
        if f["mountain_id"] in self.seen:
            return _base_name(f["name"])
        self.seen.add(f["mountain_id"])
        return f["name"]


class SiteNamer:
    """星の地点の名前: 答えの中で 1 回目は市町村つき(「丹沢湖(山北町)」)、2 回目からは短い名前(「丹沢湖」。ST.short_names の地点だけ)。返事の反映2 2026-11-29。"""

    def __init__(self, brief):
        self.short, self.seen = ST.short_names(brief), set()

    def __call__(self, f):
        if f["site_id"] in self.seen and f["site_id"] in self.short:
            return self.short[f["site_id"]]
        self.seen.add(f["site_id"])
        return f["name"]


def _plain(f):
    return f["name"]


def _fact_sentences(f, nm=_plain):
    first = (f"{f['label']}の{nm(f)}(標高{_n(f['elevation_m'])}m・{f['distance_say']})は"
             f"{_n(f['score'])}点で、基準の{_n(f['threshold'])}点を超えています。[{f['id']}]")
    vals = [v for v in f["values"] if v["key"] in ("ridge_wind_ms", "cloud_pct", "precip_wet_pct", "chill")]
    clear = []
    if f.get("cloud_clear"):                               # 生の雲量が 0 %: 数字でなく言葉で書く
        vals = [v for v in vals if v["key"] != "cloud_pct"]
        clear = [f"{CLOUD_CLEAR_SAY}です。[{f['id']}]"]
    if not vals:
        return [first] + clear
    body = "、".join(f"{v['name']}は{v['say'][0]}" for v in vals)
    return [first, f"{body}の見込みです。[{f['id']}]"] + clear


def _n(v):
    from .brief import num
    return num(v)


def _skip_days(brief):
    """見送りのまとめの文のうち、書くもの → [(まとめの文, その日の件数の事実か None)]。日の順は、枠の先頭の山が見送りの枠の並びで先の日から(危険の段階の重い順)。"""
    facts = {f["id"]: f for f in brief["facts"]}
    counts = {n["date"]: n for n in brief["hazard_counts"]}
    lines = sorted(brief["lines"].get("skips") or [], key=lambda x: skip_key(facts[x["facts"][0]]))
    return [(x, counts.get(x["date"])) for x in lines]


def _count_sentence(n):
    """件数の文(まとめの文に続けて読む)。"""
    a = n["all"]
    tail = f"で、このうち危険は {a['danger']} 座" if a["danger"] else ""
    return f"この日は、危険信号が警戒以上の山は {a['total']} 座{tail}です。[{n['id']}]"


def _ask_only(brief):
    """聞かれたときだけ出す決まった文の印(2026-12-01 返事 5 イ)。前の形の資料(印が無い)は今までどおり全部出す。"""
    return brief.get("ask_only") or {"skip_asked": True, "safety_asked": True}


def _asked_gaps(brief, gaps):
    """「山の難しさ・必要な装備…判断できません」(no_safety_info)は、難しさ・装備を聞かれた質問だけ。"""
    return [g for g in gaps if g["kind"] != "no_safety_info" or _ask_only(brief)["safety_asked"]]


def _skips_shown(brief, picked_ids):
    """見送りのまとめと件数の文を書くか: 見送り・危険を聞かれた質問か、すすめた山に危険信号があるとき。"""
    hz = {h["fact"] for h in brief["lines"]["hazards"]}
    return _ask_only(brief)["skip_asked"] or any(i in hz for i in picked_ids)


def _many_counts(brief):
    """見送りのまとめを書かない答えでも書く、警戒以上の山が多い日の件数の文(日付つき)。"""
    out = []
    for n in brief["hazard_counts"]:
        if n.get("many"):
            a = n["all"]
            tail = f"で、このうち危険は {a['danger']} 座" if a["danger"] else ""
            out.append(f"{n['label']}は、危険信号が警戒以上の山は {a['total']} 座{tail}です。[{n['id']}]")
    return out


def _joined(fs):
    return f"{fs[0]['name']}と{fs[1]['name']}" if len(fs) == 2 else "・".join(f["name"] for f in fs)


def _marks(fs):
    return "".join(f"[{f['id']}]" for f in fs)


def _named_verdict(fs, stale):
    """名指しの山(1 日ぶん)の結論の文 → (文, すすめた事実)。"""
    best, lab = N.winners(fs), fs[0]["label"]
    if len(fs) == 1:
        f = fs[0]
        if best and stale:
            return f"古い予報では、{lab}の{f['name']}が候補です。[{f['id']}]", best
        if best:
            return f"{lab}の{f['name']}は、おすすめの候補です。[{f['id']}]", best
        why = "点数が基準に届いていない" if "below_threshold" in f["main_ng"] else "危険信号が出ている"
        return f"{lab}の{f['name']}は、{why}ため、今回は見送りとしています。[{f['id']}]", []
    if not best:
        return f"{lab}は、お尋ねの山の中に、条件のそろった山がありません。{_marks(fs)}見送るのがよさそうです。", []
    head = "古い予報では、お尋ねの山の中では、" if stale else "お尋ねの山の中では、"
    if len(best) == 1:
        return f"{head}{lab}の{best[0]['name']}が{'候補' if stale else 'おすすめ'}です。{_marks(best)}", best
    tail = "が候補で" if stale else "が並び"
    return f"{head}{lab}は{_joined(best)}{tail}、点数と危険信号の段階では差がつきません。{_marks(best)}", best


def _wet_pct():
    """雨天割合を必ず書く境目(config.yaml の concierge.brief.wet_mention_pct。2026-12-07 第1部)。"""
    from .common import config
    return config()["concierge"]["brief"].get("wet_mention_pct")


def _named_block(f, hz, compact):
    """名指しの山 1 座(1 日ぶん): 点数・風・体感・雲の様子・危険信号を、どの山も同じ順で書く。"""
    m = f"[{f['id']}]"
    head = f"{f['label']}の{f['name']}(標高{_n(f['elevation_m'])}m・{f['distance_say']})は{_n(f['score'])}点で、基準の{_n(f['threshold'])}点"
    s = [head + ("に届いていません。" if "below_threshold" in f["main_ng"] else "を超えています。") + m]
    if f["detail_level"] == "score_only":
        s.append(("点数が低く、" if "below_threshold" in f["main_ng"] else "") + f"くわしい値はありません。{m}")
    elif not compact:
        vals = [v for v in f["values"] if v["key"] in ("ridge_wind_ms", "day_peak_wind_ms", "chill") or v["key"] == "cloud_pct" and not f.get("cloud_clear")
                or v["key"] == "precip_wet_pct" and f["main_ok"] and wet_must(f, _wet_pct())]      # 雨天割合は、書く決まりの山だけ(2026-12-07 第1部)
        if vals:
            s.append("、".join(f"{v['name']}は{v['say'][0]}" for v in vals) + f"の見込みです。{m}")
        if f.get("cloud_clear"):
            s.append(f"{CLOUD_CLEAR_SAY}です。{m}")
    if "hazard_hard" in f["main_ng"] and "below_threshold" not in f["main_ng"]:
        s.append(f"危険信号が出ているため、今回は見送りとしています。{m}")
    if f["id"] in hz:
        return "".join(s) + NL + f"{hz[f['id']]['text']}[{hz[f['id']]['id']}]"
    return "".join(s) + f"危険信号は出ていません。{m}"


def _named_difference(brief, day, fs):
    """名指しの山どうしの違い(1〜2 文): 行動時間帯のピークの風速の差(3 座以上なら、差のいちばん大きい組)と、値の無い山のこと。"""
    out = []
    gs = [g for g in brief.get("named_gaps") or [] if g["date"] == day and set(g["among"]) <= {f["id"] for f in fs}]
    if gs:
        g = max(gs, key=lambda x: x["diff"])                      # 同じ差なら資料の並びで先の組
        pair = [f for f in fs if f["id"] in g["among"]]
        tail = " で、差はわずかです" if g["small"] else " です"
        out.append(f"{_joined(pair)}では、{g['say'][0]}{tail}。{_marks(pair)}[{g['id']}]")
    lacking = [f for f in fs if f["detail_level"] == "score_only"]
    if lacking and len(fs) > 1:
        who = _joined(lacking) if len(lacking) > 1 else lacking[0]["name"]
        out.append(f"{who}にはくわしい値がないため、風や体感は比べられません。{_marks(lacking)}")
    return "".join(out)


def _named_days(brief, compact):
    """書く日 → (日のリスト, 省いた日があるか)。日が多いときは、名指しの山の条件のよい日から、組の数の目安まで。"""
    fs = N.facts(brief)
    days = sorted({f["date"] for f in fs})

    def key(d):
        best = min((f for f in fs if f["date"] == d), key=main_key)
        return (not any(f["main_ok"] for f in fs if f["date"] == d), -best["score"], LEVEL_RANK.get(best["hazard_level"], 0), d)
    keep, n = [], 0
    for d in sorted(days, key=key):
        k = sum(1 for f in fs if f["date"] == d)
        if keep and (compact or n + k > MAX_NAMED_BLOCKS):
            break
        keep.append(d)
        n += k
    shown = {f["mountain_id"] for f in fs if f["date"] in keep}
    for m in sorted({f["mountain_id"] for f in fs} - shown):      # どの山も 1 回は書く
        keep.append(min(f["date"] for f in fs if f["mountain_id"] == m))
    keep = sorted(set(keep))
    return keep, len(keep) < len(days)


def _draft_named(brief, compact):
    """山を名指しした質問の控えの文(利用者の決定 2026-11-25)。決まりは concierge/named.py。"""
    L, hz = brief["lines"], {h["fact"]: h for h in brief["lines"]["hazards"]}
    stale = bool(brief["shelf"].get("stale"))
    data_time = [f"{L['data_time']['text']}[{L['data_time']['id']}]"] if L["data_time"] else []
    lead_gaps = N.gaps(brief) + [g for g in brief["gaps"] if g["kind"] == "day_not_in_forecast" and not N.facts(brief)]
    gaps = [g for g in brief["gaps"] if g not in lead_gaps and g["kind"] not in ("no_mountain_above", "visibility_not_view")]      # 視程と展望の文は控えの文に入れない(2026-12-01 返事 6 イ)
    if compact:
        gaps = [g for g in gaps if g["kind"] in ("no_safety_info", "day_not_in_forecast", "star_not_examined")]
    gaps = _asked_gaps(brief, gaps)
    out = (data_time if stale else []) + [f"{g['text']}[{g['id']}]" for g in lead_gaps]      # 予報の無い山のことを先に
    days, cut = _named_days(brief, compact)
    by_day = [(d, N.facts(brief, d)) for d in days]
    picks_ = []
    for _, fs in by_day:
        text, best = _named_verdict(fs, stale)
        out.append(text)
        picks_ += best
    out += [] if stale else data_time
    tail = not stale and bool(L.get("data_runs"))         # 調べた座数・モデルの回は、答えの末尾の出典の前(2026-11-29)
    if L["coverage"] and not tail:
        out.append(f"{L['coverage']['text']}[{L['coverage']['id']}]")
    star_part, star_used = _named_stars(brief, picks_) if brief.get("stars") else ([], [])
    out += _star_head(brief) if brief.get("stars") else []
    shown = [f for _, fs in by_day for f in fs]
    out.append("")
    for i, f in enumerate(shown, 1):
        out.append((f"{i}. " if len(shown) > 1 else "") + _named_block(f, hz, compact))
    diffs = [] if compact else [x for x in (_named_difference(brief, d, fs) for d, fs in by_day) if x]
    if diffs:
        out += [""] + diffs
    if L["lead_time"] and any(not f["reliable"] for f in shown):
        if len(shown) > 1 and out[-1] != "":
            out.append("")                                 # D(2026-11-30 夜): 案の番号の行の続きに置かない(山だけの資料も。返事の反映 2026-12-01)
        out.append(f"{L['lead_time']['text']}[{L['lead_time']['id']}]")
    if cut:
        out.append("対象の日が多いため、ほかの日は省いています。")
    if star_part:
        out += [""] + _dedup(star_part)
    calm = [f for d, _ in by_day for f in N.calm_others(brief, d)] if len(brief["when"]["days"]) == 1 else []      # 例外の 1 文(日が 1 つのときだけ)
    if calm:
        out += ["", f"なお、{calm[0]['label']}の{calm[0]['name']}には、危険信号が出ていません。[{calm[0]['id']}]"]
    out.append("")
    if L.get("hazard_note") and any(h["text"] in x for h in L["hazards"] for x in out):
        out.append(f"{L['hazard_note']['text']}[{L['hazard_note']['id']}]")
    out += [f"{g['text']}[{g['id']}]" for g in gaps]
    if tail:                                               # 足りないもの〜出典は、答えの末尾の 1 つの段落(空行で分けない。2026-12-01 決定 C イ。手本 1 章)
        out += _tail(brief)
    if L.get("refresh"):
        out.append(f"{L['refresh']['text']}[{L['refresh']['id']}]")
    if L["attribution"]:
        out.append(f"{L['attribution']['text']}[{L['attribution']['id']}]")
    if brief.get("stars"):
        out.append(_ln(_star_attr(brief, star_used)))
    out += ["", "[おすすめ] " + (", ".join(f["id"] for f in picks_ + star_used) or "なし")]
    return NL.join(out) + NL


def _ln(x):
    return f"{x['text']}[{x['id']}]"


def _combined(brief):
    """結論のあとの 1 行(data_time)に星の時点も入っていて、星の時点の文がモデルの回だけか(2026-11-29)。"""
    x = brief["lines"].get("star_data_time")
    return bool(x) and RUNS_MARK in x["text"]


def _tail(brief):
    """答えの末尾、出典の前に置く決まった文(古くない予報のとき。2026-11-29): 調べた座数・モデルの回・星の時点(モデルの回だけのとき)・モード。"""
    L = brief["lines"]
    out = [_ln(L[k]) for k in ("coverage", "data_runs") if L.get(k)]
    if brief.get("stars"):
        out += ([_ln(L["star_data_time"])] if _combined(brief) else []) + [_ln(L["star_mode"])]
    return out


def _star_head(brief):
    """星の時点とモードの決まった文(古い予報のとき・星の時点が 1 行に入っていないとき、結論のそばに置く分)。"""
    L = brief["lines"]
    if brief["shelf"].get("stale") or not L.get("data_runs"):
        return [_ln(L["star_data_time"]), _ln(L["star_mode"])]
    return [] if _combined(brief) or not L.get("star_data_time") else [_ln(L["star_data_time"])]      # 無い = 山と星のモデルの回が 1 行(data_runs)に入った(返事の反映2)


def _star_sentences(s, y=None, nm=_plain, snm=_plain):
    """夜の枠 1 つ: 夜・地点・距離・晴れ間の時間帯(事実だけ)。y は案の組の山(距離を書く)。snm は星の地点の名前の書き方。"""
    vals = {v["key"]: v for v in s["values"]}
    near = next((n["say"][0] for n in s["near"] if y and n["fact"] == y["id"]), None)
    where = f"({nm(y)}から{near})" if near else f"({s['distance_say']})"
    mark = f"[{s['id']}]" + (f"[{y['id']}]" if near else "")
    out = f"{s['label']}は、{snm(s)}{where}で、{vals['clear_window']['say'][0]}に晴れ間の見込みです。{mark}"
    moon = vals.get("moon_free_window")
    if moon and moon["say"][0] != vals["clear_window"]["say"][0]:
        out += f"{s['label']}の月の無い時間帯は{moon['say'][0]}です。[{s['id']}]"
    return out


def _hl_sentence(brief, ds, per_slot=None, facts=None):
    """その夜の見どころの文(段階 3 見どころ)。名前だけ・時間帯ごと・ホシビヨリの並びの上から per_slot 件まで。→ (文, 書いた事実の id)。
    facts は、すすめた地点の晴れ間で切りそろえ直した見どころの事実(ST.recut。返事の反映2)。無ければ資料のまま。"""
    h = brief["stars"].get("highlights")
    if not h:
        return "", []
    fs = [f for f in (h["facts"] if facts is None else facts) if f["date"] == ds and f["kind"] == "star_highlight"]
    parts, ids = [], []
    for key, ja in ST.SLOTS:
        row = sorted([(sl["order"], f) for f in fs for sl in f["slots"] if sl["key"] == key], key=lambda x: x[0])[:per_slot]
        if row:
            parts.append(f"{ja}は{'・'.join(f['name'] for _, f in row)}")
            ids += [f["id"] for _, f in row]
    out = ""
    if parts:
        lab = ST.night_says(date.fromisoformat(ds))[1]
        ids = list(dict.fromkeys(ids))
        out = f"{lab}に見られる星や惑星の目安は、{'、'.join(parts)}です。" + "".join(f"[{i}]" for i in ids)
    for f in [f for f in h["showers"] if f["date"] == ds]:
        out += f"{f['label']}は、{f['name']}の{f.get('phase') or '極大の夜'}です。[{f['id']}]"
        ids.append(f["id"])
    return out, ids


def _hl_lines(brief, ids):
    """見どころを書いたときの決まった文(基準・流星群の出現数の目安と注意)。"""
    L = brief["lines"]
    if not ids:
        return []
    out = [_ln(L["star_basis"])] if L.get("star_basis") else []
    return out + [_ln(x) for x in L.get("star_showers") or [] if x["fact"] in ids]


def _star_attr(brief, shown):
    """星の帰属の文。地点の出どころがある資料で、書いた地点に OSM 由来が無ければ ODbL の無い文(段階 3 見どころ)。"""
    L = brief["lines"]
    if L.get("star_attribution_plain") and not any(ST.is_osm(s) for s in shown):
        return L["star_attribution_plain"]
    return L["star_attribution"]


def _window_end(brief, s):
    """その地点の、晴れ間が終わる理由の決まった文(2026-11-29。無ければ空)。"""
    return [_ln(x) for x in brief["lines"].get("star_window_ends") or [] if x["fact"] == s["id"]]


def _star_notes(brief, shown):
    """書いた星の地点の、確かさとリフトの決まった文。"""
    L, out = brief["lines"], []
    sl = L.get("star_lead_time")                 # 星の何日先の文(2026-12-01 返事 12 イ)
    if sl and any(s["date"] in sl["dates"] for s in shown):
        out.append(_ln(sl))
    if L["star_regime"] and any(s["regime"] == "ECMWF" for s in shown):
        out.append(_ln(L["star_regime"]))
    ids = {s["id"] for s in shown}
    return out + [_ln(x) for x in L["star_lifts"] if set(x.get("facts") or [x["fact"]]) & ids]      # facts: 冬山の注意を 1 回だけ書いた文(2026-12-18 L5)


def _star_skips(brief):
    L = brief["lines"]
    cal = [] if brief.get("digest") else [_ln(x) for x in L.get("star_calendar") or []]      # 星の地点が無い夜の流星群と月(2026-12-16)
    cal += [_ln(x) for x in L.get("star_peak") or []]                                         # 期間の答えの、極大の夜の 1 行(2026-12-17)
    cal += [_ln(x) for x in L.get("star_sky") or []]                                          # 月と惑星の接近・見える惑星(2026-12-17)
    if not L["star_skips"]:
        return cal
    out = [_ln(x) for x in L["star_skips"]][:MAX_SKIP_DAYS] + cal
    if L["star_regime"] and any(t["regime"] == "ECMWF" and t["line"] for t in brief["stars"]["counts"]):
        out.append(_ln(L["star_regime"]))
    return out


def _dedup(lines):
    return [x for i, x in enumerate(lines) if not x or x not in lines[:i]]


def day_picks(brief, compact=False, limit=None):
    """一日の流れの案から、日をまたいで順に 3 つまで(資料の並びのまま。同じ山・同じ地点の案は 1 回だけ)。"""
    by_day, out = {}, []
    for p in brief["plans"]:
        by_day.setdefault(p["date"], []).append(p)
    used = set()
    if not brief["filters"]["interest_resolved"]:          # 星が主役の質問: 昼と夜のそろう案を先に(並びはそのまま)
        by_day = {d: sorted(ps, key=lambda p: not p["adds"]) for d, ps in by_day.items()}

    def facts_of(p):
        return {f["fact"] for f in p["frames"] if f["fact"]}
    i, days = 0, sorted(by_day)
    n = 1 if compact else (limit or MAX_PICKS)
    while len(out) < n and any(i < len(by_day[d]) for d in days):
        for d in days:
            if i < len(by_day[d]) and len(out) < n:
                p = by_day[d][i]
                if not facts_of(p) & used:
                    out.append(p)
                    used |= facts_of(p)
        i += 1
    return out


def _draft_day(brief, compact):
    """星の質問の控えの文(段階 3): 一日の流れの順(朝〜日中の山 → 夜の星)で、事実だけの骨組み。
    字数の上限を超えるときは、見どころを 1 つの時間帯あたり HL_PER_SLOT_SHORT 件までに絞る(仮置き。ホシビヨリの並びの上から)。"""
    def long(t):
        return len(re.sub(r"\[[A-Z]\d{1,3}\]", "", t)) > brief["limits"]["max_chars"]
    text = _draft_day_hl(brief, compact, None)
    if brief["stars"].get("highlights") and long(text):
        text = _draft_day_hl(brief, compact, HL_PER_SLOT_SHORT)
    if long(text) and not compact:                         # まだ長いときは、案を 2 つまでにする(晴れ間が終わる理由の文が増えたため。2026-11-29。仮置き)
        text = _draft_day_hl(brief, compact, HL_PER_SLOT_SHORT, SHORT_PICKS)
    return text


def _draft_day_hl(brief, compact, per_slot, limit=None):
    L = brief["lines"]
    ys, ss = {f["id"]: f for f in brief["facts"]}, {f["id"]: f for f in brief["stars"]["facts"]}
    hz = {h["fact"]: h for h in L["hazards"]}
    stale = bool(brief["shelf"].get("stale"))
    nm, snm = Namer(), (SiteNamer(brief) if brief.get("stars") else None)
    plans = day_picks(brief, compact, limit)
    out = [_ln(L["data_time"])] if stale and L["data_time"] else []
    pairs = []
    for p in plans:
        fr = {f["kind"]: f["fact"] for f in p["frames"]}
        pairs.append((p, ys.get(fr["mountain"]), ss.get(fr["stars"])))
    old, old_s = "古い予報では、" if stale else "", "古い予報では、" if brief["stars"]["stale"] else ""
    skips = _star_skips(brief)
    no_night = [g for g in brief["gaps"] if g["kind"] == "star_not_examined"]
    if not brief["filters"]["interest_resolved"] and not any(s for _, _, s in pairs):      # 星を聞かれて、星の候補が無い: 星のことから言う
        out += [_ln(g) for g in no_night] + skips
    if pairs:
        p, y, s = pairs[0]
        if s and (p["main"]["kind"] == "stars" or not brief["filters"]["interest_resolved"]):
            out.append(f"{old_s}{s['label']}は、{snm(s)}が星の候補です。[{s['id']}]")
        else:
            out.append(f"{old}{y['label']}の{nm(y)}が候補です。[{y['id']}]" if old else f"いちばんのおすすめは、{y['label']}の{nm(y)}です。[{y['id']}]")
            if s:
                out.append(f"{old_s}{s['label']}は、近くの{snm(s)}が星の候補です。[{s['id']}]")
    elif no_night or any(g["kind"] in ("day_not_in_forecast", "shelf_unavailable") for g in brief["gaps"]):      # 予報が無い日を「見送り」と言わない
        out += [_ln(g) for g in brief["gaps"] if g["kind"] in ("day_not_in_forecast", "shelf_unavailable", "star_not_examined")]
    else:
        out.append("今回の対象の日には、条件のそろった案がありません。見送るのがよさそうです。")
    if L["data_time"] and not stale:
        out.append(_ln(L["data_time"]))
    if stale or not L.get("data_runs"):                    # 古い予報(今までどおり、結論のそばに)
        if L["coverage"]:
            out.append(_ln(L["coverage"]))
    out += _star_head(brief) + ([_ln(L["day_compare"])] if L.get("day_compare") and any(y for _, y, _ in pairs) else []) + [""]
    hl_days, hl_ids, hl_text = set(), [], []
    h = brief["stars"].get("highlights")
    hfs = ST.recut(h["facts"], [s for _, _, s in pairs if s]) if h else None      # 見どころは、すすめた地点の晴れ間の中だけ(返事の反映2)
    for i, (p, y, s) in enumerate(pairs, 1):
        num_ = f"{i}. " if len(pairs) > 1 else ""
        if y:
            out.append(f"{num_}朝〜日中(山): " + "".join(_fact_sentences(y, nm)))
            if y["id"] in hz:
                out.append(_ln(hz[y["id"]]))
        if s:
            out.append(("" if y else num_) + "夜(星): " + _star_sentences(s, y, nm, snm))
            out += _window_end(brief, s)
            if s["date"] not in hl_days:                   # 見どころは夜ごとに 1 回、案のあとの段落に(2026-11-29)
                hl, ids = _hl_sentence(brief, s["date"], per_slot, hfs)
                hl_days.add(s["date"])
                hl_ids += ids
                if hl:
                    hl_text.append(hl)
    if len(pairs) > 1:
        out.append("")                                     # D(2026-11-30 夜): 何日先の文・ECMWF だけの夜の文は、案の番号の行の続きに置かない
    if L["lead_time"] and any(y and not y["reliable"] for _, y, _ in pairs):
        out.append(_ln(L["lead_time"]))
    if hl_text:
        out += [""] + hl_text
    out += _hl_lines(brief, hl_ids)
    out += _star_notes(brief, [s for _, _, s in pairs if s])
    shown_skips = _skips_shown(brief, [y["id"] for _, y, _ in pairs if y])      # 2026-12-01 返事 5 イ
    days = [] if compact or not any(y for _, y, _ in pairs) or not shown_skips else _skip_days(brief)[:1]
    many = [] if shown_skips or not any(y for _, y, _ in pairs) else _many_counts(brief)[:1]
    if skips or days or many:
        out.append("")
    out += skips
    if days:
        out.append("次の山は、今回は見送りとしています。")
    for x, n in days:
        out.append(_ln(x) + (_count_sentence(n) if n else ""))
    out += many
    out.append("")
    if L.get("hazard_note") and any(h["text"] in x for h in L["hazards"] + (L.get("skips") or []) for x in out):
        out.append(_ln(L["hazard_note"]))
    alone = any(y and not s for _, y, s in pairs)
    gaps = [g for g in brief["gaps"] if g["kind"] != "visibility_not_view" and ((g["kind"] != "star_none_near" or alone) and not compact or g["kind"] in ("no_safety_info", "shelf_unavailable", "day_not_in_forecast", "star_not_examined", "no_star_objects"))]
    out += [_ln(g) for g in _asked_gaps(brief, gaps)]
    if not stale and L.get("data_runs"):                   # 調べた座数・モデルの回・モードは、答えの末尾の出典の前(2026-11-29)
        out += _tail(brief)                                # 足りないもの〜出典は 1 つの段落(2026-12-01 決定 C イ)
    if L.get("refresh"):
        out.append(_ln(L["refresh"]))
    out += [_ln(x) for x in (L["attribution"], _star_attr(brief, [s for _, _, s in pairs if s])) if x]
    ids = [f["id"] for _, y, s in pairs for f in (y, s) if f]
    out += ["", "[おすすめ] " + (", ".join(dict.fromkeys(ids)) or "なし")]
    return NL.join(_dedup(out)) + NL


def _named_stars(brief, picks_):
    """山を名指しした質問で星も聞かれたとき: 名指しの山に付いた夜の星 → (文のリスト, すすめた星の事実)。"""
    ss = {f["id"]: f for f in brief["stars"]["facts"]}
    out, used = [], []
    for y in picks_:
        p = next((p for p in brief["plans"] if p["main"] == {"kind": "mountain", "fact": y["id"]} and p["adds"]), None)
        s = ss.get(p["adds"][0]["fact"]) if p else None
        if s and s not in used:
            used.append(s)
            out.append("夜(星): " + _star_sentences(s, y))
            out += _window_end(brief, s)
    return out + _star_notes(brief, used) + _star_skips(brief), used


def _digest_mountain(y, nm, wet_pct=None):
    """山のベストの 1 行: 日・山の名前・点数と、予報の数字 2 つまで(稜線風速・体感温度。生の雲量が 0 % の山は言葉で)。
    雨天割合が wet_pct % 以上の山は、雨天割合を先に入れて 2 つまで(2026-12-07 第1部)。"""
    from .brief import wet_must
    vals = {v["key"]: v for v in y["values"]}
    keys = ("precip_wet_pct", "ridge_wind_ms") if wet_must(y, wet_pct) else ("ridge_wind_ms", "chill")
    nums = [f"{vals[k]['name']}は{vals[k]['say'][0]}" for k in keys if k in vals]
    out = f"{y['label']}の{nm(y)}は{_n(y['score'])}点" + (f"で、{'、'.join(nums)}の見込みです。" if nums else "です。") + f"[{y['id']}]"
    if y.get("cloud_clear"):
        out += f"{CLOUD_CLEAR_SAY}です。[{y['id']}]"
    return out


def _draft_digest(brief, compact, n_best=None, n_nature=None):
    """開いた質問のダイジェストの控えの文(2026-12-04): 山のベスト → 星空のベスト → 合わせるなら → 花・紅葉・野鳥 → 最後の 1 行 → 決まった文の段。"""
    L, dg = brief["lines"], brief["digest"]
    h = dg["heads"]
    stale = bool(brief["shelf"].get("stale"))
    Y = {f["id"]: f for f in brief["facts"]}
    S = {f["id"]: f for f in (brief.get("stars") or {}).get("facts") or []}
    E = {f["id"]: f for f in (brief.get("nature") or {}).get("facts") or []}
    P = {p["id"]: p for p in brief["plans"]}
    hz = {x["fact"]: x for x in L["hazards"]}
    nm, snm = Namer(), (SiteNamer(brief) if brief.get("stars") else None)
    wet = brief["limits"].get("wet_mention_pct")
    k = n_best or dg["best_max"]
    ys, ss = [Y[i] for i in dg["mountains"][:k]], [S[i] for i in dg["stars"][:k]]
    es = [E[i] for i in dg["nature"][:(n_nature if n_nature is not None else k)]]
    combos = [P[i] for i in dg["combos"][:1 if compact else dg["combo_max"]]]
    out = [_ln(L["data_time"])] if stale and L["data_time"] else []
    out.append("古い予報で、山と星空の候補と、合わせるならのコースをまとめます。" if stale else "山と星空の良いところと、合わせるならのコースをまとめます。")
    if L["data_time"] and not stale:
        out.append(_ln(L["data_time"]))
    if L.get("day_compare"):                               # 日どうしの比べ(2026-12-07 第1部): 予報の時点の行の次の行
        out.insert(out.index(_ln(L["data_time"])) + 1 if L["data_time"] else len(out), _ln(L["day_compare"]))
    if (stale or not L.get("data_runs")) and L["coverage"]:
        out.append(_ln(L["coverage"]))
    if brief.get("stars"):
        out += _star_head(brief)
    out.append("")
    shown_y, shown_s = list(ys), list(ss)
    if ys:
        out.append(h["mountains"])
        for y in ys:
            out.append("・" + _digest_mountain(y, nm, wet))
            if y["id"] in hz:
                out.append(_ln(hz[y["id"]]))
        out.append("")
    if ss:
        out.append(h["stars"])
        for s in ss:
            out.append("・" + _star_sentences(s, None, nm, snm))
            out += _window_end(brief, s)
        out.append("")
    if combos or L.get("digest_no_combo"):
        out.append(h["combos"])
        if not combos:
            out.append(_ln(L["digest_no_combo"]))
        for i, p in enumerate(combos, 1):
            fr = {x["kind"]: x["fact"] for x in p["frames"]}
            y, s = Y[fr["mountain"]], S[fr["stars"]]
            out.append(f"{i}. 朝〜日中(山): " + _digest_mountain(y, nm, wet))          # ダイジェストでは案の山も短い 1 行(詳しい話は聞かれたら)
            if y["id"] in hz:
                out.append(_ln(hz[y["id"]]))
            out.append("夜(星): " + _star_sentences(s, y, nm, snm))
            out += _window_end(brief, s)
            shown_y.append(y)
            shown_s.append(s)
        out.append("")
    if es:
        out.append(h["nature"])
        out += ["・" + _nature_sentence(e) for e in es]
        out.append("")
    out.append(_ln(L["digest_more"]))
    notes = []
    if L["lead_time"] and any(not y["reliable"] for y in shown_y):
        notes.append(_ln(L["lead_time"]))
    notes += _star_notes(brief, shown_s) if brief.get("stars") else []
    skips = _star_skips(brief) if brief.get("stars") else []
    shown_skips = _skips_shown(brief, [y["id"] for y in shown_y])
    days = [] if compact or not shown_skips else _skip_days(brief)[:1]
    many = [] if shown_skips else _many_counts(brief)[:1]
    rest = notes + skips + (["次の山は、今回は見送りとしています。"] if days else []) + [_ln(x) + (_count_sentence(c) if c else "") for x, c in days] + many
    if rest:
        out += [""] + rest
    out.append("")
    if L.get("hazard_note") and any(x["text"] in r for x in L["hazards"] + (L.get("skips") or []) for r in out):
        out.append(_ln(L["hazard_note"]))
    keep = ("no_safety_info", "shelf_unavailable", "day_not_in_forecast", "star_not_examined", "nature_unavailable")
    gaps = [g for g in brief["gaps"] if g["kind"] not in ("visibility_not_view", "star_none_near", "no_star_objects") and (not compact or g["kind"] in keep)]
    out += [_ln(g) for g in _asked_gaps(brief, gaps)]
    if not stale and L.get("data_runs"):
        out += _tail(brief)
    if L.get("refresh"):
        out.append(_ln(L["refresh"]))
    out += [_ln(x) for x in (L["attribution"],) if x]
    if es and L.get("nature_attribution"):
        out.append(_ln(L["nature_attribution"]))
    if brief.get("stars"):
        out.append(_ln(_star_attr(brief, shown_s)))
    ids = [f["id"] for f in shown_y + shown_s + es]
    out += ["", "[おすすめ] " + (", ".join(dict.fromkeys(ids)) or "なし")]
    return NL.join(_dedup(out)) + NL


def _digest_draft(brief, compact):
    """ダイジェストの控えの文。長すぎるときは、ベストを 2 件 → 生きものを 1 件 → 1 件ずつ、の順に短くする(仮置き)。"""
    for kw in ({}, {"n_best": 2}, {"n_best": 2, "n_nature": 1}, {"n_best": 1, "n_nature": 1}):
        text = _draft_digest(brief, compact, **kw)
        if not _final_too_long(brief, text):
            return text
    return text


def draft(brief, compact=False):
    """compact=True: 字数の上限を超えたときの短い形(見送り・足りないものの一部を省く)。生きもの(段階 4)の行は、出典の段の前に足す。
    1 番目にすすめた山が点数の 1 位でないときは、先に挙げる理由の 1 文を足す(_with_rank_reason。2026-12-07 第4部)。
    冬の通行止めの決まった文(2026-12-07 夜 第1部)は、対象の事実の印を使ったときだけ、末尾の段落の最初に足す(_with_winter)。"""
    body = _draft_body(brief, compact)
    text = _with_rank_reason(brief, body)
    if not compact and text != body and _final_too_long(brief, text) and not _final_too_long(brief, body):      # 理由の 1 文で字数を超えたときだけ、短い形
        short = _with_rank_reason(brief, _draft_body(brief, True))
        if not _final_too_long(brief, short):
            return _with_winter(brief, short)
    out = _with_winter(brief, text)
    if not compact and (brief["lines"].get("winter") or []) and _final_too_long(brief, out):      # 冬の文で字数を超えたときは短い形(2026-12-07 夜 第1部)
        short = _with_winter(brief, _with_rank_reason(brief, _draft_body(brief, True)))
        if not _final_too_long(brief, short):
            return short
    return out


def _with_winter(brief, text):
    """冬の通行止めの決まった文(一部だけ・分からない・冬の道路)を、印を使った事実があるときだけ、末尾の段落の前に 1 回ずつ足す。"""
    W = [x for x in (brief["lines"].get("winter") or []) if x["facts"] and x["key"] != "winter_generic"]      # 冬の道路の文は verify が置く
    if not W:
        return text
    used = set(re.findall(r"\[([A-Z]+\d+)\]", text))
    add = [f"{x['text']}[{x['id']}]" for x in W if set(x["facts"]) & used and x["text"] not in text]
    if not add:
        return text
    rows = text.rstrip(NL).split(NL)
    k = max(i for i, r in enumerate(rows) if r.startswith("[おすすめ]"))
    j = k - 1 if k > 0 and rows[k - 1] == "" else k
    while j > 0 and rows[j - 1] != "":                     # 末尾の段落(足りないもの〜出典)の最初に置く(新しくする方法の文を最後のままにする)
        j -= 1
    return NL.join(rows[:j] + add + rows[j:]) + NL


def _wind(f):
    return next((v for v in f.get("values") or [] if v["key"] == "ridge_wind_ms"), None)


def rank_reason(brief, f, note, numbers=True):
    """点数が 1 位の山を 1 番目にしない理由の 1 文(資料の「点数が 1 位の山との違い」[C…] の印と、両方の山の印を付ける)。
    理由は、点数では差がつかない組の並び(2026-12-07 第4部)の順に: 危険信号の軽さ → 稜線風速 → 出発地からの近さ。点数そのものは比べない。
    numbers=False(ダイジェストの 1 行。予報の数字は 2 個まで)では、風の数字を書かない。"""
    Y = {x["id"]: x for x in brief["facts"]}
    tops = [Y[i] for i in note["among"] if i in Y]
    rk = next((s for s in (tops[0]["say"] if tops else []) if s.startswith("1位")), "1位")     # 同点があれば「1位(同点 12 座)」の形(rank_tie_hidden)
    lead = f"{rk}の" + "・".join(f"{t['name']}({_n(t['score'])}点)" for t in tops)      # 相手の山は点数つき(決定 8・12。2026-12-07 夜 第3部)
    head = f"{lead}とは点数の差が小さいため、"
    marks = f"[{note['id']}][{f['id']}]" + "".join(f"[{t['id']}]" for t in tops)
    lv = LEVEL_RANK.get(f["hazard_level"], 0)
    if all(lv < LEVEL_RANK.get(t["hazard_level"], 0) for t in tops):
        why = "危険信号の出ていない" if f["hazard_level"] is None else "危険信号の軽い"
        return f"{head}{why}{f['name']}を先に挙げています。{marks}"
    w, tw = _wind(f), [_wind(t) for t in tops]
    if w and all(x and w["value"] < x["value"] for x in tw) and all(lv == LEVEL_RANK.get(t["hazard_level"], 0) for t in tops):
        if numbers:
            nums = "、".join([f"{f['name']}が{w['say'][0]}"] + [f"{t['name']}が{x['say'][0]}" for t, x in zip(tops, tw)])
            return f"{lead}ではなく、稜線風速は{nums}なので、風の弱い{f['name']}を先に挙げています。{marks}"
        return f"{lead}ではなく、稜線の風が弱い{f['name']}を先に挙げています。{marks}"      # 「点数の差が小さい」と並べると風の差の言い方に読まれる(gap_unmarked)
    return f"{head}出発地から近い{f['name']}を先に挙げています。{marks}"


def _with_rank_reason(brief, text):
    """下書きで 1 番目にすすめた山に「点数が 1 位の山との違い」[C…] があり、その印の文が無ければ、その山の印が最初に出る行のすぐ次に、理由の 1 文を別の行で足す
    (山の行は、ほかの山の行と同じく雨の検査を受ける。2026-12-07 夜 第3部 3-2)
    (verify の rank_reason_missing と同じ条件で。山を名指しした質問・星が起点の質問では足さない)。"""
    notes = {x["fact"]: x for x in brief.get("rank_notes") or []}
    fl = brief.get("filters") or {}
    if not notes or fl.get("mountains") or (brief.get("stars") and not fl.get("interest_resolved")):
        return text
    m = re.search(r"\[おすすめ\] (.*)", text)
    picks = [x.strip() for x in m.group(1).split(",")] if m else []
    first = next((i for i in re.findall(r"\[(Y\d{3})\]", text) if i in picks), None)
    n = notes.get(first)
    if not n or f"[{n['id']}]" in text:
        return text
    f = next(x for x in brief["facts"] if x["id"] == first)
    rows = text.split(NL)
    has = [i for i, r in enumerate(rows) if f"[{first}]" in r]
    # その山をすすめる行(予報の数字のある行。結論の 1 文の行は飛ばす)の次。無ければその山の印の最後の行の次
    k = next((i for i in has if re.search(r"\d+(?:\.\d+)?\s*(?:m/s|℃|%|mm)", re.sub(r"\[[A-Z]+\d+\]", " ", rows[i]))), has[-1])
    rows.insert(k + 1, rank_reason(brief, f, n, numbers=not brief.get("digest")))
    return NL.join(rows)


def _draft_body(brief, compact=False):
    if brief.get("digest"):                                # 開いた質問はダイジェストの形(2026-12-04)
        return _digest_draft(brief, compact)
    R = lambda x: _with_rank_reason(brief, x)              # noqa: E731  理由の 1 文(2026-12-07 第4部)も入れた長さで見る
    text = R(_draft_core(brief, compact))
    if (brief.get("nature") or {}).get("available"):
        text = _with_nature(text, brief, compact)
        if brief.get("stars") and not compact and not N.is_named(brief) and (_too_long(brief, text) or _final_too_long(brief, text)):
            text = _with_nature(R(_draft_day_hl(brief, compact, HL_PER_SLOT_SHORT, SHORT_PICKS)), brief, compact)   # 生きものの行を足した長さで、案を 2 つまでに(2026-11-30)
            if _final_too_long(brief, text):               # まだ長いときは、生きものの行を 2 つまでに(2026-11-30 夜。出典の文を答えで使った名所の発信元にしたため)
                text = _with_nature(R(_draft_day_hl(brief, compact, HL_PER_SLOT_SHORT, SHORT_PICKS)), brief, compact, 2)
    return text


def _too_long(brief, text):
    text = _with_winter(brief, text)                       # 冬の通行止めの決まった文も入れた長さで見る(2026-12-07 夜 第1部)
    return len(re.sub(r"\[[A-Z]\d{1,3}\]", "", text)) > brief["limits"]["max_chars"]


def _final_too_long(brief, text):
    """送る文(verify が注記・モデルの回などを置き直したあと)の長さで見る(2026-11-30 夜。野鳥の記録の文・案のあとの空行で長くなったため)。"""
    from .verify import check
    return len(check(_with_winter(brief, text), brief)["final"]) > brief["limits"]["max_chars"]


def _nature_sentence(e):
    """生きものの名所の 1 文(確かさの段で言い分ける。対象の日の状態として言い切らない)。"""
    head = f"{e['name']}({e['distance_say']})" if e.get("distance_say") else e["name"]
    if e.get("subject") == "birds":                        # A(2026-11-30 夜): 野鳥は観察の記録で(「見頃」の見込みを使わない)
        r = (e.get("bird_records") or [None])[0]
        if not r:
            return f"{head}も候補です(今年の様子は確かめられていません)。[{e['id']}]"
        when = f"{int(r['date'][5:7])}月{int(r['date'][8:10])}日時点の" + (f"{r['source']}の発表で、" if r.get("source") else "記録で、")
        if r.get("count"):
            names = f"({'・'.join(r['names'][:3])}など)" if r.get("names") else ""
            return f"{head}では、{when}{r['count']}種の野鳥が確認されていました{names}。[{e['id']}]"
        return f"{head}では、{when}「{r['text']}」と伝えられていました。[{e['id']}]"
    if e.get("flower_names"):                              # 3-3: 花は名前で
        x = e["flower_names"][0]
        where = f"{x['part']}の" if x.get("part") else ""      # 温室などの場所(2026-12-07 夜 第4部)
        return f"{head}では、{int(x['date'][5:7])}月{int(x['date'][8:10])}日時点で、{where}{x['name']}が{x['state']}でした。[{e['id']}]"
    if e["certainty"] in ("official_current", "current") and e.get("current_date") and e["current_state"] not in NT.UNKNOWN_STATES:
        d = e["current_date"]
        src = f"{e['current_source']}の発表では" if e.get("current_source") else ""
        return f"{head}は、{int(d[5:7])}月{int(d[8:10])}日時点の{src}「{e['current_state']}」でした。[{e['id']}]"
    if e.get("outlook") and e["outlook"] not in UNKNOWN_OUTLOOKS:
        ph = f"({e['phrase']})" if e.get("phrase") else ""   # 古い記録を弱める言い方(2026-12-07 夜 第4部)
        return f"{head}は、例年の目安では{e['outlook']}です{ph}。[{e['id']}]"
    return f"{head}も候補です(今年の様子は確かめられていません)。[{e['id']}]"


UNKNOWN_OUTLOOKS = ("見込みは不明",)


def _flower_sentence(w):
    names = "・".join(x["name"] for x in w["flowers"][:3])
    return f"{w['mountain']}では、{w['month']}月に{names}などの花が例年見られます({w['area']}の花ごよみ)。[{w['id']}]"


def _species_sentence(e, species):
    """種類を名指しした質問(ロウバイ・白鳥)の名所の 1 文: その種の今年の記録があればそれ、無ければその種の例年の時期。どちらも無ければ None(2026-12-17。D13)。"""
    has = lambda *xs: any(sp in (x or "") for sp in species for x in xs)      # noqa: E731
    fl = [x for x in e.get("flower_names") or [] if has(x["name"])]
    if fl:
        return _nature_sentence({**e, "flower_names": fl})
    br = [r for r in e.get("bird_records") or [] if has(r.get("text"), *(r.get("names") or []))]
    if br:
        return _nature_sentence({**e, "bird_records": br})
    season = e.get("season") or e.get("species_season")
    if not season:
        return None
    head = f"{e['name']}({e['distance_say']})" if e.get("distance_say") else e["name"]
    return f"{head}の{e.get('species') or '・'.join(species)}は、例年は{season}です。[{e['id']}]"


def _species_lines(brief):
    """種類を名指しした、生きものだけの質問: その種の名所の行(資料にある分だけ。上限は資料を作るときの top_species_question)と、載せきれない名所の「ほかに」の行。"""
    nd = brief["nature"]
    if not (nd.get("asked_species") and nature_only(brief)):
        return []
    out = [x for x in (_species_sentence(e, nd["asked_species"]) for e in nd["facts"]) if x]
    return out + ([_ln(brief["lines"]["nature_more"])] if out and brief["lines"].get("nature_more") else [])


def _apart(brief, rows):
    """名指しの場所に今年の記録が無いとき: その決まった文を先に書き、別の場所の行は「近くでは」(資料の座標で近いと言えない場所は「ほかの場所では」)と分ける。"""
    nd, L = brief["nature"], brief["lines"]
    out = [_ln(L["nature_no_record"])]
    own = {e["id"] for e in nd["facts"] if any(e["name"] == n or e["name"].startswith(n) for n in nd["no_record"])}
    mine = [r for r in rows if any(f"[{i}]" in r for i in own)]
    rest = [r for r in rows if r not in mine]
    near = [r for r in rest if any(f"[{i}]" in r for i in nd.get("no_record_near") or [])]
    for label, xs in (("近くでは", near), ("ほかの場所では", [r for r in rest if r not in near])):
        out += ["", f"{label}、次の名所があります。"] + xs if xs else []
    return out[:1] + mine + out[1:]


def nature_only(brief):
    """3-6: 生きものの興味の語だけの質問(山・星の語が無い。山の名指しも無い)。"""
    return bool((brief.get("nature") or {}).get("available") and not brief["filters"].get("interest_resolved")
                and not brief.get("stars") and not N.is_named(brief))


def nature_lines(brief, limit=3, starts_first=False, text=None, only=None):
    """案の順に、生きものの行を limit まで: 山の案に付いた名所・山の花 → 生きものが起点の案。同じ名所・同じ山の花は 1 回だけ。
    starts_first(3-6。生きものだけの質問): 生きものが起点の案を先に、山の案に付いた名所・山の花はそのあと。"""
    if starts_first:
        a = _start_lines(brief, limit)
        first = picks(brief)                               # 生きものの行が山より先に出るので、山の案からは 1 番目の山の案だけ(ほかの山の印が先に出ると、
        rest = [x for x in nature_lines(brief, limit, text=text, only=first[0]["id"] if first else "") if x not in a]      # 1 番目の山の理由の検査に当たる。2026-11-30 夜)
        return (a + rest)[:limit]
    nd = brief["nature"]
    E = {f["id"]: f for f in nd["facts"]}
    Wd = {w["id"]: w for w in nd["flowers"]}
    Y = {f["id"]: f for f in brief["facts"]}
    out, seen, flowers_seen = [], set(), set()
    named = bool(brief["filters"].get("mountains"))
    for p in brief["plans"]:
        if len(out) >= limit:
            break
        if p["main"]["kind"] == "nature" or (named and not (p["main"]["kind"] == "mountain" and Y[p["main"]["fact"]]["named"])):
            continue                                       # 山を名指しした質問では、名指しの山の案だけ
        if text is not None and p["main"]["kind"] == "mountain" and f"[{p['main']['fact']}]" not in text:
            continue
        if only is not None and p["main"]["fact"] != only:
            continue                                       # 控えの文に出ていない山の案からは拾わない(その山の危険信号の文などが増えるため。2026-11-30)
        for a in p["adds"]:
            if len(out) >= limit:
                break
            if a["kind"] == "nature" and a["fact"] not in seen and p["main"]["kind"] == "mountain":
                seen.add(a["fact"])
                y = Y[p["main"]["fact"]]
                out.append(f"{y['label']}の{y['name']}と組み合わせるなら、近くの名所も候補です。[{y['id']}][{a['fact']}] " + _nature_sentence(E[a["fact"]]))
            elif a["kind"] == "flowers" and Wd[a["fact"]]["mountain_id"] not in flowers_seen:
                flowers_seen.add(Wd[a["fact"]]["mountain_id"])
                out.append(_flower_sentence(Wd[a["fact"]]))
        if out:
            break                                          # 山の案から入れるのは、いちばん上の案の 1 つだけ
    for p in brief["plans"]:
        if len(out) >= limit:
            break
        if p["main"]["kind"] == "nature" and p["main"]["fact"] not in seen:
            seen.add(p["main"]["fact"])
            out.append(_nature_sentence(E[p["main"]["fact"]]))
    return out


def _start_lines(brief, limit):
    E = {f["id"]: f for f in brief["nature"]["facts"]}
    out, seen = [], set()
    for p in brief["plans"]:
        if len(out) < limit and p["main"]["kind"] == "nature" and p["main"]["fact"] not in seen:
            seen.add(p["main"]["fact"])
            out.append(_nature_sentence(E[p["main"]["fact"]]))
    return out


def _with_nature(text, brief, compact, limit=None):
    L = brief["lines"]
    rows = text.rstrip(NL).split(NL)
    first = nature_only(brief)
    lines = _species_lines(brief) or nature_lines(brief, limit or (2 if compact else 3), starts_first=first, text=text)
    if L.get("nature_no_record"):
        block = [""] + _apart(brief, lines)
    elif lines:
        block = ["", "花・紅葉・野鳥では、次の名所があります。"] + lines
    else:
        return text
    na = L.get("nature_attribution")
    tail = [f"{na['text']}[{na['id']}]"] if na else []
    ref = next((i for i, r in enumerate(rows) if L.get("refresh") and r.startswith(L["refresh"]["text"])), None)
    at = next((i for i, r in enumerate(rows) if L["attribution"] and r.startswith(L["attribution"]["text"])), None)
    if at is not None:                                     # 生きものの出典は、山の出典のすぐあと
        rows = rows[:at + 1] + tail + rows[at + 1:]
    else:
        pk = next(i for i, r in enumerate(rows) if r.startswith("[おすすめ]"))
        rows = rows[:pk] + tail + [""] + rows[pk:]
    put = ref if ref is not None else (at if at is not None else next(i for i, r in enumerate(rows) if r.startswith(tail[0] if tail else "[おすすめ]")))
    while put > 0 and rows[put - 1].strip() and not rows[put - 1].startswith("[おすすめ]"):
        put -= 1                                           # 末尾の 1 つの段落(足りないもの〜出典)を分けないよう、その段落の頭の前に(2026-12-01 決定 C イ)
    if first:                                              # 3-6: 生きものの行から始める(予報が古いときは、その決まった文を最初に置く決まりのまま)
        dt = L.get("data_time")
        top = 1 if brief["shelf"].get("stale") and dt and rows and rows[0].startswith(dt["text"]) else 0
        has_mountain = any(p["main"]["kind"] == "mountain" for p in brief["plans"])
        body = rows[top:] if has_mountain else [r for r in rows[top:] if not r.startswith("今回の対象の日には、条件のそろった山はありません。")]
        rows = rows[:top] + block[1:] + [""] + body
        if not has_mountain:
            rows = _drop_mountain_lines(rows, brief)
    else:
        rows = rows[:put] + block[1:] + [""] + rows[put:]  # 生きものの行は、新しくする方法の文・出典の段の前
    return NL.join(rows) + NL


MOUNTAIN_MARK_RE = re.compile(r"\[(?:Y|C|N|K|W)\d{1,3}\]")


def _drop_mountain_lines(rows, brief):
    """B(2026-11-30 夜): 生きものだけの質問で資料の案に山が無いとき、山の印も山の予報から言う足りないものも無ければ、
    山の決まった文(予報の時点・調べた座数・モデルの回・何日先・出典・新しくする方法・注記)を入れない(verify の mountain_free と同じ考え方)。"""
    from .verify import MOUNTAIN_GAPS
    L = brief["lines"]
    mgaps = {f"[{g['id']}]" for g in brief["gaps"] if g["kind"] in MOUNTAIN_GAPS}
    if any(MOUNTAIN_MARK_RE.search(r) or any(m in r for m in mgaps) for r in rows):
        return rows
    texts = [L[k]["text"] for k in ("data_time", "coverage", "data_runs", "lead_time", "attribution", "refresh", "hazard_note") if L.get(k)]
    out = []
    for r in rows:
        if any(r.startswith(t) for t in texts) or (out and not r.strip() and not out[-1].strip()):
            continue
        out.append(r)
    while out and not out[0].strip():
        out.pop(0)
    return out


def _draft_core(brief, compact=False):
    if N.is_named(brief):
        return _draft_named(brief, compact)
    if brief.get("stars"):
        return _draft_day(brief, compact)
    L = brief["lines"]
    chosen = picks(brief)
    hz = {h["fact"]: h for h in L["hazards"]}
    gaps = [g for g in brief["gaps"] if g["kind"] != "visibility_not_view"]      # 視程と展望の文は控えの文に入れない(2026-12-01 返事 6 イ)
    out = []
    stale = bool(brief["shelf"].get("stale"))
    if stale:                                              # 予報が古いとき: 最初の文は時点(古さ)。言い切らない
        if L["data_time"]:
            out.append(f"{L['data_time']['text']}[{L['data_time']['id']}]")
    nm = Namer()
    if chosen:
        f = chosen[0]
        if stale:
            out.append(f"古い予報では、{f['label']}の{nm(f)}が候補です。[{f['id']}]")
        else:
            out.append(f"いちばんのおすすめは、{f['label']}の{nm(f)}です。[{f['id']}]")
    elif not brief["shelf"]["available"]:
        g = next(g for g in gaps if g["kind"] == "shelf_unavailable")
        out.append(f"{g['text']}[{g['id']}]")
        gaps.remove(g)
    elif not brief["facts"] and any(g["kind"] == "day_not_in_forecast" for g in gaps):
        g = next(g for g in gaps if g["kind"] == "day_not_in_forecast")
        out.append(f"{g['text']}[{g['id']}]")
        gaps.remove(g)
    else:
        out.append("今回の対象の日には、条件のそろった山はありません。見送るのがよさそうです。")
    tail = not stale and bool(L.get("data_runs"))         # 調べた座数・モデルの回は、答えの末尾の出典の前(2026-11-29)
    for key in ("data_time", "coverage"):
        if L[key] and not (stale and key == "data_time") and not (tail and key == "coverage"):
            out.append(f"{L[key]['text']}[{L[key]['id']}]")
    if L.get("day_compare") and chosen:                    # 日どうしの比べ(2026-12-07 第1部): 結論のすぐあと(最初の段落の中)
        out.append(_ln(L["day_compare"]))
    out.append("")
    for i, f in enumerate(chosen, 1):
        out.append((f"{i}. " if len(chosen) > 1 else "") + "".join(_fact_sentences(f, nm)))      # 番号は、並べる山が 2 つ以上のときだけ
        if f["id"] in hz:
            out.append(f"{hz[f['id']]['text']}[{hz[f['id']]['id']}]")
    if L["lead_time"] and any(not f["reliable"] for f in chosen):
        if len(chosen) > 1:
            out.append("")                                 # D(2026-11-30 夜): 案の番号の行の続きに置かない(山だけの答えも。返事の反映 2026-12-01)
        out.append(f"{L['lead_time']['text']}[{L['lead_time']['id']}]")
    skip = [f for f in brief["facts"] if not f["main_ok"] and f["named"]][:MAX_NAMED_SKIP]
    shown_skips = _skips_shown(brief, [f["id"] for f in chosen])      # 見送りのまとめは、聞かれたとき・すすめた山に危険信号があるときだけ(2026-12-01 返事 5 イ)
    days = _skip_days(brief)[:MAX_SKIP_DAYS] if shown_skips else []
    many = [] if shown_skips else _many_counts(brief)[:MAX_SKIP_DAYS]      # 警戒以上の山が多い日は、件数の文だけ
    if compact:
        skip, days, many = skip[:1], [] if skip else [(x, None) for x, _ in days[:1]], many[:1]
        gaps = [g for g in gaps if g["kind"] in ("no_safety_info", "shelf_unavailable", "day_not_in_forecast")]
    gaps = _asked_gaps(brief, gaps)
    if skip or days or many:
        out.append("")
    said = {i for x, _ in days for i in x["facts"]}      # まとめの文で言う山は、山ごとの危険信号の文を並べない
    for f in skip:
        why = "基準に届いていません" if "below_threshold" in f["main_ng"] else "危険信号が出ているため、今回は見送りとしています"
        out.append(f"{f['label']}の{f['name']}は{_n(f['score'])}点で、{why}。[{f['id']}]")
        if f["id"] in hz and f["id"] not in said and "below_threshold" not in f["main_ng"]:
            out.append(f"{hz[f['id']]['text']}[{hz[f['id']]['id']}]")
    if days:
        out.append("次の山は、今回は見送りとしています。")
    for x, n in days:
        out.append(f"{x['text']}[{x['id']}]" + (_count_sentence(n) if n else ""))
    out += many
    out.append("")
    if L.get("hazard_note") and any(h["text"] in x for h in L["hazards"] + (L.get("skips") or []) for x in out):      # 危険信号の注記(位置は verify も置き直す)
        out.append(f"{L['hazard_note']['text']}[{L['hazard_note']['id']}]")
    for g in gaps:
        out.append(f"{g['text']}[{g['id']}]")
    if tail:                                               # 足りないもの〜出典は、答えの末尾の 1 つの段落(空行で分けない。2026-12-01 決定 C イ。手本 1 章)
        out += _tail(brief)
    if L.get("refresh"):
        out.append(f"{L['refresh']['text']}[{L['refresh']['id']}]")
    if L["attribution"]:
        out.append(f"{L['attribution']['text']}[{L['attribution']['id']}]")
    out += ["", "[おすすめ] " + (", ".join(f["id"] for f in chosen) or "なし")]
    return NL.join(out) + NL
