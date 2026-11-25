"""Kiểm thử đơn vị: chuẩn hóa, lưu trữ, lịch phiên, giới hạn tần suất, client REST, báo cáo chất lượng."""

import asyncio
import sqlite3
from datetime import date, datetime

import httpx
import pytest

from src.du_lieu import normalize as N
from src.du_lieu.quality import build_report
from src.du_lieu.store import DayStore
from src.ket_noi.neo.auth import TokenManager
from src.ket_noi.neo.config import VN_TZ
from src.ket_noi.neo.errors import NeoAuthError
from src.ket_noi.neo.rate_limit import RateLimiter
from src.ket_noi.neo.rest import NeoRestClient
from src.thu_thap import schedule as S

# Ví dụ stockInfo nguyên văn trong tài liệu NEO API, mục 6.2
DOC_HPG = {
    "symbol": "HPG", "ceilingPrice": 31900, "floorPrice": 27800, "refPrice": 29850,
    "bidPrice1": "29750.0", "bidVol1": 293000, "bidPrice2": 29700, "bidVol2": 208800, "bidPrice3": 29650,
    "bidVol3": 25900, "askPrice1": "29800.0", "askVol1": 4000, "askPrice2": 29850, "askVol2": 342000,
    "askPrice3": 29900, "askVol3": 218800, "closePrice": 29800, "closeVol": 200, "openPrice": 30000,
    "highPrice": 30100, "lowPrice": 29800, "averagePrice": 29954, "totalTradingVolume": 5736600,
    "totalTradingValue": 171836675000, "totalBidQTTY": None, "totalAskQTTY": None, "foreignBuyVolume": 58900,
    "foreignSellVolume": 679962, "foreignBuyValue": 1755220000, "foreignSellValue": 20262867600,
    "foreignNetValue": -18507647600, "foreignRemain": 2239929932, "foreignRoom": 3760978268,
}
T = datetime(2026, 11, 3, 10, 0, tzinfo=VN_TZ)


# ---------------- chuẩn hóa
def test_split_price():
    assert N.split_price("29750.0") == (29750, None)
    assert N.split_price("ATO") == (None, "ATO")
    assert N.split_price(None) == (None, None)


def test_tick_hose():
    assert [N.tick_hose(p) for p in (9_990, 10_000, 49_950, 50_000)] == [10, 50, 50, 100]


def test_normalize_doc_example_and_crosscheck():
    static, dyn = N.normalize_stock(DOC_HPG)
    assert static["ceiling_price"] == 31900 and static["foreign_room"] == 3760978268
    assert dyn["bid_price1"] == 29750 and dyn["ask_price1"] == 29800 and dyn["total_bid_qtty"] is None
    assert N.crosscheck_average(dyn) == 1  # 171.836.675.000 / 5.736.600 = 29.954


def test_foreign_net_computed_when_missing():
    m = {k: v for k, v in DOC_HPG.items() if k != "foreignNetValue"}
    assert N.normalize_stock(m)[1]["f_net_val"] == 1755220000 - 20262867600


def test_trading_date_formats():
    assert N.parse_trading_date("2026-11-03") == date(2026, 11, 3)
    assert N.parse_trading_date("03/11/2026") == date(2026, 11, 3)
    assert N.parse_trading_date("2026-11-03T00:00:00.000+00:00") == date(2026, 11, 3)
    assert N.parse_trading_date("x") is None


def test_index_timestamp():
    assert N.index_timestamp("2025-09-04", "14:45:10", T) == "2025-09-04T14:45:10+07:00"
    assert N.index_timestamp(None, "10:32:30", T) == "2026-11-03T10:32:30+07:00"


# ---------------- lưu trữ
def test_store_dedup_static_and_raw(tmp_path):
    s = DayStore(tmp_path, date(2026, 11, 3))
    assert s.add_stock("rest_vn30", DOC_HPG, T)
    assert not s.add_stock("rest_vn30", dict(DOC_HPG), T)        # trùng -> bỏ
    assert s.add_stock("rest_vn30", {**DOC_HPG, "closePrice": 29850}, T)
    s.commit()
    c = s.conn
    assert c.execute("SELECT COUNT(*) FROM quote").fetchone()[0] == 2
    assert c.execute("SELECT COUNT(*) FROM static").fetchone()[0] == 1   # phần tĩnh không đổi -> 1 dòng
    assert c.execute("SELECT reason FROM raw").fetchall() == [("first_of_day",)]
    assert c.execute("SELECT ts FROM quote LIMIT 1").fetchone()[0].endswith("+07:00")
    s.close()


def test_store_merges_partial_ws_messages(tmp_path):
    s = DayStore(tmp_path, date(2026, 11, 3))
    s.add_stock("ws", DOC_HPG, T, allow_partial=True)
    s.add_stock("ws", {"symbol": "HPG", "closePrice": 29850, "totalTradingVolume": 5736800}, T, allow_partial=True)
    s.commit()
    row = s.conn.execute("SELECT bid_price1, last_price, total_vol, partial FROM quote ORDER BY id DESC").fetchone()
    assert row == (29750, 29850, 5736800, 1)   # giữ sổ lệnh cũ, cập nhật phần mới
    s.close()


def test_store_rejects_missing_symbol(tmp_path):
    s = DayStore(tmp_path, date(2026, 11, 3))
    assert not s.add_stock("ws", {"closePrice": 1}, T)
    assert s.stats["no_symbol"] == 1
    s.close()


# ---------------- lịch phiên
@pytest.mark.parametrize("hm,expected", [((8, 0), "cho"), ((9, 30), "trong_phien"), ((12, 0), "nghi_trua"),
                                          ((14, 50), "trong_phien"), ((15, 2), "cuoi_phien"), ((16, 0), "sau_gio")])
def test_phase(hm, expected):
    assert S.phase(datetime(2026, 11, 3, *hm, tzinfo=VN_TZ)) == expected


def test_weekend_is_after_hours():
    assert S.phase(datetime(2026, 11, 7, 10, 0, tzinfo=VN_TZ)) == "sau_gio"   # thứ Bảy


def test_intervals():
    assert S.interval("vn30", "trong_phien", 2) == 2
    assert S.interval("vn30", "trong_phien", 2, ws_live=True) == 30
    assert S.interval("hose", "nghi_trua", 10) == 60


# ---------------- giới hạn tần suất
def test_rate_limit_never_exceeds():
    t = [0.0]

    async def sleep(x):
        t[0] += x

    rl = RateLimiter(5, clock=lambda: t[0], sleep=sleep)
    stamps = []

    async def go():
        for _ in range(20):
            await rl.acquire()
            stamps.append(t[0])

    asyncio.run(go())
    assert all(stamps[i + 5] - stamps[i] >= 1 - 1e-9 for i in range(len(stamps) - 5))


# ---------------- client REST
def _client(handler):
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    tok = TokenManager("u", "p", http, "https://a/auth/token")
    return http, tok, NeoRestClient(tok, http, RateLimiter(1000), "dev", "chrome", "https://b/neo-api")


def _login(req):
    return httpx.Response(200, json={"status": 1, "data": {"access_token": "t", "expires_in": 28800}})


def test_persistent_401_relogs_once_and_blocks_orders():
    logins = [0]

    def h(req):
        if req.url.path.endswith("/auth/token"):
            logins[0] += 1
            return _login(req)
        assert req.headers["x-device"] == "dev"
        return httpx.Response(401, json={"status": 0, "code": "NEOINP000401", "message": "Unauthorized"})

    async def go():
        http, tok, rest = _client(h)
        errs = 0
        for _ in range(3):
            try:
                await rest.get("/market/marketStatus")
            except NeoAuthError:
                errs += 1
        with pytest.raises(PermissionError):
            await rest.get("/trading/orders")
        await http.aclose()
        return errs, tok

    errs, tok = asyncio.run(go())
    assert errs == 3 and logins[0] == 2
    assert tok.last_expires_in == 28800


# ---------------- báo cáo chất lượng
def test_quality_report(tmp_path):
    s = DayStore(tmp_path, date(2026, 11, 3))
    for minute in range(0, 135):   # 09:15 -> 11:30, mỗi phút 1 bản ghi
        ts = datetime(2026, 11, 3, 9, 15, tzinfo=VN_TZ).timestamp() + 60 * minute
        s.add_stock("rest_vn30", {**DOC_HPG, "closePrice": 29800 + minute}, datetime.fromtimestamp(ts, VN_TZ))
    s.close()
    text, m = build_report(tmp_path / "2026-11-03.sqlite")
    assert m["fast_src"] == "rest_vn30"
    assert 59 < m["uptime_pct"] < 61       # có dữ liệu buổi sáng, thiếu buổi chiều -> ~60%
    assert "CẦN XEM LẠI" in text


def test_static_khong_mat_ten_khi_nguon_khac_thieu_ten(tmp_path):
    """REST có tên công ty, WebSocket thì không: không ghi xen kẽ dòng tĩnh, tên mới nhất không bị rỗng ('nan')."""
    from src.du_lieu import reader as R
    s = DayStore(tmp_path, date(2026, 11, 3))
    rest = {**DOC_HPG, "stockName": "Công ty Cổ phần Tập đoàn Hòa Phát"}
    s.add_stock("rest_vn30", rest, T)
    for i in range(3):
        s.add_stock("ws", {**DOC_HPG, "closePrice": 29800 + 50 * i}, T)
        s.add_stock("rest_vn30", {**rest, "closePrice": 29800 + 50 * i}, T)
    s.commit()
    assert s.conn.execute("SELECT COUNT(*) FROM static").fetchone()[0] == 1
    # file cũ (trước bản sửa): dòng tĩnh mới nhất thiếu tên -> đọc vẫn ra tên
    s.conn.execute("INSERT INTO static(ts_ms, ts, src, symbol) VALUES (1, 'x', 'ws', 'HPG')")
    s.commit()
    assert R.doc_static(s.conn).set_index("symbol").loc["HPG", "stock_name"] == rest["stockName"]
    s.close()


def test_khop_dung_nhan_ssi_khi_co():
    """Lệnh mua chờ ở 25.000 (500 cp đứng trước). 1.000 cp khớp ở 25.000: Lee–Ready (giá khớp dưới mid) đoán là bán
    chủ động -> khớp. Có nhãn SSI thì theo nhãn: BÁN chủ động -> khớp; MUA chủ động -> hàng đợi không tiến."""
    import pandas as pd
    from src.phan_tich.lenh import khop as K

    def chay(side):
        ts0 = 1793930400000 + 3600_000          # 10:00 06/11/2026, phiên liên tục
        rows = []
        for i, (tv, last) in enumerate([(10000, 25050), (10000, 25050), (11000, 25000)]):
            rows.append({"ts_ms": ts0 + 3000 * i, "bid_price1": 25000, "bid_price2": 24950, "bid_price3": 24900,
                         "bid_vol1": 500, "bid_vol2": 1000, "bid_vol3": 1000, "ask_price1": 25050 if i < 2 else 25000.0 + 50,
                         "ask_price2": 25100, "ask_price3": 25150, "ask_vol1": 1000, "ask_vol2": 1000, "ask_vol3": 1000,
                         "last_price": last, "total_vol": tv, "total_val": tv * 25000, "open_price": 25000})
        rows[1]["ask_price1"] = 25000.0 + 50
        tr = pd.DataFrame([{"ts_ms": ts0 + 5000, "price": 25000, "qty": 1000, "side": side}]) if side else None
        ds = K.anh_tu_df(pd.DataFrame(rows), tr)
        l = K.LenhAo("AAA", "MUA", 100, "LO", 25000, ts0 + 1000, 26750, 23250)
        return K.chay(l, ds)
    assert sum(k.kl for k in chay("S").tt.khop) == 100       # hàng đợi 500 trước mình, 1.000 bán chủ động -> khớp
    assert sum(k.kl for k in chay("B").tt.khop) == 0
    assert sum(k.kl for k in chay(None).tt.khop) == 100      # không có nhãn: Lee–Ready



def test_tai_lai_khi_qua_ngay_gdkhq(tmp_path):
    """Giá SSI điều chỉnh quyền đến ngày tải: qua ngày GDKHQ (có hệ số) sau lần tải trước thì phải tải lại cả chuỗi."""
    from datetime import date
    from src.du_lieu import lich_su as LS
    from src.thu_thap.tai_lich_su import _co_quyen_moi
    k = LS.KhoLichSu(tmp_path)
    k.danh_dau("ngay_ma", "DMX", date(2025, 11, 5), date(2026, 8, 10), 200)
    k.ghi("su_kien", [("DMX", "2026-08-18", "Trả cổ tức bằng tiền", None, None, "HOSE", "0.9548"),
                      ("DMX", "2026-10-02", "ĐHĐCĐ bất thường", None, None, "HOSE", "")])
    assert not _co_quyen_moi(k, "ngay_ma", "DMX", date(2026, 8, 17))     # chưa tới ngày GDKHQ
    assert _co_quyen_moi(k, "ngay_ma", "DMX", date(2026, 8, 18))
    k.danh_dau("ngay_ma", "DMX", date(2025, 11, 5), date(2026, 8, 18), 1)
    assert not _co_quyen_moi(k, "ngay_ma", "DMX", date(2026, 11, 7))     # đã tải lại sau ngày GDKHQ; ĐHĐCĐ không có hệ số
    assert not _co_quyen_moi(k, "ngay_ma", "ACB", date(2026, 11, 7))     # chưa từng tải
    k.dong()


def test_chuan_bi_khi_khong_co_thay_doi_5p():
    """Mọi lệnh đặt lúc chưa đủ 5 phút dữ liệu (thay_doi_5p = None): không lỗi abs() trên cột kiểu object."""
    import json

    import pandas as pd

    from src.luat import hose as H
    from src.phan_tich.huan_luyen.nhan_xet import chuan_bi
    phieu = json.dumps({"truc": [{"ma": "R1", "diem": 10, "mau": "xanh"}], "thay_doi_5p_pct": None})
    l = pd.DataFrame({"ts_ket_thuc_ms": [1, 2], "tong_pct": [0.1, 0.2], "phieu_json": [phieu, phieu],
                      "shortfall_json": ["{}", None], "chieu": [H.MUA, H.BAN], "ngay_du_lieu": ["2026-11-06"] * 2,
                      "ts_dat_ms": [1_780_000_000_000] * 2, "kl": [100, 100], "p_d": [50000.0, None],
                      "gia_tb_tt": [50000.0, 50100.0]})
    d = chuan_bi(l)
    assert len(d) == 2 and not d["h1"].any()


def test_xem_nhanh_nhom_nganh_va_khung(tmp_path):
    """Gom ngành SSI thành nhóm (mã chưa có ngành thì đoán theo tên); khung phát lại: giá khớp cuối mỗi phút, chưa khớp
    thì đứng ở tham chiếu, không lấy giá của phút sau."""
    from datetime import date, datetime

    import pandas as pd

    from src.du_lieu.store import DayStore
    from src.ket_noi.neo.config import VN_TZ
    from src.phan_tich.thi_truong import toan_canh as T
    assert T.nhom_nganh("Môi giới chứng khoán", "") == "Chứng khoán"
    assert T.nhom_nganh(None, "Ngân hàng Thương mại Cổ phần Á Châu") == "Ngân hàng"
    assert T.nhom_nganh(None, "Công ty Cổ phần ABC") == "Khác"
    # so sánh theo nhóm: đóng góp điểm cộng lại = biến động vốn hóa quy ra điểm; % nhóm = % đổi vốn hóa nhóm
    d = pd.DataFrame({"symbol": ["A", "B", "C"], "last_price": [11000, 19000, None], "tc": [10000, 20000, 5000],
                      "total_val": [1e9, 2e9, 0]})
    dm0 = pd.DataFrame({"symbol": ["A", "B", "C"], "nganh": ["Ngân hàng", "Ngân hàng", "Thép và sản phẩm thép"],
                        "ten": ["", "", ""], "kl_niem_yet": [1e6, 1e6, 1e6]})
    x = T.bang_ma(d, dm0, 1000.0)
    assert list(x["pct"].round(2)) == [10.0, -5.0, 0.0]
    assert abs(x["dong_gop"].sum() - 1000 * (35000 - 35000) / 35000) < 1e-9
    n = T.bang_nhom(x).set_index("nhom")
    assert n.loc["Ngân hàng", "tang"] == 1 and n.loc["Ngân hàng", "giam"] == 1 and abs(n.loc["Ngân hàng", "pct"]) < 1e-9
    ngay = date(2026, 11, 9)
    s = DayStore(tmp_path, ngay)
    for sym, tc, gio, p in (("AAA", 10000, (9, 20, 30), 10500), ("AAA", 10000, (10, 0, 5), 9500),
                            ("BBB", 20000, (9, 16, 0), None)):
        s.add_stock("rest_hose", {"symbol": sym, "tradingDate": "09/11/2026", "refPrice": tc, "ceilingPrice": tc * 1.07,
                                  "floorPrice": tc * 0.93, "closePrice": p, "bidPrice1": tc, "bidVol1": 100},
                    datetime(2026, 11, 9, *gio, tzinfo=VN_TZ))
    s.close()
    dm = pd.DataFrame({"symbol": ["AAA", "BBB"], "nganh": ["Ngân hàng", "Thép và sản phẩm thép"], "ten": ["A", "B"],
                       "kl_niem_yet": [1e6, 1e6]})
    k = T.khung_xem_nhanh(ngay, dm, tmp_path)
    i = k["ma"].index("AAA")
    g = {t: j for j, t in enumerate(k["gio"])}
    assert k["gio"][0] == "09:15" and "11:31" not in g and k["gio"][-1] == "15:00"
    assert k["p"][g["09:19"]][i] == 0 and k["p"][g["09:20"]][i] == 500 and k["p"][g["09:59"]][i] == 500
    assert k["p"][g["10:00"]][i] == -500 and k["p"][-1][i] == -500
    assert k["p"][-1][k["ma"].index("BBB")] == 0 and [n["ten"] for n in k["nhom"]] == ["Thép", "Ngân hàng"]


def test_xem_nhanh_tu_nen_phut_ssi(tmp_path, monkeypatch):
    """Ngày bộ ghi không chạy: Xem nhanh dựng từ nến 1 phút toàn sàn của SSI; giá nến đã điều chỉnh quyền được quy
    về giá thật bằng giá đóng cửa ngày đó."""
    import pandas as pd

    from src.du_lieu import lich_su as LS
    from src.phan_tich.thi_truong import toan_canh as T
    monkeypatch.setenv("NEO_DATA_DIR", str(tmp_path))
    ngay = "2026-11-03"
    kho = LS.KhoLichSu(tmp_path)
    ma = [f"A{i:02d}" for i in range(110)]
    nen, ts, dong = [], [], []
    for s in ma:
        nen += [(s, f"{ngay} 09:15", ngay, 1, 1, 1, 10000, 1), (s, f"{ngay} 10:00", ngay, 1, 1, 1, 10500, 1)]
        ts.append((s, ngay, "HOSE", 10700, 9300, 10000))
        dong.append((s, ngay, None, None, None, 10500) + (None,) * 17)
    nen += [("A00", f"{ngay} 09:15", ngay, 1, 1, 1, 5000, 1), ("A00", f"{ngay} 10:00", ngay, 1, 1, 1, 5250, 1)]  # đã chia 2
    nen += [("VNINDEX", f"{ngay} 09:15", ngay, 1, 1, 1, 1700, 1), ("VNINDEX", f"{ngay} 10:00", ngay, 1, 1, 1, 1717, 1)]
    kho.ghi("nen_phut", nen)
    kho.ghi("tran_san", ts)
    kho.ghi("ngay_ma", dong)
    kho.ghi("ngay_chi_so", [("VNINDEX", ngay, 1717, 17) + (None,) * 18])
    kho.dong()
    assert ngay in LS.ngay_phut_toan_san()
    dm = pd.DataFrame({"symbol": ma, "nganh": "Ngân hàng", "ten": ma, "kl_niem_yet": 1e6})
    k = T.khung_xem_nhanh(date(2026, 11, 3), dm, tmp_path)
    g = {t: j for j, t in enumerate(k["gio"])}
    i = k["ma"].index("A00")
    assert k["p"][g["09:15"]][i] == 0 and k["p"][g["10:00"]][i] == 500 and k["p"][-1][k["ma"].index("A05")] == 500
    assert k["cs_tc"] == 1700 and k["cs"][g["10:00"]] == 1717


def test_xu_huong_ty_trong_va_mua_chu_dong():
    """Khung 10 phút so với 10 phút trước: tỷ trọng giá trị khớp, % giá, % mua chủ động; top lên/xuống."""
    import pandas as pd

    from src.phan_tich.thi_truong import xu_huong as X
    l = pd.DataFrame({"ts_ms": [1, 2, 11, 12, 13], "symbol": ["A", "B", "A", "B", "B"],
                      "price": [100, 200, 110, 200, 200], "qty": [10, 5, 10, 10, 10], "side": ["B", "S", "B", "S", "B"]})
    x = X.trong_ngay(l, 10, 20, 0).set_index("symbol")
    # khung trước: A 1000, B 1000 (50/50); khung này: A 1100, B 4000
    assert round(x.loc["A", "ty_trong"], 2) == round(100 * 1100 / 5100, 2)
    assert round(x.loc["B", "d_ty_trong"], 2) == round(100 * 4000 / 5100 - 50, 2)
    assert round(x.loc["A", "pct"], 2) == 10.0 and x.loc["B", "mcd"] == 50 and x.loc["B", "d_mcd"] == 50
    up, dn = X.top(x.reset_index(), "d_ty_trong", 3)
    assert list(up["symbol"]) == ["B"] and list(dn["symbol"]) == ["A"]


def test_mau_giao_dien_sang():
    """Giao diện sáng: màu giá theo bảng cố định, nền tối -> sáng, chữ sáng -> tối, giữ độ trong suốt."""
    from src.giao_dien.thanh_phan.mau import doi
    assert doi("color:#45d483;background:#0f1012") == "color:#00a651;background:#" + doi("#0f1012")[1:]
    assert int(doi("#0f1012")[1:3], 16) > 0xe8 and int(doi("#e8e9ec")[1:3], 16) < 0x30
    assert doi("#f2c94c55") == "#e09b0055" and doi("rgba(255,255,255,0.1)") == "rgba(0,0,0,0.1)"
    assert doi("id='#abc-x' #fff") .endswith("#000000") and doi("không màu") == "không màu"


def test_the_ma_bien_dong_va_xep_hang_so_lieu():
    """Biến động: % so với cao/thấp 52 tuần, MA, tỷ lệ phiên gần nhất / TB (bỏ trống khi SSI thiếu số)."""
    import pandas as pd

    from src.giao_dien.thanh_phan import the_ma as TM
    nen = pd.DataFrame({"ngay": [f"d{i:03d}" for i in range(30)], "c": [100.0] * 29 + [110.0],
                        "h": [120.0] * 30, "l": [90.0] * 30})
    nm = pd.DataFrame({"kl_khop": [200, 100, 100], "gt_khop": [2e9, 1e9, 1e9], "nn_gt_mua": [None, 5, 5],
                       "nn_gt_ban": [1, 1, 1], "nn_kl_mua": [1, 1, 1], "nn_kl_ban": [1, 1, 1],
                       "kl_dat_mua": [1, 2, 2], "kl_dat_ban": [1, 1, 1], "so_lenh_mua": [1, 1, 1], "so_lenh_ban": [1, 1, 1]})
    s = TM.so_lieu_bien_dong(nen, nm, 5)
    assert round(s["cao52"], 2) == round(100 * (110 / 120 - 1), 2) and round(s["MA20"], 2) == round(100 * (110 / 100.5 - 1), 2)
    assert s["ty_kl"] == 2 and s["ty_nn_mua"] is None and s["ty_dat"] == 2 and s["n"] == 2
    assert TM.muc_xep_hang(80)[0].startswith("Rất") and TM.muc_xep_hang(10)[0].startswith("Khó")


def test_ly_do_chua_truc_tiep(tmp_path, monkeypatch):
    from datetime import datetime
    from src import cau_hinh as CH
    from src.giao_dien.thanh_phan import tu_dong as TD
    (tmp_path / "logs").mkdir()
    monkeypatch.setattr(CH, "ROOT", tmp_path)
    monkeypatch.setattr(TD, "_co_neo", lambda: True)
    monkeypatch.setattr(TD.K, "dang_chay", lambda *a, **k: False)
    now = datetime(2026, 11, 16, 11, 15, tzinfo=CH.VN_TZ)
    assert "chưa chạy hôm nay" in TD.ly_do_chua_truc_tiep(now)
    (tmp_path / "logs" / "tu_dong_thu_thap.log").write_text(
        "--- 2026-11-13 09:00:00 x ---\nERROR cũ\n--- 2026-11-16 08:55:01 y ---\nSSIError: 401\n", encoding="utf-8")
    assert "SSIError: 401" in TD.ly_do_chua_truc_tiep(now) and "cũ" not in TD.ly_do_chua_truc_tiep(now)


def test_mau_khong_boc_hai_lan_khi_nap_lai(monkeypatch):
    """Streamlit nạp lại mau.py khi file đổi: không được bọc lần hai (màu đổi hai lần = về lại màu tối)."""
    import importlib
    import plotly.graph_objects as go
    from streamlit.delta_generator import DeltaGenerator
    from src.giao_dien.thanh_phan import mau as MAU
    MAU.cai_dat()
    truoc = DeltaGenerator.markdown
    MAU = importlib.reload(MAU)
    MAU.cai_dat()
    assert DeltaGenerator.markdown is truoc
    monkeypatch.setattr(MAU, "sang", lambda: True)
    f = MAU.hinh(go.Figure(layout={"paper_bgcolor": "#0f1012"}))
    assert f.layout.paper_bgcolor.lower() != "#0f1012"


def test_chi_so_gon_kl_tung_phut():
    """Đáy biểu đồ chỉ số là KL khớp TỪNG phút (cột), không phải lũy kế."""
    import pandas as pd
    from unittest import mock
    from src.giao_dien.thanh_phan import bieu_do as BD
    t = pd.to_datetime(["2026-11-16 09:15:30", "2026-11-16 09:16:10", "2026-11-16 09:18:00"]).tz_localize("Asia/Ho_Chi_Minh")
    d = pd.DataFrame({"value": [1740.0, 1741.0, 1742.0], "total_vol": [100, 150, 400],
                      "ts_ms": t.as_unit("ns").asi8 // 10**6})
    cap = {}
    with mock.patch.object(BD, "ve_bieu_do", lambda fig, key=None: cap.setdefault("f", fig)):
        BD.chi_so_gon(d, 1734.93, t[0].date(), "x")
    bar = [tr for tr in cap["f"].data if tr.type == "bar"]
    assert bar and [round(v * 1e6) for v in bar[0].y] == [100, 50, 0, 250]


def test_gioi_thieu_va_the_ma_trang_chu():
    """Trang Giới thiệu: phiếu minh họa đủ 6 trục và có nhãn 'Ví dụ minh họa'; hộp chi tiết mã có 5 thẻ thông tin."""
    from src.giao_dien.thanh_phan import ho_so_ma as HSM
    from src.giao_dien.thanh_phan import khung as KG
    from src.giao_dien.trang import gioi_thieu as GT
    h = GT._phieu()
    assert h.count("gt-truc") == 6 and "Ví dụ minh họa" in h
    assert HSM.TAB == ["Giao dịch", "Hồ sơ", "Cổ đông", "Lịch sử", "Thống kê", "Biến động", "Dòng tiền",
                       "Điều kiện đặt lệnh", "Xếp hạng"] and set(HSM.THE_TM) < set(HSM.TAB)
    assert KG.THANH[0] == "gioi_thieu"
    assert "gioi_thieu" in KG.THANH and any(k == "gioi_thieu" for k, _, _ in KG.MENU)


def test_xem_nhanh_khong_can_tran_san_va_ngay_chi_co_vn30(tmp_path, monkeypatch):
    """Ngày không có bảng trần/sàn (chưa từng chạy tải lịch sử hôm đó): tham chiếu = đóng cửa − thay đổi của tổng hợp
    ngày. Ngày chỉ còn nến 1 phút của rổ VN30: vẫn phát lại được, chỉ gồm các mã có nến."""
    import pandas as pd

    from src.du_lieu import lich_su as LS
    from src.phan_tich.thi_truong import toan_canh as T
    monkeypatch.setenv("NEO_DATA_DIR", str(tmp_path))
    ngay = "2026-08-03"
    kho = LS.KhoLichSu(tmp_path)
    ma = [f"B{i:02d}" for i in range(40)]
    nen, dong = [], []
    for s in ma[:30]:                                   # 30 mã có nến phút, 10 mã chỉ có tổng hợp ngày
        nen += [(s, f"{ngay} 09:15", ngay, 1, 1, 1, 10000, 1), (s, f"{ngay} 10:00", ngay, 1, 1, 1, 10500, 1)]
    for s in ma:
        dong.append((s, ngay, None, None, None, 10500, None, 500) + (None,) * 15)       # đóng 10.500, +500
    kho.ghi("nen_phut", nen)
    kho.ghi("ngay_ma", dong)
    kho.dong()
    assert ngay not in LS.ngay_phut_toan_san() and ngay in LS.ngay_phut_toan_san(20)
    dm = pd.DataFrame({"symbol": ma, "nganh": "Ngân hàng", "ten": ma, "kl_niem_yet": 1e6})
    k = T.khung_xem_nhanh(date(2026, 8, 3), dm, tmp_path)
    assert k["chi_vn30"] and len(k["ma"]) == 30
    assert k["p"][-1][k["ma"].index("B05")] == 500      # +5,00% so với tham chiếu 10.000


def test_xu_huong_khung_buoi():
    """Khung 'Phiên sáng/Phiên chiều': chiều so với sáng cùng ngày; sáng so với chiều phiên trước."""
    from datetime import datetime
    from src import cau_hinh as CH
    from src.giao_dien.thanh_phan import xu_huong as XH
    d, t = date(2026, 11, 16), date(2026, 11, 13)
    ms = lambda ng, h, m: int(datetime(ng.year, ng.month, ng.day, h, m, tzinfo=CH.VN_TZ).timestamp() * 1000)  # noqa: E731
    assert XH.moc_khung(d, ms(d, 14, 0), "buoi", t) == (ms(d, 13, 0), ms(d, 14, 0), ms(d, 9, 0))
    assert XH.moc_khung(d, ms(d, 10, 0), "buoi", t) == (ms(d, 9, 0), ms(d, 10, 0), ms(t, 13, 0))
    assert XH.moc_khung(d, ms(d, 12, 0), "buoi", t) == (ms(d, 9, 0), ms(d, 11, 30), ms(t, 13, 0))   # nghỉ trưa
    assert XH.moc_khung(d, ms(d, 10, 0), "buoi", None) is None and XH.moc_khung(d, ms(d, 9, 20), "buoi", t) is None
    assert list(XH.KHUNG.values()) == ["10 phút", "Phiên sáng/Phiên chiều", "1 phiên", "5 phiên"]


def test_chi_so_uoc_tinh_bo_qua_khi_chua_du_gia():
    """Bộ ghi SSI bật giữa giờ nghỉ trưa: chưa mã nào có giá khớp thì KHÔNG ghi điểm ước tính (trước đây ghi bằng đúng
    tham chiếu, biểu đồ rơi xuống đường tham chiếu). Đủ 80% vốn hóa có giá thì ước tính trên phần có giá."""
    from datetime import datetime
    from src import cau_hinh as CH
    from src.thu_thap.thu_ssi import ThuSSI
    ghi = []

    class Kho:
        def add_index(self, src, d, now):
            ghi.append((src, d["indexValue"]))
    t = ThuSSI.__new__(ThuSSI)
    t.tc_cs, t.vn30, t.cs_kl, t.phien, t.store, t.cs_tong = {"VN30": 1000.0}, {"A", "B"}, {}, "LO", Kho(), {}
    t.kl_ny = {"A": 9.0, "B": 1.0}
    now = datetime(2026, 11, 16, 10, 0, tzinfo=CH.VN_TZ)
    t.ma = {"A": {"symbol": "A", "refPrice": 100, "closePrice": None}, "B": {"symbol": "B", "refPrice": 100, "closePrice": 110}}
    t._ghi_chi_so("VN30", now)
    assert ghi == []                                     # mới 10% vốn hóa có giá
    t.ma["A"]["closePrice"] = 101
    t._ghi_chi_so("VN30", now)
    assert ghi == [("ssi_uoc", 1019.0)]                  # 1000 × (9×101 + 1×110) / (10×100)
    t._ghi_chi_so("VN30", datetime(2026, 11, 16, 12, 0, tzinfo=CH.VN_TZ))
    assert len(ghi) == 1                                 # giờ nghỉ trưa: không ước tính


def test_loi_suat_theo_gia_tham_chieu_khong_dinh_ngay_khong_huong_quyen():
    """Mã chia tách 2:1 giữa cửa sổ: giá đóng cửa rơi một nửa nhưng thay đổi so với tham chiếu = 0. Biến động, động
    lượng, xu hướng phải tính trên lợi suất theo giá tham chiếu, không thấy một phiên 'giảm 50%' giả."""
    import numpy as np
    import pandas as pd

    from src.phan_tich.thi_truong import nhan_dinh as ND
    ngay = pd.bdate_range("2026-01-01", periods=70).strftime("%Y-%m-%d")
    rows = []
    for i, d in enumerate(ngay):
        rows.append({"symbol": "AAA", "ngay": d, "dong": 20000.0 if i < 50 else 10000.0, "thay_doi": 0.0,
                     "gt_khop": 1e9, "nn_gt_mua": 0, "nn_gt_ban": 0, "kl_dat_mua": 100, "kl_dat_ban": 100})
        rows.append({"symbol": "BBB", "ngay": d, "dong": 10000.0 * 1.01 ** i, "thay_doi": 10000.0 * 1.01 ** i * (1 - 1 / 1.01),
                     "gt_khop": 2e9, "nn_gt_mua": 0, "nn_gt_ban": 0, "kl_dat_mua": 100, "kl_dat_ban": 100})
    b = ND.chi_so_cac_ma(pd.DataFrame(rows))
    assert abs(b.loc["AAA", "bien_dong"]) < 1e-9 and abs(b.loc["AAA", "dong_luong"]) < 1e-9
    assert abs(b.loc["AAA", "xu_huong"]) < 1e-9 and abs(b.loc["BBB", "dong_luong"] - 100 * (1.01 ** 20 - 1)) < 1e-6
    p = ND.bang_gia_dieu_chinh(pd.DataFrame(rows))
    assert np.allclose(p["AAA"], 10000.0)


def test_khoi_luong_dat_va_so_lenh_khong_lan_cot(tmp_path):
    """SSI: totalBuy là số lệnh, totalTradeBuy là khối lượng. Cột khối lượng đặt phải nhận số lớn; dòng cũ ghi lẫn
    được đổi lại khi mở kho."""
    from src.du_lieu import lich_su as LS
    r = LS.tu_tong_hop_ma({"tradingDate": "13/11/2026", "symbol": "ACB", "close": 20350, "totalBuy": 7918,
                           "totalTradeBuy": 35780170, "totalSell": 3074, "totalTradeSell": 31021124})
    cot = dict(zip(LS.COT["ngay_ma"], r))
    assert (cot["kl_dat_mua"], cot["so_lenh_mua"], cot["kl_dat_ban"], cot["so_lenh_ban"]) == (35780170, 7918, 31021124, 3074)
    kho = LS.KhoLichSu(tmp_path)
    cu = list(r)
    i, j = LS.COT["ngay_ma"].index("kl_dat_mua"), LS.COT["ngay_ma"].index("so_lenh_mua")
    cu[i], cu[j] = cu[j], cu[i]                        # dòng do bản cũ ghi
    kho.ghi("ngay_ma", [tuple(cu)])
    kho.dong()
    LS.KhoLichSu(tmp_path).dong()                      # mở lại: tự đổi
    d = LS.ngay_ma("ACB", thu_muc=tmp_path)
    assert d["kl_dat_mua"].iloc[0] == 35780170 and d["so_lenh_mua"].iloc[0] == 7918


def test_phien_thieu_buoi_sang_dung_ssi(tmp_path, monkeypatch):
    """Bộ ghi chỉ chạy từ 11:20: phiên đã qua được phát lại từ nến 1 phút SSI (đủ phiên sáng); phiên đủ thì giữ file."""
    import sqlite3
    from datetime import datetime

    from src import cau_hinh as CH
    from src.du_lieu import phien_ssi as PS
    from src.du_lieu import reader as R
    from src.phan_tich.mo_phong import san_ao as SA

    def file(ngay, hh, mm):
        c = sqlite3.connect(tmp_path / f"{ngay}.sqlite")
        c.execute("CREATE TABLE quote (symbol, ts_ms, last_price, src)")
        ts = int(datetime(*map(int, ngay.split("-")), hh, mm, tzinfo=CH.VN_TZ).timestamp() * 1000)
        c.execute("INSERT INTO quote VALUES ('ACB', ?, 20000, 'rest_vn30')", (ts,))
        c.commit()
        c.close()
    file("2026-11-13", 9, 0)
    file("2026-11-16", 11, 20)
    assert not R.thieu_dau_phien(date(2026, 11, 13), tmp_path) and R.thieu_dau_phien(date(2026, 11, 16), tmp_path)
    monkeypatch.setattr(PS, "cac_ngay", lambda goc=None: [date(2026, 11, 13), date(2026, 11, 16)])
    p = SA.cac_phien(tmp_path)
    assert p[date(2026, 11, 13)] == "NEO"
    assert p[date(2026, 11, 16)] == ("SSI" if R.dung_ssi_thay(date(2026, 11, 16), tmp_path) else "NEO")
    assert R.dung_ssi_thay(date(2026, 11, 16), tmp_path) == (datetime.now(CH.VN_TZ) > datetime(2026, 11, 16, 15, 5, tzinfo=CH.VN_TZ))
    # phiên hôm nay chưa kết thúc thì chưa là "phiên đã qua"; sau 15:00 mới có
    monkeypatch.setattr(SA, "bay_gio_thuc", lambda: datetime(2026, 11, 16, 11, 0, tzinfo=CH.VN_TZ))
    assert date(2026, 11, 16) not in SA.cac_phien(tmp_path) and date(2026, 11, 13) in SA.cac_phien(tmp_path)
    monkeypatch.setattr(SA, "bay_gio_thuc", lambda: datetime(2026, 11, 16, 15, 1, tzinfo=CH.VN_TZ))
    assert date(2026, 11, 16) in SA.cac_phien(tmp_path)
    # sàn ảo trực tiếp: chỉ ngày giao dịch, 09:00–14:45
    t = lambda d, h, m: datetime(2026, 11, d, h, m, tzinfo=CH.VN_TZ)  # noqa: E731
    assert SA.trong_gio_truc_tiep(t(16, 9, 0)) and SA.trong_gio_truc_tiep(t(16, 14, 44))
    assert not SA.trong_gio_truc_tiep(t(16, 14, 45)) and not SA.trong_gio_truc_tiep(t(16, 22, 37))
    assert not SA.trong_gio_truc_tiep(t(15, 10, 0))      # Chủ Nhật


def test_chi_so_bo_diem_ve_tham_chieu_gio_nghi(tmp_path):
    """Giờ nghỉ trưa chỉ số không đổi: điểm ước tính và điểm đứng đúng tham chiếu trong giờ nghỉ bị bỏ khi đọc."""
    import sqlite3
    from datetime import datetime

    from src import cau_hinh as CH
    from src.du_lieu import reader as R
    c = sqlite3.connect(tmp_path / "x.sqlite")
    c.execute("CREATE TABLE idx (ts_ms, index_code, src, value, change)")
    ms = lambda h, m: int(datetime(2026, 11, 16, h, m, tzinfo=CH.VN_TZ).timestamp() * 1000)  # noqa: E731
    c.executemany("INSERT INTO idx VALUES (?,?,?,?,?)", [
        (ms(11, 29), "VNINDEX", "ssi_index", 1740.0, 5.07), (ms(11, 50), "VNINDEX", "ssi_uoc", 1736.0, 1.07),
        (ms(12, 10), "VNINDEX", "ssi_index", 1734.93, 0.0), (ms(13, 5), "VNINDEX", "ssi_index", 1739.0, 4.07)])
    assert list(R.doc_idx(c, "VNINDEX")["value"]) == [1740.0, 1739.0]


def test_gop_y_tai_chinh_1711():
    """R2 nội suy liên tục; H2 chỉ tính lệnh có phiếu; H5 trống khi tổng chi phí không dương."""
    import pandas as pd

    from src.phan_tich.huan_luyen import nhan_xet as HL
    from src.phan_tich.lenh.phieu import _f_r2
    assert _f_r2(0.199) < 75 < _f_r2(0.21) < 90 and _f_r2(0.2) == 75 and _f_r2(0.5) == 90 and _f_r2(3) == 100
    assert _f_r2(0) == 0 and _f_r2(None) is None
    d = pd.DataFrame({"h1": [False] * 3, "h2": [True, False, False], "co_phieu": [True, True, False],
                      "h3": [False] * 3, "r1_cao": [False] * 3, "tong_dong": [-10.0, 0.0, -5.0],
                      "co_hoi": [3.0, 0.0, 0.0], "c2_json": [None] * 3, "tong_pct": [0.1] * 3})
    r = HL.radar(d)
    assert r["H2"] == 50 and r["H5"] is None
    cc = HL.can_cu(d.assign(id=[1, 2, 3]), r)
    assert "1/2" in cc["H2"] and "Trống" in cc["H5"]


def test_do_rong_phut_tu_nen_toan_san(tmp_path):
    """Độ rộng từng phút dựng từ nến 1 phút SSI: mã chưa khớp tính đứng giá, giá giữ đến khi có nến mới."""
    from src.du_lieu import lich_su as LS
    ngay = "2026-11-16"
    kho = LS.KhoLichSu(tmp_path)
    ma = [f"A{i:02d}" for i in range(120)]
    kho.ghi("tran_san", [(m, ngay, "HOSE", 10700, 9300, 10000) for m in ma])
    nen = [(m, f"{ngay} 09:15", ngay, 1, 1, 1, 10100 if i < 70 else 9900, 100) for i, m in enumerate(ma[:100])]
    nen += [("A00", f"{ngay} 09:16", ngay, 1, 1, 1, 9800, 100), ("A99", f"{ngay} 09:16", ngay, 1, 1, 1, 10000, 100)]
    kho.ghi("nen_phut", nen)
    kho.dong()
    d = LS.do_rong_phut(ngay, tmp_path).set_index("ts")
    assert (d.loc[f"{ngay} 09:15", "adv"], d.loc[f"{ngay} 09:15", "dec"]) == (70, 30)
    assert (d.loc[f"{ngay} 09:16", "adv"], d.loc[f"{ngay} 09:16", "dec"]) == (69, 30)   # A00 sang giảm, A99 về tham chiếu
    assert d.loc[f"{ngay} 09:16", "dung"] == 1 and d.loc[f"{ngay} 09:15", "tran"] == 0
    # rổ riêng (vd VN30): chỉ đếm các mã trong rổ; trần/sàn theo masterdata
    kho = LS.KhoLichSu(tmp_path)
    kho.ghi("nen_phut", [("A01", f"{ngay} 09:17", ngay, 1, 1, 1, 10700, 100), ("A80", f"{ngay} 09:17", ngay, 1, 1, 1,
                                                                              9300, 100)])
    kho.dong()
    r = LS.do_rong_phut(ngay, tmp_path, ["A01", "A02", "A80"], 3).set_index("ts").loc[f"{ngay} 09:17"]
    assert (r["adv"], r["dec"], r["dung"], r["tran"], r["san"]) == (2, 1, 0, 1, 1)
    assert not len(LS.do_rong_phut("2026-11-17", tmp_path))


def test_hieu_chinh_nguong_theo_dai_diem():
    """Kiểm ngưỡng: chi phí tăng theo điểm -> Spearman dương, dải trên 75 tốn hơn; thiếu mẫu -> None."""
    import pandas as pd

    from src.phan_tich.kiem_chung import hieu_chinh_nguong
    diem = [5, 20, 30, 45, 60, 70, 80, 85, 92, 98] * 3
    df = pd.DataFrame({"diem_R2": diem, "chi_phi_pct": [d / 100 for d in diem]})
    h = hieu_chinh_nguong(df, "R2")
    assert h["n"] == 30 and h["spearman"] > 0.99 and h["chenh_tu_75_pct"] > 0
    assert [x["n"] for x in h["theo_dai"]] == [6, 6, 6, 6, 6]
    assert hieu_chinh_nguong(df.head(10), "R2") is None and hieu_chinh_nguong(df, "R9") is None


def test_khoi_ngoai_cuoi_ngay_bu_tung_ma(monkeypatch):
    """Vài mã đã có khối ngoại trong ngày: mã còn thiếu vẫn được bù số cuối ngày SSI (trước đây bỏ qua cả bảng)."""
    from datetime import date, datetime

    import numpy as np
    import pandas as pd

    from src import cau_hinh as CH
    from src.giao_dien.thanh_phan import bang_gia as BG
    nn = pd.DataFrame({"symbol": ["AAA", "BBB"], "nn_kl_mua": [100.0, 200.0], "nn_kl_ban": [10.0, 20.0],
                       "nn_gt_mua": [1e6, 2e6], "nn_gt_ban": [1e5, 2e5]})
    monkeypatch.setattr(BG, "_nn_ngay", lambda ngay: nn)
    d = pd.DataFrame({"symbol": ["AAA", "BBB"], "f_buy_vol": [5.0, np.nan], "f_sell_vol": [1.0, np.nan],
                      "f_buy_val": [5e4, np.nan], "f_sell_val": [1e4, np.nan], "f_net_val": [4e4, np.nan]})
    ngay = date(2026, 11, 17)
    BG._nn_cuoi_ngay(d, ngay, int(datetime(2026, 11, 17, 15, 0, tzinfo=CH.VN_TZ).timestamp() * 1000))
    assert list(d["f_buy_vol"]) == [5.0, 200.0] and d.loc[1, "f_net_val"] == 1.8e6


def test_cuoi_ngay_hom_nay_lay_khoi_ngoai_toan_san(tmp_path):
    """Sau phiên: securitiesSummary TỪNG MÃ cổ phiếu HOSE (SSI từ chối truy vấn không kèm mã) -> tổng hợp ngày mọi mã."""
    import asyncio
    from datetime import date

    from src.du_lieu import lich_su as LS
    from src.thu_thap.tai_lich_su import cuoi_ngay_hom_nay

    class Fake:
        request_count = 0

        hoi: list = []

        async def tong_hop_ma(self, symbol, tu, den, index=None):
            assert symbol is not None and tu == den == date(2026, 11, 17)
            self.hoi.append(symbol)
            self.request_count += 1
            return [{"symbol": symbol, "tradingDate": "17/11/2026", "close": "10000", "totalMatch": "100",
                     "totalForeignBuy": "50", "totalForeignSell": "20"}]

        async def tong_hop_chi_so(self, index, ngay):
            self.request_count += 1
            return []
    kho = LS.KhoLichSu(tmp_path)
    kho.conn.executemany("INSERT INTO dm_ma(symbol) VALUES (?)", [(f"{chr(65 + i // 26)}{chr(65 + i % 26)}1",) for i in range(120)] + [("E1VFVN30",)])
    f = Fake()
    kq = asyncio.run(cuoi_ngay_hom_nay(f, kho, date(2026, 11, 17), in_ra=lambda s: None))
    kho.dong()
    assert kq.so_dong["ngay_ma"] == 120 and LS.nn_du("2026-11-17", tmp_path) and not LS.nn_du("2026-11-16", tmp_path)
    assert len(f.hoi) == 120 and "E1VFVN30" not in f.hoi      # mỗi mã cổ phiếu một lần; ETF không hỏi
    # lần thử lại (chờ tự doanh): đã đủ mã -> không hỏi lại từng mã, chỉ hỏi chỉ số
    f2 = Fake()
    f2.hoi = []
    kho = LS.KhoLichSu(tmp_path)
    asyncio.run(cuoi_ngay_hom_nay(f2, kho, date(2026, 11, 17), in_ra=lambda s: None))
    kho.dong()
    assert f2.hoi == [] and f2.request_count > 0


def test_rui_ro_danh_muc(monkeypatch):
    """HHI, VaR lịch sử, thanh lý: kiểm bằng số tính tay; lịch sử chỉ lấy trước ngày mô phỏng."""
    import numpy as np
    import pandas as pd

    from src.du_lieu import lich_su as LS
    from src.phan_tich.mo_phong import rui_ro as RR
    RR._loi_suat.cache_clear()
    RR._adv.cache_clear()
    goi = []
    rng = np.random.default_rng(0)

    def nen(symbol, so_ngay=None, den=None, thu_muc=None):
        goi.append(den)
        n = so_ngay or 100
        c = 10000 * np.cumprod(1 + rng.normal(0, 0.02, n)) if symbol == "AAA" else np.full(n, 20000.0)
        return pd.DataFrame({"ngay": pd.date_range(end=den, periods=n).strftime("%Y-%m-%d"), "o": c, "h": c, "l": c,
                             "c": c, "v": 100_000.0})
    monkeypatch.setattr(LS, "nen_ngay", nen)
    RR._nganh.cache_clear()
    monkeypatch.setattr(LS, "dm_ma", lambda thu_muc=None: pd.DataFrame({"symbol": ["AAA", "BBB"], "nganh": ["Thép", None]}))
    r = RR.tinh({"AAA": (3000, 10000.0), "BBB": (1000, 10000.0)}, 50_000_000, "2026-11-13")
    assert abs(r["hhi"] - (0.75 ** 2 + 0.25 ** 2)) < 1e-12 and r["muc"] == "tập trung"
    assert r["ma_lon_nhat"] == "AAA" and abs(r["ty_trong_cp_pct"] - 80) < 1e-9 and abs(r["ty_trong_tien_pct"] - 20) < 1e-9
    # BBB chưa có ngành -> nhóm riêng, không gộp: HHI ngành = HHI mã; ngành lớn nhất là Thép 75%
    assert abs(r["hhi_nganh"] - r["hhi"]) < 1e-12 and r["nganh_lon_nhat"] == "Thép"
    assert all(d < "2026-11-13" for d in goi)                    # không nhìn trước
    assert r["so_phien_var"] == 250 and r["var"] > 0 and r["es"] >= r["var"]
    # BBB không đổi giá -> VaR chỉ đến từ 30 triệu của AAA, biến động ngày ~2% -> VaR95 khoảng 1,65·2%·30 tr
    assert 0.5e6 < r["var"] < 1.5e6
    # thanh lý: 3000 / (20% · 100.000) = 0,15 phiên
    assert abs(r["thanh_ly"]["AAA"] - 0.15) < 1e-12 and r["ma_kho_ban"] in ("AAA", "BBB")
    assert RR.tinh({"AAA": (0, 10000.0)}, 1e6, "2026-11-13") is None


def test_moc_du_lieu_bao_tre_chi_trong_phien_lien_tuc():
    from datetime import datetime

    from src.giao_dien.trang.chu import moc_du_lieu
    from src.phan_tich.mo_phong import dong_ho as DH
    t = lambda h, m, s=0: DH.ms(datetime(2026, 11, 13, h, m, s, tzinfo=VN_TZ))  # noqa: E731
    assert moc_du_lieu(t(10, 0), t(10, 0, 10), True, 30) == ("dữ liệu lúc 10:00:00", False)
    assert moc_du_lieu(t(10, 0), t(10, 0, 45), True, 30) == ("dữ liệu lúc 10:00:00, trễ 45 giây", True)
    assert moc_du_lieu(t(10, 0), t(10, 3, 5), True, 30)[0].endswith("trễ 3 phút 5 giây")
    assert moc_du_lieu(t(11, 29), t(12, 0), True, 30)[1] is False      # nghỉ trưa: đứng yên là bình thường
    assert moc_du_lieu(t(10, 0), t(10, 5), False, 30) == ("dữ liệu đến 10:00:00", False)   # ngày cũ
    assert moc_du_lieu(None, t(10, 0), True, 30) == ("chưa có dữ liệu", True)


def test_khoi_ngoai_cuoi_ngay_trong_la_khong_giao_dich(tmp_path):
    """SSI để trống khối ngoại ở mã nước ngoài không giao dịch: ngày về đủ mã thì coi là 0 và cộng được toàn sàn;
    ngày mới về một nửa số mã thì chưa cộng (cộng dở ra số sai)."""
    from src.du_lieu import lich_su as LS
    kho = LS.KhoLichSu(tmp_path)
    dong = lambda s, ng, nn, tt=0.0: (s, ng, *[None] * 13, nn, nn and nn * 10, nn and nn / 2, nn and nn * 5,  # noqa: E731
                                     None, None, tt and 1.0, tt)
    kho.ghi("ngay_ma", [dong(f"M{i:03d}", "2026-11-17", 100.0 if i % 3 else None, 1e9) for i in range(150)])
    kho.ghi("ngay_ma", [dong(f"M{i:03d}", "2026-11-18", 100.0 if i % 3 else None, 1e9) for i in range(70)])
    kho.dong()
    assert LS.nn_du("2026-11-17", tmp_path)                 # 1/3 số mã trống khối ngoại vẫn là đủ
    assert not LS.nn_du("2026-11-18", tmp_path)             # 70/150 mã: đang về dở
    t = LS.tong_ngay_ma("2026-11-17", tmp_path)
    assert t["nn_gt_mua"] == 100 * 100 * 10 and t["nn_gt_ban"] == 100 * 100 * 5 and t["gt_tt"] == 150e9
    assert LS.tong_ngay_ma("2026-11-18", tmp_path) is None
    assert not LS.co_chi_so_ngay("2026-11-17", tmp_path)
    kho = LS.KhoLichSu(tmp_path)
    cs = lambda td: ("VNINDEX", "2026-11-17", 1700.0, *[None] * 11, None, td, None, td, 1.0, 0.0, 1.0, 0.0)  # noqa: E731
    kho.ghi("ngay_chi_so", [cs(0.0)])
    kho.dong()
    assert LS.co_chi_so_ngay("2026-11-17", tmp_path) and not LS.co_chi_so_ngay("2026-11-17", tmp_path, can_tu_doanh=True)
    kho = LS.KhoLichSu(tmp_path)
    kho.ghi("ngay_chi_so", [cs(5e9)])
    kho.dong()
    assert LS.co_chi_so_ngay("2026-11-17", tmp_path, can_tu_doanh=True)


def test_lenh_tai_lich_su_co_du_ham_cho_moi_che_do():
    """`py cong_cu/tai_lich_su.py --cuoi-ngay` từng hỏng vì thiếu import (NameError lúc chạy, không lúc nạp)."""
    import importlib.util
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "cong_cu" / "tai_lich_su.py"
    spec = importlib.util.spec_from_file_location("cli_tai_lich_su", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert all(callable(getattr(m, f, None)) for f in ("cap_nhat", "cuoi_ngay_hom_nay", "tai_ma"))


def test_san_mo_phong_bang_lan_va_tim_lan():
    import pandas as pd
    from src.giao_dien.trang import san_mo_phong as SM
    m0 = {"tb": {"chi_phi_tv": 0.31, "H1": 50, "H3": None, "H5": 0}, "cach": {"K1": 100, "K4": 2, "K5": 0, "K7": 50, "H2": 0}}
    m1 = {"tb": {"chi_phi_tv": 0.16, "H1": 52, "H3": None, "H5": 74}, "cach": {"K1": 20, "K4": 3, "K5": 0, "K7": 22, "H2": 0}}
    m0["ids"], m1["ids"] = [3], [9]
    h = SM.bang_lan([m0, m1], {3: 4, 9: 5}, {3: 4, 9: 1}, {3: 1, 9: 7})
    assert "#1" in h and "#7" in h and "Lần đầu" in h and "Ít lệnh (1 lệnh)" in h
    assert "<span class='d tot'>▼ 80</span>" in h and "<span class='d xau'>▲ 74</span>" in h   # khớp ngay, lỡ cơ hội
    assert "▲ 1<" not in h and "class='d tot'>▼</span>" in h        # đổi dưới 10 không ghi; chi phí giảm
    ds = pd.DataFrame({"ma": ["FPT, VNM", "MCH"], "ngay_tap": ["2026-11-05", "2026-11-06"],
                       "ngay_du_lieu": ["2026-10-30", "2026-11-04"], "den_ngay": [None, None]})
    assert list(SM.tim_lan(ds, "vnm")["ma"]) == ["FPT, VNM"]
    assert list(SM.tim_lan(ds, "04/11")["ma"]) == ["MCH"]
    assert len(SM.tim_lan(ds, "")) == 2


def test_ro_vn30_lay_tu_file_ngay_khi_ssi_chua_tra(tmp_path):
    """Kho lịch sử chưa có rổ VN30 từ SSI: lấy rổ bộ ghi trực tiếp đã ghi (ssi_vn30/ws), không lấy rest_vn30."""
    import sqlite3
    from src.du_lieu import lich_su as LS
    c = sqlite3.connect(tmp_path / "2026-11-18.sqlite")
    c.execute("CREATE TABLE quote (symbol, ts_ms, last_price, src)")
    c.executemany("INSERT INTO quote VALUES (?, 0, 1, 'ssi_vn30')", [(f"V{i:02d}",) for i in range(30)])
    c.executemany("INSERT INTO quote VALUES (?, 0, 1, 'ssi_hose')", [(f"H{i:02d}",) for i in range(50)])
    c.commit()
    c.close()
    c = sqlite3.connect(tmp_path / "2026-11-19.sqlite")       # file dựng từ nến: mọi mã là rest_vn30 -> bỏ qua
    c.execute("CREATE TABLE quote (symbol, ts_ms, last_price, src)")
    c.executemany("INSERT INTO quote VALUES (?, 0, 1, 'rest_vn30')", [(f"X{i:03d}",) for i in range(300)])
    c.commit()
    c.close()
    ds = LS.vn30(tmp_path)
    assert len(ds) == 30 and ds[0] == "V00"
    import json
    kho = LS.KhoLichSu(tmp_path) if hasattr(LS, "KhoLichSu") else None
    if kho is not None:                 # SSI trả cả sàn cho rổ VN30: bỏ, dùng rổ từ file ngày
        kho.conn.execute("INSERT OR REPLACE INTO meta VALUES ('vn30', ?)", (json.dumps([f"X{i:03d}" for i in range(300)]),))
        kho.conn.commit()
        assert LS.vn30(tmp_path)[0] == "V00"


def test_lenh_dieu_kien_mua_kich_hoat_dat_lenh_lo():
    """Lệnh điều kiện mua: giá khớp giảm về ≤ giá kích hoạt -> tự đặt LO mua ở giá đặt; thiếu sức mua -> tự hủy."""
    import pandas as pd
    from types import SimpleNamespace as NS
    from src.phan_tich.mo_phong import lenh_dk as LDK
    sua, dat = [], []
    nk = NS(cap_nhat_lenh_dk=lambda i, **kw: sua.append(kw))
    nguon = NS(thong_tin_ma=lambda s: NS(san=18900, tran=21700))
    a = pd.DataFrame({"ts_ms": [1, 2, 3], "last_price": [20300, 20100, 19950]})
    dk = {"id": 1, "symbol": "ACB", "loai": "mua_duoi", "sl": 20000, "sl_gh": 19950, "kl": 1000, "trang_thai": "cho",
          "kiem_ms": 0}
    tb = LDK._xu_ly_mua(nk, nguon, dict(dk), a, NS(suc_mua=1e9), 3, "LT_SANG", lambda yd: dat.append(yd) or 99)
    assert dat and dat[0].chieu == "MUA" and dat[0].gia == 19950 and dat[0].kl == 1000 and dat[0].loai == "LO"
    assert sua[-1]["trang_thai"] == "da_dat" and any("mua ảo #99" in x for x in tb)
    sua.clear(); dat.clear()
    LDK._xu_ly_mua(nk, nguon, dict(dk), a, NS(suc_mua=1e6), 3, "LT_SANG", lambda yd: dat.append(yd) or 99)
    assert not dat and sua[-1]["trang_thai"] == "huy"
    sua.clear()
    LDK._xu_ly_mua(nk, nguon, dict(dk), a.iloc[:1], NS(suc_mua=1e9), 1, "LT_SANG", lambda yd: 99)
    assert sua[-1] == {"kiem_ms": 1}      # chưa chạm: chỉ ghi đã kiểm tới đâu


def test_lenh_gtc_dat_lai_phan_con_lai_phien_sau():
    """GTC: phiên đầu đặt LO; lệnh còn chờ thì không đặt thêm; hết phiên khớp một phần thì phiên sau đặt phần còn lại."""
    import pandas as pd
    from datetime import datetime
    from types import SimpleNamespace as NS
    from src import cau_hinh as CH
    from src.phan_tich.mo_phong import lenh_dk as LDK
    ms = lambda d, h: int(datetime(2026, 11, d, h, tzinfo=CH.VN_TZ).timestamp() * 1000)  # noqa: E731
    sua, dat, lenh = [], [], pd.DataFrame()
    nk = NS(cap_nhat_lenh_dk=lambda i, **kw: sua.append(kw), ds_lenh=lambda: lenh)
    nguon = NS(thong_tin_ma=lambda s: NS(san=18900, tran=21700))
    tk = NS(suc_mua=1e9, vi_tri={})
    dk = {"id": 1, "symbol": "ACB", "loai": "gtc_mua", "sl_gh": 20000, "kl": 1000, "trang_thai": "cho",
          "tu_ngay": "2026-11-16", "lenh_id": None}
    LDK._xu_ly_gtc(nk, nguon, dict(dk), tk, ms(16, 10), "LT_SANG", "2026-11-16", lambda yd: dat.append(yd) or 7)
    assert dat[-1].gia == 20000 and dat[-1].kl == 1000 and sua[-1]["trang_thai"] == "gtc"
    dk.update(trang_thai="gtc", lenh_id=7)
    lenh = pd.DataFrame({"id": [7], "ts_dat_ms": [ms(16, 10)], "ts_ket_thuc_ms": [None], "kl_khop_tt": [0]})
    nk.ds_lenh = lambda: lenh
    n = len(dat)
    LDK._xu_ly_gtc(nk, nguon, dict(dk), tk, ms(16, 11), "LT_SANG", "2026-11-16", lambda yd: dat.append(yd) or 8)
    assert len(dat) == n                                  # lệnh hôm nay còn chờ khớp
    lenh = pd.DataFrame({"id": [7], "ts_dat_ms": [ms(16, 10)], "ts_ket_thuc_ms": [ms(16, 15)], "kl_khop_tt": [400]})
    nk.ds_lenh = lambda: lenh
    LDK._xu_ly_gtc(nk, nguon, dict(dk), tk, ms(17, 10), "LT_SANG", "2026-11-17", lambda yd: dat.append(yd) or 8)
    assert dat[-1].kl == 600 and sua[-1]["lenh_id"] == 8
    assert LDK._xu_ly_gtc(nk, nguon, {**dk, "tu_ngay": "2026-11-20"}, tk, ms(17, 10), "LT_SANG", "2026-11-17",
                          lambda yd: 1/0) == []           # chưa tới ngày hiệu lực


def test_dong_nguon_truoc_khi_thay_file_phien():
    """Windows không cho xóa file đang mở: trước khi dựng lại phiên, đóng nguồn của đúng ngày đó (ngày khác giữ nguyên)."""
    from datetime import date
    from src.du_lieu import phien_ssi as PS
    from src.giao_dien.thanh_phan import chung as C
    assert C._dong_nguon in PS.TRUOC_KHI_THAY
    dong = []

    class Gia:
        def __init__(self, t):
            self.t = t

        def dong(self):
            dong.append(self.t)
    C._DANG_MO.clear()
    C._DANG_MO[("x", date(2026, 10, 30))] = Gia("30")
    C._DANG_MO[("x", date(2026, 10, 31))] = Gia("31")
    C._dong_nguon(date(2026, 10, 30))
    assert dong == ["30"] and list(C._DANG_MO) == [("x", date(2026, 10, 31))]
    C._DANG_MO.clear()


def test_loc_vn30_khong_tra_ca_san():
    """Nhóm VN30: file đánh dấu cả sàn là VN30 thì lọc theo rổ của kho; không có rổ thì bảng trống, không hiện cả sàn."""
    import pandas as pd
    from types import SimpleNamespace as NS
    from src.giao_dien.thanh_phan import bang_gia as BG
    d = pd.DataFrame({"symbol": ["ACB", "FPT", "AAA", "VIX"]})
    assert list(BG.loc_nhom(d, NS(vn30=["ACB", "FPT"]), "", "VN30")["symbol"]) == ["ACB", "FPT"]
    ca_san = NS(vn30=[f"M{i}" for i in range(300)] + ["ACB"])
    BG_LS = __import__("src.du_lieu.lich_su", fromlist=["x"])
    old = BG_LS.vn30
    try:
        BG_LS.vn30 = lambda thu_muc=None: ["ACB"]
        assert list(BG.loc_nhom(d, ca_san, "", "VN30")["symbol"]) == ["ACB"]
        BG_LS.vn30 = lambda thu_muc=None: []
        assert BG.loc_nhom(d, NS(vn30=[]), "", "VN30").empty
    finally:
        BG_LS.vn30 = old
    assert len(BG.loc_nhom(d, NS(vn30=[]), "", "Toàn HOSE")) == 4


def test_ro_vn30_mot_ma_la_hong(monkeypatch):
    """Kho lưu rổ VN30 chỉ 1 mã (gặp thật trên máy người dùng) là hỏng: không dùng, --ro-vn30 lấy lại."""
    from src.du_lieu import lich_su as LS
    monkeypatch.setattr(LS, "VN30_MIN", 20)
    assert not LS.ro_hop_le(["ACB"]) and LS.ro_hop_le([f"M{i}" for i in range(30)])
    assert not LS.ro_hop_le([f"M{i}" for i in range(300)])


def test_moc_doi_kho_tinh_ca_file_wal(tmp_path):
    """Kho lịch sử chạy WAL: nến vừa ghi nằm ở file -wal, file chính chưa đổi giờ sửa. Khóa bộ nhớ đệm phải đổi theo
    (lỗi thật: mở máy lúc 10h, nến 9h–10h đã tải mà biểu đồ vẫn trống tới khi khởi động lại)."""
    import os
    from src.du_lieu import lich_su as LS
    kho = LS.KhoLichSu(tmp_path)
    p = LS.duong_dan(tmp_path)
    os.utime(p, (1_000_000, 1_000_000))
    kho.conn.execute("INSERT OR REPLACE INTO meta VALUES ('x', '1')")
    kho.conn.commit()
    w = p.with_name(p.name + "-wal")
    assert w.exists() and LS.moc_doi(tmp_path) == w.stat().st_mtime > 1_000_000
    kho.dong()


def test_phien_can_bu_khi_mo_may_ngoai_gio():
    """Mở máy 00:10 thứ Bảy 21/11: phiên cần bù là thứ Sáu 20/11. Trước 9h ngày giao dịch: phiên hôm trước."""
    from datetime import date, datetime
    from src import cau_hinh as CH
    from src.thu_thap import tai_lich_su as TL
    t = lambda d, h, m=0: datetime(2026, 11, d, h, m, tzinfo=CH.VN_TZ)  # noqa: E731
    assert TL.phien_da_xong(t(21, 0, 10)) == date(2026, 11, 20)
    assert TL.phien_gan_nhat(date(2026, 11, 21), t(21, 0, 10)) == date(2026, 11, 20)
    assert TL.phien_da_xong(t(20, 14)) == date(2026, 11, 19) and TL.phien_da_xong(t(20, 15, 1)) == date(2026, 11, 20)
    assert TL.phien_gan_nhat(date(2026, 11, 20), t(20, 8)) == date(2026, 11, 19)
    assert TL.phien_gan_nhat(date(2026, 11, 20), t(20, 10)) == date(2026, 11, 20)


def test_bang_gia_bu_tu_nen_phut_ssi_khi_bo_ghi_tat():
    """Ảnh cuối của bộ ghi lúc 13:15, nến SSI tới 14:45: giá, tổng KL, GT, cao/thấp lấy từ SSI; sổ lệnh ước tính quanh
    giá. Mã có ảnh mới hơn nến thì giữ nguyên (GT không bị xóa trắng: bản đồ nhiệt cần nó)."""
    import pandas as pd
    from types import SimpleNamespace as NS
    from src.phan_tich.mo_phong import dong_ho as DH
    t1315, t1445 = 1_000_000_000, 1_000_000_000 + 90 * 60_000
    d = pd.DataFrame({"symbol": ["ACB", "FPT"], "ts_ms": [t1315, t1445 + 120_000], "last_price": [20000, 45000],
                      "total_vol": [1000, 5000], "total_val": [2e7, 2.2e8], "high_price": [20100, 45100],
                      "low_price": [19900, 44900], "bid_price1": [19950, 44950], "ask_price1": [20000, 45000],
                      "last_vol": [100, 200]})
    s = pd.DataFrame({"symbol": ["ACB", "FPT"], "ts_ms": [t1445, t1445], "c": [20300, 46000], "h": [20400, 46000],
                      "l": [19800, 44000], "v": [9000, 9999], "gt": [1.8e8, 4.6e8], "h1": [20300, 46000],
                      "l1": [20300, 46000], "v1": [500, 600]})
    st_ = pd.DataFrame({"ceiling_price": [21400, 48150], "floor_price": [18600, 41850]}, index=["ACB", "FPT"])
    x = DH.NguonNgay._bu_cac_ma(NS(tong_phut_ssi=lambda den: s, static=st_), d, t1445 + 200_000)
    a, f = x.iloc[0], x.iloc[1]
    assert a["last_price"] == 20300 and a["total_vol"] == 9000 and a["high_price"] == 20400 and a["low_price"] == 19800
    assert a["total_val"] == 1.8e8 and a["bid_price1"] == 20300 and a["ask_price1"] == 20350 and a["last_vol"] == 500
    assert f["last_price"] == 45000 and f["bid_price1"] == 44950 and f["total_val"] == 2.2e8   # bộ ghi mới hơn: giữ


def test_chi_so_bu_khoang_bo_ghi_tat_giua_phien(monkeypatch):
    """Bộ ghi có 09:00–09:02 rồi tắt; nến SSI 09:00–09:05: chỉ thêm 09:03–09:05, lũy kế KL nối tiếp bộ ghi."""
    import pandas as pd
    from types import SimpleNamespace as NS
    from src.du_lieu import reader as R
    from src.phan_tich.mo_phong import dong_ho as DH
    p = 60_000
    ghi = pd.DataFrame({"ts_ms": [0, p, 2 * p], "index_code": "VN30", "value": [100.0, 101, 102],
                        "change": [0.0, 1, 2], "total_vol": [10, 20, 30]})
    monkeypatch.setattr(R, "doc_idx", lambda conn, ma, den: ghi)
    ssi = pd.DataFrame({"ts_ms": [i * p for i in range(6)], "o": 100.0, "c": [100.0, 101, 102, 103, 104, 105],
                        "v": [5, 5, 5, 7, 8, 9]})
    gia = NS(conn=None, phut_ssi=lambda ma, den: ssi, tham_chieu_chi_so=lambda ma: None, do_rong_ssi=lambda ma="VNINDEX": pd.DataFrame(),
             _kl_phut_ssi=lambda ma: pd.DataFrame({"v": [1] * 6, "gt": [1000.0] * 6}, index=[i * p for i in range(6)]),
             _dau_cuoi_phien=lambda d, ma, den, tc: d)
    d = DH.NguonNgay.chi_so_idx(gia, "VN30", 10 * p)
    assert list(d["ts_ms"] // p) == [0, 1, 2, 3, 4, 5] and list(d["value"]) == [100, 101, 102, 103, 104, 105]
    assert list(d["total_vol"]) == [10, 20, 30, 37, 45, 54]
    assert list(d["total_val"].iloc[3:]) == [1000, 2000, 3000]       # GT nối tiếp từ Σ giá × KL các cổ phiếu


def test_phien_thieu_danh_dau_sao(tmp_path):
    """Ngày đánh dấu *: không có file bộ ghi, bộ ghi bật muộn, hoặc dừng trước 14:45. Đủ 09:00–14:45 thì không."""
    import sqlite3
    from datetime import date, datetime
    from src import cau_hinh as CH
    from src.phan_tich.mo_phong import san_ao as SA

    def file(d, *gio):
        c = sqlite3.connect(tmp_path / f"2026-11-{d}.sqlite")
        c.execute("CREATE TABLE quote (symbol, ts_ms, last_price, src)")
        for h, m in gio:
            ts = int(datetime(2026, 11, int(d), h, m, tzinfo=CH.VN_TZ).timestamp() * 1000)
            c.execute("INSERT INTO quote VALUES ('ACB', ?, 20000, 'ws')", (ts,))
        c.commit()
        c.close()
    file("13", (9, 0), (14, 46))
    file("16", (9, 0), (13, 20))
    file("17", (11, 0), (14, 50))
    assert not SA.phien_thieu(date(2026, 11, 13), tmp_path)
    assert SA.phien_thieu(date(2026, 11, 16), tmp_path) and SA.phien_thieu(date(2026, 11, 17), tmp_path)
    assert SA.phien_thieu(date(2026, 11, 18), tmp_path)


def test_anh_chup_noi_tu_nen_ssi_sau_khi_bo_ghi_dung(monkeypatch):
    """Bộ ghi dừng 13:20:30; nến SSI 13:20–13:22: nối ảnh ước tính từ 13:21 (giá theo nến, KL lũy kế nối tiếp), nhãn
    uoc_ssi; mốc cuối dữ liệu kéo tới hết nến SSI cuối. Phiên chưa xong (đang trong giờ) thì không nối."""
    import pandas as pd
    from datetime import date, datetime, time
    from types import SimpleNamespace as NS
    from src import cau_hinh as CH
    from src.luat import hose as H
    from src.du_lieu import lich_su as LS
    from src.phan_tich.mo_phong import dong_ho as DH
    ng = date(2026, 11, 20)
    ms = lambda h, m, s=0: int(datetime(2026, 11, 20, h, m, s, tzinfo=CH.VN_TZ).timestamp() * 1000)  # noqa: E731
    ghi = pd.DataFrame({"ts_ms": [ms(13, 20, 30)], "src": "ws", "symbol": "ACB", "last_price": 20000,
                        "total_vol": 1000, "total_val": 20_000_000, "open_price": 19900, "high_price": 20100,
                        "low_price": 19800, "bid_price1": 19950})
    nen = pd.DataFrame({"ts": ["2026-11-20 13:20", "2026-11-20 13:21", "2026-11-20 13:22"], "o": [20000.0] * 3,
                        "h": [20000.0, 20200, 20300], "l": [20000.0] * 3, "c": [20000.0, 20200, 20300],
                        "v": [100, 400, 800], "ts_ms": [ms(13, 20), ms(13, 21), ms(13, 22)]})
    n = DH.NguonNgay.__new__(DH.NguonNgay)
    n.ngay, n.thu_muc, n.uoc_tinh, n._bu, n._ssi = ng, None, False, {}, {}
    n._nap = lambda sym: ghi
    n.phut_ssi = lambda sym, den: nen
    n.thong_tin_ma = lambda sym: H.ThongTinMa("ACB", 20000, 21400, 18600)
    monkeypatch.setattr(LS, "moc_doi", lambda thu_muc=None: 1.0)
    monkeypatch.setattr(DH, "bay_gio_thuc", lambda: datetime(2026, 11, 21, 0, 30, tzinfo=CH.VN_TZ))
    d = n.anh("ACB", ms(15, 0))
    bu = d[d["src"] == "uoc_ssi"]
    assert len(bu) == 8 and bu["ts_ms"].min() >= ms(13, 21) and bu["last_price"].iloc[-1] == 20300
    assert bu["total_vol"].iloc[-1] == 1000 + 400 + 800 and bu["bid_price1"].notna().all()
    monkeypatch.setattr(DH, "bay_gio_thuc", lambda: datetime(2026, 11, 20, 13, 30, tzinfo=CH.VN_TZ))
    assert len(n.anh("ACB", ms(15, 0))) == 1
    # mốc cuối dữ liệu: phiên xong thì tới hết nến VNINDEX cuối của SSI
    monkeypatch.setattr(DH, "bay_gio_thuc", lambda: datetime(2026, 11, 21, 0, 30, tzinfo=CH.VN_TZ))
    monkeypatch.setattr(LS, "duong_dan", lambda thu_muc=None: NS(exists=lambda: True))
    monkeypatch.setattr(LS, "phut_cuoi", lambda sym, ngay, thu_muc=None: "14:45")
    n.conn = NS(execute=lambda q: NS(fetchone=lambda: (ms(13, 20, 30),)))
    assert n.ts_dau_cuoi()[1] == DH.ms_luc(ng, time(15, 0))      # phiên đã xong: tới hết phiên


def test_xu_huong_lay_nen_phut_khi_khong_co_lenh_khop(monkeypatch):
    """Không có file bộ ghi (hoặc phút không có lệnh khớp): Xu hướng dựng từ nến 1 phút SSI (giá đóng × KL)."""
    import pandas as pd
    from src.du_lieu import lich_su as LS
    from src.du_lieu import reader as R
    from src.giao_dien.thanh_phan import xu_huong as XH
    from src.phan_tich.thi_truong import xu_huong as X
    from datetime import date, time
    ng = date(2026, 11, 20)
    monkeypatch.setattr(R, "mo", lambda d, *a, **k: (_ for _ in ()).throw(FileNotFoundError()))
    monkeypatch.setattr(LS, "co_lich_su", lambda *a: True)
    ts = [f"2026-11-20 14:{m:02d}" for m in range(10, 30)]
    monkeypatch.setattr(LS, "nen_phut_ngay_du", lambda ngay, *a: pd.DataFrame(
        {"symbol": ["ACB"] * 20 + ["FPT"] * 20, "ts": ts * 2, "c": [20000.0] * 20 + [45000.0] * 19 + [46000.0],
         "h": 0.0, "l": 0.0, "v": [100] * 20 + [10] * 10 + [1000] * 10}))
    tu, den, truoc = XH.moc_khung(ng, XH._ms(ng, time(14, 46)), "10p")
    l = XH._lenh.__wrapped__(ng.isoformat(), truoc, den)
    x = X.trong_ngay(l, tu, den, truoc).set_index("symbol")
    assert x.loc["FPT", "d_ty_trong"] > 0 > x.loc["ACB", "d_ty_trong"] and round(x.loc["FPT", "pct"], 2) == 2.22


def test_chi_so_du_khung_9h_den_15h(monkeypatch):
    """Nến 1 phút chỉ có 09:15–14:29: thêm 09:00 ở tham chiếu (ATO), 14:45 = đóng cửa ngày SSI (ATC), 15:00 đi ngang.
    Chưa tới giờ nào thì không thêm điểm của giờ đó (sàn mô phỏng không nhìn trước)."""
    import pandas as pd
    from datetime import date, time
    from types import SimpleNamespace as NS
    from src.phan_tich.mo_phong import dong_ho as DH
    ng = date(2026, 11, 20)
    m = lambda h, mi: DH.ms_luc(ng, time(h, mi))  # noqa: E731
    d = pd.DataFrame({"ts_ms": [m(9, 15), m(14, 29)], "index_code": "VNINDEX", "value": [1680.0, 1685.06],
                      "change": [-9.62, -4.56], "total_vol": [1e6, 4e8], "total_val": [1e9, 1e13]})
    n = NS(ngay=ng, vn30=[], do_rong_ssi=lambda ma: pd.DataFrame(), _dong_cua_chi_so=lambda ma: {"gia_tri": 1678.68, "thay_doi": -10.94, "kl_khop": 5.2e8,
                                                  "gt_khop": 1.5e13, "so_tang": 98, "so_giam": 211, "so_dung": 86})
    x = DH.NguonNgay._dau_cuoi_phien(n, d, "VNINDEX", m(15, 5), 1689.62)
    assert [DH.tu_ms(t).strftime("%H:%M") for t in x["ts_ms"]] == ["09:00", "09:15", "14:29", "14:45", "15:00"]
    assert x["value"].iloc[0] == 1689.62 and x["value"].iloc[-2] == x["value"].iloc[-1] == 1678.68
    assert round(x["change"].iloc[-2], 2) == -10.94 and x["total_vol"].iloc[-2] == 5.2e8 and x["advances"].iloc[-2] == 98
    y = DH.NguonNgay._dau_cuoi_phien(n, d[d["ts_ms"] <= m(14, 0)], "VNINDEX", m(14, 0), 1689.62)
    assert DH.tu_ms(int(y["ts_ms"].iloc[-1])).strftime("%H:%M") == "09:15"        # 14:00: chưa có ATC


def test_chi_so_dong_cua_vn30_khong_lay_do_rong_0_cua_ssi():
    """SSI trả độ rộng VN30 = 0/0/0: điểm đóng cửa lấy độ rộng phút 14:45 dựng từ nến các mã trong rổ."""
    import pandas as pd
    from datetime import date, time
    from types import SimpleNamespace as NS
    from src.phan_tich.mo_phong import dong_ho as DH
    ng = date(2026, 11, 20)
    m = lambda h, mi: DH.ms_luc(ng, time(h, mi))  # noqa: E731
    d = pd.DataFrame({"ts_ms": [m(14, 29)], "index_code": "VN30", "value": [1786.84], "change": [-1.67]})
    dr = pd.DataFrame({"ts_ms": [m(14, 29), m(14, 45)], "advances": [8, 7], "declines": [21, 23], "no_change": [1, 0],
                       "ceiling_count": [0, 0], "floor_count": [0, 1]})
    n = NS(ngay=ng, vn30=["A"] * 30, do_rong_ssi=lambda ma: dr, _dong_cua_chi_so=lambda ma: {
        "gia_tri": 1776.35, "kl_khop": None, "gt_khop": None, "so_tang": 0, "so_giam": 0, "so_dung": 0})
    x = DH.NguonNgay._dau_cuoi_phien(n, d, "VN30", m(14, 50), 1788.51).set_index("ts_ms")
    assert (x.at[m(14, 45), "advances"], x.at[m(14, 45), "declines"], x.at[m(14, 45), "floor_count"]) == (7, 23, 1)


def test_tu_chay_tong_hop_va_kiem_chung(tmp_path, monkeypatch):
    """Ngoài giờ, ứng dụng chỉ tự tổng hợp ngày ghi chưa tổng hợp (--cap-nhat). Kiểm chứng và huấn luyện không tự chạy
    hằng ngày (chạy một lần trên toàn bộ dữ liệu rồi đóng gói)."""
    from datetime import date
    from src import cau_hinh as CH
    from src.du_lieu import reader as R
    from src.giao_dien.thanh_phan import tu_dong as TD
    from src.phan_tich.thi_truong import tong_hop as T
    p = tmp_path / "tong_hop.sqlite"
    monkeypatch.setattr(CH, "tong_hop_path", lambda: p)
    monkeypatch.setattr(R, "danh_sach_ngay", lambda *a: [date(2026, 11, 19), date(2026, 11, 20)])
    f = TD._can_phan_tich.__wrapped__
    assert f("x") == ["--cap-nhat"]                                 # chưa có file tổng hợp
    c = T.mo_tong_hop(p)
    c.execute("INSERT INTO phien (ngay, trang_thai, cap_nhat_luc) VALUES ('2026-11-19', 'DAT', '2026-11-20T15:20:00+07:00')")
    c.commit()
    assert f("x") == ["--cap-nhat"]                                 # còn 20/11 chưa tổng hợp
    c.execute("INSERT INTO phien (ngay, trang_thai, cap_nhat_luc) VALUES ('2026-11-20', 'DAT', '2026-11-20T15:20:00+07:00')")
    c.commit()
    assert f("x") == []                                             # đủ: không tự kiểm chứng / huấn luyện
    c.close()


def test_che_thong_tin_nhay_cam():
    """Số tiền kiểu 1.200.100.000 không bị coi là IP; IP thật, token, khóa bị che; mã nguồn chỉ tính gán thẳng giá trị."""
    from src.ket_noi.neo.logs import che, tim_nhay_cam
    assert tim_nhay_cam("GT 1.200.100.000 đồng, giá 5.816.064.000, bản 1.66.0, 127.0.0.1") == []
    assert che("lỗi kết nối 103.15.51.7:443") == "lỗi kết nối [đã che]:443"
    # chuỗi mẫu ghép lúc chạy: tệp kiểm thử không được chứa chuỗi giống bí mật thật (K10 quét cả thư mục tests)
    tk, mk, jw = "connection" + "Token=", "pass" + "word", "ey" + "J"
    assert che(f"wss://h/signalr?{tk}AbCdEf123456&x=1") == "wss://h/signalr?[đã che]&x=1"
    assert tim_nhay_cam(f"Bearer {jw}hbGciOiJIUzI1NiJ9.{jw}zdWIiOiIxMjM0NTY3ODkwIn0.abc") == ["token JWT"]
    assert tim_nhay_cam('{"' + mk + '": "hunter22"}') == ["khóa/mật khẩu"]
    assert tim_nhay_cam(f"{mk} = os.getenv('NEO_PASSWORD')", ma_nguon=True) == []
    assert tim_nhay_cam("NEO_PASS" + "WORD=abc12345", ma_nguon=True) == ["khóa/mật khẩu"]


def test_log_tu_che_ip_va_token(tmp_path):
    import logging
    from src.ket_noi.neo.logs import setup_logging
    f = setup_logging(tmp_path, "thu")
    try:
        logging.getLogger("x").warning("Lỗi mạng tại %s: %s", "/a", "ConnectTimeout host=10.20.30.40 " + "tok" +
                                       "en=AbCdEf123456789")
        for h in logging.getLogger().handlers:
            h.flush()
        txt = f.read_text(encoding="utf-8")
        assert "10.20.30.40" not in txt and "AbCdEf123456789" not in txt and "[đã che]" in txt
    finally:
        for h in logging.getLogger().handlers[:]:
            h.close()
        logging.getLogger().handlers[:] = []


def test_k10_tu_che_log_cu_va_bao_tep_khac(tmp_path, monkeypatch):
    """Log cũ có IP: tự che tại chỗ, không đánh trượt. Tài liệu/báo cáo có IP: trượt, chỉ ghi tên tệp và loại."""
    from src import cau_hinh as CH
    from src.phan_tich import kiem_chung as KC
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "a.log").write_text("lỗi 103.15.51.7:443", encoding="utf-8")
    monkeypatch.setattr(CH, "ROOT", tmp_path)
    r = KC.k10_an_toan()
    assert r["ket_qua"] == "DAT" and r["chi_tiet"]["da_che_log"] == 1
    assert "103.15" not in (tmp_path / "logs" / "a.log").read_text(encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "b.md").write_text("máy chủ 103.15.51.7", encoding="utf-8")
    r = KC.k10_an_toan()
    assert r["ket_qua"] == "KHONG_DAT" and r["chi_tiet"]["phat_hien"] == ["docs/b.md (địa chỉ IP)"]
    assert "103" not in r["tom_tat"]


def test_tien_do_tai_lan_dau():
    """Màn chờ lần đầu đọc đúng bước và tiến độ từ nhật ký lượt tải lịch sử mới nhất."""
    from src.giao_dien.thanh_phan import tu_dong as TD
    cu = ["--- 2026-11-20 08:00:00 giao diện khởi động tai_lich_su ---", "  Tổng hợp chỉ số: 250 ngày"]
    moi = ["--- 2026-11-21 16:59:50 giao diện khởi động tai_lich_su ---", "Rổ VN30: lưu 30 mã"]
    assert TD.tien_do_tai(cu + moi) == (1, 0.0, "", "2026-11-21 16:59:50")
    b, p, ct, _ = TD.tien_do_tai(cu + moi + ["Danh mục: 400 cổ phiếu HOSE, rổ VN30 30 mã",
                                            "  Nến 1 phút ACB      (11/33): 60.000 nến từ 21/11/2025"])
    assert (b, ct) == (2, "11/33 mã") and abs(p - (1 + 11 / 33) / 6) < 1e-9
    assert TD.tien_do_tai(moi + ["  Nến 1 phút toàn sàn: 100/400 mã, 5.000 nến"])[:3] == (3, (2 + .25) / 6, "100/400 mã")
    assert TD.tien_do_tai(moi + ["  Nến ngày: 90.000 dòng"])[:3] == (5, 4 / 6, "")
    assert TD.tien_do_tai(moi + ["  Tổng hợp ngày từng mã: 98.000 dòng"])[0] == 6
    assert TD.tien_do_tai([]) == (1, 0.0, "", None)


def test_lan_dau_may_trong(tmp_path, monkeypatch):
    """Ổ đĩa trống (bản chạy mạng vừa khởi động lại): trang cần dữ liệu thị trường hiện màn chờ."""
    from src import cau_hinh as CH
    from src.giao_dien.thanh_phan import tu_dong as TD
    monkeypatch.setenv("NEO_DATA_DIR", str(tmp_path))
    assert CH.data_dir() == tmp_path
    assert TD.lan_dau()


def test_do_rong_vn30_cuoi_ngay_tu_dem(tmp_path):
    """SSI trả 0 tăng/giảm/đứng cho VN30: thẻ chỉ số trang chủ (bản chạy mạng) tự đếm trong rổ từ giá đóng cửa."""
    import json

    from src.du_lieu import lich_su as LS
    ngay = "2026-11-20"
    kho = LS.KhoLichSu(tmp_path)
    kho.conn.execute("INSERT OR REPLACE INTO meta VALUES ('vn30', ?)", (json.dumps(["AAA", "BBB", "CCC"]),))
    kho.conn.commit()
    # đóng cửa/thay đổi: AAA +500 (chạm trần 10.700), BBB −200, CCC đứng giá
    kho.ghi("ngay_ma", [(s, ngay, None, None, None, d, None, ch) + (None,) * 15
                        for s, d, ch in (("AAA", 10700, 700), ("BBB", 9800, -200), ("CCC", 10000, 0))])
    kho.ghi("tran_san", [(s, ngay, "HOSE", 10700, 9300, 10000) for s in ("AAA", "BBB", "CCC")])
    kho.ghi("ngay_chi_so", [("VN30", ngay, 1786.84, -1.67, -0.09, 2e8, 6e12) + (None,) * 2 + (0, 0, 0, 0, 0)
                            + (None,) * 8])
    kho.ghi("nen_phut", [("VN30", f"{ngay} 09:15", ngay, 1, 1, 1, 1788.0, 10)])
    kho.dong()
    r = LS.chi_so_trong_ngay("VN30", ngay, tmp_path).iloc[-1]
    assert (r["advances"], r["declines"], r["no_change"], r["ceiling_count"], r["floor_count"]) == (1, 1, 1, 1, 0)


def test_goi_du_lieu_dong_mo(tmp_path):
    """Gói dữ liệu đã ghi: đóng gói lấy cả phần còn trong -wal, bỏ nhật ký người dùng; mở gói chỉ bù tệp còn thiếu."""
    import sqlite3

    from src.du_lieu import goi_du_lieu as GD
    nguon, goi, dich = tmp_path / "data", tmp_path / "goi", tmp_path / "moi"
    (nguon / "mo_hinh" / "A1").mkdir(parents=True)
    (nguon / "mo_hinh" / "A1" / "the_mo_hinh.json").write_text("{}", encoding="utf-8")
    (nguon / "nguoi_dung").mkdir()
    (nguon / "nguoi_dung" / "nhat_ky.sqlite").write_bytes(b"rieng tu")
    c = sqlite3.connect(nguon / "2026-11-20.sqlite")
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE t(x)")
    c.execute("INSERT INTO t VALUES (42)")
    c.commit()                                  # chưa checkpoint: dòng 42 vẫn nằm trong -wal
    sqlite3.connect(nguon / "ssi_lich_su.sqlite").execute("CREATE TABLE u(y)").connection.close()
    dm = GD.dong_goi(nguon, goi, bao=lambda m: None)
    c.close()
    assert {t["ten"] for t in dm["tep"]} == {"2026-11-20.sqlite", "ssi_lich_su.sqlite", "mo_hinh"}
    assert not list(goi.glob("*nhat_ky*"))
    dich.mkdir()
    (dich / "ssi_lich_su.sqlite").write_bytes(b"")          # đã có: không ghi đè
    assert {t["ten"] for t in GD.can_mo(goi, dich)} == {"2026-11-20.sqlite", "mo_hinh"}
    assert GD.mo_goi(goi, dich, bao=lambda m: None) == 2
    assert sqlite3.connect(dich / "2026-11-20.sqlite").execute("SELECT x FROM t").fetchall() == [(42,)]
    assert (dich / "mo_hinh" / "A1" / "the_mo_hinh.json").exists() and (dich / "ssi_lich_su.sqlite").stat().st_size == 0
    assert GD.can_mo(goi, dich) == [] and not list(dich.glob(".*dang_mo"))
    assert GD.can_mo(tmp_path / "khong_co", dich) == []


def test_len_github_tu_luu_phien_moi(tmp_path, monkeypatch):
    """Phiên bộ ghi vừa ghi xong được nén và đẩy lên du_lieu_goc/ của GitHub một lần; không có khóa thì không làm gì."""
    import base64
    import json
    import sqlite3

    from src.du_lieu import goi_du_lieu as GD
    sqlite3.connect(tmp_path / "2026-11-20.sqlite").execute("CREATE TABLE t(x)").connection.close()
    sqlite3.connect(tmp_path / "2026-11-19.sqlite").execute("CREATE TABLE t(x)").connection.close()
    kho = {"du_lieu_goc/danh_muc.json": json.dumps({"tep": [{"ten": "2026-11-20.sqlite"}]}).encode()}

    class Tra:
        def __init__(self, ma, j=None):
            self.status_code, self._j = ma, j

        def json(self):
            return self._j

        def raise_for_status(self):
            assert self.status_code < 400

    def gh(pt, duong, token, json=None):
        assert token == "khoa-thu"
        if pt == "GET":
            return Tra(200, {"content": base64.b64encode(kho[duong]).decode(), "sha": "s"}) if duong in kho else Tra(404)
        kho[duong] = base64.b64decode(json["content"])
        return Tra(201)

    monkeypatch.setattr(GD, "_gh", gh)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert GD.len_github(bao=lambda m: None, dich=tmp_path) == []
    monkeypatch.setenv("GITHUB_TOKEN", "khoa-thu")
    assert GD.len_github(bao=lambda m: None, dich=tmp_path) == ["2026-11-19.sqlite"]
    assert "du_lieu_goc/2026-11-19.sqlite.xz" in kho
    assert [t["ten"] for t in json.loads(kho["du_lieu_goc/danh_muc.json"])["tep"]] == ["2026-11-19.sqlite",
                                                                                          "2026-11-20.sqlite"]
    assert GD.len_github(bao=lambda m: None, dich=tmp_path) == []                       # đã lên kho: không đẩy lại


def test_ket_nhat_ky_ma_hoa_rieng_tung_tai_khoan(tmp_path, monkeypatch):
    """Két nhật ký: lưu lên GitHub đã mã hóa, tên két không lộ tài khoản; máy khác đăng nhập cùng tài khoản lấy về được;
    tài khoản khác không mở được; sai chìa không giải mã được; máy sửa sau thì đẩy bản mới lên."""
    import base64
    import hashlib
    import os
    import sqlite3

    import pytest
    from cryptography.fernet import InvalidToken

    from src.du_lieu import ket_nhat_ky as KET
    kho: dict[str, bytes] = {}

    class Tra:
        def __init__(self, ma, j=None, noi=b""):
            self.status_code, self._j, self.content = ma, j, noi

        def json(self):
            return self._j

        def raise_for_status(self):
            assert self.status_code < 400

    def gh(pt, duong, tho=False, json=None, params=None):
        if duong.startswith("git/"):
            return Tra(200, {"object": {"sha": "m"}})
        ten = duong.removeprefix("contents/")
        sha = lambda b: hashlib.sha1(b).hexdigest()  # noqa: E731
        if pt == "GET":
            return Tra(404) if ten not in kho else Tra(200, {"sha": sha(kho[ten])}, kho[ten] if tho else b"")
        kho[ten] = base64.b64decode(json["content"])
        return Tra(201, {"content": {"sha": sha(kho[ten])}})

    monkeypatch.setattr(KET, "_gh", gh)
    monkeypatch.setenv("GITHUB_TOKEN", "khoa-thu")
    monkeypatch.setenv("NHAT_KY_KHOA", "chia-bi-mat-thu")
    ma = "a1b2c3d4e5f60718"
    a, b = tmp_path / "may_a" / ma / "nhat_ky.sqlite", tmp_path / "may_b" / ma / "nhat_ky.sqlite"
    a.parent.mkdir(parents=True)
    c = sqlite3.connect(a)
    c.execute("CREATE TABLE buoi(x)")
    c.execute("INSERT INTO buoi VALUES (1)")
    c.commit()
    c.close()
    assert KET.dong_bo(ma, a) == "day_len"
    (ten, ket), = kho.items()
    assert ma not in ten and b"SQLite" not in ket                                     # tên và nội dung không lộ gì
    assert KET.dong_bo(ma, b) == "tai_ve"                                            # máy khác, cùng tài khoản
    assert sqlite3.connect(b).execute("SELECT x FROM buoi").fetchall() == [(1,)]
    assert KET.dong_bo("ffffffffffffffff", tmp_path / "khac" / "nhat_ky.sqlite") == "giu"   # tài khoản khác: két khác
    monkeypatch.setenv("NHAT_KY_KHOA", "chia-sai")
    with pytest.raises(InvalidToken):
        KET._fernet(ma).decrypt(ket)
    monkeypatch.setenv("NHAT_KY_KHOA", "chia-bi-mat-thu")
    assert KET.dong_bo(ma, a) == "giu"                                               # không ai sửa: không làm gì
    c = sqlite3.connect(a)                                                           # máy A tập thêm
    c.execute("INSERT INTO buoi VALUES (2)")
    c.commit()
    c.close()
    t = KET._luc(a) + 120
    os.utime(a, (t, t))
    KET.quet_va_day(goc=a.parent.parent, bao=lambda m: None)                          # luồng nền đẩy lên
    assert KET.dong_bo(ma, b) == "tai_ve"                                            # máy B đăng nhập lại: có bản mới
    assert sqlite3.connect(b).execute("SELECT COUNT(*) FROM buoi").fetchone() == (2,)
    monkeypatch.delenv("NHAT_KY_KHOA")
    assert KET.dong_bo(ma, a) == "tat"


def test_k11_bo_anh_truoc_phien_va_phien_ghi_do_dang(monkeypatch):
    """K11: ảnh chụp trước 09:00 (số phiên trước) không được tính; phiên bộ ghi dừng trước 14:45 bị bỏ và ghi tên."""
    from datetime import date, time
    import pandas as pd
    from src.du_lieu import lich_su as LS
    from src.du_lieu import reader as R
    from src.phan_tich import kiem_chung as KC
    from src.phan_tich.mo_phong.dong_ho import ms_luc
    d1, d2 = date(2026, 11, 4), date(2026, 11, 20)

    def anh(d, gio, kl):
        return {"symbol": "ACB", "ts_ms": ms_luc(d, gio), "total_vol": kl, "total_val": kl * 25.0,
                "open_price": 25.0, "high_price": 26.0, "low_price": 24.0}
    quote = {d1: pd.DataFrame([anh(d1, time(1, 11), 9_999_999), anh(d1, time(14, 50), 1000)]),
             d2: pd.DataFrame([anh(d2, time(13, 21), 400)])}
    ssi = pd.DataFrame([{"symbol": "ACB", "kl_khop": 1000, "gt_khop": 25000.0, "mo": 25.0, "cao": 26.0, "thap": 24.0}])

    class _C:
        def __init__(self, d): self.d = d
        def close(self): pass
    monkeypatch.setattr(LS, "co_lich_su", lambda *a: True)
    monkeypatch.setattr(LS, "ngay_ma", lambda **k: ssi)
    monkeypatch.setattr(R, "danh_sach_ngay", lambda *a: [d1, d2])
    monkeypatch.setattr(R, "mo", lambda d, *a: _C(d))
    monkeypatch.setattr(R, "doc_quote", lambda c, tu_ms=0, **k: quote[c.d][quote[c.d]["ts_ms"] >= tu_ms])
    kq = KC.k11_neo_ssi()
    assert kq["ket_qua"] == "DAT" and kq["chi_tiet"]["so_ma_ngay"] == 1
    assert kq["chi_tiet"]["phien_bo"] == ["20/11 (bộ ghi dừng 13:21)"] and "20/11" in kq["tom_tat"]


def test_loc_nhom_bang_rong_khong_loi():
    """23/11/2026: reboot giờ nghỉ trưa -> file ngày có nhưng chưa có khung giá, bảng rỗng không cột -> KeyError 'symbol'."""
    import pandas as pd
    from src.giao_dien.thanh_phan import bang_gia as BG
    for nhom in BG.NHOM:
        assert BG.loc_nhom(pd.DataFrame(), None, "", nhom).empty
    assert BG.loc_nhom(pd.DataFrame(), None, "FPT", "VN30").empty


def test_nguon_ngay_doc_lai_danh_muc_khi_mo_truoc_bo_ghi(tmp_path):
    """23/11/2026: reboot -> trang mở NguonNgay trước khi bộ ghi ghi danh mục; danh mục đọc một lần nên bảng giá rỗng
    mãi dù giá đã về. Nay lam_moi() đọc lại danh mục."""
    from datetime import date, datetime
    from src.du_lieu.store import DayStore
    from src.ket_noi.neo.config import VN_TZ
    from src.phan_tich.mo_phong import dong_ho as DH
    ngay = date(2026, 11, 23)
    s = DayStore(tmp_path, ngay)
    n = DH.NguonNgay(ngay, tmp_path)
    assert n.ds_ma() == []
    s.add_stock("ssi_hose", {"symbol": "FPT", "tradingDate": "23/11/2026", "refPrice": 45000, "ceilingPrice": 48150,
                             "floorPrice": 41850, "closePrice": 45100, "bidPrice1": 45000, "bidVol1": 100},
                datetime(2026, 11, 23, 13, 0, 5, tzinfo=VN_TZ))
    s.close()
    n.lam_moi()
    assert n.ds_ma() == ["FPT"]
    n.dong()


def test_trang_thai_du_lieu_tach_tung_mat_xich():
    """Nghỉ trưa / đầu phiên chiều không bị gọi là trễ; trễ khi bộ ghi chạy khác với bộ ghi dừng."""
    from datetime import datetime
    from src import cau_hinh as CH
    from src.thu_thap.trang_thai import phan_loai
    d = lambda h, m, s=0: datetime(2026, 11, 25, h, m, s, tzinfo=CH.VN_TZ)  # noqa: E731  thứ Tư, ngày giao dịch
    ms = lambda x: int(x.timestamp() * 1000)  # noqa: E731
    ma = lambda now, moi, bo_ghi=True: phan_loai(now, ms(moi) if moi else None, bo_ghi, 30).ma  # noqa: E731
    assert ma(d(12, 0), d(11, 30)) == "NGHI_TRUA"
    assert ma(d(13, 0, 30), d(11, 30)) == "CHO_DU_LIEU"           # vừa hết nghỉ trưa: chờ, chưa phải trễ
    assert phan_loai(d(13, 5), ms(d(11, 30)), True, 30).tre_giay == 300    # trễ tính từ 13:00, không từ 11:30
    assert ma(d(10, 0, 10), d(10, 0)) == "TRUC_TIEP"
    assert ma(d(10, 1), d(10, 0)) == "TRE"
    assert ma(d(10, 1), d(10, 0), False) == "BO_GHI_DUNG"
    assert ma(d(9, 5), d(9, 4, 59)) == "DINH_KY"
    assert ma(d(8, 30), None, False) == "TRUOC_PHIEN" and ma(d(15, 30), d(14, 45), False) == "DA_DONG_CUA"
    assert ma(datetime(2026, 11, 24, 10, 0, tzinfo=CH.VN_TZ), None, False) == "NGAY_NGHI"    # lễ (ngay_nghi.json)
    assert not phan_loai(d(12, 0), None, False).co_van_de and phan_loai(d(10, 1), ms(d(10, 0)), True).co_van_de


def test_so_phien_thoat_vi_the():
    """KL ÷ (KL bình quân 20 phiên × tỷ lệ tham gia); thiếu bình quân thì không ước tính."""
    from src.phan_tich.lenh.phieu import so_phien_thoat
    assert so_phien_thoat(200_000, 1_000_000, 10) == 2.0
    assert so_phien_thoat(50_000, 1_000_000, 10) == 0.5
    assert so_phien_thoat(1000, None, 10) is None and so_phien_thoat(1000, 0, 10) is None


def test_vnindex_bu_khoi_ngoai_khi_cot_la_so_nguyen(tmp_path):
    """Trang chủ từng lỗi TypeError: cột khối ngoại VNINDEX toàn số 0 nguyên, gán tổng từng mã (số thực) bị pandas từ chối."""
    from src.du_lieu import lich_su as LS
    ngay = "2026-11-25"
    kho = LS.KhoLichSu(tmp_path)
    kho.ghi("ngay_chi_so", [("VNINDEX", ngay, 1700.0) + (None,) * 15 + (0, 0, 0, 0)])
    kho.ghi("ngay_ma", [(s, ngay, *[None] * 13, 10.25, 1.25e9, 3.5, 2.5e8) + (None,) * 4 for s in ("AAA", "BBB")])
    kho.dong()
    r = LS.ngay_chi_so("VNINDEX", ngay, ngay, tmp_path).iloc[0]
    assert (r["nn_kl_mua"], r["nn_gt_mua"], r["nn_kl_ban"], r["nn_gt_ban"]) == (20.5, 2.5e9, 7.0, 5e8)
    kho = LS.KhoLichSu(tmp_path)        # khối ngoại từng mã chưa về (SUM toàn NULL): không lỗi, để trống
    kho.ghi("ngay_chi_so", [("VNINDEX", "2026-11-26", 1700.0) + (None,) * 15 + (0, 0, 0, 0)])
    kho.ghi("ngay_ma", [("AAA", "2026-11-26") + (None,) * 21])
    kho.dong()
    assert LS.ngay_chi_so("VNINDEX", "2026-11-26", "2026-11-26", tmp_path)["nn_gt_mua"].isna().all()


def test_ngay_nghi_le_khong_thanh_phien(tmp_path):
    """24/11/2026 thêm vào ngày nghỉ khi bộ ghi đã chạy sáng hôm đó: tệp rỗng không được liệt kê hay đẩy lên GitHub."""
    from src.du_lieu import goi_du_lieu as G
    from src.du_lieu import reader as R
    for n in ("2026-11-23", "2026-11-24"):
        (tmp_path / f"{n}.sqlite").write_bytes(b"")
    assert [d.isoformat() for d in R.danh_sach_ngay(tmp_path)] == ["2026-11-23"]
    assert [p.stem for p in G.phien_chua_luu(tmp_path, goi=tmp_path / "khong_co")] == ["2026-11-23"]
