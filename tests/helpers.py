"""テストの共通部品。import すると nonet(ソケット禁止)も有効になる。"""
import importlib.util
import io
import os
import shutil
import sys
import tempfile
from contextlib import redirect_stderr
from pathlib import Path

import nonet  # noqa: F401  (ソケット禁止)

os.environ["BIYORI_CONCIERGE_TEST_CLOCK"] = "1"     # 2026-12-03: 資料の generator を、git を呼ばず generated_at = now にする(concierge/brief.py の _test_clock)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
FIX = ROOT / "tests" / "fixtures"
FAKE_YAMA = FIX / "yamabiyori"
HOOK_PATH = ROOT / "collect" / "measure" / "sitecustomize.py"
NET_SCRIPT = FIX / "net_probe.py"


def tmpdir(test, prefix="biyori-c-"):
    d = Path(tempfile.mkdtemp(prefix=prefix))
    test.addCleanup(shutil.rmtree, d, True)
    return d


def load_hook(**env):
    """計測フックを、フックを有効にせずに(BIYORI_REQ_LOG なし)モジュールとして読む。env は読み込み時だけ設定する。"""
    keep = {k: os.environ.pop(k, None) for k in list(os.environ) if k.startswith("BIYORI_")}
    os.environ.update(env)
    err = io.StringIO()
    try:
        spec = importlib.util.spec_from_file_location("biyori_hook_under_test", HOOK_PATH)
        m = importlib.util.module_from_spec(spec)
        with redirect_stderr(err):
            spec.loader.exec_module(m)
    finally:
        for k in env:
            os.environ.pop(k, None)
        for k, v in keep.items():
            if v is not None:
                os.environ[k] = v
    return m, err.getvalue()


class Stopped(Exception):
    pass


# 出発地が横浜だったころ(2026-12-14 より前)に作った例の前提を固定する(本人の決定 2026-12-14 で既定は東京 = 東京駅)。
# 距離・近い順・「横浜から」の文・答えの見本(docs/answer-voice.md など)が横浜からの値なので、そのテストのファイルでは
# config.local.yaml で出発地を横浜に上書きした形にする(期待値は変えない)。setUpModule / tearDownModule で使う。
YOKOHAMA = {"name": "横浜", "lat": 35.466, "lon": 139.622}
_pins = []


def pin_origin_yokohama():
    from unittest import mock
    p = mock.patch("concierge.common._local_config", lambda: {"origin": {"default": dict(YOKOHAMA)}})
    p.start()
    _pins.append(p)


def unpin_origin():
    while _pins:
        _pins.pop().stop()

