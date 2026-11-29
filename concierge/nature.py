"""段階 4: イキモノビヨリの資料の取り込み(開発指示書 6.4。対応表は docs/ikimonobiyori-mapping.md)。

- 呼び出し(fetch)は CLI の層(concierge/__main__.py)だけが使う。brief.build() は、ここで読んだもの(nature)を引数で受け取るだけで、
  自分では子プロセスを呼ばない(テストは見本の JSON を読む入口 load_sample を使う)。
- イキモノビヨリが仕上げた文(fallback.text)は使わない。点数(score・breakdown)は資料に入れない(山・星の点数と尺度が違う)。
- どこかで失敗しても止めない: problem に理由を入れて返し、資料は山・星だけで作る(足りないもの nature_unavailable)。"""
import json
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

SCHEMA_IN = "ikimonobiyori-guide-brief/1"
WF_SCHEMA = "ikimono-wildflower/1"
# 興味の語(schemas/biyori-vocabulary.yaml の key)→ イキモノビヨリの候補の subject
SUBJECT_OF = {"autumn_leaves": "autumn_leaves", "flowers": "flowers", "wildflowers": "flowers", "higanbana": "flowers",
              "sunflower": "flowers", "cherry_blossom": "flowers", "birds": "birds", "wintering_birds": "birds"}
NATURE_KEYS = tuple(SUBJECT_OF) + ("fireflies", "bioluminescence")      # イキモノビヨリの語(ホタル・発光生物は資料に対応する subject が無い)
SUBJECT_LABEL = {"autumn_leaves": "紅葉", "flowers": "花", "birds": "野鳥"}
EVIDENCE_KINDS = ("current", "typical", "event", "safety")
UNAVAILABLE = "花・紅葉・野鳥の情報は今回使えませんでした。"
NO_SUBJECT = "「{labels}」の情報は、イキモノビヨリの資料にありません。"
DAY_MISMATCH = "{days}の花・紅葉・野鳥の情報は、今回の資料の対象の日に入っていません。"


def keys_of(interest_keys):
    """興味の語(正式な key)のうち、イキモノビヨリの語。"""
    return [k for k in interest_keys or [] if k in NATURE_KEYS]


# ---------------------------------------------------------------- 呼び出し(CLI の層だけ)
def _read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8")), None
    except (OSError, ValueError) as e:
        return None, f"read_failed: {type(e).__name__}"


def _check(doc):
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA_IN:
        return f"schema: {(doc or {}).get('schema') if isinstance(doc, dict) else type(doc).__name__}"
    if not isinstance(doc.get("candidates"), list) or not isinstance(doc.get("facts"), list):
        return "schema: candidates/facts"
    return None


def load_sample(brief_path, wildflower_dir=None):
    """見本の JSON を読む入口(テスト・試し用。子プロセスを呼ばない)。花暦は wildflower_dir の mNNN-M.json(無ければ None)。"""
    doc, err = _read_json(brief_path)
    err = err or _check(doc)
    wf_dir = Path(wildflower_dir) if wildflower_dir else None

    def wildflower(site, month):
        if wf_dir is None:
            return None
        d, e = _read_json(wf_dir / f"{site}-{month}.json")
        return d if not e and isinstance(d, dict) and d.get("schema") == WF_SCHEMA else None
    return {"brief": None if err else doc, "problem": err, "wildflower": wildflower, "source": "sample"}


def _run(argv, cwd, timeout):
    return subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", timeout=timeout,
                          env=dict(os.environ, PYTHONUTF8="1"))


def fetch(question, now_iso, c, run=_run):
    """本番の入口: config(config.local.yaml を重ねたもの)の ikimonobiyori.path で ask brief を 1 回呼ぶ。
    標準出力は 3 行(id・JSON のパス・Markdown のパス)なので、2 行目の JSON を読む。花暦は呼ばれたときに 1 回ずつ(同じ山・月は 1 回)。"""
    nc = c["concierge"]["nature"]
    path = Path(((c.get("ikimonobiyori") or {}).get("path")) or "C:/ikimonobiyori")
    cache = {}

    def none_wf(site, month):
        return None
    if not (path / "ikimonobiyori").is_dir():
        return {"brief": None, "problem": "not_found", "wildflower": none_wf, "source": str(path)}
    if os.environ.get("BIYORI_UNDER_TEST") == "1":            # テストの中では子プロセスを呼ばない(見本の入口 load_sample を使う)
        return {"brief": None, "problem": "under_test", "wildflower": none_wf, "source": str(path)}
    py = sys.executable
    try:
        r = run([py, "-X", "utf8", "-m", "ikimonobiyori.ask", "brief", question, "--now", now_iso], path, nc["timeout_s"])
    except subprocess.TimeoutExpired:
        return {"brief": None, "problem": "timeout", "wildflower": none_wf, "source": str(path)}
    except OSError as e:
        return {"brief": None, "problem": f"run_failed: {type(e).__name__}", "wildflower": none_wf, "source": str(path)}
    lines = (r.stdout or "").strip().splitlines()
    if r.returncode != 0 or len(lines) < 2:
        return {"brief": None, "problem": f"exit_{r.returncode}", "wildflower": none_wf, "source": str(path)}
    doc, err = _read_json(lines[1].strip())
    err = err or _check(doc)

    def wildflower(site, month):
        if (site, month) not in cache:
            cache[(site, month)] = None
            try:
                w = run([py, "-X", "utf8", "-m", "ikimonobiyori.guide", "wildflower", "--site", site, "--month", str(month), "--json"],
                        path, nc["wildflower_timeout_s"])
                d = json.loads(w.stdout) if w.returncode == 0 else None
                cache[(site, month)] = d if isinstance(d, dict) and d.get("schema") == WF_SCHEMA else None
            except (subprocess.TimeoutExpired, OSError, ValueError):
                pass
        return cache[(site, month)]
    return {"brief": None if err else doc, "problem": err, "wildflower": wildflower, "source": str(path)}


# ---------------------------------------------------------------- 資料
def _days_of(periods):
    out = set()
    for p in periods or []:
        try:
            a, b = date.fromisoformat(p[0]), date.fromisoformat(p[-1])
        except (ValueError, TypeError, IndexError):
            continue
        while a <= b:
            out.add(a)
            a += timedelta(days=1)
    return out


def _md(iso_day):
    try:
        d = date.fromisoformat(str(iso_day)[:10])
    except ValueError:
        return []
    return [f"{d.month}月{d.day}日", f"{d.month}/{d.day}"]


def _base(name):
    return name.split("(")[0].strip()


def _evidence(ib, name):
    out = []
    for f in ib.get("facts") or []:
        pl = f.get("place") or ""
        if f.get("kind") in EVIDENCE_KINDS and pl and (pl == name or _base(pl) == _base(name)):
            out.append({"source_fact": f.get("id"), "kind": f.get("kind"), "content": f.get("content"), "source": f.get("source"),
                        "source_class": f.get("source_class"), "url": f.get("url"), "observed": f.get("observed"),
                        "stale_days": (f.get("fields") or {}).get("stale_days")})
    return out


UNKNOWN_STATES = ("状態不明",)          # 状態の語として扱わない現況(イキモノビヨリの「状態不明」)


def _certainty(cand, ev):
    if cand.get("current_state") and cand.get("current_date") and cand["current_state"] not in UNKNOWN_STATES:
        cur = [e for e in ev if e["kind"] == "current" and e["observed"] == cand["current_date"]]
        if any(e["source_class"] == "official" for e in cur):
            return "official_current"
        return "current"
    if any(e["kind"] == "typical" for e in ev):
        return "typical"
    return "none"


def _current_source(cand, ev):
    cur = [e for e in ev if e["kind"] == "current" and e["observed"] == cand.get("current_date") and e.get("source")]
    cur.sort(key=lambda e: e["source_class"] != "official")
    return cur[0]["source"] if cur else None


def select(nat, keys, target_days, org, c, B):
    """→ 生きものの部分(id なし)と、足りないものの文 [(kind, text, say)]。"""
    nc = c["concierge"]["nature"]
    gaps = []
    if nat is None:
        return None, gaps
    ib = nat.get("brief")
    if ib is None:
        gaps.append(("nature_unavailable", UNAVAILABLE, []))
        return {"available": False, "problem": nat.get("problem") or "unavailable", "facts": [], "cards": [], "flowers": [],
                "pool": [], "known_names": [], "days": []}, gaps
    want = list(dict.fromkeys(SUBJECT_OF[k] for k in keys if k in SUBJECT_OF))
    vocab = B._vocab()["interests"]
    nosub = [k for k in keys if k not in SUBJECT_OF]
    if nosub:
        gaps.append(("nature_no_subject", NO_SUBJECT.format(labels="・".join(vocab[k]["label"] for k in nosub)), []))
    covered = _days_of((ib.get("dates") or {}).get("periods"))
    days = [d for d in target_days if d in covered]
    miss = [d for d in target_days if d not in covered]
    if miss and want:
        labs = "・".join(B.md_label(d) for d in miss)
        gaps.append(("nature_day_mismatch", DAY_MISMATCH.format(days=labs), [B.md_label(d) for d in miss]))
    same_origin = (ib.get("origin") or "") == org["name"]
    max_km = c["origin"]["max_straight_line_km"]
    pool, excluded, seen = [], {}, set()
    known = []
    for cand in ib.get("candidates") or []:
        name = cand.get("name")
        if not name:
            continue
        known.append(name)
        sub = cand.get("subject")
        why = None
        if sub is None:
            why = "no_subject"
        elif sub not in want:
            why = "other_subject"
        km = cand.get("distance_km") if same_origin else None
        if why is None and not same_origin:
            if cand.get("lat") is None or cand.get("lon") is None:
                why = "no_coords_for_origin"
            else:
                km = B.distance_km(org["lat"], org["lon"], cand["lat"], cand["lon"])
        if why is None and km is not None and km > max_km:
            why = "out_of_range"
        if why is None and (sub, name) in seen:
            why = "duplicate"
        if why:
            excluded[why] = excluded.get(why, 0) + 1
            continue
        seen.add((sub, name))
        ev = _evidence(ib, name)
        cert = _certainty(cand, ev)
        dsay = None
        if km is not None:
            dsay = (cand.get("distance_text") if same_origin and cand.get("distance_text") else B.distance_say(km, c))
        stale = [e["stale_days"] for e in ev if e["kind"] == "current" and e.get("stale_days")]
        src = _current_source(cand, ev)
        say = [name, _base(name), SUBJECT_LABEL[sub]]
        if dsay:
            say += [dsay, dsay.replace("直線で", "")]
        for x in (cand.get("prefecture"), cand.get("city"), cand.get("current_state"), cand.get("outlook"), src):
            if x:
                say.append(x)
        if cand.get("current_date"):
            say += _md(cand["current_date"]) + [f"{m}時点" for m in _md(cand["current_date"])]
        sources = list(dict.fromkeys(e["source"] for e in sorted(ev, key=lambda e: e["source_class"] != "official") if e.get("source")))
        pool.append({"id": None, "kind": "nature_place", "subject": sub, "subject_label": SUBJECT_LABEL[sub], "name": name,
                     "rank": cand.get("rank"), "place_id": cand.get("place_id"), "lat": cand.get("lat"), "lon": cand.get("lon"),
                     "coord_precision": cand.get("coord_precision"), "mountain_site_ref": cand.get("mountain_site_ref"),
                     "prefecture": cand.get("prefecture"), "city": cand.get("city"),
                     "distance_km": None if km is None else round(km, 1), "distance_say": dsay,
                     "outlook": cand.get("outlook"), "current_state": cand.get("current_state"), "current_date": cand.get("current_date"),
                     "current_source": src, "certainty": cert, "stale_days": max(stale) if stale else None,
                     "sources": sources, "evidence": ev, "say": list(dict.fromkeys(say)),
                     "say_more": [e["content"] for e in ev if e.get("content")], "selected_by": None, "dates": [d.isoformat() for d in days]})
    order = {s: i for i, s in enumerate(want)}
    pool.sort(key=lambda f: (order[f["subject"]], f["rank"] is None, f["rank"] or 0, f["distance_km"] is None, f["distance_km"] or 0, f["name"]))
    return {"available": True, "problem": None, "generator": ib.get("generator"), "source_brief": ib.get("id"), "now": ib.get("now"),
            "origin": ib.get("origin"), "periods": (ib.get("dates") or {}).get("periods"), "subjects": want,
            "refresh": {k: (ib.get("auto_refresh") or {}).get(k) for k in ("requests", "refused", "elapsed_s")} if ib.get("auto_refresh") else None,
            "missing": list(ib.get("missing") or []), "excluded": excluded, "pool": pool, "known_names": sorted(set(known), key=len, reverse=True),
            "facts": [], "cards": [], "flowers": [], "days": [d.isoformat() for d in days], "_cards": ib.get("cards") or [],
            "_nc": nc}, gaps


def _near(f, lat, lon, B, near_km):
    if f["lat"] is None or f["lon"] is None or lat is None or lon is None:
        return None
    km = B.distance_km(lat, lon, f["lat"], f["lon"])
    return km if km <= near_km else None


def for_mountain(nd, mid, lat, lon, B, c):
    """山の近くの生きものの候補 → (事実, 直線距離 or None, 結びつき)。mountain_site_ref が同じなら距離によらず。無ければ None。"""
    hits = []
    for f in nd["pool"]:
        if f["mountain_site_ref"] == f"yamabiyori:{mid}":
            hits.append((0, f, _near(f, lat, lon, B, 10 ** 9), "mountain_site_ref"))
        else:
            km = _near(f, lat, lon, B, c["combo"]["near_km"])
            if km is not None:
                hits.append((1, f, km, "near"))
    hits.sort(key=lambda x: (x[0], x[1]["rank"] is None, x[1]["rank"] or 0, x[2] if x[2] is not None else 0, x[1]["name"]))
    return (hits[0][1], hits[0][2], hits[0][3]) if hits else None


def for_star(nd, s, B, c):
    hits = []
    for f in nd["pool"]:
        km = _near(f, s.get("lat"), s.get("lon"), B, c["combo"]["near_km"])
        if km is not None:
            hits.append((f["rank"] is None, f["rank"] or 0, km, f["name"], f))
    hits.sort(key=lambda x: x[:4])
    return (hits[0][4], hits[0][2], "near") if hits else None


def flowers_for(nd, nat, facts, c):
    """主役の枠・名指しの山の、その月の花(花暦の status が ok のときだけ)→ 花の事実(id なし)。同じ山・月は 1 回だけ引く。"""
    nc = c["concierge"]["nature"]
    out, done = [], {}
    for f in facts:
        if f.get("kind") != "mountain_day" or f.get("selected_by") not in ("top", "named", "star"):
            continue
        month = int(f["date"][5:7])
        key = (f["mountain_id"], month)
        if key not in done:
            done[key] = nat["wildflower"](f["mountain_id"], month)
        wf = done[key]
        if not wf or wf.get("status") != "ok" or not wf.get("flowers"):
            continue
        fl = wf["flowers"][:nc["flowers_max"]]
        pubs = list(dict.fromkeys(s.get("publisher") for x in fl for s in x.get("sources") or [] if s.get("publisher")))
        names = [x["name"] for x in fl if x.get("name")]
        say = names + [f"{month}月", wf.get("area") or ""] + [x.get("bloom") or "" for x in fl] + pubs
        out.append({"id": None, "kind": "mountain_flowers", "mountain_id": f["mountain_id"], "mountain": f["name"], "fact": f["id"],
                    "date": f["date"], "month": month, "area": wf.get("area"), "status": wf["status"],
                    "flowers": [{"name": x.get("name"), "bloom": x.get("bloom"), "grade_label": x.get("grade_label"),
                                 "protected": x.get("protected")} for x in fl],
                    "more": max(0, len(wf["flowers"]) - len(fl)), "publishers": pubs, "caveats": list(wf.get("caveats") or []),
                    "say": [s for s in dict.fromkeys(say) if s]})
    return out


def cards_for(nd, mountain_names, c):
    """選んだ名所・山の名前に結びつくカードと、一般の話のカード(cards_max 枚まで)。カードに月(months)があれば、対象の日の月のものだけ。"""
    names = {f["name"] for f in nd["facts"]} | {_base(f["name"]) for f in nd["facts"]} | {_base(n) for n in mountain_names}
    out = []
    for k in nd.pop("_cards"):
        where = f"{k.get('place') or ''} {k.get('where') or ''}"
        months = {int(d[5:7]) for d in nd["days"]}
        if k.get("months") and months and not months & set(k["months"]):
            continue
        if any(n and n in where for n in names) or k.get("link") == "一般の話(テーマ)":
            out.append({"id": None, "source_card": k.get("id"), "title": k.get("title"), "place": k.get("place"), "where": k.get("where"),
                        "facts": list(k.get("facts") or []), "months": k.get("months"), "confidence": k.get("confidence"),
                        "source": k.get("source"), "url": k.get("url"), "source_class": k.get("source_class")})
        if len(out) >= c["concierge"]["nature"]["cards_max"]:
            break
    return out


def attribution(nd):
    v = (nd.get("generator") or {}).get("version") or "(版は不明)"
    srcs = []
    for f in nd["facts"]:
        srcs += f["sources"][:2]
    for w in nd["flowers"]:
        srcs += w["publishers"][:2]
    srcs = list(dict.fromkeys(srcs))[:4]
    return (f"花・紅葉・野鳥の情報は、イキモノビヨリ {v} が集めた" + ("、" + "・".join(srcs) + "などの" if srcs else "") + "発表と例年の目安です。")


RULES = [
    "花・紅葉・野鳥の名所・状態・日付・距離を書いた文の終わりに、生きものの事実の印 [E…] を付ける。名所の名前は資料の名前のまま。資料に無い名所・状態・日付を書かない。",
    "今年の現況は、日付と発信元を付けて「11月27日時点、○○の発表では散り始めでした」のように書く。対象の日(今週末など)の状態として「見頃です」と言い切らない(「見頃の見込みです」「見頃を過ぎているかもしれません」は書いてよい)。現況の無い名所は「例年は…」「…の見込み」とだけ書く。",
    "山の花は、花の事実 [W…] にある花の名前だけを「例年この時期に咲く花」として書く。花暦の無い山には書かない。",
    "生きものの知識は、知識の事実 [R…] にあることだけを印つきで書く(種の見分け方・特徴は特に)。",
    "イキモノビヨリの順位や点数を書かない。山の点数・星の順位と比べない。",
    "生きものの印を 1 つでも使ったら、生きものの出典の決まった文 [L…](nature_attribution)を出典の段にそのまま写す。",
    "一日の流れの枠は 朝〜日中の山 → 日中の生き物 → 夜の星 の順。生きものは、資料の案(枠 day_nature)にある組だけを山・星と組み合わせる。",
]


CERT_SAY = {"official_current": "公式で確認(日付つき)", "current": "紹介サイトなどの現況(日付つき)", "typical": "例年の目安", "none": "名前と距離だけ"}


def render_md(b):
    """資料の Markdown の生きものの部分。"""
    nd = b["nature"]
    out = ["", "## 生きもの(花・紅葉・野鳥。イキモノビヨリの資料から)", ""]
    if not nd["available"]:
        return out + [f"(今回は使えませんでした。理由: {nd['problem']})"]
    g = nd.get("generator") or {}
    out.append(f"- もと: イキモノビヨリ {g.get('version')}(commit {g.get('commit') or '不明'})の資料 {nd.get('source_brief')}。対象の日 {'・'.join(nd['days']) or 'なし'}。"
               f"出発地 {nd.get('origin')}。候補 {nd['counts']['pool']} 件のうち {nd['counts']['used']} 件を使った(外した理由ごとの件数 {nd['counts']['excluded']})")
    if nd.get("refresh"):
        out.append(f"- 現況の読み直し(イキモノビヨリ自身の動き): 通信 {nd['refresh'].get('requests')} 件" + (f"・読み直さなかった理由 {nd['refresh']['refused']}" if nd["refresh"].get("refused") else ""))
    out += ["", "### 名所 [E…](順位と点数は書かない。山・星の点数と比べない)", ""]
    for f in nd["facts"]:
        cur = (f"今年の現況「{f['current_state']}」({f['current_date'] or '日付なし'}" + (f"・{f['current_source']}" if f["current_source"] else "") + ")"
               if f["current_state"] else "今年の現況なし")
        stale = f"。現況は対象の日より {f['stale_days']} 日以上前(古い。時点を書くか見込みで書く)" if f["stale_days"] else ""
        coord = ("座標なし(山・星の地点との近さは測れない)" if f["lat"] is None else
                 f"座標の細かさ {f['coord_precision'] or '不明'}" + ("(5〜7km ずれうる)" if f["coord_precision"] == "area_10km" else ""))
        out.append(f"- [{f['id']}] {f['subject_label']}・{f['name']}({f['prefecture'] or ''}{f['city'] or ''}・{f['distance_say'] or '距離なし'})。"
                   f"見込み「{f['outlook'] or 'なし'}」・{cur}{stale}。確かさ: {CERT_SAY[f['certainty']]}。{coord}"
                   + (f"。山の名所({f['mountain_site_ref']})" if f["mountain_site_ref"] else ""))
        out.append(f"  - 書いてよい表記: {' / '.join(f['say'])}")
        for e in f["evidence"]:
            out.append(f"  - 事実({e['kind']}・{e['source'] or '出典なし'}{'・公式' if e['source_class'] == 'official' else ''}): {e['content']}")
    if nd["flowers"]:
        out += ["", "### 山の花 [W…](花ごよみ。その月に例年見られる花)", ""]
        for w in nd["flowers"]:
            names = "・".join(f"{x['name']}({x['bloom']})" for x in w["flowers"])
            out.append(f"- [{w['id']}] {w['mountain']}({w['fact']}・{w['month']}月・{w['area']}): {names}" + (f" ほか {w['more']} 種" if w["more"] else "")
                       + f"。出典: {'・'.join(w['publishers'])}")
            for x in w["caveats"]:
                out.append(f"  - 注意: {x}")
    if nd["cards"]:
        out += ["", "### 生きものの知識 [R…](書けるのはこの文だけ)", ""]
        for k in nd["cards"]:
            out.append(f"- [{k['id']}] {k['title']}(出典: {k['source']}): " + " / ".join(k["facts"]))
    adds = [(p["id"], p["date"], p["main"]["fact"], a) for p in b["plans"] for a in p["adds"] if a["kind"] in ("nature", "flowers")]
    starts = [(p["id"], p["date"], p["main"]["fact"]) for p in b["plans"] if p["main"]["kind"] == "nature"]
    if adds or starts:
        out += ["", "### 案に入った生きもの(枠 日中(生き物))", ""]
        out += [f"- {pid}: {d} {m} に {a['fact']}" + (f"(直線約{a['distance_km']}km・{'山の名所' if a.get('by') == 'mountain_site_ref' else '近く'})" if a["kind"] == "nature" and a.get("distance_km") is not None else "")
                for pid, d, m, a in adds]
        out += [f"- {pid}: {d} 生きものが起点 {m}" for pid, d, m in starts]
    if nd.get("missing"):
        out += ["", "### イキモノビヨリの足りないもの(答えに写さない)", ""] + [f"- {x}" for x in nd["missing"]]
    return out
