"""
Kiểm thử đầu-cuối: chạy thật bộ ghi (thu_thap) và chương trình kiểm thử (kiem_thu)
với máy chủ NEO giả lập (tests/fake_neo.py). Không gọi API thật.
"""

import asyncio
import os
import sqlite3
import time as _time
from datetime import datetime, time
from pathlib import Path

from src.thu_thap.kiem_tra_neo import ProbeOptions, run_probe
from src.ket_noi.neo.config import VN_TZ, Settings
from src.thu_thap.collector import RunOptions, run_collector
from tests.fake_neo import ACCOUNT, HOSE, PASSWORD, TOKEN, USERNAME, VN30, FakeNeo

os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"


def settings(tmp: Path, mode="auto", vn30_s=0.5) -> Settings:
    return Settings(USERNAME, PASSWORD, "dev", "chrome", 50, tmp / "data", tmp / "logs",
                    vn30_seconds=vn30_s, hose_seconds=1, index_seconds=1, mode=mode)


def clock(start: datetime):
    t0 = _time.monotonic()
    return lambda: datetime.fromtimestamp(start.timestamp() + (_time.monotonic() - t0), VN_TZ)


def run_collect(tmp: Path, ws_mode: str, start: datetime, minutes: float, mode="auto", stop_at=time(15, 5)):
    fake = FakeNeo(ws_mode=ws_mode)
    fake.start_http()

    async def go():
        await fake.start_ws()
        try:
            return await run_collector(settings(tmp, mode), RunOptions(
                run_now=True, max_minutes=minutes, stop_at=stop_at, auth_url=fake.base + "/auth/token",
                api_base_url=fake.base + "/neo-api", ws_url=fake.ws_url, ws_probe_seconds=2, now=clock(start),
                report_dir=tmp / "bao_cao"))
        finally:
            await fake.stop_ws()

    path = asyncio.run(go())
    fake.stop_http()
    return Path(path), fake


TUE_10AM = datetime(2026, 11, 3, 10, 0, tzinfo=VN_TZ)


def q(path, sql):
    c = sqlite3.connect(path)
    try:
        return c.execute(sql).fetchall()
    finally:
        c.close()


def test_collector_rest_fallback_when_ws_silent(tmp_path):
    path, fake = run_collect(tmp_path, "silent", TUE_10AM, 0.3)
    assert path.name == "2026-11-03.sqlite"
    src = dict(q(path, "SELECT src, COUNT(DISTINCT symbol) FROM quote GROUP BY src"))
    assert src["rest_vn30"] == len(VN30) and src["rest_hose"] == len(HOSE) and "ws" not in src
    assert q(path, "SELECT COUNT(*) FROM quote WHERE src='rest_vn30'")[0][0] > len(VN30)   # nhiều lần chụp
    assert q(path, "SELECT COUNT(*) FROM idx")[0][0] > 0
    assert q(path, "SELECT COUNT(*) FROM session")[0][0] > 0
    modes = [d for (d,) in q(path, "SELECT detail FROM event WHERE kind='mode'")]
    assert modes and modes[0].startswith("REST")
    assert q(path, "SELECT COUNT(*) FROM quote WHERE bid_text1='ATO' AND bid_price1 IS NULL")[0][0] >= 1
    assert q(path, "SELECT COUNT(*) FROM quote WHERE ts NOT LIKE '%+07:00'")[0][0] == 0
    assert q(path, "SELECT SUM(avg_check=0) FROM quote")[0][0] == 0
    assert (tmp_path / "bao_cao" / "2026-11-03.md").exists()
    assert [k for (k,) in q(path, "SELECT kind FROM event ORDER BY id")][0] == "start"
    assert q(path, "SELECT kind FROM event ORDER BY id DESC LIMIT 1")[0][0] == "stop"
    assert all("/trading/orders" not in r for r in fake.requests)


def test_collector_uses_websocket_when_auth_works(tmp_path):
    path, fake = run_collect(tmp_path, "ok", TUE_10AM, 0.15)
    src = dict(q(path, "SELECT src, COUNT(*) FROM quote GROUP BY src"))
    assert src.get("ws", 0) > len(VN30)
    assert q(path, "SELECT COUNT(*) FROM quote WHERE src='ws' AND partial=1")[0][0] > 0
    modes = [d for (d,) in q(path, "SELECT detail FROM event WHERE kind='mode'")]
    assert "theo tài liệu" in modes[0]
    assert q(path, "SELECT COUNT(*) FROM idx WHERE src='ws_marketInfo'")[0][0] > 0


def test_collector_websocket_avro_sync_like_official_sdk(tmp_path):
    """Giao thức thật của stock-stream (NeoInvestSDK): đồng bộ lược đồ, dữ liệu nhị phân Avro."""
    path, _ = run_collect(tmp_path, "avro", TUE_10AM, 0.15)
    modes = [d for (d,) in q(path, "SELECT detail FROM event WHERE kind='mode'")]
    assert "Avro" in modes[0]
    src = dict(q(path, "SELECT src, COUNT(*) FROM quote GROUP BY src"))
    assert src.get("ws", 0) > len(VN30)
    assert q(path, "SELECT COUNT(*) FROM idx WHERE src='ws_marketInfo'")[0][0] > 0
    assert q(path, "SELECT COUNT(*) FROM quote WHERE src='ws' AND last_price IS NOT NULL")[0][0] > 0


def test_collector_ws_with_headers_fallback(tmp_path):
    path, _ = run_collect(tmp_path, "headers", TUE_10AM, 0.35)
    modes = [d for (d,) in q(path, "SELECT detail FROM event WHERE kind='mode'")]
    assert "kèm header" in modes[0]
    assert dict(q(path, "SELECT src, COUNT(*) FROM quote GROUP BY src")).get("ws", 0) > 0


def test_collector_stops_without_neo_end_of_day_snapshot(tmp_path):
    """Cuối ngày không chụp ảnh NEO nữa: số liệu cuối ngày lấy từ SSI. Bộ ghi vẫn dừng đúng giờ."""
    start = datetime(2026, 11, 3, 15, 0, 57, tzinfo=VN_TZ)
    path, _ = run_collect(tmp_path, "silent", start, 1, mode="rest", stop_at=time(15, 1, 8))
    assert q(path, "SELECT COUNT(*) FROM quote WHERE src='eod'")[0][0] == 0
    assert q(path, "SELECT COUNT(*) FROM event WHERE kind='stop'")[0][0] == 1


def test_collector_after_hours_does_nothing(tmp_path):
    fake = FakeNeo(ws_mode="silent")
    fake.start_http()
    path = asyncio.run(run_collector(settings(tmp_path), RunOptions(
        auth_url=fake.base + "/auth/token", api_base_url=fake.base + "/neo-api", ws_url=fake.ws_url,
        now=clock(datetime(2026, 11, 7, 20, 0, tzinfo=VN_TZ)))))   # thứ Bảy 20h
    fake.stop_http()
    assert path is None and not list(tmp_path.glob("*.sqlite"))


def _probe(tmp_path, ws_mode="ok", rest_401=False):
    fake = FakeNeo(ws_mode=ws_mode, rest_401=rest_401)
    fake.start_http()

    async def go():
        await fake.start_ws()
        try:
            return await run_probe(settings(tmp_path), ProbeOptions(
                poll_seconds=3, ws_listen_seconds=2, check_ip=False, auth_url=fake.base + "/auth/token",
                api_base_url=fake.base + "/neo-api", ws_url=fake.ws_url, ws_doc_url=fake.ws_url,
                ws_auth_wait=2, out_dir=tmp_path / "kq"))
        finally:
            await fake.stop_ws()

    md = asyncio.run(go())
    fake.stop_http()
    return Path(md).read_text(encoding="utf-8"), Path(md)


def test_probe_report_content_and_no_secrets(tmp_path):
    text, md = _probe(tmp_path, "ok")
    assert "[OK] Đăng nhập thành công" in text and "28800" in text
    assert "Gọi 11 mã: bị từ chối, mã NEOINP000021" in text
    assert f"Toàn HOSE lấy được {len(HOSE) + 2} mã" in text
    assert "`bidPrice1`" in text and "`foreignRoom`" in text
    assert "WebSocket XÁC THỰC ĐƯỢC với: 1. Theo tài liệu" in text
    assert "Bắt tay: HTTP 101" in text
    assert "1 tiểu khoản cơ sở" in text
    samples = (md.parent / md.name.replace("bao_cao", "mau_du_lieu").replace(".md", ".json")).read_text(encoding="utf-8")
    for secret in (TOKEN, PASSWORD, USERNAME, ACCOUNT, "NGUYEN VAN A"):
        assert secret not in text, secret
        assert secret not in samples, secret


def test_probe_reports_ws_silent_and_401(tmp_path):
    text, _ = _probe(tmp_path, "silent")
    assert "WebSocket KHÔNG xác thực được với cả 6 cách" in text
    assert "[KHÔNG] 5. Code mẫu tài liệu (websocket-client)" in text   # code mẫu đã thực sự được chạy
    text401, _ = _probe(tmp_path, "silent", rest_401=True)
    assert "IP hiện tại có thể chưa được đăng ký" in text401


def test_probe_finds_origin_requirement(tmp_path):
    """Máy chủ chỉ trả lời khi có Origin (như code mẫu websocket-client): chương trình kiểm thử phải chỉ ra được."""
    text, _ = _probe(tmp_path, "origin")
    assert "[KHÔNG] 1. Theo tài liệu (dạng mục 6.1)" in text
    assert "[OK] 3. Thêm Origin như code mẫu" in text
    assert "XÁC THỰC ĐƯỢC với: 3. Thêm Origin như code mẫu" in text


def test_collector_uses_origin_variant(tmp_path):
    path, _ = run_collect(tmp_path, "origin", TUE_10AM, 0.25)
    modes = [d for (d,) in q(path, "SELECT detail FROM event WHERE kind='mode'")]
    assert "Origin như code mẫu" in modes[0]
    assert dict(q(path, "SELECT src, COUNT(*) FROM quote GROUP BY src")).get("ws", 0) > 0
