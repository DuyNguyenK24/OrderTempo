"""Kiểm thử lớp SSI: client chỉ đọc, kho lịch sử, tải tăng dần, luồng khớp lệnh có chiều chủ động."""

import asyncio

import pandas as pd
import sqlite3
from datetime import date, datetime

import httpx
import pytest

from src.du_lieu import lich_su as LS
from src.du_lieu.store import DayStore
from src.ket_noi.neo.config import VN_TZ
from src.ket_noi.ssi.config import SSISettings
from src.ket_noi.ssi.rest import SSIAuthError, SSIClient
from src.ket_noi.ssi.stream import TradeStream
from src.thu_thap.tai_lich_su import cap_nhat
from tests.fake_ssi import FakeSSI, chay_luong

HOM_NAY = date(2026, 11, 4)
S = SSISettings(api_key="k", api_secret="s", rps=20, stream="auto")


def _client(fake: FakeSSI) -> tuple[SSIClient, httpx.AsyncClient]:
    http = httpx.AsyncClient(transport=fake.transport())
    return SSIClient(S, http, "https://ssi.gia"), http


def test_chi_doc_chan_duong_dan_giao_dich():
    for p in ("/api/v3/trading/order", "/api/v3/trading/fco/order", "/api/v3/account/info",
              "/api/v3/data/../trading/order", "/API/V3/TRADING/ORDER/BATCH"):
        with pytest.raises(PermissionError):
            SSIClient.kiem_tra_duong_dan(p)
    SSIClient.kiem_tra_duong_dan("/api/v3/data/ohlc")
    import inspect
    from src.ket_noi.ssi import rest
    src = inspect.getsource(rest)
    assert ".put(" not in src and ".delete(" not in src and '"otp"' not in src


def test_thieu_khoa():
    with pytest.raises(SSIAuthError):
        SSIClient(SSISettings("", "", 8, "auto"), httpx.AsyncClient())


def test_phan_trang_va_204():
    async def run():
        fake = FakeSSI(HOM_NAY, page_cap=300)
        c, http = _client(fake)
        rows = await c.ohlc("FPT", "2026/11/02 00:00:00", "2026/11/04 23:59:59", "1m")
        assert len(rows) == 3 * 226                       # 226 nến mỗi ngày: đủ, không bị cắt ở 300/trang
        assert await c.ohlc("FPT", "2026/11/07 00:00:00", "2026/11/08 23:59:59", "1m") == []   # cuối tuần -> 204
        assert fake.logins == 1 and c.rate_limit.get("limit") == "20"
        await http.aclose()
    asyncio.run(run())


def test_tai_lan_dau_roi_tang_dan(tmp_path, monkeypatch):
    from src import cau_hinh as CH
    goc = CH.thong_so()
    monkeypatch.setattr(CH, "thong_so", lambda: {**goc, "lich_su": {"lan_dau_ngay": 20, "so_nam_nen_ngay": 1,
                                                                     "chi_so": ["VN30"], "cua_so_phut_ngay": 7}})

    async def run(ngay):
        fake = FakeSSI(ngay)
        c, http = _client(fake)
        kho = LS.KhoLichSu(tmp_path)
        kq = await cap_nhat(c, kho, hom_nay=ngay, in_ra=lambda s: None)
        kho.dong()
        await http.aclose()
        return kq, fake

    kq, fake = asyncio.run(run(HOM_NAY))
    assert not kq.loi, kq.loi
    assert all(not x.split()[1].startswith("/api/v3/trading") for x in fake.calls)
    d = LS.nen_phut("FPT", thu_muc=tmp_path)
    assert d["ngay"].nunique() == 15 and len(d) == 15 * 226
    assert d["ts"].iloc[0].endswith("09:15") and d["ts"].is_monotonic_increasing
    nm = LS.ngay_ma(thu_muc=tmp_path)
    assert set(nm["symbol"]) == {"ACB", "FPT", "HPG", "VCB", "AAA", "BBB"}       # chỉ cổ phiếu, bỏ ETF/CW
    assert nm["gt_khop"].notna().all() and nm["ngay"].str.match(r"\d{4}-\d{2}-\d{2}").all()
    cs = LS.ngay_chi_so("VN30", thu_muc=tmp_path)
    assert len(cs) == 15 and cs["td_gt_mua"].iloc[0] == 4e10
    assert LS.tran_san("FPT", "2026-11-04", thu_muc=tmp_path)["tran"] > 0
    assert len(LS.su_kien("FPT", thu_muc=tmp_path)) >= 1
    assert LS.dm_ma(thu_muc=tmp_path)["nganh"].notna().any()
    assert set(LS.do_phu(thu_muc=tmp_path)["bang"]) >= {"nen_phut", "ngay_ma", "ngay_chi_so"}

    # Lần sau (2 ngày giao dịch sau): chỉ tải phần thiếu, tính từ ngày cuối đã có
    kq2, fake2 = asyncio.run(run(date(2026, 11, 6)))
    assert not kq2.loi
    d2 = LS.nen_phut("FPT", thu_muc=tmp_path)
    assert d2["ngay"].nunique() == 17
    goi_phut = [x for x in fake2.calls if x.endswith("/ohlc")]
    assert len(goi_phut) < len([x for x in fake.calls if x.endswith("/ohlc")])


def test_luong_khop_lenh_co_chieu(tmp_path):
    async def run():
        server, url, nhan = await chay_luong("ok", so_tin=12)
        store = DayStore(tmp_path, HOM_NAY)

        async def tok():
            return "tok-gia"

        st = TradeStream(tok, ["trade.ACB-FPT-HPG-VCB"], lambda k, d, t: store.add_trade("ssi", d, t), url=url)
        task = asyncio.create_task(st.run())
        for _ in range(100):
            await asyncio.sleep(0.05)
            if store.stats["trade"] >= 12:
                break
        st.stop()
        await asyncio.wait_for(task, 5)
        server.close()
        store.close()
        return nhan, st

    nhan, st = asyncio.run(run())
    assert nhan[0] == {"method": "SUBSCRIBE", "channel": "DATA", "topics": ["trade.ACB-FPT-HPG-VCB"]}
    assert any(m.get("method") == "PONG" for m in nhan[1:])
    rows = sqlite3.connect(tmp_path / "2026-11-04.sqlite").execute("SELECT symbol, price, side FROM trade").fetchall()
    assert len(rows) == 12 and {r[2] for r in rows} == {"B", "S"} and st.ever_data


def test_luong_bi_tu_choi_vi_otp():
    async def run():
        server, url, _ = await chay_luong("otp")

        async def tok():
            return "tok-gia"

        st = TradeStream(tok, ["trade.vn30"], lambda *a: None, url=url)
        await asyncio.wait_for(st.run(), 10)
        server.close()
        return st

    st = asyncio.run(run())
    assert st.rejected and "401016" in st.rejected


def test_doi_dinh_dang():
    assert LS.parse_ngay("04/11/2026") == "2026-11-04" == LS.parse_ngay("2026/11/04")
    assert LS.parse_phut("2026/11/04 14:45:00") == "2026-11-04 14:45"
    assert LS.so("1,234.5") == 1234.5 and LS.so("") is None
    assert LS.la_co_phieu("FPT") and not LS.la_co_phieu("E1VFVN30") and not LS.la_co_phieu("CTCB2501")
    assert LS.la_co_phieu("HT1") and LS.la_co_phieu("NT2") and not LS.la_co_phieu("1AB")   # mã có chữ số vẫn là cổ phiếu
    assert datetime.now(VN_TZ)


def test_giao_dien_tu_khoi_dong_tai_lich_su(tmp_path, monkeypatch):
    """Mở trang: lịch sử SSI cũ -> tự chạy tai_lich_su ở nền; đang có tiến trình chạy hoặc dữ liệu giả lập -> không."""
    from src.giao_dien.thanh_phan import tu_dong as TD
    from src.ket_noi.ssi import config as SC
    from src.thu_thap import khoa as K
    monkeypatch.setenv("NEO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(TD, "load_ssi_settings", lambda: SC.SSISettings("k", "s", 8, "auto"))
    monkeypatch.setattr(TD, "_co_neo", lambda: False)
    goi = []
    monkeypatch.setattr(TD, "_chay_nen", lambda ten, lenh: goi.append(ten))
    TD._lan_thu().clear()
    TD.khoi_dong()
    assert goi[:1] == ["tai_lich_su"]                   # chưa có lịch sử -> tải (trong giờ: kèm bộ ghi trực tiếp SSI)
    goi.clear()
    K.danh_dau(tmp_path, "tai_lich_su")
    TD.khoi_dong()
    assert "tai_lich_su" not in goi                     # đang tải -> không chạy thêm
    K.bo(tmp_path, "tai_lich_su")
    (tmp_path / "DU_LIEU_GIA_LAP.txt").write_text("x")
    goi.clear()
    TD.khoi_dong()
    assert goi == []                                    # thư mục giả lập -> không bao giờ gọi API


def test_bo_thu_thap_khong_chay_trung(tmp_path):
    from src.thu_thap import khoa as K
    from tests.test_e2e import TUE_10AM, run_collect
    K.danh_dau(tmp_path / "data", "thu_thap")
    import pytest
    with pytest.raises(TypeError):                      # run_collect trả None -> Path(None) lỗi: bộ thu thập đã từ chối chạy
        run_collect(tmp_path, "silent", TUE_10AM, 0.05)
    assert not list((tmp_path / "data").glob("*.sqlite"))


def test_nen_ngay_chi_so_du_phong_qua_tong_hop(tmp_path, monkeypatch):
    """API nến không nhận mã chỉ số -> nến ngày VN30 lấy từ securitiesSummary?index=."""
    from src import cau_hinh as CH
    goc = CH.thong_so()
    monkeypatch.setattr(CH, "thong_so", lambda: {**goc, "lich_su": {"lan_dau_ngay": 10, "so_nam_nen_ngay": 1,
                                                                     "chi_so": ["VN30"], "cua_so_phut_ngay": 7}})

    async def run():
        fake = FakeSSI(HOM_NAY, chi_so_khong_co_nen=True)
        c, http = _client(fake)
        kho = LS.KhoLichSu(tmp_path)
        kq = await cap_nhat(c, kho, hom_nay=HOM_NAY, chi={"nen_ngay"}, in_ra=lambda s: None)
        kho.dong()
        await http.aclose()
        return kq
    asyncio.run(run())
    d = LS.nen_ngay("VN30", thu_muc=tmp_path)
    assert len(d) > 200 and (d["h"] >= d["l"]).all()


def test_lay_nhanh_nen_phut_hom_nay(tmp_path):
    """--hom-nay: chỉ nến 1 phút của hôm nay, không đánh dấu đã tải để lần bù lịch sử sau không bỏ sót ngày."""
    async def run():
        fake = FakeSSI(HOM_NAY)
        c, http = _client(fake)
        kho = LS.KhoLichSu(tmp_path)
        kq = await cap_nhat(c, kho, hom_nay=HOM_NAY, in_ra=lambda s: None, chi_hom_nay=True)
        kho.dong()
        await http.aclose()
        return kq, fake
    kq, fake = asyncio.run(run())
    assert not kq.loi and kq.so_dong["nen_phut_hom_nay"] > 0
    d = LS.nen_phut("FPT", thu_muc=tmp_path)
    assert set(d["ngay"]) == {"2026-11-04"} and len(d) == 226
    assert not len(LS.do_phu(thu_muc=tmp_path))
    assert not any(x.endswith("/securitiesSummary") for x in fake.calls)


def test_nen_ngay_du_phong_tu_tong_hop_ngay(du_lieu_nho):
    """Mã ngoài rổ tải nến ngày (vd. BID khi rổ SSI thiếu) vẫn có nến ngày dựng từ tổng hợp ngày toàn HOSE."""
    import sqlite3
    from src.du_lieu import lich_su as LS
    c = sqlite3.connect(LS.duong_dan())
    co_nen = {r[0] for r in c.execute("SELECT DISTINCT symbol FROM nen_ngay")}
    ngoai = [r[0] for r in c.execute("SELECT DISTINCT symbol FROM ngay_ma") if r[0] not in co_nen]
    c.close()
    assert ngoai, "dữ liệu mẫu cần có mã chỉ có tổng hợp ngày"
    d = LS.nen_ngay(ngoai[0], so_ngay=30)
    assert len(d) and list(d.columns) == ["ngay", "o", "h", "l", "c", "v"] and (d["c"] > 0).all()


def test_tai_rieng_mot_ma_theo_yeu_cau(tmp_path):
    """Giao diện mở một mã chưa có lịch sử: tải riêng mã đó (nến ngày + nến 1 phút 30 ngày), chỉ GET."""
    from src.thu_thap.tai_lich_su import tai_ma

    async def run():
        fake = FakeSSI(HOM_NAY, nen_ngay_toi_da=200)        # SSI từ chối khoảng ngày dài: phải tự chia nhỏ
        c, http = _client(fake)
        kho = LS.KhoLichSu(tmp_path)
        kq = await tai_ma(c, kho, ["AAA"], hom_nay=HOM_NAY, in_ra=lambda s: None)
        kho.dong()
        await http.aclose()
        return kq, fake

    kq, fake = asyncio.run(run())
    assert not kq.loi, kq.loi
    assert all(not x.split()[1].startswith("/api/v3/trading") for x in fake.calls)
    assert len(LS.nen_ngay("AAA", so_ngay=2000, thu_muc=tmp_path)) > 700      # đủ 3 năm dù từng lần chỉ được 200 ngày
    assert len(LS.nen_phut("AAA", thu_muc=tmp_path)) > 0


def test_bo_ghi_truc_tiep_ssi(tmp_path, monkeypatch):
    """Không có NEO: bộ ghi SSI nhận quote/trade/room/chỉ số/phiên qua luồng v3 và ghi file ngày CÙNG định dạng NEO,
    nên bảng giá, sàn mô phỏng đọc được như phiên NEO; file được nhận là nguồn SSI."""
    import json

    from websockets.asyncio.server import serve

    from src.du_lieu import reader as R
    from src.thu_thap import thu_ssi as T
    nhan: list = []

    async def handler(ws):
        nhan.append(json.loads(await ws.recv()))
        tin = [("indexsummary.VNINDEX", {"s": "VNINDEX", "b": "HOSE", "ss": "ATO", "t": "2026/11/04 09:15:03",
                                         "v": "1733.74", "c": "-3.15", "adv": "120", "dec": "180", "nc": "60",
                                         "tmq": "490000", "tmv": "12000000000"})] \
            if any(t.startswith("indexsummary") for t in nhan[-1]["topics"]) else [("market.flag", {"b": "HOSE", "t": "09:15:00", "f": "LO"}),
               ("quote.FPT", {"s": "FPT", "t": "09:15:01", "bids": [[29950, 1000], [29900, 500], [29850, 200]],
                              "asks": [[30000, 800], [30050, 300], [30100, 100]]}),
               ("trade.FPT", {"s": "FPT", "t": "09:15:02", "p": "30000", "q": "100", "si": "B", "v": "1100",
                              "a": "29990", "o": "29950", "h": "30000", "l": "29900"}),
               ("room.FPT", {"s": "FPT", "t": "09:15:02", "tr": "1000", "cr": "400", "bq": "50", "bv": "1500000",
                             "sq": "0", "sv": "0"}),
               ("quote.AAA", {"s": "AAA", "t": "09:15:03", "bids": [[9990, 100]], "asks": [[10000, 100]]}),
               ("quote.E1VFVN30", {"s": "E1VFVN30", "bids": [[1, 1]], "asks": [[2, 2]]}),     # ETF: bỏ
               # khung chỉ số thật (09/11/2026): chỉ có "v" = tổng KL khớp lũy kế, không có điểm
               ("trade.index.VN30", {"s": "VN30", "t": "09:15:03", "v": "330200541"})]
        for topic, d in tin:
            await ws.send(json.dumps({"topic": topic, "data": d}))
        try:
            async for _ in ws:
                pass
        except Exception:  # noqa: BLE001
            pass

    gio = datetime(2026, 11, 4, 9, 15, 30, tzinfo=VN_TZ)
    fake = FakeSSI(HOM_NAY)

    async def run():
        server = await serve(handler, "127.0.0.1", 0)
        url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        monkeypatch.setattr(T, "load_ssi_settings", lambda: S)
        monkeypatch.setattr(T, "make_http", lambda: httpx.AsyncClient(transport=fake.transport()))
        monkeypatch.setattr(T.LS, "ngay_chi_so", lambda cs, **k: pd.DataFrame({"gia_tri": [1846.39 if cs == "VN30"
                                                                                           else 1725.36]}))
        monkeypatch.setattr(T.LS, "dm_ma", lambda: pd.DataFrame({"symbol": ["FPT"], "kl_niem_yet": [1.5e9]}))
        p = await T.chay_ssi(tmp_path, run_now=True, max_minutes=0.08, api_url="https://ssi.gia",
                             stream_url=url, now=lambda: gio, report_dir=tmp_path / "bc")
        server.close()
        return p

    p = asyncio.run(run())
    assert T.tim_khoa_diem({"s": "VN30", "v": 330200541, "iv": "1830.5"}, 1846.39) == "iv"
    assert T.tim_khoa_diem({"s": "VN30", "v": 330200541}, 1846.39) is None
    chinh = next(x for x in nhan if "quote.HOSE@*" in x["topics"])
    assert set(chinh["topics"]) >= {"quote.HOSE@*", "trade.HOSE@*", "trade.index.VN30", "market.flag"}
    assert any("indexsummary.VNINDEX" in x["topics"] for x in nhan)                     # luồng tổng hợp chỉ số riêng
    assert not any("order" in t or "portfolio" in t for x in nhan for t in x["topics"])   # chỉ dữ liệu thị trường
    c = R.mo(HOM_NAY, tmp_path)
    q = R.doc_quote(c)
    fpt = q[q["symbol"] == "FPT"].iloc[-1]
    assert (fpt["bid_price1"], fpt["ask_price1"], fpt["last_price"], fpt["total_vol"]) == (29950, 30000, 30000, 1100)
    assert c.execute("SELECT f_buy_vol, session FROM quote WHERE symbol='FPT' ORDER BY id DESC").fetchone() == (50, "LO")
    assert R.nguon_cua_ma(c)["FPT"] == "ssi_vn30" and R.nguon_cua_ma(c)["AAA"] == "ssi_hose"
    assert "E1VFVN30" not in set(q["symbol"]) and "FPT" in R.ma_vn30(c)
    assert c.execute("SELECT side FROM trade WHERE symbol='FPT'").fetchone()[0] == "B"
    # điểm ước tính theo vốn hóa (FPT tham chiếu fake -> giá khớp 30.000), KL = số máy chủ gửi, không ghi KL vào ô điểm
    v, kl, src = c.execute("SELECT value, total_vol, src FROM idx WHERE index_code='VN30' AND total_vol=330200541"
                           ).fetchone()
    tc_fpt = c.execute("SELECT ref_price FROM static WHERE symbol='FPT' AND ref_price IS NOT NULL").fetchone()[0]
    assert src == "ssi_uoc" and abs(v - 1846.39 * 30000 / tc_fpt) < 0.01
    # indexsummary: điểm (cả điểm dự kiến ATO) và độ rộng do sàn tính, không phải ước tính
    assert c.execute("SELECT value, advances, declines, src FROM idx WHERE index_code='VNINDEX' AND value=1733.74"
                     ).fetchone() == (1733.74, 120, 180, "ssi_index")
    assert R.ts_moi_nhat(c) is not None
    c.close()
    assert R.nguon_file(HOM_NAY, tmp_path) == "SSI" and p and (tmp_path / "bc").exists()


def test_chon_nguon_truc_tiep(tmp_path, monkeypatch):
    """thu_thap.py: có tài khoản NEO -> NEO; NEO từ chối -> SSI; không có tài khoản NEO -> SSI; --nguon neo thì không đổi."""
    from dataclasses import replace

    import thu_thap as TT
    from src.ket_noi.neo.config import load_settings
    from src.thu_thap import thu_ssi
    from src.thu_thap.collector import RunOptions
    goi = []

    async def ssi(*a, **k):
        goi.append("ssi")
        return tmp_path / "ssi"

    async def neo_tu_choi(*a, **k):
        goi.append("neo")
        raise SystemExit("Đăng nhập thất bại (HTTP 401)")

    monkeypatch.setattr(thu_ssi, "chay_ssi", ssi)
    monkeypatch.setattr(TT, "run_collector", neo_tu_choi)
    s = replace(load_settings(require_login=False), username="u", password="p", data_dir=tmp_path)
    assert asyncio.run(TT._chay(s, RunOptions(), "tu_dong")) == tmp_path / "ssi" and goi == ["neo", "ssi"]
    goi.clear()
    assert asyncio.run(TT._chay(replace(s, username=""), RunOptions(), "tu_dong")) and goi == ["ssi"]
    with pytest.raises(SystemExit):
        asyncio.run(TT._chay(s, RunOptions(), "neo"))


def test_giao_dien_tu_bat_bo_ghi_khong_can_neo(tmp_path, monkeypatch):
    """Trong giờ giao dịch, máy chỉ có khóa SSI (không tài khoản NEO, không ai đăng nhập): vẫn tự bật bộ ghi trực tiếp."""
    from src.giao_dien.thanh_phan import tu_dong as TD
    from src.ket_noi.ssi import config as SC
    monkeypatch.setenv("NEO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(TD, "load_ssi_settings", lambda: SC.SSISettings("k", "s", 8, "auto"))
    monkeypatch.setattr(TD, "_co_neo", lambda: False)
    monkeypatch.setattr(TD.LS, "ngay_moi_nhat", lambda: date(2026, 11, 6))
    monkeypatch.setattr(TD, "datetime", type("D", (), {"now": staticmethod(
        lambda tz=None: datetime(2026, 11, 9, 10, 0, tzinfo=VN_TZ))}))
    goi = []
    monkeypatch.setattr(TD, "_chay_nen", lambda ten, lenh: goi.append(ten))
    TD._lan_thu().clear()
    TD.khoi_dong()
    assert "thu_thap" in goi


def test_sua_file_ngay_ssi_ban_dau(tmp_path, monkeypatch):
    """File ngày của bộ ghi SSI bản đầu (09/11/2026): thiếu tham chiếu và ghi KL vào ô điểm chỉ số -> sửa từ lịch sử."""
    from src.thu_thap.thu_ssi import sua_file_ngay
    monkeypatch.setenv("NEO_DATA_DIR", str(tmp_path))
    kho = LS.KhoLichSu(tmp_path)
    kho.ghi("tran_san", [("AAA", "2026-11-09", "HOSE", 10700, 9300, 10000), ("BBB", "2026-11-09", "HOSE", 21400, 18600,
                                                                               20000)])
    kho.ghi("ngay_chi_so", [("VNINDEX", "2026-11-06", 1000.0) + (None,) * 19])
    kho.ghi("dm_ma", [("AAA", "HOSE", "A", None, 1e6, None, ""), ("BBB", "HOSE", "B", None, 1e6, None, "")])
    kho.dong()
    st_ = DayStore(tmp_path, date(2026, 11, 9))
    t = datetime(2026, 11, 9, 10, 0, tzinfo=VN_TZ)
    st_.log_event(t, "start", "nguon=SSI vn30=0 ma=2")
    for sym, p in (("AAA", 11000), ("BBB", 20000)):
        st_.add_stock("ssi_hose", {"symbol": sym, "tradingDate": "09/11/2026", "closePrice": p, "closeVol": 100,
                                   "totalTradingVolume": 100, "totalTradingValue": p * 100, "bidPrice1": p,
                                   "bidVol1": 100, "askPrice1": p + 50, "askVol1": 100}, t)
    st_.add_index("ssi_index", {"indexCode": "VNINDEX", "indexValue": 8108477, "indexTime": "10:00:01",
                                "dateString": "2026-11-09"}, t.replace(second=1))
    st_.close()
    p = tmp_path / "2026-11-09.sqlite"
    assert "2 mã" in sua_file_ngay(p) and sua_file_ngay(p) is None                  # chạy lại: không còn gì để sửa
    c = sqlite3.connect(p)
    v, kl, src, tang = c.execute("SELECT value, total_vol, src, advances FROM idx").fetchone()
    assert (v, kl, src, tang) == (round(1000 * (11000 + 20000) / (10000 + 20000), 2), 8108477, "ssi_uoc", 1)
    assert c.execute("SELECT ref_price FROM static WHERE symbol='AAA' AND ref_price IS NOT NULL").fetchone() == (10000,)
    c.close()


def test_tham_chieu_tu_file_hom_truoc_khi_lich_su_cham(tmp_path, monkeypatch):
    """13/11/2026: lịch sử SSI chưa có phiên 12/11 lúc 08:55 -> tham chiếu chỉ số lấy từ file ngày 12/11 bộ ghi đã lưu;
    file đã ghi theo tham chiếu cũ thì sua_file_ngay tính lại; bước giá trống (0) thành rỗng."""
    from src.thu_thap.thu_ssi import cuoi_ngay_truoc, sua_file_ngay
    monkeypatch.setenv("NEO_DATA_DIR", str(tmp_path))
    kho = LS.KhoLichSu(tmp_path)
    kho.ghi("ngay_chi_so", [("VNINDEX", "2026-11-12", 1734.75) + (None,) * 19])
    kho.dong()
    t12 = datetime(2026, 11, 12, 14, 46, tzinfo=VN_TZ)
    st_ = DayStore(tmp_path, date(2026, 11, 12))
    st_.add_stock("ssi_hose", {"symbol": "ACB", "tradingDate": "12/11/2026", "closePrice": 20400, "closeVol": 100,
                               "totalTradingVolume": 100, "totalTradingValue": 2040000}, t12)
    st_.add_index("ssi_index", {"indexCode": "VNINDEX", "indexValue": 1734.75, "indexTime": "14:46:00",
                                "dateString": "2026-11-12"}, t12)
    st_.close()
    assert cuoi_ngay_truoc(tmp_path, date(2026, 11, 13)) == ("2026-11-12", {"ACB": 20400.0}, {"VNINDEX": 1734.75})
    assert cuoi_ngay_truoc(tmp_path, date(2026, 11, 12)) is None
    t = datetime(2026, 11, 13, 10, 0, tzinfo=VN_TZ)
    st_ = DayStore(tmp_path, date(2026, 11, 13))
    st_.log_event(t, "start", "nguon=SSI vn30=0 ma=1")
    st_.add_stock("ssi_hose", {"symbol": "ACB", "tradingDate": "13/11/2026", "bidPrice1": 20400, "bidVol1": 100,
                               "bidPrice2": 0, "bidVol2": 0}, t)
    st_.close()
    p = tmp_path / "2026-11-13.sqlite"
    c = sqlite3.connect(p)
    c.execute("INSERT INTO idx(ts_ms, ts, src, index_code, value, change, pct_change) VALUES (1, 'x', 'ssi_index', "
              "'VNINDEX', 1734.93, -11.97, -0.69)")
    c.commit()
    c.close()
    assert "ô giá 0" in sua_file_ngay(p) and sua_file_ngay(p) is None
    c = sqlite3.connect(p)
    assert c.execute("SELECT change, pct_change FROM idx").fetchone() == (0.18, 0.01)
    assert c.execute("SELECT bid_price2, bid_vol2 FROM quote").fetchone() == (None, None)
    c.close()


def test_bo_ghi_ssi_khong_bo_gia_khi_danh_muc_loi(tmp_path, monkeypatch):
    """23/11/2026: danh mục HOSE, rổ VN30 và masterdata lỗi lúc khởi động -> danh sách mã rỗng, mọi khung giá bị bỏ,
    bảng giá trống dù chỉ số vẫn chạy. Nay: lấy danh mục SSI đã tải, rổ VN30 đã lưu, và mã lạ trong luồng vẫn được ghi."""
    from src.thu_thap import thu_ssi as T
    fake = FakeSSI(HOM_NAY, loi=("securitiesByBoard", "masterdata"))
    monkeypatch.setattr(T.LS, "dm_ma", lambda: pd.DataFrame({"symbol": ["FPT", "E1VFVN30"], "ten": ["Công ty FPT", None],
                                                             "kl_niem_yet": [1.5e9, None]}))
    monkeypatch.setattr(T.LS, "vn30", lambda thu_muc=None: [f"M{i:02d}" for i in range(30)])
    gio = datetime(2026, 11, 4, 9, 15, 30, tzinfo=VN_TZ)
    thu = T.ThuSSI(tmp_path, run_now=True, now=lambda: gio)

    async def nap():
        async with httpx.AsyncClient(transport=fake.transport()) as http:
            c = T.SSIClient(S, http, "https://ssi.gia")
            await c.dang_nhap()
            await thu._nap_danh_muc(c)
    asyncio.run(nap())
    assert set(thu.ma) >= {"FPT"} and "E1VFVN30" not in thu.ma and len(thu.vn30) == 30
    thu.store = DayStore(tmp_path, HOM_NAY)
    thu._tin("quote", {"s": "HPG", "bids": [[25000, 100]], "asks": [[25050, 100]]}, gio)
    thu._tin("quote", {"s": "E1VFVN30", "bids": [[1, 1]], "asks": [[2, 2]]}, gio)
    assert "HPG" in thu.ma and "HPG" in thu.doi and "HPG" in thu.thieu_gia and "E1VFVN30" not in thu.ma
    thu.store.close()
