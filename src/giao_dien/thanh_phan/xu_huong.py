"""
XU HƯỚNG trên giao diện: dải chạy ngang ở trang chủ (10 phút gần nhất) và thẻ "Xu hướng" trong Thị trường chuyên
sâu (10 phút, 30 phút, phiên chiều so với sáng, 1 phiên, 1 tuần). Số liệu: phan_tich/thi_truong/xu_huong.py.
"""

from datetime import date, datetime, time, timedelta
from html import escape

import pandas as pd
import streamlit as st

from src.du_lieu import lich_su as LS
from src.du_lieu import reader as R
from src.ket_noi.neo.config import VN_TZ
from src.phan_tich.thi_truong import xu_huong as X
from src.giao_dien.thanh_phan.chung import GIAM, TANG, TC, so

CSS = """<style>
.xh-dai{display:flex;align-items:center;gap:0;border:1px solid #222938;border-radius:10px;background:#0d1118;
  overflow:hidden;margin:8px 0 2px;height:38px;}
.xh-dai .nhan{flex:0 0 auto;padding:0 14px;height:100%;display:flex;align-items:center;background:#161f33;color:#cfe0ff;
  font-weight:700;font-size:13px;white-space:nowrap;border-right:1px solid #222938;}
.xh-dai .nhan small{font-weight:500;color:#8a93a5;margin-left:6px;font-size:11.5px;}
.xh-chay{flex:1;overflow:hidden;position:relative;mask-image:linear-gradient(90deg,transparent,#000 3%,#000 97%,transparent);}
.xh-chay > div{display:flex;}
/* hai bản giống hệt nhau, mỗi bản rộng ít nhất bằng khung và tự trượt đúng bằng bề rộng của chính nó: bản sau nối liền
   bản trước nên dải chạy vòng tròn liên tục, không giật về đầu */
.xh-chay .xh-vong{flex:0 0 auto;min-width:100%;display:flex;justify-content:space-around;gap:48px;padding-right:48px;
  white-space:nowrap;animation:xhChay var(--t,60s) linear infinite;}
.xh-chay:hover .xh-vong{animation-play-state:paused;}
@keyframes xhChay{from{transform:translateX(0)}to{transform:translateX(-100%)}}
.xh-muc{font-size:13px;font-variant-numeric:tabular-nums;color:#c9cfdb;} .xh-muc b{color:#e9ecf2;margin-right:5px;}
/* mỗi thẻ cần ~440px để tên nhóm ngành và số không bị cắt: tự chia 3 / 2 / 1 cột theo bề rộng (kể cả khi phóng to) */
.xh-luoi{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(440px,100%),1fr));gap:12px;}
.xh-the{border:1px solid #222938;border-radius:12px;background:#0f131b;overflow:hidden;}
.xh-the h4{margin:0;padding:10px 14px;font-size:15px;color:#e9ecf2;border-bottom:1px solid #222938;background:#181b22;}
.xh-the h4 small{font-size:11.5px;font-weight:500;color:#8a93a5;margin-left:8px;}
.xh-hai{display:grid;grid-template-columns:1fr 1fr;}
.xh-hai > div + div{border-left:1px solid #1e2430;}
.xh-cot-ten{padding:8px 12px;font-size:12.5px;font-weight:600;border-bottom:1px solid #1e2430;}
.xh-dong{display:grid;grid-template-columns:var(--o,52px) minmax(0,1fr);gap:10px;align-items:center;height:52px;
  padding:0 12px;border-bottom:1px solid #1b1d22;}
.xh-dong .ma{padding:3px 6px;border-radius:6px;background:#22262f;font-weight:700;font-size:12px;color:#e9ecf2;
  text-align:center;line-height:1.25;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;}
.xh-the.nhom{--o:104px;}
.xh-dong .so{font-size:12.5px;line-height:1.5;font-variant-numeric:tabular-nums;color:#e9ecf2;min-width:0;}
.xh-dong .so > div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.xh-dai .xem{flex:0 0 auto;display:none;align-items:center;height:100%;padding:0 14px;border-left:1px solid #222938;
  color:#7aa7ff;font-size:13px;font-weight:600;text-decoration:none;white-space:nowrap;background:#0d1118;}
.xh-dai:hover .xem{display:flex;} .xh-dai .xem:hover{background:#161f33;}
.xh-dong .so i{font-style:normal;margin-left:4px;}
.xh-rong{padding:14px;color:#8a93a5;font-size:13px;}
</style>"""

KHUNG = {"10p": "10 phút", "buoi": "Phiên sáng/Phiên chiều", "1n": "1 phiên", "1t": "5 phiên"}


def _ms(ngay: date, t: time) -> int:
    return int(datetime.combine(ngay, t, VN_TZ).timestamp() * 1000)


@st.cache_data(max_entries=24, show_spinner=False)
def _lenh(ngay: str, tu: int, den: int, _moc: float = 0.0) -> pd.DataFrame:
    """Lệnh khớp (ts_ms, symbol, price, qty, side) trong (tu, den]. Phút nào bộ ghi không có lệnh khớp (tắt máy, bật
    muộn, phiên chỉ có SSI) thì lấy nến 1 phút SSI: mỗi nến một dòng giá đóng × KL, không có nhãn mua/bán."""
    cot = ["ts_ms", "symbol", "price", "qty", "side"]
    try:
        c = R.mo(date.fromisoformat(ngay))
        try:
            l = R.doc_trade_khung(c, tu, den)
        finally:
            c.close()
    except FileNotFoundError:
        l = pd.DataFrame(columns=cot)
    n = LS.nen_phut_ngay_du(ngay) if LS.co_lich_su() else pd.DataFrame()
    if len(n):
        t = pd.to_datetime(n["ts"]).dt.tz_localize(VN_TZ)
        n = n.assign(ts_ms=(t - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1) + 60_000)  # lúc nến đóng
        n = n[(n["ts_ms"] > tu) & (n["ts_ms"] <= den)]
        co = set((pd.to_numeric(l["ts_ms"]) - 1) // 60_000) if len(l) else set()
        n = n[~((n["ts_ms"] - 1) // 60_000).isin(co)]
        if len(n):
            l = pd.concat([l, pd.DataFrame({"ts_ms": n["ts_ms"], "symbol": n["symbol"], "price": n["c"],
                                            "qty": n["v"], "side": None})], ignore_index=True).sort_values("ts_ms")
    if len(l):
        l = l.astype({"ts_ms": "int64", "price": "float64", "qty": "float64"})     # ghép với nến: không để thành object
    return l[l["symbol"].map(LS.la_co_phieu)].reset_index(drop=True) if len(l) else l


@st.cache_data(ttl=600, show_spinner=False)
def _ngay_ma(den: str, so_phien: int) -> tuple[pd.DataFrame, list]:
    tu = (date.fromisoformat(den) - timedelta(days=int(so_phien * 1.6) + 10)).isoformat()
    nm = LS.ngay_ma(tu=tu, den=den) if LS.co_lich_su() else pd.DataFrame()
    return nm, sorted(nm["ngay"].unique().tolist()) if len(nm) else []


def _phien_truoc(ngay: date) -> date | None:
    """Phiên liền trước có file của bộ ghi (để so buổi sáng nay với buổi chiều phiên trước)."""
    ds = [d for d in R.danh_sach_ngay() if d < ngay]
    return ds[-1] if ds else None


def moc_khung(ngay: date, bay_gio_ms: int, khung: str, truoc_ngay: date | None = None) -> tuple[int, int, int] | None:
    """(tu, den, truoc) cho khung trong phiên; giờ nghỉ trưa / sau 14:30 thì lấy tới hết phiên liên tục gần nhất
    (bỏ ATC: một lệnh khớp lớn lúc 14:45 làm lệch mọi tỷ trọng).
    "buoi" = buổi đang diễn ra so với buổi liền trước: buổi chiều (từ 13:10) so với buổi sáng cùng ngày; buổi sáng
    (từ 09:25) so với buổi chiều của phiên trước `truoc_ngay` (không có thì None)."""
    t = datetime.fromtimestamp(bay_gio_ms / 1000, VN_TZ).time()
    den = bay_gio_ms // 60_000 * 60_000          # tròn phút: trực tiếp thì mỗi phút mới đọc lại lệnh khớp
    if t > time(14, 30):
        den = _ms(ngay, time(14, 30))
    elif time(11, 30) < t < time(13, 0):
        den = _ms(ngay, time(11, 30))
    if khung == "buoi":
        if t >= time(13, 10):
            return _ms(ngay, time(13, 0)), den, _ms(ngay, time(9, 0))
        if t < time(9, 25) or truoc_ngay is None:
            return None
        return _ms(ngay, time(9, 0)), den, _ms(truoc_ngay, time(13, 0))
    dai = 10 * 60_000
    tu = den - dai
    truoc = tu - dai
    nghi = _ms(ngay, time(13, 0)) - _ms(ngay, time(11, 30))
    if _ms(ngay, time(11, 30)) < tu < _ms(ngay, time(13, 0)) + dai:       # khung trước rơi vào giờ nghỉ trưa
        truoc -= nghi
    return tu, den, truoc


def du_lieu(nguon, bay_gio_ms: int, khung: str) -> tuple[pd.DataFrame, str]:
    """Bảng xu hướng từng mã + chú thích khung. Rỗng nếu chưa đủ dữ liệu."""
    ngay = nguon.ngay
    if khung in ("1n", "1t"):
        n = 1 if khung == "1n" else 5
        nm, ds = _ngay_ma(ngay.isoformat(), 2 * n)
        ds = [d for d in ds if d <= ngay.isoformat()]
        x = X.theo_ngay(nm, ds, n) if len(ds) > n else pd.DataFrame()
        if x.empty:
            return x, "Chưa có tổng hợp ngày SSI của phiên này (có sau khi tải lịch sử, khoảng 15:10)."
        w = ds[-n:]
        return x, (f"Phiên {_dm(w[-1])} so với phiên {_dm(ds[-n - 1])}" if n == 1 else
                   f"5 phiên {_dm(w[0])}–{_dm(w[-1])} so với 5 phiên liền trước")
    pt = _phien_truoc(ngay) if khung == "buoi" else None
    m = moc_khung(ngay, bay_gio_ms, khung, pt)
    if m is None:
        return pd.DataFrame(), ("Buổi đang xem chưa đủ 10 phút, hoặc phiên trước không có dữ liệu lệnh khớp để so"
                                if khung == "buoi" else "Chưa đủ dữ liệu")
    tu, den, truoc = m
    sang = khung == "buoi" and truoc < _ms(ngay, time(0, 0))          # buổi sáng: khung trước nằm ở phiên trước
    if sang:      # chiều phiên trước chỉ lấy tới 14:30 (bỏ ATC) rồi nối với sáng nay
        l = pd.concat([_lenh(pt.isoformat(), truoc, _ms(pt, time(14, 30)), LS.moc_doi()), _lenh(ngay.isoformat(), tu, den, LS.moc_doi())],
                      ignore_index=True)
    else:
        l = _lenh(ngay.isoformat(), truoc, den, LS.moc_doi())
    tc = nguon.static["ref_price"] if "ref_price" in nguon.static else None
    x = X.trong_ngay(l, tu, den, truoc, tc) if len(l) else pd.DataFrame()
    g = lambda v: datetime.fromtimestamp(v / 1000, VN_TZ).strftime("%H:%M")  # noqa: E731
    if x.empty:
        return x, "Phiên này chưa có dữ liệu khớp lệnh hay nến 1 phút cho khung này."
    if khung == "buoi":
        so_voi = (f"Phiên sáng {g(tu)}–{g(den)} so với phiên chiều {pt:%d/%m}" if sang else
                  f"Phiên chiều {g(tu)}–{g(den)} so với phiên sáng")
    else:
        so_voi = f"{g(tu)}–{g(den)} so với {g(truoc)}–{g(tu)}"
    return x, f"{so_voi} · {ngay:%d/%m/%Y}"


def _dm(s: str) -> str:
    return f"{s[8:10]}/{s[5:7]}"


def _mau(v) -> str:
    return TC if v is None or v != v or abs(v) < 0.005 else TANG if v > 0 else GIAM


def _so(v, le: int = 2, dau: bool = True) -> str:
    if v is None or v != v:
        return "–"
    return ("+" if dau and v > 0 else "") + so(v, le)


def _dong(r, ma_mau: bool, c1: tuple, c2: tuple) -> str:
    """Một dòng kiểu Top Trends: ô mã + 2 dòng số (giá trị ▲/▼ (thay đổi))."""
    def o(cot, d_cot, fmt, d_fmt):
        v, dv = r.get(cot), r.get(d_cot) if d_cot else None
        mui = "" if dv is None or dv != dv else ("▲" if dv > 0 else "▼")
        return (f"<div>{fmt(v)}" + (f"<i style='color:{_mau(dv)}'>{mui} ({d_fmt(dv)})</i>" if d_cot else "")
                + "</div>")
    ten = escape(str(r["symbol"]))
    nen = f"background:{_mau(r.get('pct'))}22;border:1px solid {_mau(r.get('pct'))}55" if ma_mau else ""
    return (f"<div class='xh-dong'><span class='ma' style='{nen}' title='{ten}'>{ten}</span><div class='so'>"
            f"{o(*c1)}{o(*c2)}</div></div>")


def the(tieu_de: str, x: pd.DataFrame, cot: str, c1: tuple, c2: tuple, n: int = 8,
        ten_len: str = "Tỷ trọng tăng", ten_xuong: str = "Tỷ trọng giảm", lop: str = "", phu: str = "") -> str:
    """Thẻ hai cột (đang lên / đang xuống) xếp theo `cot`. c1, c2: (cột, cột thay đổi | None, định dạng, định dạng Δ)."""
    if x.empty:
        return f"<div class='xh-the {lop}'><h4>{tieu_de}<small>{phu}</small></h4><div class='xh-rong'>Chưa có dữ liệu.</div></div>"
    up, dn = X.top(x, cot, n)
    cot_html = lambda ds, ten, m: (f"<div><div class='xh-cot-ten' style='color:{m}'>{ten}</div>"  # noqa: E731
                                   + ("".join(_dong(r, True, c1, c2) for _, r in ds.iterrows())
                                      or "<div class='xh-rong'>–</div>") + "</div>")
    return (f"<div class='xh-the {lop}'><h4>{tieu_de}<small>{phu}</small></h4><div class='xh-hai'>{cot_html(up, '↗ ' + ten_len, TANG)}"
            f"{cot_html(dn, '↘ ' + ten_xuong, GIAM)}</div></div>")


TY_TRONG = ("ty_trong", "d_ty_trong", lambda v: f"{_so(v, 2, False)}%", lambda v: _so(v, 2))
GIA = ("pct", None, lambda v: f"<span style='color:{_mau(v)}'>Giá {_so(v, 2)}%</span>", None)


def trang(nguon, bay_gio_ms: int) -> None:
    """Thẻ Xu hướng trong Thị trường chuyên sâu."""
    st.markdown(CSS, unsafe_allow_html=True)
    k = st.segmented_control("Khung thời gian", list(KHUNG), default="10p", key="tt_xh_khung",
                             format_func=KHUNG.get, label_visibility="collapsed") or "10p"
    x, chu = du_lieu(nguon, bay_gio_ms, k)
    st.markdown(f"<p class='kl-h2-phu' style='margin:4px 0 10px'>{chu}. <b>Tỷ trọng</b> = phần trăm giá trị khớp toàn "
                "sàn rơi vào mã/nhóm trong khung; ▲▼ là thay đổi so với khung trước (điểm %). Tỷ trọng tăng có thể do mã "
                "giao dịch sôi động hơn hoặc do cả sàn giao dịch ít đi; nó không đồng nghĩa với tiền mới chảy vào. Trang "
                "phân tích, không phải khuyến nghị đầu tư.</p>", unsafe_allow_html=True)
    if x.empty:
        return
    g = X.nhom(x, LS.dm_ma() if LS.co_lich_su() else pd.DataFrame())
    if k in ("1n", "1t"):
        ba = the("Khối ngoại", x, "nn", ("nn", "d_nn", lambda v: f"{_so(v / 1e9 if v == v else v, 1)} tỷ",
                                        lambda v: _so(v / 1e9 if v == v else v, 1)), GIA,
                 ten_len="Mua ròng", ten_xuong="Bán ròng", phu="khối ngoại ròng (thay đổi) · giá")
    else:
        # chỉ mã giao dịch nhiều ở CẢ HAI khung: mã ít lệnh thì tỷ lệ mua chủ động nhảy 0% ↔ 100% vô nghĩa
        y = x[(x["gt"] >= x["gt"].median()) & (x["gt_0"].fillna(0) >= x["gt_0"].median())] if len(x) > 20 else x
        ba = the("Mua chủ động", y, "d_mcd", ("mcd", "d_mcd", lambda v: f"{_so(v, 0, False)}%",
                                             lambda v: _so(v, 0)), GIA, ten_len="Bên mua lấn", ten_xuong="Bên bán lấn",
                 phu="% mua chủ động (thay đổi) · giá")
    st.markdown("<div class='xh-luoi'>" + the("Cổ phiếu", x, "d_ty_trong", TY_TRONG, GIA, phu="tỷ trọng GT (thay đổi) · giá")
                + the("Nhóm ngành", g, "d_ty_trong", TY_TRONG, GIA, lop="nhom", phu="tỷ trọng GT (thay đổi) · giá") + ba + "</div>", unsafe_allow_html=True)


def dai_chay(nguon, bay_gio_ms: int) -> None:
    """Dải chạy ngang ở trang chủ: các mã tăng tỷ trọng giao dịch mạnh nhất trong 10 phút gần nhất (tỷ trọng giá trị khớp tăng mạnh
    nhất so với 10 phút trước) kèm % giá trong khung. Một ý, một màu theo giá; rê chuột hiện "Xem tất cả"."""
    x, _ = du_lieu(nguon, bay_gio_ms, "10p")
    m = moc_khung(nguon.ngay, bay_gio_ms, "10p")
    g = lambda v: datetime.fromtimestamp(v / 1000, VN_TZ).strftime("%H:%M")  # noqa: E731
    giai = (f"Mã tăng tỷ trọng giao dịch: tỷ trọng giá trị khớp toàn sàn tăng mạnh nhất trong {g(m[0])}–{g(m[1])} so với 10 phút "
            "trước; số là % giá trong khung. Trang phân tích, không phải khuyến nghị đầu tư.") if m else ""
    up = X.top(x, "d_ty_trong", 12)[0] if len(x) else x
    if len(up):
        noi = "".join(f"<span class='xh-muc'><b>{escape(r['symbol'])}</b><span style='color:{_mau(r['pct'])}'>"
                      f"{_so(r['pct'], 2)}%</span></span>" for _, r in up.iterrows())
        chay = (f"<div class='xh-chay'><div style='--t:{max(30, 4 * len(up))}s'><div class='xh-vong'>{noi}</div>"
                f"<div class='xh-vong' aria-hidden='true'>{noi}</div></div></div>")
    else:
        chay = ("<div class='xh-chay'><span class='xh-muc' style='padding-left:16px;color:#8a93a5'>Chưa có giao dịch "
                "khớp trong khung 10 phút đang xem (phiên liên tục bắt đầu 09:15).</span></div>")
    st.markdown(CSS + f"<div class='xh-dai' title='{giai}'><div class='nhan'>Xu hướng</div>{chay}"
                "<a class='xem' href='/thi-truong?the=xu-huong' target='_self'>Xem tất cả →</a></div>",
                unsafe_allow_html=True)
