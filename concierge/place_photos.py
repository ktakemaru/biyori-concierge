"""地図(動かせる地図)のカードに出す場所の写真(2026-12-17 本人の決定)。

写真は、イキモノビヨリの `guide place-photos`(通信しない。リポジトリに載った承認済みの写真 → その PC のキャッシュの順に読む)から受け取る。
ここから Wikimedia・iNaturalist へ直接は通信しない。イキモノビヨリが無い・古い版(この入口が無い)・返事の形が違うときは、写真なし(エラーにしない)。"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from . import nature as NT

SCHEMA = "ikimono-place-photo-cards/1"
DATA_URI_RE = re.compile(r"data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}")


def argv(py, refs, candidates=False):
    out = [py, "-X", "utf8", "-m", "ikimonobiyori.guide", "place-photos"]
    for ref, name in refs:
        out += ["--place", f"{ref}|{name}" if ref else name]
    return out + (["--include-candidate-photos"] if candidates else []) + ["--json"]


def _photo(x):
    """返事の写真 1 枚の形を確かめる。違えば None。"""
    if not isinstance(x, dict) or not all(isinstance(x.get(k), str) and x[k] for k in ("data_uri", "author", "license", "page")):
        return None
    u = urlsplit(x["page"])
    if u.scheme != "https" or u.hostname != "commons.wikimedia.org" or not DATA_URI_RE.fullmatch(x["data_uri"]):
        return None
    return {k: x[k] for k in ("data_uri", "author", "license", "page")} | {"mark": x["mark"] if isinstance(x.get("mark"), str) else None}


def parse(doc):
    """→ {場所の ID か名前: [写真]}。"""
    out = {}
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        return out
    for c in doc.get("cards") or []:
        if isinstance(c, dict) and (ph := _photo(c.get("photo"))) and (c.get("ref") or c.get("name")):
            out.setdefault(c.get("ref") or c["name"], []).append(ph)
    return out


def refs_of(brief, ids):
    """答えですすめた生きものの名所 [(場所の ID か None, 名前)](山・星の地点は、今は写真なし)。"""
    E = {f["id"]: f for f in (brief.get("nature") or {}).get("facts") or []}
    return list(dict.fromkeys((E[i].get("place_id"), E[i]["name"]) for i in ids or [] if i in E))


def fetch(brief, ids, c, candidates=False, run=None):
    """→ {場所の ID か名前: [写真]}。読めなければ空。"""
    pc = c["concierge"]["map"]["html"]["photos"]
    refs = refs_of(brief, ids)[: pc["max_places"]]
    path = Path(((c.get("ikimonobiyori") or {}).get("path")) or "C:/ikimonobiyori")
    under_test = os.environ.get("BIYORI_UNDER_TEST") == "1" or os.environ.get("BIYORI_CONCIERGE_TEST_CLOCK") == "1"     # livepoint._under_test と同じ(2026-12-18)
    if not refs or not (path / "ikimonobiyori").is_dir() or (run is None and under_test):
        return {}
    try:
        r = (run or NT._run)(argv(sys.executable, refs, candidates), path, pc["timeout_s"])
        return parse(json.loads(r.stdout)) if r.returncode == 0 else {}
    except (subprocess.TimeoutExpired, OSError, ValueError, TypeError):
        return {}
