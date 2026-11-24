"""
Đồng hồ và nguồn dữ liệu ngày (đặc tả mục 17).

Một bộ máy duy nhất cho cả chế độ trực tiếp, cuối ngày và phát lại; chỉ khác nguồn đồng hồ.
QUY TẮC VÀNG: mọi hàm phân tích nhận `bay_gio_ms` và chỉ đọc dữ liệu có ts <= bay_gio_ms.
"""

import time as _time
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pandas as pd

from src import cau_hinh as CH
from src.du_lieu import reader as R
from src.luat import hose as H
from src.phan_tich.thi_truong import chi_so as CS
from src.phan_tich.lenh import khop as K

TRUC_TIEP, CUOI_NGAY, PHAT_LAI = "TRUC_TIEP", "CUOI_NGAY", "PHAT_LAI"


def ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def tu_ms(x: int) -> datetime:
    return datetime.fromtimestamp(x / 1000, CH.VN_TZ)


def ms_luc(ngay: date, gio: time) -> int:
    return ms(datetime.combine(ngay, gio, CH.VN_TZ))


_LECH_GIO: float | None = None


def bay_gio_thuc() -> datetime:
    """Giờ thật. Riêng để KIỂM THỬ chế độ trực tiếp trên dữ liệu giả lập: đặt biến môi trường
    NEO_GIO_THU=2026-11-02T10:00:00 thì đồng hồ bắt đầu chạy từ thời điểm đó."""
    global _LECH_GIO
    import os
    gt = os.getenv("NEO_GIO_THU")
    if not gt:
        return datetime.now(CH.VN_TZ)
    if _LECH_GIO is None:
        moc = datetime.fromisoformat(gt)
        moc = moc if moc.tzinfo else moc.replace(tzinfo=CH.VN_TZ)
        _LECH_GIO = moc.timestamp() - _time.time()
    return datetime.fromtimestamp(_time.time() + _LECH_GIO, CH.VN_TZ)


# ---------------------------------------------------------------- nhận biết chế độ
def la_nghi_trua(now: datetime) -> bool:
    return time(11, 30) <= now.time() < time(13, 0)


def nhan_biet_che_do(thu_muc: Path | None = None, now: datetime | None = None) -> tuple[str, date | None]:
    """Trực tiếp nếu có file hôm nay, đang trong giờ và dữ liệu mới; cuối ngày nếu có file hôm nay; còn lại phát lại."""
    now = now or bay_gio_thuc()
    ds = [d for d in R.danh_sach_ngay(thu_muc) if d <= now.date()]
    if not ds:
        return PHAT_LAI, None
    hom_nay = now.date()
    if hom_nay in ds:
        try:
            c = R.mo(hom_nay, thu_muc)
            moi = R.ts_moi_nhat(c)
            c.close()
        except Exception:  # noqa: BLE001
            moi = None
        if moi is None:     # file hôm nay có mà chưa có dòng nào (ngày nghỉ chưa ghi lịch, bộ ghi chưa nhận được gì):
            ds.remove(hom_nay)          # xem phiên gần nhất có dữ liệu thay vì bảng trống
            return (PHAT_LAI, ds[-1]) if ds else (PHAT_LAI, None)
        cham = CH.tham_so("giao_dien", "du_lieu_cham_giay")
        trong_gio = time(9, 0) <= now.time() < time(15, 0)        # 14:45–15:00: thỏa thuận, giá chốt ATC
        if trong_gio and moi and ms(now) - moi <= cham * 1000:
            return TRUC_TIEP, hom_nay
        # Nghỉ trưa: sàn không khớp nên dữ liệu đứng yên, nhưng vẫn là phiên trực tiếp (giá chốt phiên sáng). Hai phút
        # đầu phiên chiều cũng vậy: bản ghi đầu tiên chưa kịp về thì không được rơi khỏi chế độ trực tiếp
        if (la_nghi_trua(now) or time(13, 0) <= now.time() < time(13, 2)) and moi \
                and moi >= ms_luc(hom_nay, time(11, 25)):
            return TRUC_TIEP, hom_nay
        return CUOI_NGAY, hom_nay
    return PHAT_LAI, ds[-1]


# ---------------------------------------------------------------- đồng hồ
@dataclass
class DongHoPhatLai:
    """Trạng thái đồng hồ phát lại; lưu được trong st.session_state (chỉ có số và chuỗi)."""
    ngay: date
    moc_du_lieu_ms: int
    toc_do: float = 1.0
    dang_chay: bool = False
    moc_thuc: float = field(default_factory=_time.time)

    @property
    def ket_thuc_ms(self) -> int:
        return ms_luc(self.ngay, time(14, 45, 30))

    def bay_gio_ms(self) -> int:
        if not self.dang_chay:
            return self.moc_du_lieu_ms
        v = self.moc_du_lieu_ms + int((_time.time() - self.moc_thuc) * 1000 * self.toc_do)
        return min(v, self.ket_thuc_ms)

    def _chot(self) -> None:
        self.moc_du_lieu_ms = self.bay_gio_ms()
        self.moc_thuc = _time.time()

    def chay(self) -> None:
        self._chot()
        self.dang_chay = True

    def dung(self) -> None:
        self._chot()
        self.dang_chay = False

    def doi_toc_do(self, toc_do: float) -> None:
        self._chot()
        self.toc_do = float(toc_do)

    def nhay_toi(self, dich_ms: int) -> None:
        """Chỉ cho đi về phía trước."""
        self._chot()
        self.moc_du_lieu_ms = min(max(self.moc_du_lieu_ms, int(dich_ms)), self.ket_thuc_ms)

    @property
    def het(self) -> bool:
        return self.bay_gio_ms() >= self.ket_thuc_ms


# ---------------------------------------------------------------- nguồn dữ liệu một ngày
def _chu(x) -> str | None:
    """Ô trống trong bảng static là NaN (float): coi như không có."""
    return x if isinstance(x, str) and x.strip() else None


class NguonNgay:
    """Đọc và đệm dữ liệu một ngày cho giao diện; mọi truy vấn có giới hạn `den_ms`."""

    def __init__(self, ngay: date, thu_muc: Path | None = None):
        self.ngay = ngay
        self.thu_muc = thu_muc
        self.conn = R.mo(ngay, thu_muc, phat_lai=True)
        self.nguon = R.nguon_cua_ma(self.conn)
        self.static = R.doc_static(self.conn).set_index("symbol")
        self.vn30 = R.ma_vn30(self.conn)
        if len(self.vn30) > 40:     # file đánh dấu "VN30" cho cả sàn (dựng khi chưa có rổ): lọc theo rổ VN30 của SSI
            from src.du_lieu import lich_su as LS
            ro = set(LS.vn30())
            self.vn30 = [m for m in self.vn30 if m in ro]
        self.gia_lap = R.la_gia_lap(self.conn)
        self.uoc_tinh = R.la_uoc_tinh(self.conn)
        self._quote: dict[str, pd.DataFrame] = {}
        self._trade: dict[str, pd.DataFrame] = {}
        self._phut: dict = {}
        self._tc_cs: dict = {}
        self._cac_ma: dict = {}
        self._ssi: dict = {}
        self._bu: dict = {}

    def dong(self) -> None:
        self.conn.close()

    # ---- danh sách mã
    def ds_ma(self) -> list[str]:
        st = self.static
        if "stock_type" in st:
            st = st[(st["stock_type"].fillna("ST").str.upper() == "ST")]
        return sorted(set(st.index) & set(self.nguon))

    def thong_tin_ma(self, symbol: str) -> H.ThongTinMa | None:
        if symbol not in self.static.index:
            return None
        s = self.static.loc[symbol]
        f = lambda c: None if pd.isna(s.get(c)) else int(s.get(c))  # noqa: E731
        return H.ThongTinMa(symbol, f("ref_price"), f("ceiling_price"), f("floor_price"),
                            _chu(s.get("stock_type")) or "ST", _chu(s.get("trading_status")))

    def ten_ma(self, symbol: str) -> str:
        try:
            v = self.static.loc[symbol, "stock_name"]
        except KeyError:
            return ""
        return "" if v is None or (isinstance(v, float) and v != v) else str(v)

    # ---- ảnh chụp
    def _nap(self, symbol: str) -> pd.DataFrame:
        if symbol not in self._quote:
            self._quote[symbol] = R.doc_quote(self.conn, symbol, nguon=self.nguon)
        return self._quote[symbol]

    def lam_moi(self) -> None:
        """Chế độ trực tiếp: đọc thêm các dòng mới cho mã đã nạp."""
        if _time.monotonic() - getattr(self, "_nguon_luc", 0) > 60:     # đếm theo nguồn tốn ~0,5 s: mỗi phút một lần
            self.nguon = R.nguon_cua_ma(self.conn) or self.nguon
            # trang mở trước khi bộ ghi kịp ghi danh mục (vd. vừa reboot): đọc lại, không thì danh sách mã rỗng mãi
            st_ = R.doc_static(self.conn).set_index("symbol")
            if len(st_) > len(self.static):
                self.static = st_
            if len(self.vn30) < 30:
                v = R.ma_vn30(self.conn)
                self.vn30 = v if len(self.vn30) < len(v) <= 40 else self.vn30
            self._nguon_luc = _time.monotonic()
        for sym, df in list(self._quote.items()):
            tu = int(df["ts_ms"].max()) + 1 if len(df) else None
            moi = R.doc_quote(self.conn, sym, tu_ms=tu, nguon=self.nguon)
            if len(moi):
                self._quote[sym] = pd.concat([df, moi], ignore_index=True)
        self._trade.clear()
        self._cac_ma.clear()

    def _xong(self) -> bool:
        """Phiên của nguồn đã kết thúc (ngày đã qua, hoặc hôm nay sau 15:00): được nối phần bộ ghi bỏ lỡ từ SSI."""
        now = bay_gio_thuc()
        return not self.uoc_tinh and (self.ngay < now.date() or (self.ngay == now.date() and now.time() >= time(15, 0)))

    def _du(self, symbol: str) -> pd.DataFrame:
        """Ảnh chụp của mã; phiên đã xong mà bộ ghi dừng sớm (tắt máy giữa phiên) thì nối thêm ảnh chụp ước tính dựng
        từ nến 1 phút SSI cho phần còn lại: giá, KL là thật, sổ lệnh 3 bước giá là ước tính (nhãn src='uoc_ssi')."""
        df = self._nap(symbol)
        if not len(df) or not self._xong():
            return df
        from src.du_lieu import lich_su as LS
        k = (LS.moc_doi(self.thu_muc), len(df))
        if self._bu.get(symbol, (None,))[0] != k:
            self._bu[symbol] = (k, self._noi_ssi(symbol, df))
        return self._bu[symbol][1]

    def _noi_ssi(self, symbol: str, df: pd.DataFrame) -> pd.DataFrame:
        from src.du_lieu import normalize as N
        from src.du_lieu import phien_ssi as PS
        cuoi = df.iloc[-1]
        n = self.phut_ssi(symbol, 1 << 62)
        n = n[n["ts_ms"] >= (int(cuoi["ts_ms"]) // 60_000 + 1) * 60_000] if len(n) else n
        tt = self.thong_tin_ma(symbol)
        if not len(n) or tt is None or not (tt.tham_chieu and tt.tran and tt.san):
            return df
        so = lambda c: None if pd.isna(cuoi.get(c)) else int(cuoi.get(c))  # noqa: E731
        dau = (so("total_vol") or 0, so("total_val") or 0, so("open_price"), so("high_price"), so("low_price"),
               so("last_price"))
        tz = CH.VN_TZ
        luc = lambda hm, giay: datetime.combine(self.ngay, time(int(hm[:2]), int(hm[3:5])), tz) + timedelta(seconds=giay)  # noqa: E731
        rows = []
        for rec, t in PS.anh_tu_nen(symbol, "", self.ngay.isoformat(), tt.tham_chieu, tt.tran, tt.san, n, luc, dau):
            dyn = N.normalize_stock(rec)[1]
            rows.append({**dyn, "ts_ms": int(t.timestamp() * 1000), "src": "uoc_ssi", "symbol": symbol})
        bu = pd.DataFrame(rows).reindex(columns=df.columns)
        bu = bu[bu["ts_ms"] > int(cuoi["ts_ms"])]
        return pd.concat([df, bu], ignore_index=True) if len(bu) else df

    def anh(self, symbol: str, den_ms: int) -> pd.DataFrame:
        df = self._du(symbol)
        return df[df["ts_ms"] <= den_ms]

    def ds_anh(self, symbol: str, den_ms: int | None = None) -> list[K.Anh]:
        df = self._du(symbol)
        if den_ms is not None:
            df = df[df["ts_ms"] <= den_ms]
        if symbol not in self._trade:       # khớp lệnh SSI có nhãn B/S (nếu ngày đó có luồng SSI)
            self._trade[symbol] = R.doc_trade(self.conn, symbol)
        return K.anh_tu_df(df, self._trade[symbol])

    def anh_cuoi(self, symbol: str, den_ms: int) -> pd.Series | None:
        df = self.anh(symbol, den_ms)
        return df.iloc[-1] if len(df) else None

    def ts_dau_cuoi(self) -> tuple[int | None, int | None]:
        # theo rowid (id) thay vì MIN/MAX(ts_ms): không phải quét cả bảng mỗi giây khi file trong ngày đã rất lớn
        a = self.conn.execute("SELECT ts_ms FROM quote WHERE src!='eod' ORDER BY id LIMIT 1").fetchone()
        b = self.cuoi_ghi()
        if self._xong() and b:  # phiên đã xong: dữ liệu (bộ ghi + nến SSI + đóng cửa ATC) phủ tới hết phiên 15:00
            b = max(b, self._cuoi_ssi() or 0, ms_luc(self.ngay, time(15, 0)))
        return (a[0] if a else None), b

    def cuoi_ghi(self) -> int | None:
        """Giờ (ms) bản ghi cuối cùng trong tệp phiên, chưa tính phần nối từ nến SSI."""
        b = self.conn.execute("SELECT MAX(ts_ms) FROM (SELECT ts_ms FROM quote WHERE src!='eod' ORDER BY id DESC "
                              "LIMIT 2000)").fetchone()
        return b[0] if b else None

    def _cuoi_ssi(self) -> int | None:
        """Hết nến 1 phút SSI cuối cùng của ngày (theo VNINDEX), ms; đệm theo lần đổi của kho lịch sử."""
        from src.du_lieu import lich_su as LS
        if not LS.duong_dan(self.thu_muc).exists():
            return None
        k = LS.moc_doi(self.thu_muc)
        if self._ssi.get("_cuoi", (None,))[0] != k:
            hm = LS.phut_cuoi("VNINDEX", self.ngay.isoformat(), self.thu_muc)
            v = ms_luc(self.ngay, time(int(hm[:2]), int(hm[3:5]))) + 60_000 if hm else None
            self._ssi["_cuoi"] = (k, v)
        return self._ssi["_cuoi"][1]

    # ---- bảng phút hôm nay đến thời điểm den_ms (chỉ phút đã trọn)
    def phut_den(self, symbol: str, den_ms: int) -> pd.DataFrame:
        key = (symbol, den_ms // 60000)
        if key not in self._phut:
            tt = self.thong_tin_ma(symbol)
            d = self.anh(symbol, den_ms).reset_index(drop=True)
            _, ph = CS.xu_ly_ma(d, tt.tran if tt else None, tt.san if tt else None, vn30=symbol in self.vn30)
            phut_nay = CS.phut_cua([den_ms])[0]
            ph = ph[ph["phut"] < phut_nay]
            self._phut = {k: v for k, v in self._phut.items() if k[0] != symbol}
            self._phut[key] = ph
        return self._phut[key]

    # ---- giá trị các mã cùng lúc (mốc M3)
    def anh_cac_ma(self, den_ms: int, cua_so_giay: int = 60) -> pd.DataFrame:
        """Mỗi mã một dòng: ảnh mới nhất (giá, lũy kế) + trung vị spread/độ sâu trong `cua_so_giay` giây gần nhất.

        Dùng trung vị cửa sổ ngắn thay cho một ảnh đơn lẻ để so được với mốc lịch sử (vốn là trung vị theo phút).
        Phiên đã xong mà bộ ghi dừng sớm: mã nào có nến 1 phút SSI mới hơn ảnh cuối thì lấy số theo SSI (_bu_cac_ma).
        """
        d = self._anh_cac_ma_ghi(den_ms, cua_so_giay)
        if not len(d) or not self._xong():
            return d
        from src.du_lieu import lich_su as LS
        k = (den_ms // 60_000, cua_so_giay, LS.moc_doi(self.thu_muc), id(d))
        if self._ssi.get("_cac", (None,))[0] != k:
            self._ssi["_cac"] = (k, self._bu_cac_ma(d, den_ms))
        return self._ssi["_cac"][1]

    def _bu_cac_ma(self, d: pd.DataFrame, den_ms: int) -> pd.DataFrame:
        """Giá, tổng KL, GT (≈ Σ giá đóng × KL từng nến), cao/thấp theo nến SSI; sổ lệnh 3 bước giá ước tính quanh giá
        khớp như phiên dựng từ SSI (SSI không trả sổ lệnh quá khứ)."""
        import numpy as np
        from src.du_lieu import phien_ssi as PS
        s = self.tong_phut_ssi(den_ms)
        if s is None or not len(s) or "ts_ms" not in d:
            return d
        s = s.set_index("symbol")
        moi = d["symbol"].map(s["ts_ms"])
        thay = moi.notna() & (moi >= pd.to_numeric(d["ts_ms"], errors="coerce").fillna(0))
        if not thay.any():
            return d
        d = d.copy()
        sy = d.loc[thay, "symbol"]
        for cot, k in (("last_price", "c"), ("total_vol", "v"), ("total_val", "gt"), ("last_vol", "v1")):
            d.loc[thay, cot] = sy.map(s[k]).values
        d.loc[thay, "avg_price"] = (sy.map(s["gt"]) / sy.map(s["v"]).replace(0, np.nan)).values
        for cot, ham, k in (("high_price", np.fmax, "h"), ("low_price", np.fmin, "l")):
            if cot in d:
                d.loc[thay, cot] = ham(pd.to_numeric(d.loc[thay, cot], errors="coerce"), sy.map(s[k])).values
        for cot in [x for x in d.columns if x.startswith(("bid_", "ask_"))]:
            d.loc[thay, cot] = np.nan
        st_ = self.static
        for i in d.index[thay]:
            sym = d.at[i, "symbol"]
            x = s.loc[sym]
            tran = st_["ceiling_price"].get(sym) if "ceiling_price" in st_ else None
            san = st_["floor_price"].get(sym) if "floor_price" in st_ else None
            if tran is None or san is None or pd.isna(tran) or pd.isna(san) or pd.isna(x["c"]):
                continue
            g = int(PS._lam_tron(x["c"]))
            bk = PS._book(g, int(tran), int(san), int(x["v1"] or 0), PS.so_buoc_spread(x["h1"], x["l1"], g))
            for k, v in bk.items():
                cot = f"{'bid' if k.startswith('bid') else 'ask'}_{'price' if 'Price' in k else 'vol'}{k[-1]}"
                if cot in d and v is not None:
                    d.at[i, cot] = v
        d.loc[thay, "ts_ms"] = (sy.map(s["ts_ms"]) + 60_000).values
        if "spread_tick" in d:          # chỉ số sổ lệnh (spread, độ sâu) tính lại theo sổ lệnh ước tính
            m = CS.chuan_hoa_anh(d.loc[thay])
            for c in [c for c in m.columns if c in d.columns and c not in ("id",)]:
                d.loc[thay, c] = m[c].values
        return d

    def _anh_cac_ma_ghi(self, den_ms: int, cua_so_giay: int = 60) -> pd.DataFrame:
        key = (den_ms // 250, cua_so_giay)       # 0,25 giây: bảng giá làm mới 0,5 giây, ô khớp sáng gần lúc khớp
        if key not in self._cac_ma and den_ms >= self._dong_bo_moi():
            self._cac_ma = {key: self._tong_hop_cac_ma(self._tang["cuoi"], self._tang["gan"], den_ms, cua_so_giay)}
        if key not in self._cac_ma:
            rows = pd.read_sql_query(
                f"SELECT * FROM quote WHERE src IN ({R._IN}) AND ts_ms<=? AND ts_ms>?",
                self.conn, params=[int(den_ms), int(den_ms) - max(cua_so_giay, 120) * 1000])
            best = pd.Series(self.nguon)
            if len(rows):
                rows = rows[rows["src"].values == best.reindex(rows["symbol"]).values]
            # mã không có dòng nào trong cửa sổ (sau 14:45, nghỉ trưa, mã ít giao dịch): lấy ảnh cuối cùng trước den_ms
            co = set(rows["symbol"].tolist()) if len(rows) else set()
            if any(s not in co for s in best.index):     # một truy vấn cho mọi mã thiếu (trước: mỗi mã một truy vấn)
                cu = pd.read_sql_query(
                    "SELECT q.* FROM quote q JOIN (SELECT symbol, src, MAX(ts_ms) m FROM quote WHERE ts_ms<=? "
                    f"AND src IN ({R._IN}) GROUP BY symbol, src) t "
                    "ON q.symbol=t.symbol AND q.src=t.src AND q.ts_ms=t.m", self.conn, params=[int(den_ms)])
                cu = cu[(cu["src"].values == best.reindex(cu["symbol"]).values) & ~cu["symbol"].isin(co)]
                cu = cu.drop_duplicates("symbol", keep="last")
                if len(cu):
                    rows = pd.concat([rows, cu], ignore_index=True) if len(rows) else cu.reset_index(drop=True)
            self._cac_ma = {key: self._tong_hop_cac_ma(rows, rows.iloc[0:0], den_ms, cua_so_giay)}
        return self._cac_ma[key]

    @staticmethod
    def _tong_hop_cac_ma(rows: pd.DataFrame, them: pd.DataFrame, den_ms: int, cua_so_giay: int) -> pd.DataFrame:
        rows = pd.concat([rows, them], ignore_index=True) if len(them) else rows
        if not len(rows):
            return rows
        rows = CS.chuan_hoa_anh(rows.sort_values(["symbol", "ts_ms"]).drop_duplicates("id").reset_index(drop=True))
        cuoi = rows.drop_duplicates("symbol", keep="last").set_index("symbol")
        gan = rows[rows["ts_ms"] > den_ms - cua_so_giay * 1000]
        tv = gan.groupby("symbol")[["spread_tick", "spread_pct", "sau1_mua", "sau1_ban", "sau3_mua", "sau3_ban",
                                    "lech"]].median()
        cuoi.update(tv)
        return cuoi.reset_index()

    def _dong_bo_moi(self) -> int:
        """Bộ nhớ "ảnh mới nhất mỗi mã + các dòng 2 phút gần nhất", cập nhật bằng các dòng có id mới (rẻ: theo rowid).
        Dùng khi xem tại thời điểm mới nhất (trực tiếp, cuối ngày) để khỏi truy vấn cả bảng mỗi giây.
        Trả ts_ms mới nhất đã biết (thời điểm từ đó trở đi được phục vụ từ bộ nhớ này)."""
        best = pd.Series(self.nguon)
        chon = lambda d: d[d["src"].values == best.reindex(d["symbol"]).values]  # noqa: E731
        if getattr(self, "_tang", None) is None:
            cuoi = pd.read_sql_query(
                "SELECT q.* FROM quote q JOIN (SELECT symbol, src, MAX(id) m FROM quote WHERE src IN "
                f"({R._IN}) GROUP BY symbol, src) t ON q.id = t.m", self.conn)
            moi = int(cuoi["ts_ms"].max()) if len(cuoi) else 0
            gan = pd.read_sql_query(f"SELECT * FROM quote WHERE src IN ({R._IN}) AND ts_ms>?",
                                    self.conn, params=[moi - 130_000])
            self._tang = {"id": int(max(cuoi["id"].max() if len(cuoi) else 0, gan["id"].max() if len(gan) else 0)),
                          "cuoi_tat_ca": cuoi, "gan_tat_ca": gan, "moi": moi}
        else:
            them = pd.read_sql_query(f"SELECT * FROM quote WHERE id>? AND src IN ({R._IN})",
                                     self.conn, params=[self._tang["id"]])
            if len(them):
                t = self._tang
                t["id"] = int(them["id"].max())
                t["moi"] = max(t["moi"], int(them["ts_ms"].max()))
                t["cuoi_tat_ca"] = pd.concat([t["cuoi_tat_ca"], them], ignore_index=True) \
                    .drop_duplicates(["symbol", "src"], keep="last")
                g = pd.concat([t["gan_tat_ca"], them], ignore_index=True)
                t["gan_tat_ca"] = g[g["ts_ms"] > t["moi"] - 130_000]
        t = self._tang
        t["cuoi"], t["gan"] = chon(t["cuoi_tat_ca"]), chon(t["gan_tat_ca"])
        return t["moi"]

    def tv_gan_day(self, symbol: str, den_ms: int, cua_so_giay: int = 60) -> dict:
        """Trung vị các chỉ số sổ lệnh của một mã trong cửa sổ ngắn trước den_ms (dùng để xếp hạng)."""
        d = self.anh(symbol, den_ms)
        if d.empty:
            return {}
        # sổ lệnh không đổi thì bộ ghi không ghi dòng mới (sau 14:45, nghỉ trưa): khi đó dùng ảnh cuối cùng
        d = d[d["ts_ms"] > den_ms - cua_so_giay * 1000] if (d["ts_ms"] > den_ms - cua_so_giay * 1000).any() else d.tail(1)
        a = CS.chuan_hoa_anh(d.reset_index(drop=True))
        return a[["spread_tick", "spread_pct", "sau3_mua", "sau3_ban"]].median().to_dict()

    def phut_ssi(self, ma: str, den_ms: int, truoc_ms: int | None = None) -> pd.DataFrame:
        """Nến 1 phút SSI của ngày này (ts_ms, o, h, l, c, v) đến den_ms, chỉ phần trước `truoc_ms`: lấp khoảng
        trống đầu phiên khi bộ thu thập NEO bật muộn. Trống nếu không có lịch sử SSI hoặc file đã dựng từ SSI."""
        from src.du_lieu import lich_su as LS
        p = LS.duong_dan(self.thu_muc)
        if self.uoc_tinh or not p.exists():
            return pd.DataFrame()
        k = (ma, LS.moc_doi(self.thu_muc))
        if self._ssi.get(ma, (None,))[0] != k:
            n = LS.nen_phut(ma, self.ngay.isoformat(), self.ngay.isoformat(), self.thu_muc)
            if len(n):
                t = pd.to_datetime(n["ts"]).dt.tz_localize(CH.VN_TZ)
                n["ts_ms"] = (t - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1)
            self._ssi[ma] = (k, n)
        n = self._ssi[ma][1]
        if not len(n):
            return n
        # chỉ nến đã đóng trước den_ms (phát lại không nhìn trước phút đang chạy)
        return n[(n["ts_ms"] + 60_000 <= den_ms) & (n["ts_ms"] < (truoc_ms if truoc_ms is not None else den_ms + 1))]

    def tong_phut_ssi(self, den_ms: int) -> pd.DataFrame:
        """Mỗi mã một dòng từ nến 1 phút SSI của ngày, chỉ các nến đã đóng trước den_ms: ts_ms (đầu nến cuối), c, h,
        l, v (cộng cả ngày). Dùng bù bảng giá khi bộ ghi tắt giữa phiên. Trống nếu file đã dựng từ SSI."""
        from src.du_lieu import lich_su as LS
        if self.uoc_tinh or not LS.duong_dan(self.thu_muc).exists():
            return pd.DataFrame()
        k = LS.moc_doi(self.thu_muc)
        if self._ssi.get("_tong", (None,))[0] != k:
            n = LS.nen_phut_ngay_du(self.ngay.isoformat(), self.thu_muc)
            if len(n):
                t = pd.to_datetime(n["ts"]).dt.tz_localize(CH.VN_TZ)
                n["ts_ms"] = (t - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1)
            self._ssi["_tong"] = (k, n, {})
        _, n, dem = self._ssi["_tong"]
        phut = int(den_ms) // 60_000
        if phut not in dem:
            x = n[n["ts_ms"] + 60_000 <= den_ms] if len(n) else n
            x = x.assign(gt=x["c"] * x["v"]) if len(x) else x
            dem.clear()
            dem[phut] = x.sort_values("ts_ms").groupby("symbol").agg(gt=("gt", "sum"), 
                ts_ms=("ts_ms", "last"), c=("c", "last"), h=("h", "max"), l=("l", "min"), v=("v", "sum"),
                h1=("h", "last"), l1=("l", "last"), v1=("v", "last")).reset_index() \
                if len(x) else pd.DataFrame()
        return dem[phut]

    def do_rong_ssi(self, ma: str = "VNINDEX") -> pd.DataFrame:
        """ts_ms, advances, declines, no_change, ceiling_count, floor_count theo từng phút từ nến 1 phút SSI
        (VNINDEX: toàn HOSE; VN30: rổ VN30), có bộ nhớ đệm."""
        from src.du_lieu import lich_su as LS
        p = LS.duong_dan(self.thu_muc)
        k = LS.moc_doi(self.thu_muc) if p.exists() else None
        if self._ssi.get("_do_rong" + ma, (None,))[0] != k:
            ro = (list(self.vn30) or LS.vn30(self.thu_muc)) if ma == "VN30" else None
            d = LS.do_rong_phut(self.ngay.isoformat(), self.thu_muc, ro, LS.VN30_MIN if ro is not None else 100) \
                if k else pd.DataFrame()
            if len(d):
                t = pd.to_datetime(d["ts"]).dt.tz_localize(CH.VN_TZ)
                d = pd.DataFrame({"ts_ms": (t - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1),
                                  "advances": d["adv"].values, "declines": d["dec"].values,
                                  "no_change": d["dung"].values, "ceiling_count": d["tran"].values,
                                  "floor_count": d["san"].values})
            self._ssi["_do_rong" + ma] = (k, d)
        return self._ssi["_do_rong" + ma][1]

    def _kl_phut_ssi(self, ma: str) -> pd.Series:
        """Theo ts_ms: tổng KL (v) và GT ≈ Σ giá đóng × KL (gt) nến 1 phút SSI của các cổ phiếu trong chỉ số
        (VN30: rổ VN30; còn lại: mọi cổ phiếu)."""
        from src.du_lieu import lich_su as LS
        k = ("_kl_" + ma, LS.moc_doi(self.thu_muc))
        if self._ssi.get(k[0], (None,))[0] != k[1]:
            n = LS.nen_phut_ngay_du(self.ngay.isoformat(), self.thu_muc)
            if len(n):
                n = n[n["symbol"].isin(set(self.vn30) or set(LS.vn30(self.thu_muc)))] if ma == "VN30" else \
                    n[n["symbol"].map(LS.la_co_phieu)]
            if len(n):
                t = pd.to_datetime(n["ts"]).dt.tz_localize(CH.VN_TZ)
                n = n.assign(ts_ms=(t - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1), gt=n["c"] * n["v"])
            self._ssi[k[0]] = (k[1], n.groupby("ts_ms")[["v", "gt"]].sum() if len(n) else pd.DataFrame())
        return self._ssi[k[0]][1]

    def chi_so_idx(self, ma: str, den_ms: int) -> pd.DataFrame:
        d = R.doc_idx(self.conn, ma, den_ms)
        x = self.phut_ssi(ma, den_ms)
        if len(x):
            # mọi phút bộ ghi không có (bật muộn, tắt giữa phiên, mất kết nối): lấy nến 1 phút SSI
            if len(d):
                x = x[~(x["ts_ms"] // 60_000).isin(set(d["ts_ms"] // 60_000))]
        if len(x) and not pd.to_numeric(x["v"], errors="coerce").fillna(0).any():
            # nến chỉ số không kèm khối lượng: KL từng phút = tổng KL nến 1 phút các cổ phiếu (rổ VN30 cho VN30)
            kl = self._kl_phut_ssi(ma)
            x = x.assign(v=x["ts_ms"].map(kl["v"]).fillna(0).values) if len(kl) else x
        if len(x):
            moc = (d["value"].iloc[0] - d["change"].iloc[0]) if len(d) and pd.notna(d["change"].iloc[0]) else x["o"].iloc[0]
            gt = self._kl_phut_ssi(ma)
            bu = pd.DataFrame({"ts_ms": x["ts_ms"].values, "index_code": ma, "value": x["c"].values,
                               "change": x["c"].values - moc, "_v": x["v"].values,
                               "_g": x["ts_ms"].map(gt["gt"]).values if len(gt) else float("nan")})
            if ma in ("VNINDEX", "VN30"):   # độ rộng từng phút dựng từ nến 1 phút SSI (toàn HOSE / rổ VN30)
                dr = self.do_rong_ssi(ma)
                if len(dr):
                    bu = bu.merge(dr, on="ts_ms", how="left")
            d = pd.concat([d, bu], ignore_index=True).sort_values("ts_ms", kind="stable").reset_index(drop=True) \
                if len(d) else bu
            # lũy kế khối lượng liền mạch: dòng SSI = lũy kế bộ ghi gần nhất trước nó + KL các phút SSI từ đó
            la_bu = d["_v"].notna()
            tv = pd.to_numeric(d["total_vol"], errors="coerce") if "total_vol" in d else pd.Series(float("nan"), d.index)
            nhom = (~la_bu).cumsum()
            d["total_vol"] = tv.where(~la_bu, tv.ffill().fillna(0) + d["_v"].fillna(0).groupby(nhom).cumsum())
            if d["_g"].notna().any():       # GT lũy kế nối tiếp như KL (GT phút = Σ giá × KL các cổ phiếu)
                tg = pd.to_numeric(d["total_val"], errors="coerce") if "total_val" in d else pd.Series(float("nan"), d.index)
                d["total_val"] = tg.where(~la_bu, tg.ffill().fillna(0) + d["_g"].fillna(0).groupby(nhom).cumsum())
            d = d.drop(columns=["_v", "_g"])
        tc = self.tham_chieu_chi_so(ma)
        if tc and len(d) and "change" in d:
            cu = d["value"] - pd.to_numeric(d["change"], errors="coerce")
            if ((cu - tc).abs() > 0.02).any():      # file ghi theo tham chiếu sai (13/11/2026): lấy đóng cửa phiên trước
                if "src" in d:              # điểm ƯỚC TÍNH = tham chiếu cũ × tỷ lệ vốn hóa: co giãn theo tham chiếu đúng
                    uoc = (d["src"] == "ssi_uoc") & cu.notna() & (cu > 0)
                    d = d.assign(value=d["value"].where(~uoc, d["value"] * tc / cu))
                d = d.assign(change=d["value"] - tc)
        return self._dau_cuoi_phien(d, ma, den_ms, tc)

    def _dau_cuoi_phien(self, d: pd.DataFrame, ma: str, den_ms: int, tc: float | None) -> pd.DataFrame:
        """Phủ đủ khung 09:00–15:00 như bảng giá CTCK, chỉ tới `den_ms` (không nhìn trước):
        - 09:00–09:15 (ATO, chưa khớp): đứng ở tham chiếu nếu nguồn không có điểm nào trước 09:14;
        - 14:45: kết quả ATC = điểm đóng cửa ngày (tổng hợp chỉ số SSI) nếu nguồn chưa có điểm từ 14:45 (nến 1 phút
          không có đợt ATC nên đường dừng ở 14:29);
        - 15:00: đi ngang ở giá đóng cửa (sau ATC chỉ còn thỏa thuận, chỉ số không đổi)."""
        luc = lambda h, m: ms_luc(self.ngay, time(h, m))  # noqa: E731
        if tc is None and len(d) and "change" in d and pd.notna(d["change"].iloc[0]):
            tc = float(d["value"].iloc[0] - d["change"].iloc[0])
        them = []
        if tc and den_ms >= luc(9, 0) and (not len(d) or int(d["ts_ms"].iloc[0]) >= luc(9, 14)):
            them.append({"ts_ms": luc(9, 0), "index_code": ma, "value": tc, "change": 0.0, "total_vol": 0,
                         "total_val": 0})
        if den_ms >= luc(14, 45) and (not len(d) or int(d["ts_ms"].iloc[-1]) < luc(14, 45)):
            dong = self._dong_cua_chi_so(ma)
            if dong is not None:
                tv = pd.to_numeric(d["total_vol"], errors="coerce").max() if len(d) and "total_vol" in d else None
                tg = pd.to_numeric(d["total_val"], errors="coerce").max() if len(d) and "total_val" in d else None
                kl, gt = dong.get("kl_khop"), dong.get("gt_khop")
                r = {"ts_ms": luc(14, 45), "index_code": ma, "value": float(dong["gia_tri"]),
                     "change": float(dong["gia_tri"]) - tc if tc else dong.get("thay_doi"),
                     # lũy kế ngày của SSI (gồm ATC) nếu lớn hơn phần đã cộng từ nến phút
                     "total_vol": kl if pd.notna(kl) and (tv is None or pd.isna(tv) or kl > tv) else tv,
                     "total_val": gt if pd.notna(gt) and (tg is None or pd.isna(tg) or gt > tg) else tg}
                # độ rộng lúc đóng cửa: ưu tiên tự đếm từ giá ATC (nến 14:45) của từng mã trong rổ; số cuối ngày của
                # SSI chỉ là dự phòng, và chỉ khi hợp lệ (VN30 SSI có lúc trả 0/0/0 hoặc số của cả sàn)
                dr = self.do_rong_ssi(ma) if ma in ("VNINDEX", "VN30") else pd.DataFrame()
                dr = dr[dr["ts_ms"] <= luc(14, 45)] if len(dr) else dr
                db = {a: dong.get(b) for a, b in (("advances", "so_tang"), ("declines", "so_giam"),
                                                  ("no_change", "so_dung"))}
                tran_ro = len(self.vn30) if ma == "VN30" else None
                if len(dr):
                    r.update({c: dr[c].iloc[-1] for c in dr.columns if c != "ts_ms"})
                elif all(pd.notna(v) for v in db.values()) and 0 < sum(db.values()) <= (tran_ro or float("inf")):
                    r.update(db)
                them.append(r)
        if den_ms >= luc(15, 0) and (len(d) or them):
            cuoi = (them[-1] if them and them[-1]["ts_ms"] >= luc(14, 45) else d.iloc[-1].to_dict()) \
                if (len(d) or them) else None
            if cuoi is not None and int(cuoi["ts_ms"]) >= luc(14, 45) and int(cuoi["ts_ms"]) < luc(15, 0):
                them.append({**cuoi, "ts_ms": luc(15, 0)})
        if not them:
            return d
        return pd.concat([d, pd.DataFrame(them)], ignore_index=True).sort_values("ts_ms", kind="stable") \
            .reset_index(drop=True) if len(d) else pd.DataFrame(them)

    def _dong_cua_chi_so(self, ma: str) -> dict | None:
        """Dòng tổng hợp ngày của chỉ số (SSI indexSummary) cho phiên này, hoặc None. Đệm theo lần đổi của kho."""
        from src.du_lieu import lich_su as LS
        if not LS.duong_dan(self.thu_muc).exists():
            return None
        k = ("_dong_" + ma, LS.moc_doi(self.thu_muc))
        if self._ssi.get(k[0], (None,))[0] != k[1]:
            x = LS.ngay_chi_so(ma, self.ngay.isoformat(), self.ngay.isoformat(), self.thu_muc)
            x = x[pd.to_numeric(x["gia_tri"], errors="coerce") > 0] if len(x) else x
            self._ssi[k[0]] = (k[1], x.iloc[-1].to_dict() if len(x) else None)
        return self._ssi[k[0]][1]

    def tham_chieu_chi_so(self, ma: str) -> float | None:
        """Điểm đóng cửa phiên liền trước theo lịch sử SSI, chỉ khi lịch sử đã có đúng phiên liền trước (lịch sử chậm
        thì không dùng, tránh lấy nhầm phiên cũ hơn)."""
        if ma not in self._tc_cs:
            self._tc_cs[ma] = None
            try:
                from src.du_lieu import lich_su as LS
                h = LS.ngay_chi_so(ma, den=(self.ngay - timedelta(days=1)).isoformat(), thu_muc=self.thu_muc)
                truoc = [x for x in R.danh_sach_ngay(self.thu_muc) if x < self.ngay]
                if len(h):
                    ngay_h = str(h.iloc[-1]["ngay"])
                    if not truoc or ngay_h >= max(truoc).isoformat():
                        self._tc_cs[ma] = float(h.iloc[-1]["gia_tri"])
            except Exception:  # noqa: BLE001  không có lịch sử: giữ thay đổi trong file
                pass
        return self._tc_cs[ma]

    def thay_doi_vn30_pct(self, tu_ms: int, den_ms: int) -> float | None:
        d = R.doc_idx(self.conn, "VN30", den_ms)
        if d.empty:
            return None
        a = d[d["ts_ms"] <= tu_ms]
        if a.empty:
            return None
        v0, v1 = a["value"].iloc[-1], d["value"].iloc[-1]
        return (v1 - v0) / v0 * 100 if v0 else None
