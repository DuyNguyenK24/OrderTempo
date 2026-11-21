"""
THẺ THÔNG TIN MÃ kiểu bảng giá VPBS (đặt cạnh "Bảng giá" ở sàn mô phỏng): Thống kê, Hồ sơ, Cổ đông, Biến động,
Xếp hạng. CHỈ dùng dữ liệu SSI FastConnect đã tải (data/ssi_lich_su.sqlite: tổng hợp ngày từng mã, nến ngày, danh mục,
sự kiện quyền) — không nguồn thứ ba.

Mọi số liệu tính TỚI `den` (sàn mô phỏng: hết phiên liền trước ngày đang tập), không nhìn trước.

  thong_ke(symbol, den, key)   lịch sử giá, giao dịch khối ngoại, thống kê đặt lệnh (30 phiên gần nhất)
  ho_so(symbol, den)           thông tin cơ bản, niêm yết, sự kiện quyền
  co_dong(symbol, den, key)    sở hữu nước ngoài (room tổng − room còn) so với phần còn lại, diễn biến 1 năm
  bien_dong(symbol, den, key)  % thay đổi giá, so với MA, cao/thấp 52 tuần, thanh khoản & khối ngoại theo N phiên
  xep_hang(symbol, den, key)   xếp hạng KHẢ NĂNG GIAO DỊCH trong toàn HOSE (thanh khoản, ổn định, biến động, tác động
                               giá, dòng tiền khối ngoại, tỷ lệ đặt mua/đặt bán) — mô tả, không phải khuyến nghị đầu tư

Những gì VPBS có mà API SSI/NEO không cung cấp (ban lãnh đạo, danh sách cổ đông lớn, báo cáo tài chính, xếp hạng tài
chính): ghi rõ là không có, không tự bịa.
"""

from datetime import date, timedelta
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.du_lieu import lich_su as LS
from src.giao_dien.thanh_phan import bieu_do as BD
from src.giao_dien.thanh_phan import radar as RD
from src.giao_dien.thanh_phan.chung import CHU, GIAM, TANG, TC, so, ve_bieu_do
from src.phan_tich.thi_truong.toan_canh import nhom_nganh

THE = ["Bảng giá", "Biểu đồ", "Thống kê", "Hồ sơ", "Cổ đông", "Biến động", "Xếp hạng"]

CSS = """<style>
.tm-bang{max-height:430px;overflow:auto;border:1px solid #222938;border-radius:10px;}
.tm-bang table{width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums;}
.tm-bang th{position:sticky;top:0;background:#171c26;color:#9aa3b4;font-weight:600;padding:7px 8px;text-align:right;
  border-bottom:1px solid #222938;white-space:nowrap;}
.tm-bang th.n{text-align:center;border-left:1px solid #222938;}
.tm-bang td{padding:6px 8px;text-align:right;border-bottom:1px solid #171c26;color:#e9ecf2;white-space:nowrap;}
.tm-bang td:first-child, .tm-bang th:first-child{text-align:left;}
.tm-bang tr:hover td{background:#151a24;}
.tm-o{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:4px 28px;}
.tm-o div{display:flex;justify-content:space-between;gap:10px;padding:5px 0;border-bottom:1px solid #171c26;font-size:13px;}
.tm-o span{color:#9aa3b4;} .tm-o b{color:#e9ecf2;font-weight:600;font-variant-numeric:tabular-nums;text-align:right;}
.tm-h{font-size:15px;font-weight:700;color:#e9ecf2;margin:6px 0 8px;}
.tm-thieu{color:#8a93a5;font-size:12.5px;border:1px dashed #2f384a;border-radius:8px;padding:8px 12px;margin-top:10px;}
.tm-hai{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px;}
.tm-hai div{display:flex;justify-content:space-between;align-items:center;background:#11151d;border:1px solid #222938;
  border-radius:10px;padding:12px 16px;font-size:13.5px;color:#c9cfdb;} .tm-hai b{font-size:15px;}
.tm-o span{flex-shrink:0;}
.tm-ba{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;}
@media (max-width:900px){.tm-ba{grid-template-columns:1fr;}}
.tm-the{background:#11151d;border:1px solid #222938;border-radius:10px;padding:10px 14px 6px;}
.tm-tt{font-size:12.5px;font-weight:600;color:#a9c6ff;margin-bottom:4px;}
.tm-the .tm-o div:last-child{border-bottom:0;}
.tm-xh{padding-right:12px;}
.tm-tach{display:block;font-style:normal;font-size:12px;color:#8a93a5;margin:12px 0 2px;padding-top:8px;border-top:1px solid #3a4356;}
.tm-kq{border:1px solid #222938;border-radius:12px;padding:14px 16px;background:#0f131b;}
.tm-kq .hang{font-size:30px;font-weight:700;font-variant-numeric:tabular-nums;color:#e9ecf2;}
.tm-kq .nhan{display:inline-block;padding:6px 14px;border-radius:999px;font-weight:700;margin:6px 0 10px;}
</style>"""


def _f(v):
    return None if v is None or pd.isna(v) else float(v)


def _mau(v) -> str:
    return CHU if v is None or v != v or abs(v) < 1e-9 else TANG if v > 0 else GIAM


def _doi_txt(d, p) -> str:
    if d is None or p is None or d != d or p != p:
        return "–"
    mui = "↗" if d > 0 else "↘" if d < 0 else ""
    return f"<span style='color:{_mau(d)}'>{mui} {so(abs(d) / 1000, 2)} ({so(abs(p), 2)}%)</span>"


@st.cache_data(ttl=600, show_spinner=False, max_entries=64)
def _nm(symbol: str, den: str, ngay_lui: int = 420) -> pd.DataFrame:
    """Tổng hợp ngày của một mã, mới nhất trước, tới `den`."""
    if not LS.co_lich_su():
        return pd.DataFrame()
    tu = (date.fromisoformat(den) - timedelta(days=ngay_lui)).isoformat()
    d = LS.ngay_ma(symbol, tu, den)
    return d.sort_values("ngay", ascending=False).reset_index(drop=True) if len(d) else d


@st.cache_data(ttl=600, show_spinner=False, max_entries=64)
def _nen(symbol: str, den: str) -> pd.DataFrame:
    """Nến ngày ĐÃ ĐIỀU CHỈNH quyền (để % thay đổi, MA không bị gãy khi chia cổ tức/tách cổ phiếu), cũ trước."""
    if not LS.co_lich_su():
        return pd.DataFrame()
    d = LS.nen_ngay(symbol, 300, den)
    return d.sort_values("ngay").reset_index(drop=True) if len(d) else d


@st.cache_data(ttl=600, show_spinner=False, max_entries=8)
def _dm() -> pd.DataFrame:
    return LS.dm_ma().set_index("symbol") if LS.co_lich_su() else pd.DataFrame()


def _bang(dau: str, hang: list[str], dau2: str = "") -> str:
    return (f"<div class='tm-bang'><table>{dau2}<tr>{dau}</tr>{''.join(hang)}</table></div>")


def _ty(v) -> str:
    return "–" if v is None or v != v else so(v / 1e9, 2)


# ------------------------------------------------------------------ Thống kê
def thong_ke(symbol: str, den: str, key: str) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    k = st.segmented_control("Thống kê", ["Lịch sử giá", "Giao dịch NN", "Thống kê đặt lệnh"], default="Lịch sử giá",
                             key=f"{key}_tk", label_visibility="collapsed") or "Lịch sử giá"
    d = _nm(symbol, den).head(30)
    if d.empty:
        st.caption("Chưa có tổng hợp ngày SSI của mã này (chạy cong_cu/tai_lich_su.py).")
        return
    hang = []
    if k == "Lịch sử giá":
        dc = _nen(symbol, den).set_index("ngay")["c"] if len(_nen(symbol, den)) else pd.Series(dtype=float)
        for r in d.itertuples(index=False):
            tong_kl = (_f(r.kl_khop) or 0) + (_f(r.kl_tt) or 0)
            tong_gt = (_f(r.gt_khop) or 0) + (_f(r.gt_tt) or 0)
            hang.append(f"<tr><td>{r.ngay[8:10]}/{r.ngay[5:7]}/{r.ngay[:4]}</td><td><b>{so(_f(r.dong) / 1000, 2)}</b></td>"
                        f"<td>{so(_f(dc.get(r.ngay)) / 1000, 2) if r.ngay in dc else '–'}</td>"
                        f"<td>{_doi_txt(_f(r.thay_doi), _f(r.thay_doi_pct))}</td><td>{so(_f(r.kl_khop))}</td>"
                        f"<td>{_ty(_f(r.gt_khop))}</td><td>{so(_f(r.kl_tt))}</td><td>{_ty(_f(r.gt_tt))}</td>"
                        f"<td>{so(tong_kl)}</td><td>{_ty(tong_gt)}</td><td>{so(_f(r.mo) / 1000, 2)}</td>"
                        f"<td>{so(_f(r.cao) / 1000, 2)}</td><td>{so(_f(r.thap) / 1000, 2)}</td></tr>")
        dau2 = ("<tr><th rowspan=2>Ngày</th><th rowspan=2>Đóng cửa</th><th rowspan=2 title='Giá đóng cửa đã điều chỉnh "
                "quyền (SSI)'>Đóng cửa ĐC</th><th rowspan=2>Thay đổi</th><th colspan=2 class='n'>GD khớp lệnh</th>"
                "<th colspan=2 class='n'>GD thỏa thuận</th><th colspan=2 class='n'>Tổng GD</th>"
                "<th colspan=3 class='n'>Giá</th></tr>")
        dau = "<th>Khối lượng</th><th>Giá trị (tỷ)</th>" * 3 + "<th>Mở cửa</th><th>Cao nhất</th><th>Thấp nhất</th>"
    elif k == "Giao dịch NN":
        for r in d.itertuples(index=False):
            kl_r = (_f(r.nn_kl_mua) or 0) - (_f(r.nn_kl_ban) or 0)
            gt_r = (_f(r.nn_gt_mua) or 0) - (_f(r.nn_gt_ban) or 0)
            hang.append(f"<tr><td>{r.ngay[8:10]}/{r.ngay[5:7]}/{r.ngay[:4]}</td>"
                        f"<td style='color:{_mau(kl_r)}'>{so(kl_r)}</td><td style='color:{_mau(gt_r)}'>{_ty(gt_r)}</td>"
                        f"<td><b>{so(_f(r.dong) / 1000, 2)}</b></td><td>{_doi_txt(_f(r.thay_doi), _f(r.thay_doi_pct))}</td>"
                        f"<td>{so(_f(r.nn_kl_mua))}</td><td>{_ty(_f(r.nn_gt_mua))}</td><td>{so(_f(r.nn_kl_ban))}</td>"
                        f"<td>{_ty(_f(r.nn_gt_ban))}</td><td>{so(_f(r.room_con))}</td></tr>")
        dau2 = ("<tr><th rowspan=2>Ngày</th><th rowspan=2>KL ròng</th><th rowspan=2>GT ròng (tỷ)</th>"
                "<th rowspan=2>Đóng cửa</th><th rowspan=2>Thay đổi</th><th colspan=2 class='n'>Mua</th>"
                "<th colspan=2 class='n'>Bán</th><th rowspan=2>Room còn lại</th></tr>")
        dau = "<th>Khối lượng</th><th>Giá trị (tỷ)</th>" * 2
    else:
        for r in d.itertuples(index=False):
            cl = (_f(r.kl_dat_mua) or 0) - (_f(r.kl_dat_ban) or 0)
            hang.append(f"<tr><td>{r.ngay[8:10]}/{r.ngay[5:7]}/{r.ngay[:4]}</td><td><b>{so(_f(r.dong) / 1000, 2)}</b></td>"
                        f"<td>{_doi_txt(_f(r.thay_doi), _f(r.thay_doi_pct))}</td><td>{so(_f(r.so_lenh_mua))}</td>"
                        f"<td>{so(_f(r.kl_dat_mua))}</td><td>{so(_f(r.so_lenh_ban))}</td><td>{so(_f(r.kl_dat_ban))}</td>"
                        f"<td style='color:{_mau(cl)}'>{so(cl)}</td></tr>")
        dau2 = ("<tr><th rowspan=2>Ngày</th><th rowspan=2>Đóng cửa</th><th rowspan=2>Thay đổi</th>"
                "<th colspan=2 class='n'>Mua</th><th colspan=2 class='n'>Bán</th>"
                "<th rowspan=2>Chênh lệch KL (Mua − Bán)</th></tr>")
        dau = "<th>Số lệnh đặt</th><th>Khối lượng</th>" * 2
    st.markdown(_bang(dau, hang, dau2), unsafe_allow_html=True)
    st.caption(f"{len(d)} phiên gần nhất tới {den[8:10]}/{den[5:7]}/{den[:4]} · nguồn: tổng hợp ngày SSI FastConnect.")


# ------------------------------------------------------------------ Hồ sơ
def ho_so(symbol: str, den: str, vn30=()) -> None:
    """`vn30`: rổ VN30 của file ngày đang xem (cùng nguồn với nhãn VN30 ở đầu hộp)."""
    st.markdown(CSS, unsafe_allow_html=True)
    dm = _dm()
    m = dm.loc[symbol] if symbol in dm.index else pd.Series(dtype=object)
    d = _nm(symbol, den)
    r = d.iloc[0] if len(d) else pd.Series(dtype=object)
    room = d.dropna(subset=["room_con", "room_tong"]) if len(d) else d
    r_room = room.iloc[0] if len(room) else r                     # phiên gần nhất CÓ số room (SSI đôi khi bỏ trống)
    kl_ny = _f(m.get("kl_niem_yet"))
    dong = _f(r.get("dong"))
    nam = d.head(250)
    so_huu = _so_huu(r_room, kl_ny)
    o = [("Mã CP", symbol), ("Tên đầy đủ", escape(str(m.get("ten") or "–"))), ("Sàn niêm yết", m.get("san_gd") or "HOSE"),
         ("Ngành (SSI)", escape(str(m.get("nganh") or "–"))),
         ("Nhóm ngành", nhom_nganh(m.get("nganh"), m.get("ten"))),
         ("Ngày giao dịch đầu tiên", _ngay(m.get("ngay_gd_dau"))), ("Thuộc rổ VN30", "Có" if symbol in vn30 or symbol in LS.vn30() else "Không")]
    o2 = [("SL CP niêm yết", so(kl_ny)), ("Vốn hóa thị trường", f"{so(kl_ny * dong / 1e9, 2)} tỷ" if kl_ny and dong else "–"),
          ("Giá đóng cửa gần nhất", f"{so(dong / 1000, 2)} ({_ngay(r.get('ngay'))})" if dong else "–"),
          ("Cao / thấp 52 tuần", f"{so(_f(nam['cao'].max()) / 1000, 2)} / {so(_f(nam['thap'].min()) / 1000, 2)}"
           if len(nam) else "–"),
          ("Room NN tối đa", so(_f(r_room.get("room_tong")))), ("Room NN còn lại", so(_f(r_room.get("room_con")))),
          ("Tỷ lệ sở hữu nước ngoài", f"{so(so_huu, 2)}%" if so_huu is not None else "–")]
    c1, c2 = st.columns(2, gap="large")
    c1.markdown("<div class='tm-h'>Thông tin cơ bản</div><div class='tm-o'>"
                + "".join(f"<div><span>{a}</span><b>{b}</b></div>" for a, b in o) + "</div>", unsafe_allow_html=True)
    c2.markdown("<div class='tm-h'>Thông tin niêm yết</div><div class='tm-o'>"
                + "".join(f"<div><span>{a}</span><b>{b}</b></div>" for a, b in o2) + "</div>", unsafe_allow_html=True)
    sk = LS.su_kien(symbol) if LS.co_lich_su() else pd.DataFrame()
    sk = sk[sk["ngay_gdkhq"].fillna("").astype(str).str.len() >= 10] if len(sk) else sk    # chỉ sự kiện có ngày GDKHQ
    if len(sk):
        sk = sk.sort_values("ngay_gdkhq", ascending=False).head(12)
        hang = [f"<tr><td>{_ngay(x.ngay_gdkhq)}</td><td>{_ngay(x.ngay_chot)}</td><td>{_ngay(x.ngay_thuc_hien)}</td>"
                f"<td style='text-align:left;white-space:normal'>{escape(str(x.tieu_de or ''))}</td></tr>"
                for x in sk.itertuples(index=False)]
        st.markdown("<div class='tm-h' style='margin-top:14px'>Lịch sự kiện quyền</div>"
                    + _bang("<th>Ngày GDKHQ</th><th>Ngày chốt</th><th>Ngày thực hiện</th><th style='text-align:left'>"
                            "Nội dung</th>", hang), unsafe_allow_html=True)
    st.markdown("<div class='tm-thieu'><b>Lưu ý dữ liệu:</b> Các thông tin giới thiệu doanh nghiệp, ban lãnh đạo, công ty "
                "con/liên kết và báo cáo tài chính hiện không nằm trong phạm vi cung cấp của NEO API và SSI FastConnect."
                "</div>", unsafe_allow_html=True)


def _ngay(s) -> str:
    s = "" if s is None or (isinstance(s, float) and s != s) else str(s)
    return f"{s[8:10]}/{s[5:7]}/{s[:4]}" if len(s) >= 10 and s[4] == "-" else (s or "–")


def _so_huu(r, kl_ny) -> float | None:
    """% sở hữu nước ngoài = (room tối đa − room còn lại) / số CP niêm yết (room tính bằng số cổ phiếu)."""
    rt, rc = _f(r.get("room_tong")), _f(r.get("room_con"))
    if not kl_ny or rt is None or rc is None or rt < rc:
        return None
    return 100 * (rt - rc) / kl_ny


# ------------------------------------------------------------------ Cổ đông
def co_dong(symbol: str, den: str, key: str) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    dm = _dm()
    kl_ny = _f(dm.loc[symbol, "kl_niem_yet"]) if symbol in dm.index else None
    d = _nm(symbol, den)
    if d.empty or not kl_ny:
        st.caption("Chưa đủ dữ liệu room khối ngoại / số cổ phiếu niêm yết.")
        return
    room = d.dropna(subset=["room_con", "room_tong"])
    nn = _so_huu(room.iloc[0], kl_ny) if len(room) else None
    c1, c2 = st.columns([1, 1.3], gap="large")
    with c1:
        if nn is None:
            st.caption("SSI chưa có room khối ngoại của mã này.")
        else:
            fig = go.Figure(go.Pie(values=[nn, 100 - nn], labels=["Cổ đông nước ngoài", "Cổ đông khác"], hole=0.55,
                                   marker=dict(colors=["#4c9cf0", "#b6bdcb"]), sort=False, textinfo="text",
                                   text=[f"{so(nn, 2)}%", f"{so(100 - nn, 2)}%"],
                                   hovertemplate="%{label}: %{value:.2f}%<extra></extra>"))
            BD.bo_cuc(fig, 300, le=dict(l=10, r=10, t=10, b=10), chu_thich=True)
            fig.update_layout(legend=dict(orientation="h", y=-0.05, x=0.5, xanchor="center"))
            ve_bieu_do(fig, f"{key}_cd_tron")
            st.caption(f"Tỷ lệ sở hữu nước ngoài: {so(nn, 2)}%, tính đến {_ngay(room.iloc[0]['ngay'])} = (room tối đa − room "
                       "còn lại) / KL niêm yết. Room lấy từ tổng hợp ngày SSI (securitiesSummary), KL niêm yết từ danh "
                       "mục mã SSI.")
    with c2:
        x = d.sort_values("ngay").copy()
        x["nn"] = [_so_huu(r, kl_ny) for _, r in x.iterrows()]
        x = x.dropna(subset=["nn"])
        if len(x) > 1:
            fig = go.Figure(go.Scatter(x=pd.to_datetime(x["ngay"]), y=x["nn"], mode="lines", line=dict(color="#4c9cf0"),
                                       fill="tozeroy", fillcolor="rgba(76,156,240,0.12)",
                                       hovertemplate="%{x|%d/%m/%Y}: %{y:.2f}%<extra></extra>"))
            BD.bo_cuc(fig, 300, le=dict(l=8, r=8, t=30, b=8))
            fig.update_layout(title=dict(text="Tỷ lệ sở hữu nước ngoài 1 năm (%)", font=dict(size=13)))
            lo, hi = float(x["nn"].min()), float(x["nn"].max())
            fig.update_yaxes(range=[max(0, lo - (hi - lo) * 0.3 - 0.2), hi + (hi - lo) * 0.3 + 0.2])
            ve_bieu_do(fig, f"{key}_cd_ls")
    st.markdown("<div class='tm-thieu'><b>Nguồn dữ liệu:</b> Tỷ lệ sở hữu nước ngoài ở trên tính hoàn toàn từ số liệu SSI "
                "FastConnect (room khối ngoại và KL niêm yết). Riêng danh sách từng cổ đông lớn (cá nhân, tổ chức) thì "
                "NEO API và SSI FastConnect không cung cấp, nên trang không hiển thị.</div>", unsafe_allow_html=True)


# ------------------------------------------------------------------ Biến động
PHIEN = {"5 phiên": 5, "10 phiên": 10, "20 phiên": 20, "30 phiên": 30, "60 phiên": 60, "1 năm": 250}


def so_lieu_bien_dong(nen: pd.DataFrame, nm: pd.DataFrame, n: int) -> dict:
    """nen: nến ngày điều chỉnh (cũ trước); nm: tổng hợp ngày (mới trước). Số liệu bảng Biến động."""
    out = {}
    if len(nen):
        c = nen["c"].astype(float)
        g = float(c.iloc[-1])
        nam = nen.tail(250)
        out["cao52"] = 100 * (g / float(nam["h"].max()) - 1)
        out["thap52"] = 100 * (g / float(nam["l"].min()) - 1)
        for ten, k in (("1 tuần", 5), ("1 tháng", 21), ("3 tháng", 63), ("6 tháng", 126), ("1 năm", 250)):
            out[ten] = 100 * (g / float(c.iloc[-k - 1]) - 1) if len(c) > k else None
        for k in (20, 50, 130, 200):
            out[f"MA{k}"] = 100 * (g / float(c.tail(k).mean()) - 1) if len(c) >= k else None
    if len(nm) > 1:
        cuoi, qk = nm.iloc[0], nm.iloc[1:n + 1]
        tb = lambda cot: float(pd.to_numeric(qk[cot], errors="coerce").mean())  # noqa: E731
        def ty(cot):
            v, t = _f(cuoi[cot]), tb(cot)
            return v / t if v is not None and t and t == t else None
        nn_r = pd.to_numeric(qk["nn_gt_mua"], errors="coerce") - pd.to_numeric(qk["nn_gt_ban"], errors="coerce")
        nn_kl = pd.to_numeric(qk["nn_kl_mua"], errors="coerce") - pd.to_numeric(qk["nn_kl_ban"], errors="coerce")
        out.update(tb_kl=tb("kl_khop"), ty_kl=ty("kl_khop"), tb_gt=tb("gt_khop"), ty_gt=ty("gt_khop"),
                   ty_nn_mua=ty("nn_gt_mua"), ty_nn_ban=ty("nn_gt_ban"), tb_nn_rong=float(nn_r.mean()),
                   tb_nn_kl=float(nn_kl.mean()), ty_dat=(tb("kl_dat_mua") / tb("kl_dat_ban")) if tb("kl_dat_ban") else None,
                   ty_lenh=(tb("so_lenh_mua") / tb("so_lenh_ban")) if tb("so_lenh_ban") else None, n=len(qk))
    return out


def bien_dong(symbol: str, den: str, key: str) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    nen, nm = _nen(symbol, den), _nm(symbol, den)
    if nen.empty and nm.empty:
        st.caption("Chưa có lịch sử SSI của mã này.")
        return
    s = so_lieu_bien_dong(nen, nm, 5)
    p = lambda v: f"<b style='color:{_mau(v)}'>{'–' if v is None else so(v, 2) + '%'}</b>"  # noqa: E731
    st.markdown(f"<div class='tm-hai'><div>Giá so với giá cao 52 tuần {p(s.get('cao52'))}</div>"
                f"<div>Giá so với giá thấp 52 tuần {p(s.get('thap52'))}</div></div>", unsafe_allow_html=True)
    ky = ["1 tuần", "1 tháng", "3 tháng", "6 tháng", "1 năm"]
    st.markdown("<div class='tm-h'>Thay đổi giá</div>" + _bang(
        "<th></th>" + "".join(f"<th>{k}</th>" for k in ky),
        ["<tr><td>% thay đổi</td>" + "".join(f"<td>{p(s.get(k))}</td>" for k in ky) + "</tr>"]), unsafe_allow_html=True)
    ma = ["MA20", "MA50", "MA130", "MA200"]
    st.markdown("<div class='tm-h' style='margin-top:12px'>Giá so với MA</div>" + _bang(
        "<th></th>" + "".join(f"<th>{k}</th>" for k in ma),
        ["<tr><td>% chênh lệch</td>" + "".join(f"<td>{p(s.get(k))}</td>" for k in ma) + "</tr>"]),
        unsafe_allow_html=True)
    c1, c2 = st.columns([1, 2.2], vertical_alignment="bottom")
    c1.markdown("<div class='tm-h' style='margin-top:12px'>Biến động giao dịch</div>", unsafe_allow_html=True)
    with c2:
        k = st.segmented_control("Số phiên", list(PHIEN), default="5 phiên", key=f"{key}_bd_n",
                                 label_visibility="collapsed") or "5 phiên"
    s = so_lieu_bien_dong(nen, nm, PHIEN[k])
    lan = lambda v: "–" if v is None or v != v else so(v, 2)  # noqa: E731
    cot = [("Thanh khoản", [("TB KLGD (CP)", so(s.get("tb_kl"))), ("KLGD gần nhất / TB (lần)", lan(s.get("ty_kl"))),
                            ("TB GTGD (tỷ)", _ty(s.get("tb_gt"))), ("GTGD gần nhất / TB (lần)", lan(s.get("ty_gt")))]),
           ("Khối ngoại", [("GT mua NN / TB (lần)", lan(s.get("ty_nn_mua"))),
                           ("GT bán NN / TB (lần)", lan(s.get("ty_nn_ban"))),
                           ("GT ròng NN TB (tỷ)", _ty(s.get("tb_nn_rong"))), ("KL ròng NN TB (CP)", so(s.get("tb_nn_kl")))]),
           ("Đặt lệnh", [("KL đặt mua / đặt bán (lần)", lan(s.get("ty_dat"))),
                         ("Số lệnh đặt mua / đặt bán (lần)", lan(s.get("ty_lenh")))])]
    st.markdown("<div class='tm-ba'>" + "".join(
        f"<section class='tm-the'><div class='tm-tt'>{t}</div><div class='tm-o' style='grid-template-columns:1fr'>"
        + "".join(f"<div><span>{a}</span><b>{b}</b></div>" for a, b in c) + "</div></section>" for t, c in cot)
        + "</div>", unsafe_allow_html=True)
    st.caption(f"\"Gần nhất\" là phiên {_ngay(nm.iloc[0]['ngay']) if len(nm) else '–'}; TB là trung bình {s.get('n', 0)} "
               "phiên liền trước, NN là khối ngoại. Giá dùng nến ngày đã điều chỉnh quyền của SSI.")


# ------------------------------------------------------------------ Xếp hạng
TRUC_XH = [("thanh_khoan", "Thanh khoản", "Giá trị khớp trung vị 20 phiên: càng cao càng dễ mua/bán khối lượng lớn"),
           ("on_dinh", "Ổn định thanh khoản", "Giá trị khớp ít dao động giữa các phiên (hệ số biến thiên thấp)"),
           ("bien_dong", "Biến động giá thấp", "Độ lệch chuẩn % thay đổi giá ngày thấp: ít bị trượt giá do dao động"),
           ("tac_dong", "Tác động giá thấp", "Amihud thấp: 1 tỷ đồng giao dịch ít làm giá dịch chuyển"),
           ("khoi_ngoai", "Dòng tiền khối ngoại", "Khối ngoại mua ròng so với tổng giá trị giao dịch 20 phiên (tham khảo)"),
           ("dat_mua", "Tỷ lệ đặt mua/đặt bán", "KL đặt mua / KL đặt bán 20 phiên (mọi lệnh đã đặt): > 1 bên mua đặt nhiều hơn")]
NAC_XH = [(0, 25, "Thấp", "nhóm 25% thấp nhất HOSE"), (25, 50, "Dưới trung bình", "dưới trung vị HOSE"),
          (50, 75, "Khá", "trên trung vị HOSE"), (75, 101, "Cao", "nhóm 25% cao nhất HOSE")]


TRUC_DIEM = ("thanh_khoan", "on_dinh", "bien_dong", "tac_dong")       # các trục tính vào điểm tổng


@st.cache_data(ttl=900, show_spinner="Đang xếp hạng toàn HOSE...", max_entries=8)
def bang_xep_hang(den: str, n: int = 20) -> pd.DataFrame:
    """Điểm phân vị (0–100, cao = thuận lợi khi giao dịch) của mọi mã HOSE trên 6 trục, n phiên tới `den`."""
    if not LS.co_lich_su():
        return pd.DataFrame()
    tu = (date.fromisoformat(den) - timedelta(days=int(n * 1.6) + 10)).isoformat()
    d = LS.ngay_ma(tu=tu, den=den)
    if d.empty:
        return d
    ngay = sorted(d["ngay"].unique())[-n:]
    d = d[d["ngay"].isin(ngay) & d["symbol"].map(LS.la_co_phieu)].copy()
    if "gt_tt" not in d:
        d["gt_tt"] = 0
    for c in ("gt_khop", "gt_tt", "thay_doi_pct", "nn_gt_mua", "nn_gt_ban", "kl_dat_mua", "kl_dat_ban"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["amihud"] = d["thay_doi_pct"].abs() / (d["gt_khop"] / 1e9).where(d["gt_khop"] > 0)
    d["nn"] = d["nn_gt_mua"].fillna(0) - d["nn_gt_ban"].fillna(0)
    d["gt_tong"] = d["gt_khop"].fillna(0) + d["gt_tt"].fillna(0)        # khối ngoại của SSI gồm cả thỏa thuận
    g = d.groupby("symbol")
    x = pd.DataFrame({"gt": g["gt_khop"].median(), "cv": g["gt_khop"].std() / g["gt_khop"].mean(),
                      "sd": g["thay_doi_pct"].std(), "am": g["amihud"].mean(),
                      "nn": g["nn"].sum() / g["gt_tong"].sum().where(g["gt_tong"].sum() > 0),
                      "dat": g["kl_dat_mua"].sum() / g["kl_dat_ban"].sum().where(g["kl_dat_ban"].sum() > 0),
                      "so_phien": g.size()})
    x = x[(x["so_phien"] >= max(5, n // 2)) & (x["gt"] > 0)]
    r = lambda s, tang=True: 100 * s.rank(pct=True, ascending=tang)  # noqa: E731
    out = pd.DataFrame({"thanh_khoan": r(x["gt"]), "on_dinh": r(x["cv"], False), "bien_dong": r(x["sd"], False),
                        "tac_dong": r(x["am"], False), "khoi_ngoai": r(x["nn"]), "dat_mua": r(x["dat"])}, index=x.index)
    # Điểm tổng chỉ gồm 4 trục về điều kiện thực hiện. Khối ngoại và tỷ lệ đặt mua/đặt bán là chiều của dòng tiền: lợi cho
    # người bán thì bất lợi cho người mua, nên chỉ hiển thị để tham khảo, không cộng vào điểm "dễ giao dịch".
    out["diem"] = out[list(TRUC_DIEM)].mean(axis=1, skipna=True)
    out["hang"] = out["diem"].rank(ascending=False, method="min")
    return out


def muc_xep_hang(diem: float) -> tuple[str, str]:
    if diem >= 70:
        return "Rất thuận lợi để giao dịch", TANG
    if diem >= 55:
        return "Thuận lợi", "#7fcf9b"
    if diem >= 40:
        return "Cần thận trọng khi đặt lệnh lớn", TC
    return "Khó giao dịch: thanh khoản / biến động bất lợi", GIAM


def xep_hang(symbol: str, den: str, key: str) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    b = bang_xep_hang(den)
    if b.empty or symbol not in b.index:
        st.caption("Chưa đủ dữ liệu 20 phiên để xếp hạng mã này.")
        return
    r = b.loc[symbol]
    c1, c2 = st.columns([1.3, 1], gap="large")
    with c1:
        RD.ve([{"ten": t, "diem": None if pd.isna(r[k]) else float(r[k]), "mota": mt} for k, t, mt in TRUC_XH], NAC_XH,
              key=f"{key}_xh", cao=380, nhan_chinh=symbol,
              mau_diem=lambda v: TANG if v >= 75 else "#7fcf9b" if v >= 50 else TC if v >= 25 else GIAM)
    with c2:
        nhan, mau = muc_xep_hang(float(r["diem"]))
        st.markdown(
            "<div class='tm-xh'><div class='tm-h'>Điểm thành phần</div><div class='tm-o' style='grid-template-columns:1fr'>"
            + "".join(("<em class='tm-tach'>Tham khảo, không tính vào điểm</em>" if k == TRUC_XH[len(TRUC_DIEM)][0] else "")
                      + f"<div title='{escape(mt)}'><span>{t}</span>"
                      f"<b>{'–' if pd.isna(r[k]) else so(r[k], 0)}</b></div>" for k, t, mt in TRUC_XH)
            + f"</div><div class='tm-kq' style='margin-top:14px'><div style='color:#9aa3b4;font-size:12.5px'>"
            f"Mức độ thuận lợi khi đặt lệnh</div><div class='nhan' style='background:{mau}22;color:{mau};"
            f"border:1px solid {mau}66'>{nhan}</div><div style='display:flex;justify-content:space-between'>"
            f"<span style='color:#9aa3b4'>Xếp hạng</span><span class='hang'>{int(r['hang'])}/{len(b)}</span></div>"
            f"<div style='display:flex;justify-content:space-between'><span style='color:#9aa3b4'>Điểm</span>"
            f"<b style='color:{mau};font-size:18px'>{so(r['diem'], 1)}</b></div></div></div>", unsafe_allow_html=True)
    st.caption(f"Điểm phân vị trong {len(b)} cổ phiếu HOSE, 20 phiên tới {_ngay(den)}, từ tổng hợp ngày SSI. Xếp hạng "
               "mức độ **dễ giao dịch** để luyện đặt lệnh (thanh khoản, trượt giá), không đánh giá doanh nghiệp. Điểm và "
               "thứ hạng là trung bình 4 trục đầu; khối ngoại và tỷ lệ đặt mua/đặt bán cho biết chiều dòng tiền nên chỉ để "
               "tham khảo. Không phải khuyến nghị đầu tư.")
