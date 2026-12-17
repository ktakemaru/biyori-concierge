"""python -X utf8 -m concierge <sync|status|brief|verify|point-notice>(指示書 6.1)。どれも通信しない(sync の git だけ。
brief --point の取り直しだけは、ヤマビヨリの診断モードを 1 回呼ぶ。Open-Meteo への通信はヤマビヨリのもの。2026-12-04)。"""
import argparse
import sys
from pathlib import Path

from .common import data_dir, parse_now


def _nature_input(a, now):
    """生きものの興味の語があるときだけ、イキモノビヨリの資料を読む(段階 4。無い・失敗しても止めない)。それ以外は None(今までと同じ資料)。"""
    from . import brief, nature
    from .common import config, iso
    c = config()
    _, other, _ = brief.resolve_interests(a.interest, c)
    if not nature.keys_of(other):
        return None
    if a.ikimono_brief:
        return nature.load_sample(a.ikimono_brief, a.ikimono_wildflower_dir)
    org, _ = brief.resolve_origin(a.origin, c)
    return nature.fetch(a.question, iso(now), c, origin=org)      # 出発地が既定と違えば --origin で渡す(2026-12-01。提案 I4)


def _point_args(p):
    """登録外の場所(2026-12-04。docs/brief-fields.md「登録外の場所」)。座標は質問・会話の値か、答える AI が調べた値を出典つきで渡す(コードは推測しない)。"""
    p.add_argument("--point", help="登録外の場所「名前,緯度,経度[,標高m]」。ヤマビヨリに登録済みの山は名前だけでよい")
    p.add_argument("--point-source", help="緯度・経度の出典(URL など)。無ければ「会話で示された値」")
    p.add_argument("--point-elevation-source", help="標高の出典。無ければ緯度・経度の出典と同じ")


def _point_decision(a, base, now):
    """→ (場所, 何をするか, 読めない理由)。通信しない。"""
    import json
    from . import brief, livepoint as LP
    from .common import config
    from .shelf import shelf_dir
    c = config()
    org, _ = brief.resolve_origin(a.origin, c)
    m = json.loads((shelf_dir(base) / "yamabiyori" / "mountains.json").read_text(encoding="utf-8")) if (shelf_dir(base) / "yamabiyori" / "mountains.json").is_file() else {}
    ints, other, _ = brief.resolve_interests(a.interest, c)
    stars_only = not ints and any(k in brief.ST.INTERESTS for k in other)          # 夜空だけを聞かれた: 今回は取り直さない
    mlist = (m or {}).get("mountains") or []
    pt, why = LP.read_point(a.point, a.point_source, a.point_elevation_source, mlist, c)
    if why:
        return None, None, why
    names = LP.star_site_names(base)
    return pt, {"c": c, "org": org, "mountains": mlist, "stars": names, "stars_only": stars_only,
                "decision": LP.decide(pt, base, now, c, org, mlist, names, stars_only)}, None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -X utf8 -m concierge")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync", help="data ブランチを取り込んで手元の置き場に写す(失敗しても止めない)")
    p = sub.add_parser("status", help="棚の写しがいつ時点か・どの回か・何時間前か")
    p.add_argument("--now")
    p = sub.add_parser("brief", help="質問のための資料を作る")
    p.add_argument("--question", required=True)
    p.add_argument("--when", default="今週末")
    p.add_argument("--region", action="append")
    p.add_argument("--interest", action="append")
    p.add_argument("--origin")
    p.add_argument("--mountain", action="append")
    p.add_argument("--now")
    # 生きもの(段階 4): イキモノビヨリを呼ばずに、見本の資料(ask brief の JSON)と花暦の置き場(mNNN-M.json)を読む(テスト・試し用)
    p.add_argument("--ikimono-brief")
    p.add_argument("--ikimono-wildflower-dir")
    _point_args(p)
    p = sub.add_parser("point-notice", help="登録外の場所を取り直すときの予告の 1 行を出す(取り直さないときは何も出さない。通信しない)")
    _point_args(p)
    p.add_argument("--interest", action="append")
    p.add_argument("--origin")
    p.add_argument("--now")
    p = sub.add_parser("verify", help="下書きを資料と照らす")
    p.add_argument("draft")
    p.add_argument("--brief", required=True)
    p.add_argument("--now")
    p = sub.add_parser("map", help="答えですすめた場所の地図(1 つで完結した SVG)を作る(通信しない。docs/answer-map.md)")
    p.add_argument("--brief", required=True)
    p.add_argument("--ids", help="すすめた事実の id(「Y001,S003,E001」)。無ければ最後に verify を通った答えの id")
    p.add_argument("--out", help="書き出すファイル(無ければ標準出力)")
    p.add_argument("--html", action="store_true", help="動かせる地図(1 つで完結した HTML。段階・時間帯・夜の雲。2026-12-07 夜 第8部)")
    p.add_argument("--include-candidate-photos", action="store_true", help="見本だけ: まだ承認していない場所の写真も「[仮] 未承認の写真」と付けて出す(--html のとき)")
    a = ap.parse_args(argv)
    try:
        base = data_dir()
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    if a.cmd == "sync":
        from . import shelf
        r = shelf.sync(base, parse_now(None))
        print(r["message"])
        behind = shelf.behind_line()                 # 手元の main が origin/main より古いときだけ(2026-12-07 第5部)
        if behind:
            print(behind)
        return 0
    if a.cmd == "status":
        from . import status
        sys.stdout.write(status.render(base, parse_now(a.now)))
        return 0
    if a.cmd == "point-notice":
        from . import livepoint as LP
        now = parse_now(a.now)
        pt, x, why = _point_decision(a, base, now)
        if why:
            print(f"場所を読めませんでした: {why}", file=sys.stderr)
            return 2
        line = LP.notice(x["decision"], pt, x["c"])
        if line:
            print(line)
        return 0
    if a.cmd == "brief":
        from . import brief
        try:
            now = parse_now(a.now)
            point, mountains = None, a.mountain
            if a.point:
                from . import livepoint as LP
                pt, x, why = _point_decision(a, base, now)
                if why:
                    raise ValueError(why)
                act = x["decision"]["action"]
                if act == "shelf_mountain":                  # 76 座にある山: 取り直さず、今までどおり名指しの山として答える
                    mountains = list(mountains or []) + [pt["name"]]
                elif act == "shelf_stars":                   # 星の地点: 取り直さない(今までどおりの資料)
                    print(f"{pt['name']}は星の地点にあるため、取り直していません。", file=sys.stderr)
                else:
                    point = LP.prepare(pt, base, now, x["c"], x["org"], x["mountains"], x["stars"], x["stars_only"])
                    r = point["result"] or {}
                    if r.get("elapsed_s") is not None and not r.get("reused"):
                        print(f"取り直し: {r['elapsed_s']} 秒({r.get('problem') or '成功'})", file=sys.stderr)
            nature = _nature_input(a, now) if point is None else None
            doc = brief.build(question=a.question, when=a.when, region=a.region, interest=a.interest, origin=a.origin,
                              mountains=mountains, now=now, base=base, nature=nature, point=point)
        except ValueError as e:
            print(f"資料を作れませんでした: {e}", file=sys.stderr)
            return 2
        jp, mp = brief.save(doc, base)
        print(doc["id"])
        print(jp)
        print(mp)
        return 0
    if a.cmd == "verify":
        from . import verify
        try:
            text = Path(a.draft).read_text(encoding="utf-8")
        except OSError as e:
            print(f"下書きを読めませんでした: {e}", file=sys.stderr)
            return 2
        res = verify.run(text, a.brief, base, parse_now(a.now))
        if res["status"] == "NO_BRIEF":
            print(f"資料 {a.brief} がありません(brief を先に実行する)", file=sys.stderr)
            return 2
        if res["status"] == "OLD_BRIEF":
            print(f"資料 {a.brief} は前の形のもので、照らせません。資料を作り直してください(brief をもう一度実行する)", file=sys.stderr)
            return 2
        if res["status"] == "FAIL":
            sys.stderr.write(verify.report(res))
            return 1
        if res["status"] == "FALLBACK":
            sys.stderr.write(verify.report(res) + "3 回目も不合格のため、控えの文を出しました。\n")
        sys.stdout.write(res["text"])
        return 0
    if a.cmd == "map":
        from . import brief as B
        from . import map as MP
        b = B.load(a.brief, base)
        if b is None:
            print(f"資料 {a.brief} がありません(brief を先に実行する)", file=sys.stderr)
            return 2
        ids, why = MP.picks_for(a.brief, base, a.ids)
        if why:
            print(why, file=sys.stderr)
            return 2
        if a.html:                                          # 動かせる地図(2026-12-07 夜 第8部。docs/answer-map.md「動かせる地図」)
            from . import map_html as MH
            from .shelf import shelf_dir
            from . import place_photos as PP
            from .common import config
            photos = PP.fetch(b, ids, config(), candidates=a.include_candidate_photos)      # 場所の写真(イキモノビヨリの承認済みの写真。無ければ今までと同じ地図)
            html, info = MH.render_html(b, ids, shelf_dir=shelf_dir(base), photos=photos)
            if a.out:
                Path(a.out).write_text(html, encoding="utf-8", newline="\n")
                print(a.out)
            else:
                sys.stdout.write(html)
            if info["no_coord"]:
                print(f"地図に出せない場所(座標が無い): {'・'.join(info['no_coord'])}", file=sys.stderr)
            if MH._hc()["show_cloud"] and not info["cloud"]:      # 雲を出さない設定(既定。2026-12-08)のときは言わない
                print("雲の値(cloud_all)が棚に無いため、雲は出していません", file=sys.stderr)
            return 0
        svg, info = MP.render(b, ids, MP.load_land())
        if a.out:
            Path(a.out).write_text(svg, encoding="utf-8", newline="\n")
            print(a.out)
        else:
            sys.stdout.write(svg)
        for k, msg in (("none", "地図に出せない場所(座標が無い)"), ("odd", "紅葉・花・野鳥のどれでもない種類(花のマークにした)")):
            if info[k]:
                print(f"{msg}: {'・'.join(info[k])}", file=sys.stderr)
        if not info["background"]:
            print("陸地のデータが無い(または範囲の外)ため、背景なしの模式図にしました", file=sys.stderr)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
