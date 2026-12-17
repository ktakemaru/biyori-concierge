"""登録外の場所(棚の 76 座・星の地点に無い場所)の山の予報を、その場でヤマビヨリの診断モードで取り直す(2026-12-04。利用者の要望)。

- 呼ぶのはヤマビヨリの今ある CLI だけ(mountain_weather_detail.py の登録外の山の入口 --name・--lat・--lon・--elevation・--json-out)。
  ヤマビヨリは変えない。Open-Meteo への通信はヤマビヨリのもの(コンシェルは通信しない)。呼び方はイキモノビヨリ(concierge/nature.py の fetch)と同じ形。
- 座標・標高はコンシェルのコードで推測しない。質問・会話の値か、答える AI が公式のページなどで調べた値を出典つきで受け取る(--point・--point-source)。
  ヤマビヨリの CLI は標高を必ず求め、標高を調べる入口を持たないので、標高の無い場所は取り直さない(足りないものに理由を書く)。
- 棚に無くても、手元のヤマビヨリに登録済みの山(棚ができたあとに足された山)は、登録外の入口では断られるので --mountain <山の ID> で呼ぶ(2026-12-17)。
  登録済みかどうかは、手元のヤマビヨリの山の一覧を読むだけで確かめる(collect.yamabiyori.load_mountains。実行しない・通信しない)。座標・標高はその一覧の値。
- 取り直した結果は、データ置き場の livepoints/ に控えとして残す(棚には入れない)。同じ場所を collect.stale_after_hours(24 時間)以内に
  もう一度聞かれたら控えを使い、予告は出さない。
- 資料は「1 座だけの棚」(virtual_shelf)を作って、今の資料の作り方(名指しの山の答え方)に通す。山の ID は p001(登録外。76 座の m001〜と重ならない)。
- 決定論の部分(予告の 1 行・控えを使うか・資料の節)は通信しない。テストの中(BIYORI_UNDER_TEST=1・BIYORI_CONCIERGE_TEST_CLOCK=1)では子プロセスを呼ばない(作り物の run を渡したときだけ呼ぶ)。"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from collect.yamabiyori import EVIDENCE_COLUMNS, HAZARD_HARD, HAZARD_LABEL, SCHEMA_IN, load_mountains

from .common import JST, dump_json, iso, md_label, parse_iso, read_json, write_text
from .texts import age_say

DIR = "livepoints"
KEY_LEN = 16
POINT_ID = "p001"
CACHE_SCHEMA = "biyori-livepoint/1"
GAP_KINDS = ("point_failed", "point_out_of_range", "point_no_stars")
# 1 座だけの棚では意味の無い「名指しの山」の足りないもの(取り直せなかったときは point_failed の 1 行で言う)
NAMED_GAPS = ("named_not_in_list", "named_out_of_range", "named_no_forecast")


def lc(c):
    return c["concierge"]["livepoint"]


# ---------------------------------------------------------------- 入口の値
def parse_point(spec, source=None, elevation_source=None, c=None):
    """「名前,緯度,経度[,標高]」(区切りは「,」か「、」)→ (場所の dict, 読めない理由 or None)。座標は推測しない(読めなければ止める)。"""
    parts = [p.strip() for p in (spec or "").replace("、", ",").split(",")]
    if len(parts) not in (3, 4) or not parts[0]:
        return None, "「名前,緯度,経度」(標高があれば「名前,緯度,経度,標高」)の形で渡してください"
    try:
        lat, lon = float(parts[1]), float(parts[2])
        elev = float(parts[3]) if len(parts) == 4 and parts[3] else None
    except ValueError:
        return None, "緯度・経度・標高は数で渡してください"
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None, "緯度・経度が範囲の外です"
    src = (source or "").strip() or (lc(c)["source_default"] if c else "会話で示された値")
    if elev is not None:
        elev = int(elev) if elev == int(elev) else elev
    return {"name": parts[0], "lat": lat, "lon": lon, "elevation_m": elev, "source": src,
            "elevation_source": ((elevation_source or "").strip() or src) if elev is not None else None}, None


def registered(name, c):
    """手元のヤマビヨリに登録済みの山か → 山の一覧の 1 件 or None。一覧が無い・読めないときは None(今までどおり登録外の場所として扱う)。"""
    from .brief import find_mountain
    try:
        return find_mountain(name, load_mountains(yama_path(c)))
    except (OSError, ValueError, SyntaxError):
        return None


def point_of(m, c):
    """山の一覧の 1 件 → 場所の dict(parse_point と同じ形に registered を足したもの)。"""
    src = lc(c)["source_registered"]
    return {"name": m["name"], "lat": m["lat"], "lon": m["lon"], "elevation_m": m["elevation_m"], "source": src, "elevation_source": src,
            "registered": {k: m.get(k) for k in ("id", "region", "access")}}


def read_point(spec, source, elevation_source, mountains, c):
    """入口の値 → (場所の dict, 読めない理由 or None)。棚の山は渡された値のまま(取り直さない)。棚に無い登録済みの山は、ヤマビヨリの一覧の値にする。
    名前だけを渡されたときは、棚か手元のヤマビヨリの一覧にある山だけを受ける(座標は推測しない)。"""
    from .brief import find_mountain
    s = (spec or "").strip()
    name_only = bool(s) and "," not in s and "、" not in s
    pt, why = (None, None) if name_only else parse_point(spec, source, elevation_source, c)
    if why:
        return None, why
    name = s if name_only else pt["name"]
    m = find_mountain(name, mountains or [])
    if m:
        return (pt or point_of(m, c)), None
    m = registered(name, c)
    if m:
        return point_of(m, c), None
    return (pt, None) if pt else parse_point(spec, c=c)


def key(point):
    """控えの名前(場所の名前・緯度・経度・標高から。同じ値なら同じ控え)。"""
    s = json.dumps([point["name"], round(point["lat"], 6), round(point["lon"], 6), point["elevation_m"]], ensure_ascii=False)
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:KEY_LEN]


def cache_path(base, point):
    return Path(base) / DIR / f"{key(point)}.json"


def star_site_names(base):
    """星の地点の名前(棚の写しのホシビヨリの出力の site_index。読めなければ空)。検査はしない(予告の判断に使うだけ。速さのため)。"""
    from collect.hoshibiyori import MODES, NATIVE_PATH
    from .shelf import shelf_dir
    out = set()
    for k in MODES:
        n = read_json(shelf_dir(base) / NATIVE_PATH[k])
        for x in (n.get("site_index") or []) if isinstance(n, dict) else []:
            out |= {v for v in (x.get("label"), x.get("name")) if v}
    return out


def on_shelf(point, mountains, star_names=()):
    """棚にある場所か → 'mountain'(76 座の名前・ID と同じ)/ 'stars'(星の地点の名前と同じ)/ None。名前で見る(座標が近いだけでは同じとみなさない)。"""
    from .brief import find_mountain
    if find_mountain(point["name"], mountains or []):
        return "mountain"
    if point["name"] in set(star_names or ()):
        return "stars"
    return None


def cached(base, point, now, c):
    """24 時間(collect.stale_after_hours)以内に取り直した控え → その中身 or None。"""
    d = read_json(cache_path(base, point))
    if not isinstance(d, dict) or d.get("schema") != CACHE_SCHEMA or not isinstance(d.get("report"), dict):
        return None
    t = parse_iso(d.get("fetched_at"))
    if t is None:
        return None
    age = (now - t).total_seconds() / 3600
    return d if 0 <= age < c["collect"]["stale_after_hours"] else None


def decide(point, base, now, c, origin, mountains, star_names=(), stars_only=False):
    """何をするか(通信しない)→ {"action", "km"}。action:
    shelf_mountain / shelf_stars(棚にある。取り直さない)/ out_of_range(出発地から直線 250km より遠い)/
    stars_only(夜空だけを聞かれた。今回は取り直さない)/ cached(24 時間以内の控え)/ no_elevation(標高が無い)/ fetch(取り直す)。"""
    from .brief import distance_km
    km = round(distance_km(origin["lat"], origin["lon"], point["lat"], point["lon"]), 1)
    where = on_shelf(point, mountains, star_names)
    if where:
        return {"action": f"shelf_{where}", "km": km}
    if km > c["origin"]["max_straight_line_km"]:
        return {"action": "out_of_range", "km": km}
    if stars_only:
        return {"action": "stars_only", "km": km}
    if cached(base, point, now, c):
        return {"action": "cached", "km": km}
    if point["elevation_m"] is None:
        return {"action": "no_elevation", "km": km}
    return {"action": "fetch", "km": km}


def notice(decision, point, c):
    """最初の長いコマンドの前に伝える 1 行(取り直すときだけ。ほかは None)。時間の目安は config の値(ヤマビヨリの AGENTS.md の所要時間の表と、
    コンシェルの AGENTS.md §6 の表から引いた値。自分で見積もらない)。30 秒かからない見込みでも出す(利用者の要望 2026-12-04)。"""
    if decision["action"] != "fetch":
        return None
    x = lc(c)
    return x["notice_registered" if point.get("registered") else "notice"].format(name=point["name"], time=x["notice_time"])


# ---------------------------------------------------------------- 呼び出し(CLI の層だけ)
def _run(argv, cwd, timeout):
    return subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          env=dict(os.environ, PYTHONUTF8="1"))


def _under_test():
    """テストの中か(BIYORI_UNDER_TEST=1、またはテストの共通部品が立てる BIYORI_CONCIERGE_TEST_CLOCK=1。concierge.brief の _test_clock と同じ)。"""
    return os.environ.get("BIYORI_UNDER_TEST") == "1" or os.environ.get("BIYORI_CONCIERGE_TEST_CLOCK") == "1"


def yama_path(c):
    return Path(((c.get("yamabiyori") or {}).get("path")) or "C:/yamabiyori")


def yama_python(c, path):
    """ヤマビヨリを動かす python: config の yamabiyori.python。空なら、ヤマビヨリの venv の python(Windows は venv/Scripts/python.exe、ほかは venv/bin/python)、
    それも無ければコンシェルの python(ヤマビヨリの CLI は numpy を使うので、コンシェルの python では動かないことがある)。"""
    p = (c.get("yamabiyori") or {}).get("python")
    if p:
        return str(p)
    for x in (path / "venv" / "Scripts" / "python.exe", path / "venv" / "bin" / "python"):
        if x.is_file():
            return str(x)
    return sys.executable


def yama_version(path):
    """ヤマビヨリの版(.claude-plugin/plugin.json の version。collect.yamabiyori.load_version と同じ場所を、読むだけ)。読めなければ None。"""
    try:
        return json.loads((path / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError):
        return None


def argv_of(py, point, json_out):
    """診断モードの登録外の山の入口(ヤマビヨリの CLI: --name・--lat・--lon・--elevation は 4 つ一緒。--json-out は --name と一緒に使える)。
    登録済みの山は --mountain <山の ID>(上の 4 つとは一緒に使えない)。"""
    if point.get("registered"):
        return [py, "-X", "utf8", "mountain_weather_detail.py", "--mountain", point["registered"]["id"], "--json-out", str(json_out)]
    return [py, "-X", "utf8", "mountain_weather_detail.py", "--name", point["name"], "--lat", repr(point["lat"]), "--lon", repr(point["lon"]),
            "--elevation", str(point["elevation_m"]), "--json-out", str(json_out)]


# ヤマビヨリが断った・止まった理由の種類(config の livepoint.problems の名前)と、その文の目印(2026-12-17)。上から順に見る。
# 目印はヤマビヨリの mountain_weather_detail.py(custom_mountain_from_args・main_single_mountain)と mountain_weather_core.py(OpenMeteoRateLimitError)の文
FAIL_KINDS = (("registered", re.compile(r"登録済みの山です")), ("rate_limit", re.compile(r"取得に失敗しました.*(?:429|利用上限)")),
              ("network", re.compile(r"取得に失敗しました")))


def failure(r):
    """終了コードが 0 でなかった回 → (理由の種類 or None, ヤマビヨリが出した文の最後の 1〜2 行 or None)。
    ヤマビヨリは理由を標準出力に書く(標準エラーは始まりの 1 行や、落ちたときの記録)ので、両方を終わりから見る。"""
    outs = [[x.strip() for x in (t or "").splitlines() if x.strip()] for t in (r.stdout, r.stderr)]
    for rows in outs:
        for x in reversed(rows):
            for kind, rx in FAIL_KINDS:
                if rx.search(x):
                    return kind, x
    rows = (outs[1] if r.returncode != 2 and outs[1] else outs[0]) or outs[1]
    return ("unknown" if r.returncode == 2 else None), " / ".join(rows[-2:]) or None


def check_report(d):
    """ヤマビヨリの --json-out(yamabiyori-report-data/1。診断モード)として読めるか → 理由 or None。"""
    if not isinstance(d, dict) or d.get("schema") != SCHEMA_IN:
        return "schema"
    if d.get("mode") != "diagnosis" or not isinstance(d.get("days"), list) or not d["days"]:
        return "no_days"
    return None


def fetch(point, base, now, c, run=None, clock=time.monotonic):
    """取り直す(控えがあれば控えを使う)→ {"report", "problem", "reused", "fetched_at", "elapsed_s", "version", "path"}。
    失敗・時間切れでは止めない(problem に理由。資料の足りないものになる)。"""
    hit = cached(base, point, now, c)
    if hit:
        return {"report": hit["report"], "problem": None, "reused": True, "fetched_at": hit["fetched_at"], "elapsed_s": hit.get("elapsed_s"),
                "version": hit.get("version"), "path": str(cache_path(base, point))}
    out = {"report": None, "problem": None, "reused": False, "fetched_at": None, "elapsed_s": None, "version": None, "path": None}
    if point["elevation_m"] is None:
        return out | {"problem": "no_elevation"}
    path = yama_path(c)
    if not (path / "mountain_weather_detail.py").is_file():
        return out | {"problem": "not_found"}
    if _under_test() and run is None:                 # テストの中では、作り物の run を渡したときだけ呼ぶ
        return out | {"problem": "under_test"}
    tmp = Path(base) / DIR / f"{key(point)}.yamabiyori.json"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    if tmp.exists():
        tmp.unlink()
    run = run or _run
    t0 = clock()
    try:
        r = run(argv_of(yama_python(c, path), point, tmp), path, lc(c)["timeout_s"])
    except subprocess.TimeoutExpired:
        return out | {"problem": "timeout", "elapsed_s": round(clock() - t0, 1)}
    except OSError as e:
        return out | {"problem": f"run_failed: {type(e).__name__}", "elapsed_s": round(clock() - t0, 1)}
    el = round(clock() - t0, 1)
    if r.returncode != 0:
        kind, said = failure(r)
        return out | {"problem": f"exit_{r.returncode}", "problem_kind": kind, "problem_detail": said, "elapsed_s": el}
    d = read_json(tmp)
    why = check_report(d)
    if why:
        return out | {"problem": why, "elapsed_s": el}
    ver = yama_version(path)
    keep = {"schema": CACHE_SCHEMA, "point": point, "fetched_at": iso(now), "elapsed_s": el, "version": ver, "report": d}
    write_text(cache_path(base, point), dump_json(keep))
    tmp.unlink()
    return {"report": d, "problem": None, "reused": False, "fetched_at": iso(now), "elapsed_s": el, "version": ver, "path": str(cache_path(base, point))}


def prepare(point, base, now, c, origin, mountains, star_names=(), stars_only=False, run=None, clock=time.monotonic):
    """brief の前の 1 手(CLI が呼ぶ): 何をするかを決め、取り直す・控えを使うときだけ fetch する → 資料に渡す dict。"""
    dec = decide(point, base, now, c, origin, mountains, star_names, stars_only)
    res = fetch(point, base, now, c, run, clock) if dec["action"] in ("fetch", "cached", "no_elevation") else None
    return {"point": point, "action": dec["action"], "km": dec["km"], "result": res}


# ---------------------------------------------------------------- 資料
def proposal_of(row):
    """--json-out の days[] の 1 日 → 棚の提案と同じ形(brief._fact が読む項目だけ)。値の名前は棚の evidence と同じ(collect.yamabiyori の EVIDENCE_COLUMNS)。
    危険信号は collect.yamabiyori の取り込みと同じ形(HAZARD_LABEL・HAZARD_HARD)。"""
    hz = row.get("hazards") or {}
    cons = [{"kind": "hazard", "hazard": k, "level": hz[k], "text": f"{lab}:{hz[k]}", "hard": hz[k] in HAZARD_HARD}
            for k, lab in HAZARD_LABEL.items() if hz.get(k) not in (None, "-")]
    ev = [{"metric": k, "value": row.get(k), "unit": u} for k, u in EVIDENCE_COLUMNS]
    return {"place": {"site_ref": f"yamabiyori:{POINT_ID}"}, "time_window": {"start": f"{row['date']}T00:00:00+09:00"},
            "suitability": {"score": {"value": row["score"]}}, "constraints": cons, "evidence": ev}


def mountain_of(point):
    """資料の事実に使う場所(76 座の形にそろえる。id は p001。地域・行き方はヤマビヨリの登録外の山と同じ「登録外」「指定」)。"""
    return {"id": POINT_ID, "name": point["name"], "elevation_m": point["elevation_m"], "lat": point["lat"], "lon": point["lon"],
            "region": "登録外", "access": "指定"} | {k: v for k, v in (point.get("registered") or {}).items() if k != "id" and v}


def virtual_shelf(prep, now):
    """取り直した結果 → concierge.shelf.load と同じ形の「1 座だけの棚」。予報が無いとき(失敗・範囲の外など)は提案の無い棚。"""
    res = prep.get("result") or {}
    rep = res.get("report")
    props = [proposal_of(r) for r in (rep or {}).get("days") or [] if r.get("date") and isinstance(r.get("score"), (int, float))]
    entry = {"status": "ok", "data_time": res.get("fetched_at") or iso(now), "version": res.get("version"),
             "coverage": {"total_mountains": 1, "fetched": 1 if props else 0, "pool_size": 1}, "model_runs": None, "files": []}
    return {"ok": True, "problem": None, "manifest": {"agents": {"yamabiyori": entry}}, "entry": entry,
            "proposals": {"proposals": props}, "mountains": {"mountains": [mountain_of(prep["point"])]}, "sync": None}


def source_line(point, c):
    """座標の出典の決まった文(答えに必ず出す。利用者が確かめられるように)。"""
    x = lc(c)
    s = x["source_line"].format(name=point["name"], source=point["source"])
    if point.get("elevation_m") is not None:
        s += x["elevation_line"].format(elevation=point["elevation_m"], source=point["elevation_source"])
    return s


def time_line(point, fetched_at, now, c):
    """予報の時点の決まった文(取り直した時刻と、何時間前か)。"""
    t = parse_iso(fetched_at).astimezone(JST)
    a = age_say(round((now - t).total_seconds() / 3600, 1))
    return lc(c)["time_line"].format(name=point["name"], when=f"{md_label(t.date())} {t.hour}:{t.minute:02d}", age=f"({a})" if a else "")


def problem_text(point, problem, c, kind=None):
    """取り直せなかった理由の 1 行(資料の足りないものの形)。kind(failure の種類)があれば、その言い方。ヤマビヨリの文そのものは答えに出さない。"""
    probs = lc(c)["problems"]
    why = probs.get(kind) or probs.get(problem) or probs.get(problem.split(":")[0]) or probs["other"]
    return lc(c)["failed"].format(name=point["name"], why=why)


def adjust(prep, lines, gaps, star_keys, origin, now, c, gap):
    """資料の決まった文・足りないものを、登録外の場所の答えに合わせる(build の中、番号を振る前に呼ぶ)。
    data_time → 取り直した時刻の文 / coverage → 座標(と標高)の出典の文(今の検査で必ず要る文)/ attribution → 指定の地点と標高の文。
    1 座だけの棚では意味の無い文(モデルの回・名指しの山の足りないもの・星が使えない文)を外し、登録外の場所の足りないものを足す。"""
    p, res, act = prep["point"], prep.get("result") or {}, prep["action"]
    x = lc(c)
    ok = bool(res.get("report"))
    if ok:
        lines["data_time"] = time_line(p, res["fetched_at"], now, c)
    else:
        lines.pop("data_time", None)
        lines.pop("lead_time", None)
    if p.get("registered"):                                # 登録済みの山: 棚の山と同じに、座標・標高の出典の文は書かない
        lines.pop("coverage", None)
    else:
        lines["coverage"] = source_line(p, c)
    lines.pop("data_runs", None)
    lines.pop("refresh", None)
    if ok:
        lines["attribution"] = x["attribution_registered" if p.get("registered") else "attribution"].format(version=res.get("version") or "(版は不明)")
    else:
        lines.pop("attribution", None)
    drop = set(NAMED_GAPS) | {"no_mountain_above"} | ({"day_not_in_forecast"} if not ok else set())      # 基準に届かない日は、その場所の事実の文で言う
    gaps[:] = [g for g in gaps if g["kind"] not in drop and not (star_keys and g["kind"] == "interest_not_mountain" and "星" in g["text"])]
    if act == "out_of_range":
        gap("point_out_of_range", x["out_of_range"].format(name=p["name"], origin=origin["name"], km=c["origin"]["max_straight_line_km"]),
            [p["name"], f"{c['origin']['max_straight_line_km']}km"])
    elif not ok and act != "stars_only":
        gap("point_failed", problem_text(p, res.get("problem") or "other", c, res.get("problem_kind")), [p["name"]])
    if star_keys:
        gap("point_no_stars", x["no_stars"])


def unrank(facts):
    """1 座だけの棚の順位(いつも「1位」)は意味が無いので、順位と、その書いてよい表記を外す(build の中、番号を振る前に呼ぶ)。"""
    from .brief import rank_say
    for f in facts:
        drop = set(rank_say(f))
        f["rank"], f["rank_ties"] = None, None
        f["say"] = [x for x in f["say"] if x not in drop]


def section(prep):
    """資料の point(登録外の場所。答えに出さない記録。docs/brief-fields.md「登録外の場所」)。"""
    p, res = prep["point"], prep.get("result") or {}
    rep = res.get("report") or {}
    return {"id": POINT_ID, "name": p["name"], "lat": p["lat"], "lon": p["lon"], "elevation_m": p["elevation_m"],
            "source": p["source"], "elevation_source": p["elevation_source"], "distance_km": prep["km"], "action": prep["action"],
            "fetched_at": res.get("fetched_at"), "reused": bool(res.get("reused")), "elapsed_s": res.get("elapsed_s"),
            "problem": res.get("problem"), "yamabiyori_version": res.get("version"), "generated": rep.get("generated"),
            **({"registered_id": p["registered"]["id"]} if p.get("registered") else {}),
            **{k: res[k] for k in ("problem_kind", "problem_detail") if res.get(k)}}
