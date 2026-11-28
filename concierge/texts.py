"""決まった文の部品(status・brief・控えの文で共通)。値は棚から、言い方はここだけで決める。"""
from .common import JST, md_label, parse_iso, jst_time_label

SLOT_JA = {"morning": "朝", "evening": "夕"}
MODEL_JA = {"jma_msm": "気象庁 MSM", "ecmwf_ifs025": "ECMWF"}


def init_label(init):
    """'2026-11-21T15:00:00Z' → 「11月22日(日) 0時」(日本時間)。読めなければ None。"""
    t = parse_iso(init)
    if t is None:
        return None
    t = t.astimezone(JST)
    return f"{md_label(t.date())} {t.hour}時"


def runs_text(model_runs):
    """→ 「気象庁 MSM は 11月22日(日) 0時の回、ECMWF は 11月21日(土) 21時の回」。分からないものは「不明」。"""
    parts = []
    for key, ja in MODEL_JA.items():
        lab = init_label(((model_runs or {}).get(key) or {}).get("init"))
        parts.append(f"{ja} は {lab}の回" if lab else f"{ja} の回は不明")
    return "、".join(parts)


def data_time_label(entry):
    t = parse_iso((entry or {}).get("data_time"))
    return None if t is None else jst_time_label(t)


def coverage_counts(entry):
    c = (entry or {}).get("coverage") or {}
    total, fetched, pool = c.get("total_mountains"), c.get("fetched"), c.get("pool_size")
    return total, pool, fetched


def age_say(age):
    """予報の古さ(時間)→ 「約12時間前」(切り捨て。古い予報の文の「N 時間前」と同じ数え方)。1 時間に満たなければ「1時間以内」。分からなければ None。"""
    if age is None:
        return None
    n = int(age)
    return "1時間以内" if n < 1 else f"約{n}時間前"


def time_with_age(entry, age):
    """→ 「11月28日(土) 11:12 時点(約12時間前)」。古さが分からなければ「11月28日(土) 11:12 時点」。"""
    a = age_say(age)
    return f"{data_time_label(entry)} 時点" + (f"({a})" if a else "")


RUNS_MARK = "のもとにしたモデルの回は、"


def runs_line(head, model_runs):
    """予報のもとにしたモデルの回の文(答えの末尾、出典の前に置く)。"""
    if not any(init_label(((model_runs or {}).get(k) or {}).get("init")) for k in MODEL_JA):
        return f"{head}{RUNS_MARK}記録にありません。"
    return f"{head}{RUNS_MARK}{runs_text(model_runs)}です。"
