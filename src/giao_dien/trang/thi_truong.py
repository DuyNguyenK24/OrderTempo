"""
THỊ TRƯỜNG CHUYÊN SÂU (đặc tả 18.5, chức năng B1) cho người dùng chuyên nghiệp và chuyên viên phân tích.

  Toàn cảnh             bản đồ nhiệt HOSE theo giá trị khớp, độ rộng thị trường, top tăng/giảm, giá trị, khối ngoại
  Xem nhanh             phát lại một phiên đã kết thúc: VN-Index + bản đồ nhiệt toàn HOSE theo nhóm ngành, ô lật khi
                        đổi màu (thanh_phan/xem_nhanh.py)
  Thanh khoản           bản đồ spread × độ sâu, bảng so ngang với điểm khác thường (so với lịch sử chính mã, M1)
  Khung giờ             trung vị giá trị khớp / spread theo khung 30 phút qua các phiên đạt chất lượng
  Chỉ số                VN-Index và VN30 cùng gốc (% so với tham chiếu), độ rộng và giá trị khớp theo thời gian
  Lịch sử               nến ngày chỉ số, khối ngoại và TỰ DOANH ròng theo ngày, đường A/D, bản đồ ngành theo kỳ,
                        bảng so ngang nhiều phiên (giá trị khớp thật, tỷ lệ đặt mua/bán, khối ngoại)

Bấm vào một dòng của bảng so ngang để mở hồ sơ mã. Chỉ mô tả thị trường, không phải khuyến nghị đầu tư.
"""

from datetime import time

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.du_lieu import lich_su as LS
from src.phan_tich.mo_phong import dong_ho as DH
from src.phan_tich.mo_phong import san_ao as SA
from src.phan_tich.thi_truong import so_ngang as TT

from src.giao_dien.thanh_phan import bang_gia as BG
from src.giao_dien.thanh_phan import bieu_do as BD
from src.giao_dien.thanh_phan import ho_so_ma as HSM
from src.giao_dien.thanh_phan import khung as KG
from src.giao_dien.thanh_phan import nhan_dinh as ND
from src.giao_dien.thanh_phan.chung import chon_mot, CHU, CHU_PHU, GIAM, TANG, TC, conn_th, gio, luoi_the, nguon_ngay, pct, so, khoa_the, the, the_tu_dia_chi, tien, ve_bieu_do, KHUYEN_CAO


def hien(ctx) -> None:
    st.markdown("<h1 style='margin:8px 0 2px;font-size:26px'>Thị trường chuyên sâu</h1><p class='kl-h2-phu'>Toàn cảnh "
                "HOSE, thanh khoản và vi cấu trúc từng mã, khung giờ giao dịch, lịch sử 1 năm. "
                f"{KHUYEN_CAO}</p>", unsafe_allow_html=True)
    if not ctx.ds_ngay:      # chưa có phiên NEO nào: vẫn xem được toàn bộ phần lịch sử SSI
        if ctx.ngay_ssi:
            st.caption("Chưa có phiên ghi sổ lệnh theo giây nên chưa có phần sổ lệnh, vi cấu trúc và khung giờ; phần dưới "
                       "là lịch sử một năm.")
            _lich_su(ctx.ngay_ssi)
        else:
            st.warning("Chưa có dữ liệu: chạy bộ thu thập (NEO hoặc SSI) trong giờ giao dịch, hoặc `py cong_cu/tai_lich_su.py` để "
                       "tải lịch sử SSI.")
        return
    ds = list(reversed(ctx.ds_ngay))
    with st.container(key="kp_tt_dk", horizontal=True, vertical_alignment="bottom", gap="medium"):
        ngay = st.selectbox("Ngày", ds, format_func=lambda d: f"{d:%d/%m/%Y}{' *' if SA.phien_thieu(d) else ''}",
                            key="tt_ngay", width=180, help="Ngày có dấu * là phiên chưa đủ dữ liệu chi tiết từng giây.")
        nguon = nguon_ngay(ngay)
        truc_tiep = ctx.che_do == DH.TRUC_TIEP and ngay == ctx.ngay
        if not truc_tiep:
            t = st.slider("Thời điểm", time(9, 0), time(15, 0), time(15, 0), step=pd.Timedelta(minutes=5),
                          format="HH:mm", key="tt_gio", width=420)
        nhom = chon_mot("Phạm vi", ["Toàn HOSE", "VN30"], default="Toàn HOSE", key="tt_nhom")

    # Trực tiếp: cả trang tự cập nhật theo giờ thật (15 giây một lần: các bảng so sánh toàn HOSE khá nặng)
    @st.fragment(run_every=15 if truc_tiep else None)
    def than():
        if truc_tiep:
            nguon.lam_moi()
            _, moi = nguon.ts_dau_cuoi()
            bay_gio = min(DH.ms(DH.bay_gio_thuc()), moi or 0)
            st.markdown(f"<span class='kl-chip'><i style='background:#45d483'></i>Trực tiếp · cập nhật 15 giây/lần · "
                        f"dữ liệu đến {gio(bay_gio)}</span>", unsafe_allow_html=True)
        else:
            bay_gio = DH.ms_luc(ngay, t)
        _noi_dung(ctx, nguon, ngay, bay_gio, nhom)

    than()


def _noi_dung(ctx, nguon, ngay, bay_gio: int, nhom: str) -> None:
    th = conn_th()
    d = BG.du_lieu_bang(nguon, bay_gio, chi_vn30=(nhom == "VN30"))
    if d.empty:
        st.info("Không có ảnh chụp nào trong 2 phút trước thời điểm này.")
        return
    d = d.copy()
    d["pct"] = 100 * (d["last_price"] - d["tc"]) / d["tc"]
    d["gt"] = pd.to_numeric(d["total_val"], errors="coerce").fillna(0)
    d["nn"] = pd.to_numeric(d.get("f_net_val"), errors="coerce").fillna(0)
    _kpi(nguon, d, bay_gio)
    mac = the_tu_dia_chi(KG.CON["thi_truong"])      # từ mục lục hoặc "Xem tất cả" ở dải Xu hướng trang chủ
    t1, t1b, t1c, t2, t3, t4, t5 = st.tabs(KG.CON["thi_truong"], key=khoa_the("tt_the", bool(mac)), default=mac)
    with t1:
        _toan_canh(d)
        _so_nganh(d, nguon, bay_gio)
    with t1b:
        _xem_nhanh(ctx, ngay)
    with t1c:
        from src.giao_dien.thanh_phan import xu_huong as XH
        XH.trang(nguon, bay_gio)
    with t2:
        _vi_cau_truc(nguon, bay_gio, th, nhom == "VN30")
    with t3:
        _khung_gio(th, nguon, ngay)
    with t4:
        _chi_so(nguon, bay_gio)
    with t5:
        _lich_su(ctx.ngay_ssi or ngay)       # lịch sử luôn tính đến phiên SSI mới nhất


def _xem_nhanh(ctx, ngay_trang) -> None:
    """Phát lại một phiên ĐÃ KẾT THÚC toàn HOSE (phiên đang chạy chưa có trọn ngày nên không có ở đây)."""
    from datetime import datetime

    from src.giao_dien.thanh_phan import xem_nhanh as XN
    now = DH.bay_gio_thuc()
    ngay_ls = _ngay_phut_ls(LS.moc_doi())
    xong = [d for d in sorted(set(ctx.ds_ngay) | set(ngay_ls), reverse=True)
            if d < now.date() or (d == now.date() and now.time() >= time(15, 5))]
    if not xong:
        st.info("Chưa có phiên nào đã kết thúc để phát lại.")
        return
    c1, c2 = st.columns([1, 3], vertical_alignment="bottom")
    ngay = c1.selectbox("Phiên đã kết thúc", xong, index=xong.index(ngay_trang) if ngay_trang in xong else 0,
                        format_func=lambda d: f"{d:%d/%m/%Y}", key="tt_xn_ngay")
    c2.markdown("<p class='kl-h2-phu' style='margin:0 0 8px'>Bấm <b>▶ Phát</b> để xem lại cả phiên từ 09:15 đến 15:00; "
                "kéo thanh thời gian để tua. Diện tích ô theo vốn hóa, màu theo % thay đổi so với tham chiếu; tím là giá "
                "trần, xanh lơ là giá sàn. Trang phân tích, không phải khuyến nghị đầu tư.</p>", unsafe_allow_html=True)
    k = _khung_xn(ngay.isoformat(), datetime.now().strftime("%Y%m%d%H"))
    if k is None:
        st.caption("Phiên này thiếu ảnh chụp bảng giá hoặc danh mục mã từ FastConnect API.")
        return
    if k.pop("chi_vn30", False):
        st.caption("Phiên này chỉ còn nến 1 phút của rổ VN30 nên bản đồ chỉ gồm các mã VN30.")
    if XN.co_san():
        XN.ve(k, key="tt_xn")
    else:
        st.caption("Cần Streamlit 1.51 trở lên để phát lại.")


@st.cache_data(show_spinner=False, max_entries=2)
def _ngay_phut_ls(m: float) -> list:
    """Ngày có nến 1 phút toàn sàn trong lịch sử SSI (phiên bộ ghi không chạy vẫn phát lại được)."""
    from datetime import date
    return [date.fromisoformat(x) for x in LS.ngay_phut_toan_san(20)]     # từ 20 mã: ngày cũ chỉ có rổ VN30


@st.cache_data(show_spinner="Đang dựng khung phát lại cả phiên...", max_entries=6)
def _khung_xn(ngay: str, _gio: str) -> dict | None:
    from datetime import date

    from src.phan_tich.thi_truong.toan_canh import khung_xem_nhanh
    return khung_xem_nhanh(date.fromisoformat(ngay), LS.dm_ma() if LS.co_lich_su() else pd.DataFrame())


def _kpi(nguon, d: pd.DataFrame, bay_gio: int) -> None:
    o = []
    for ma, ten in (("VNINDEX", "VN-Index"), ("VN30", "VN30")):
        tk = BD.thong_ke_chi_so(nguon.chi_so_idx(ma, bay_gio))
        if tk:
            m = TANG if tk["thay_doi"] > 0 else GIAM if tk["thay_doi"] < 0 else TC
            o.append(the(ten, so(tk["gia_tri"], 2), f"{'+' if tk['pct'] > 0 else ''}{pct(tk['pct'])} · GT "
                     f"{tien(tk['gt'])}", m))
    tang, giam = int((d["pct"] > 0).sum()), int((d["pct"] < 0).sum())
    o.append(the("Giá trị khớp (phạm vi)", tien(d["gt"].sum()), f"{len(d)} mã có giao dịch"))
    o.append(the("Độ rộng", f"{tang} ▲ / {giam} ▼", f"{len(d) - tang - giam} đứng · trần "
                 f"{int((d['last_price'] >= d['tran']).sum())} · sàn {int((d['last_price'] <= d['san']).sum())}",
                 TANG if tang > giam else GIAM if giam > tang else TC))
    nn = d["nn"].sum()
    o.append(the("Khối ngoại ròng", tien(nn, dau=True), "giá trị mua − bán", TANG if nn > 0 else GIAM if nn < 0 else CHU))
    st.markdown(luoi_the(o, rong=190), unsafe_allow_html=True)


def _toan_canh(d: pd.DataFrame) -> None:
    c1, c2 = st.columns([1.7, 1], gap="medium")
    with c1, st.container(key="kp_tt_tm"):
        st.markdown("<div class='kl-h3'>Bản đồ nhiệt thị trường</div><p class='kl-h2-phu'>Diện tích ô theo giá trị khớp; "
                    "màu theo % thay đổi so với tham chiếu: xanh là tăng, đỏ là giảm, xám là đứng giá.</p>",
                    unsafe_allow_html=True)
        x = d[d["gt"] > 0]
        BD.ban_do_nhiet(list(x["symbol"]), [""] * len(x), list(x["gt"]), list(x["pct"]), key="tt_tm", cao=480)
    with c2:
        with st.container(key="kp_tt_rong"):
            st.markdown("<div class='kl-h3'>Độ rộng thị trường</div>", unsafe_allow_html=True)
            tang, giam = int((d["pct"] > 0.001).sum()), int((d["pct"] < -0.001).sum())
            st.markdown(BD.thanh_do_rong(tang, len(d) - tang - giam, giam, int((d["last_price"] >= d["tran"]).sum()),
                                         int((d["last_price"] <= d["san"]).sum())), unsafe_allow_html=True)
            gt_tang = d.loc[d["pct"] > 0, "gt"].sum()
            gt_giam = d.loc[d["pct"] < 0, "gt"].sum()
            tong = d["gt"].sum() or 1
            st.markdown(f"<p class='kl-h2-phu' style='margin-top:10px'>Giá trị khớp ở mã tăng {100 * gt_tang / tong:.0f}% · "
                        f"ở mã giảm {100 * gt_giam / tong:.0f}%</p>", unsafe_allow_html=True)
        with st.container(key="kp_tt_gt"):
            st.markdown("<div class='kl-h3'>Giá trị khớp lớn nhất</div><p class='kl-h2-phu'>Tỷ đồng</p>",
                        unsafe_allow_html=True)
            _thanh_ngang(d.nlargest(8, "gt"), "gt", 1e9, "#4f8cff", "tt_topgt", ".1f", 250)
    c = st.columns(3, gap="medium")
    with c[0], st.container(key="kp_tt_tang"):
        st.markdown("<div class='kl-h3'>Tăng mạnh nhất</div><p class='kl-h2-phu'>% so với tham chiếu</p>",
                    unsafe_allow_html=True)
        _thanh_ngang(d[d["pct"] > 0].nlargest(8, "pct"), "pct", 1, TANG, "tt_tang", "+.2f", 260)
    with c[1], st.container(key="kp_tt_giam"):
        st.markdown("<div class='kl-h3'>Giảm mạnh nhất</div><p class='kl-h2-phu'>% so với tham chiếu</p>",
                    unsafe_allow_html=True)
        _thanh_ngang(d[d["pct"] < 0].nsmallest(8, "pct"), "pct", 1, GIAM, "tt_giam", "+.2f", 260)
    with c[2], st.container(key="kp_tt_nn"):
        st.markdown("<div class='kl-h3'>Khối ngoại mua/bán ròng</div><p class='kl-h2-phu'>Tỷ đồng; 5 mã mua ròng và 5 mã "
                    "bán ròng lớn nhất.</p>", unsafe_allow_html=True)
        x = pd.concat([d[d["nn"] > 0].nlargest(5, "nn"), d[d["nn"] < 0].nsmallest(5, "nn")]).sort_values("nn")
        if len(x):
            fig = go.Figure(go.Bar(y=x["symbol"], x=x["nn"] / 1e9, orientation="h", marker_line_width=0,
                                   marker_color=[TANG if v > 0 else GIAM for v in x["nn"]],
                                   text=[f"{v / 1e9:+.2f}" for v in x["nn"]], textposition="outside", cliponaxis=False,
                                   textfont=dict(color=CHU_PHU, size=11),
                                   hovertemplate="%{y}: %{x:+.2f} tỷ<extra></extra>"))
            BD.bo_cuc(fig, 260, le=dict(l=48, r=48, t=8, b=8))
            fig.update_layout(hovermode="closest")
            fig.add_vline(x=0, line=dict(color="#566074", width=1))
            ve_bieu_do(fig, "tt_nn")
        else:
            st.caption("Chưa có dữ liệu khối ngoại.")


def _so_nganh(d: pd.DataFrame, nguon, bay_gio: int) -> None:
    """So sánh theo nhóm ngành tại thời điểm đang xem: xếp theo điểm đóng góp vào VN-Index (ước tính theo vốn hóa)."""
    from src.phan_tich.thi_truong import toan_canh as TCN
    tk = BD.thong_ke_chi_so(nguon.chi_so_idx("VNINDEX", bay_gio))
    x = TCN.bang_ma(d, LS.dm_ma() if LS.co_lich_su() else pd.DataFrame(), tk["tham_chieu"] if tk else None,
                    ten_fn=nguon.ten_ma)
    nhom = TCN.bang_nhom(x)
    if not len(nhom):
        return
    hang = []
    lon = max(1e-9, float(nhom["dong_gop"].abs().max()))
    for r in nhom.itertuples():
        m = TANG if r.pct > 0 else GIAM if r.pct < 0 else TC
        w = abs(r.dong_gop) / lon * 50
        g = x[x["nhom"] == r.nhom]
        top = g.reindex(g["dong_gop"].abs().sort_values(ascending=False).index).head(3)
        hang.append(
            f"<tr><td class='t'>{r.nhom}</td><td style='color:{m}'>{'+' if r.pct > 0 else ''}{so(r.pct, 2)}%</td>"
            f"<td><div class='kl-ng-thanh'><i style='{'left' if r.dong_gop >= 0 else 'right'}:50%;width:{w:.1f}%;"
            f"background:{TANG if r.dong_gop > 0 else GIAM}'></i></div></td>"
            f"<td style='color:{TANG if r.dong_gop > 0 else GIAM if r.dong_gop < 0 else TC}'>{r.dong_gop:+.2f}</td>"
            f"<td><span style='color:{TANG}'>{r.tang}</span> / <span style='color:{GIAM}'>{r.giam}</span> / "
            f"<span style='color:{TC}'>{r.dung}</span></td><td>{tien(r.gt)}</td><td class='t'>"
            + ", ".join(f"{t.symbol} <span style='color:{TANG if t.dong_gop > 0 else GIAM}'>{t.dong_gop:+.2f}</span>"
                        for t in top.itertuples()) + "</td></tr>")
    with st.container(key="kp_tt_nganh"):
        st.markdown("<div class='kl-h3'>So sánh theo nhóm ngành</div><p class='kl-h2-phu'>Xếp theo điểm đóng góp ước "
                    "tính vào VN-Index, dựa trên vốn hóa niêm yết chưa điều chỉnh free-float; % là thay đổi vốn hóa của "
                    "nhóm.</p>"
                    "<div class='kl-bang-cs gon'><table><tr><th class='t'>Nhóm ngành</th><th>%</th>"
                    "<th style='width:24%'>Đóng góp điểm</th><th></th><th>Tăng / giảm / đứng</th><th>Giá trị khớp</th>"
                    "<th class='t'>Mã ảnh hưởng nhất</th></tr>" + "".join(hang) + "</table></div>",
                    unsafe_allow_html=True)


def _thanh_ngang(x: pd.DataFrame, cot: str, chia: float, mau: str, key: str, fmt: str, cao: int) -> None:
    if x.empty:
        st.caption("Không có mã nào.")
        return
    x = x.iloc[::-1]
    v = x[cot] / chia
    nhan = [format(t, fmt) + ("%" if cot == "pct" else "") for t in v]
    fig = go.Figure(go.Bar(y=x["symbol"], x=v.abs(), orientation="h", marker_color=mau, marker_line_width=0,
                           text=nhan, textposition="outside", cliponaxis=False, customdata=nhan,
                           textfont=dict(color=CHU_PHU, size=11), hovertemplate="%{y}: %{customdata}<extra></extra>"))
    BD.bo_cuc(fig, cao, le=dict(l=8, r=8, t=8, b=8))
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(showgrid=False, showticklabels=False, range=[0, float(v.abs().max()) * 1.25 or 1])
    ve_bieu_do(fig, key)


def _vi_cau_truc(nguon, bay_gio: int, th, chi_vn30: bool) -> None:
    from datetime import time as _t
    from src.phan_tich.mo_phong import dong_ho as DH
    cuoi_lt = DH.ms_luc(nguon.ngay, _t(14, 29, 59))
    if bay_gio > cuoi_lt:          # sau phiên liên tục sổ lệnh không còn đủ hai phía: dùng sổ lệnh cuối phiên liên tục
        st.caption("Sau 14:30 sổ lệnh không còn đủ hai phía; bản đồ dùng sổ lệnh lúc 14:29:59.")
        bay_gio = cuoi_lt
    s = TT.so_ngang(nguon, bay_gio, th, chi_vn30)
    if s.empty:
        st.info("Không có ảnh chụp nào trong 2 phút trước thời điểm này.")
        return
    s = s.copy()
    for c in ("diem_spread", "diem_mong", "muc_khac_thuong"):
        if c not in s:
            s[c] = np.nan
    with st.container(key="kp_tt_sc"):
        st.markdown("<div class='kl-h3'>Bản đồ thanh khoản</div><p class='kl-h2-phu'>Mỗi chấm là một mã. Trục ngang: "
                    "chênh lệch mua–bán; trục đứng: độ sâu ba bước giá hai phía; cả hai dùng thang log. Cỡ chấm theo giá "
                    "trị khớp, màu theo mức khác thường so với chính mã. Góc dưới bên phải là vùng khó đặt lệnh lớn.</p>", unsafe_allow_html=True)
        x = s[(s["spread_pct"] > 0) & (s["sau3_tb"] > 0)].copy()
        kt = x["muc_khac_thuong"].fillna(0)
        gt = x["gt_khop"].fillna(0)
        ghi = (gt >= gt.nlargest(25).min() if len(x) > 25 else gt >= 0) | (kt >= 75)
        fig = go.Figure(go.Scatter(
            x=x["spread_pct"], y=x["sau3_tb"] / 1e6, mode="markers+text", text=np.where(ghi, x["symbol"].astype(object), "").tolist(),
            textposition="top center", textfont=dict(size=11, color="#e9ecf2"),
            marker=dict(size=np.clip(np.sqrt(gt / 1e9) * 4, 6, 40), color=kt, opacity=0.85,
                        colorscale=[[0, "#5b8def"], [0.6, "#5b8def"], [0.8, "#f2c94c"], [1, "#ff5c5c"]], cmin=0, cmax=100,
                        line=dict(color="#0a0d13", width=1),
                        colorbar=dict(title="khác<br>thường", thickness=10, tickfont=dict(color=CHU_PHU))),
            hovertext=x["symbol"].astype(object), customdata=np.stack([x["spread_tick"], gt / 1e9, kt], -1).tolist(),
            hovertemplate="<b>%{hovertext}</b><br>Spread %{x:.3f}% (%{customdata[0]:.1f} bước)<br>Độ sâu %{y:,.0f} tr đ"
                          "<br>GT khớp %{customdata[1]:,.1f} tỷ<br>Mức khác thường %{customdata[2]:.0f}<extra></extra>"))
        BD.bo_cuc(fig, 520)
        fig.update_layout(hovermode="closest")
        fig.update_yaxes(type="log", title_text="độ sâu 3 bước (tr đ)")
        fig.update_xaxes(type="log", title_text="chênh lệch mua–bán % (log)", showspikes=False)
        ve_bieu_do(fig, "tt_sc")
    KG.tieu_de("So ngang từng mã", "Điểm 0–100 so với lịch sử của chính mã trong cùng khung giờ; điểm cao là bất lợi "
                                   "cho người đặt lệnh, ô trống là chưa đủ lịch sử. Bấm một dòng để xem chi tiết mã.")
    bang = pd.DataFrame({"Mã": s["symbol"], "VN30": s["vn30"].map({True: "VN30", False: ""}),
                         "Giá khớp": s["last_price"] / 1000, "Spread (bước)": s["spread_tick"],
                         "Spread %": s["spread_pct"], "Độ sâu 3 bước (tr đ)": s["sau3_tb"] / 1e6,
                         "GT khớp (tỷ)": s["gt_khop"] / 1e9, "Điểm spread": s["diem_spread"],
                         "Điểm sổ mỏng": s["diem_mong"], "Mức khác thường": s["muc_khac_thuong"]}).reset_index(drop=True)
    cfg = {"Giá khớp": st.column_config.NumberColumn(format="%.2f"),
           "Spread (bước)": st.column_config.NumberColumn(format="%.1f"),
           "Spread %": st.column_config.NumberColumn(format="%.3f"),
           "Độ sâu 3 bước (tr đ)": st.column_config.NumberColumn(format="%,.0f"),
           "GT khớp (tỷ)": st.column_config.NumberColumn(format="%.2f"),
           "Điểm spread": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f"),
           "Điểm sổ mỏng": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f"),
           "Mức khác thường": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f")}
    sk = st.dataframe(bang, hide_index=True, width="stretch", height=420, on_select="rerun",
                      selection_mode="single-cell", key=f"tt_bang_{chi_vn30}", column_config=cfg)
    o = list(sk.selection.cells) if sk is not None and hasattr(sk, "selection") and sk.selection else []
    hang = int(o[0][0]) if o else None
    if hang is None:
        st.session_state.pop("_tt_sel", None)
    elif st.session_state.get("_tt_sel") != (hang, len(bang)):      # mỗi lần bấm mở hộp một lần
        st.session_state["_tt_sel"] = (hang, len(bang))
        st.session_state["tt_xem"] = str(bang.iloc[hang]["Mã"])
    HSM.hop("tt_xem", nguon, "tt", lambda: bay_gio)


def _khung_gio(th, nguon, ngay) -> None:
    if th is None:
        st.info("Chưa có dữ liệu tổng hợp các phiên. Hệ thống tự tổng hợp ngoài giờ giao dịch.")
        return
    with st.container(key="kp_tt_kg"):
        cot = chon_mot("Chỉ số", ["gt_khop", "spread_pct_tv"], default="gt_khop", key="tt_kg_cot",
                                   format_func={"gt_khop": "Giá trị khớp", "spread_pct_tv": "Spread %"}.get)
        bd = TT.ban_do_khung(th, ngay, nguon.vn30 or nguon.ds_ma()[:30], cot)
        if bd.empty:
            st.info("Chưa có phiên nào trước ngày này để làm hồ sơ khung giờ.")
            return
        z = bd.values / (1e9 if cot == "gt_khop" else 1)
        st.markdown(f"<div class='kl-h3'>{'Giá trị khớp' if cot == 'gt_khop' else 'Spread %'} theo khung 30 phút</div>"
                    "<p class='kl-h2-phu'>Trung vị qua các phiên đạt chất lượng trước ngày đang xem; màu đậm hơn là "
                    + ("thanh khoản cao hơn." if cot == "gt_khop" else "chênh lệch mua–bán rộng hơn.") + "</p>",
                    unsafe_allow_html=True)
        fig = go.Figure(go.Heatmap(z=z, x=list(bd.columns), y=list(bd.index), xgap=2, ygap=2,
                                   colorscale=[[0, "#171c26"], [1, "#7aa7ff" if cot == "gt_khop" else "#d95926"]],
                                   colorbar=dict(title="tỷ đ" if cot == "gt_khop" else "%", thickness=10,
                                                 tickfont=dict(color=CHU_PHU)),
                                   hovertemplate="%{y} · %{x}<br>%{z:,.2f}<extra></extra>"))
        BD.bo_cuc(fig, max(320, 22 * len(bd)))
        fig.update_layout(hovermode="closest")
        fig.update_xaxes(showspikes=False, side="top")
        fig.update_yaxes(autorange="reversed", showspikes=False)
        ve_bieu_do(fig, "tt_kg")
        st.caption("Khung 11:15–11:30 chỉ dài 15 phút vì phiên sáng kết thúc lúc 11:30.")


def _chi_so(nguon, bay_gio: int) -> None:
    with st.container(key="kp_tt_cs_nen"):
        with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
            st.markdown("<div class='kl-h3' style='margin:0'>Biểu đồ kỹ thuật trong phiên</div>", unsafe_allow_html=True)
            ma = chon_mot("Chỉ số", ["VNINDEX", "VN30"], default="VNINDEX", key="tt_cs_ma",
                                      label_visibility="collapsed",
                                      format_func={"VNINDEX": "VN-Index", "VN30": "VN30"}.get)
            khung = chon_mot("Khung nến", ["1min", "5min", "15min"], default="5min", key="tt_cs_khung",
                                         label_visibility="collapsed",
                                         format_func=lambda k: k.replace("min", " phút"))
        st.markdown("<p class='kl-h2-phu'><b style='color:#f2c94c'>MA20</b>, <b style='color:#d77cff'>MA50</b>: "
                    "trung bình giá đóng cửa của 20 và 50 nến. <b style='color:#7aa7ff'>Dải Bollinger</b>: MA20 ± 2 độ "
                    "lệch chuẩn. Trang phân tích, không phải khuyến nghị đầu tư.</p>",
                    unsafe_allow_html=True)
        BD.chi_so(nguon.chi_so_idx(ma, bay_gio), key="tt_cs_nen", cao=440, khung=khung, ky_thuat=True)
    c1, c2 = st.columns([1.4, 1], gap="medium")
    with c1, st.container(key="kp_tt_cs"):
        st.markdown("<div class='kl-h3'>VN-Index và VN30 cùng gốc</div><p class='kl-h2-phu'>% thay đổi so với tham chiếu "
                    "của từng chỉ số, cùng một thang.</p>", unsafe_allow_html=True)
        fig = go.Figure()
        for (ma, ten), mau in zip((("VNINDEX", "VN-Index"), ("VN30", "VN30")), BD.CHUOI):
            d = nguon.chi_so_idx(ma, bay_gio)
            tk = BD.thong_ke_chi_so(d)
            if tk is None:
                continue
            y = 100 * (pd.to_numeric(d["value"], errors="coerce") - tk["tham_chieu"]) / tk["tham_chieu"]
            fig.add_scatter(x=BD._t(d["ts_ms"]), y=y, name=ten, mode="lines", line=dict(color=mau, width=2),
                            hovertemplate=ten + " %{y:+.2f}%<extra></extra>")
        fig.add_hline(y=0, line=dict(color="#566074", width=1, dash="dot"))
        BD.bo_cuc(fig, 340, chu_thich=True)
        fig.update_yaxes(ticksuffix="%", side="right")
        fig.update_xaxes(rangebreaks=BD.NGHI_TRUA, tickformat="%H:%M")
        ve_bieu_do(fig, "tt_cs")
    with c2, st.container(key="kp_tt_ad"):
        st.markdown("<div class='kl-h3'>Độ rộng VN-Index theo thời gian</div><p class='kl-h2-phu'>Số mã tăng trừ số mã "
                    "giảm; trên 0 là bên tăng chiếm ưu thế.</p>", unsafe_allow_html=True)
        d = nguon.chi_so_idx("VNINDEX", bay_gio)
        if len(d) and "advances" in d and d["advances"].notna().any():
            tang, giam = pd.to_numeric(d["advances"], errors="coerce"), pd.to_numeric(d["declines"], errors="coerce")
            ad = (tang - giam).where(tang + giam > 0)          # ATO chưa mã nào khớp: không vẽ (không phải "cân bằng")
            t = BD._t(d["ts_ms"])
            fig = go.Figure()
            fig.add_hline(y=0, line=dict(color="#3a4254", width=1))
            # mỗi màu chỉ vẽ ở phần của nó: trước đây đường xanh nằm dọc mức 0 cả buổi khi đang âm (và ngược lại),
            # nhìn như hai màu cùng tồn tại
            fig.add_scatter(x=t, y=ad.where(ad >= 0), mode="lines", line=dict(color=TANG, width=1.5), fill="tozeroy",
                            fillcolor="rgba(69,212,131,0.18)", name="Tăng > giảm", hovertemplate="%{y:+.0f}<extra></extra>")
            fig.add_scatter(x=t, y=ad.where(ad <= 0), mode="lines", line=dict(color=GIAM, width=1.5), fill="tozeroy",
                            fillcolor="rgba(255,92,92,0.18)", name="Giảm > tăng", hovertemplate="%{y:+.0f}<extra></extra>")
            BD.bo_cuc(fig, 340)
            fig.update_xaxes(rangebreaks=BD.NGHI_TRUA, tickformat="%H:%M")
            fig.update_yaxes(side="right")
            ve_bieu_do(fig, "tt_ad")
        else:
            st.caption("Chưa có dữ liệu độ rộng.")


# ---------------------------------------------------------------- lịch sử 1 năm (SSI)
KY = {"1 tuần": 7, "1 tháng": 31, "3 tháng": 92, "6 tháng": 183, "1 năm": 366}


@st.cache_data(show_spinner=False, ttl=900)
def _ls_doc(den: str, m: float) -> dict:
    """Đọc một lần đủ kỳ dài nhất; đổi kỳ chỉ lọc trong bộ nhớ, không đọc lại tệp lịch sử."""
    tu = (pd.Timestamp(den) - pd.Timedelta(days=max(KY.values()))).date().isoformat()
    return {"vni": LS.ngay_chi_so("VNINDEX", tu, den), "nen": LS.nen_ngay("VNINDEX", den=den),
            "ma": LS.ngay_ma(tu=tu, den=den), "dm": LS.dm_ma(), "gia_lap": LS.la_gia_lap()}


@st.fragment      # đổi kỳ chỉ chạy lại phần lịch sử, không dựng lại cả trang
def _lich_su(ngay) -> None:
    if not LS.co_lich_su():
        st.info("Chưa có lịch sử SSI. Thêm SSI_API_KEY/SSI_API_SECRET vào .env rồi chạy `py cong_cu/tai_lich_su.py` "
                "(lần đầu tải 1 năm; sau đó bộ thu thập tự cập nhật mỗi ngày).")
        return
    with st.container(horizontal=True, vertical_alignment="bottom", gap="medium"):
        ky = chon_mot("Kỳ", list(KY), default="3 tháng", key="tt_ky")
        from datetime import datetime
        from src import cau_hinh as CH
        from src.giao_dien.thanh_phan.tu_dong import ngay_can_co
        can = ngay_can_co(datetime.now(CH.VN_TZ))
        # SSI công bố tổng hợp ngày muộn (có hôm tới tối): nói rõ phiên còn chờ thay vì để người xem tưởng dữ liệu đứng
        cho = (f". Tổng hợp ngày phiên {can:%d/%m} chưa được FastConnect API công bố, web tự cập nhật khi có"
               if ngay < can else "")
        st.caption(f"Tính đến {ngay:%d/%m/%Y} · Nguồn: FastConnect API{cho}")
    den = ngay.isoformat()
    tu = (pd.Timestamp(ngay) - pd.Timedelta(days=KY[ky])).date().isoformat()
    d = _ls_doc(den, LS.moc_doi())
    if d["gia_lap"]:
        st.markdown("<span class='kl-chip'><i style='background:#f2c94c'></i>LỊCH SỬ GIẢ LẬP</span>", unsafe_allow_html=True)
    vni, ma = d["vni"], d["ma"]
    vni = vni[vni["ngay"] >= tu].reset_index(drop=True) if len(vni) else vni
    ma = ma[ma["ngay"] >= tu] if len(ma) else ma
    if not len(vni) and not len(ma):
        st.info("Kỳ này chưa có dữ liệu lịch sử.")
        return
    o = []
    if len(vni):
        dau, cuoi = vni["gia_tri"].iloc[0] - (vni["thay_doi"].iloc[0] or 0), vni["gia_tri"].iloc[-1]
        p = 100 * (cuoi - dau) / dau if dau else None
        nn = (vni["nn_gt_mua"] - vni["nn_gt_ban"]).sum()
        td = (vni["td_gt_mua"] - vni["td_gt_ban"]).sum()
        co_td = bool((vni["td_gt_mua"].fillna(0) + vni["td_gt_ban"].fillna(0)).gt(0).any())   # SSI thường không trả
        o += [the("VN-Index trong kỳ", so(cuoi, 2), pct(p) if p is not None else "", TANG if (p or 0) > 0 else GIAM),
              the("GT khớp TB/phiên", tien(vni["gt_khop"].mean()), f"{len(vni)} phiên"),
              the("Khối ngoại ròng", tien(nn, dau=True), "cộng dồn kỳ", TANG if nn > 0 else GIAM),
              *([the("Tự doanh ròng", tien(td, dau=True), "cộng dồn kỳ", TANG if td > 0 else GIAM)] if co_td else []),
              the("Phiên tăng", f"{int((vni['thay_doi'] > 0).sum())}/{len(vni)}", "VN-Index")]
    st.markdown(luoi_the(o, rong=170), unsafe_allow_html=True)
    with st.container(key="kp_tt_ls_nd"):
        ND.danh_gia_thi_truong(den)
    c1, c2 = st.columns([1.4, 1], gap="medium")
    with c1, st.container(key="kp_tt_ls_cs"):
        st.markdown("<div class='kl-h3'>VN-Index</div>", unsafe_allow_html=True)
        nen = d["nen"]
        nen = nen[nen["ngay"] >= tu] if len(nen) else nen
        if len(nen):
            BD.nen_ngay(nen, key="tt_ls_vni", cao=330, don_vi=1)
        elif len(vni):      # chưa có nến ngày của chỉ số: vẽ đường giá trị đóng cửa từ tổng hợp chỉ số
            BD.duong_lich_su(vni, "gia_tri", key="tt_ls_vni", ten="VN-Index", cao=330)
            st.caption("Chưa có nến ngày của VN-Index, tạm vẽ giá trị đóng cửa.")
        else:
            st.caption("Chưa có dữ liệu VN-Index từ FastConnect API.")
    with c2, st.container(key="kp_tt_ls_dt"):
        co_td = len(vni) and bool((vni["td_gt_mua"].fillna(0) + vni["td_gt_ban"].fillna(0)).gt(0).any())
        st.markdown("<div class='kl-h3'>Dòng tiền ròng theo ngày</div><p class='kl-h2-phu'>"
                    + ("Khối ngoại và tự doanh công ty chứng khoán" if co_td else "Khối ngoại")
                    + ", tỷ đồng. Nguồn: FastConnect API.</p>", unsafe_allow_html=True)
        if len(vni):
            x = vni.assign(nn=vni["nn_gt_mua"] - vni["nn_gt_ban"], td=vni["td_gt_mua"] - vni["td_gt_ban"])
            BD.cot_rong(x, [("nn", "Khối ngoại ròng")] + ([("td", "Tự doanh ròng")] if co_td else []), key="tt_ls_dt",
                        cao=330)
    bang = _bang_ky(ma, d["dm"])
    with st.container(key="kp_tt_ls_tm"):
        st.markdown("<div class='kl-h3'>Bản đồ ngành trong kỳ</div><p class='kl-h2-phu'>Diện tích theo tổng giá trị "
                    "khớp trong kỳ; màu theo % thay đổi giá trong kỳ.</p>",
                    unsafe_allow_html=True)
        if len(bang):
            x = bang[bang["gt"] > 0]
            nganh = x.groupby("nganh").agg(gt=("gt", "sum")).reset_index()
            nganh["pct"] = [np.average(x.loc[x["nganh"] == n_, "pct"].fillna(0), weights=x.loc[x["nganh"] == n_, "gt"])
                            for n_ in nganh["nganh"]]
            BD.ban_do_nhiet(list(nganh["nganh"]) + list(x["symbol"]), [""] * len(nganh) + list(x["nganh"]),
                            list(nganh["gt"]) + list(x["gt"]), list(nganh["pct"]) + list(x["pct"]), key="tt_ls_tm",
                            cao=560)
    c1, c2 = st.columns([1, 1], gap="medium")
    with c1, st.container(key="kp_tt_ls_ad"):
        st.markdown("<div class='kl-h3'>Đường A/D lũy kế</div><p class='kl-h2-phu'>Cộng dồn hiệu số mã tăng và mã "
                    "giảm qua các phiên; đường đi lên cho thấy phần đông cổ phiếu cùng tăng.</p>", unsafe_allow_html=True)
        if len(vni):
            BD.duong_lich_su(vni.assign(ad=(vni["so_tang"] - vni["so_giam"]).cumsum()), "ad", key="tt_ls_ad",
                             ten="A/D lũy kế", cao=330)
    with c2, st.container(key="kp_tt_ls_ng"):
        st.markdown("<div class='kl-h3'>Xếp hạng ngành</div><p class='kl-h2-phu'>% thay đổi giá trong kỳ, bình quân gia quyền theo "
                    "giá trị khớp.</p>", unsafe_allow_html=True)
        if len(bang):
            x = bang[bang["gt"] > 0]
            ng = pd.DataFrame({"nganh": sorted(x["nganh"].unique())})
            ng["pct"] = [np.average(x.loc[x["nganh"] == n_, "pct"].fillna(0), weights=x.loc[x["nganh"] == n_, "gt"])
                         for n_ in ng["nganh"]]
            ng = ng.sort_values("pct")
            fig = go.Figure(go.Bar(x=ng["pct"], y=ng["nganh"], orientation="h", text=[f"{v:+.1f}%" for v in ng["pct"]],
                                   textposition="outside", cliponaxis=False,
                                   marker_color=[TANG if v >= 0 else GIAM for v in ng["pct"]],
                                   hovertemplate="%{y}: %{x:+.2f}%<extra></extra>"))
            BD.bo_cuc(fig, 330)
            fig.update_xaxes(ticksuffix="%", zeroline=True, zerolinecolor="#566074")
            ve_bieu_do(fig, "tt_ls_ng")
    with st.container(key="kp_tt_ls_bang"):
        st.markdown("<div class='kl-h3'>So ngang nhiều phiên</div><p class='kl-h2-phu'>Cộng dồn trong kỳ: giá trị khớp, tỷ "
                    "lệ khối lượng đặt mua trên đặt bán và khối ngoại ròng.</p>", unsafe_allow_html=True)
        if len(bang):
            bang = bang.sort_values("gt", ascending=False)
            st.dataframe(pd.DataFrame({
                "Mã": bang["symbol"], "Ngành": bang["nganh"], "% kỳ": bang["pct"].map(lambda v: pct(v)),
                "GT khớp TB/phiên": bang["gt_tb"].map(tien), "KL đặt mua/đặt bán": bang["dat"].map(lambda v: so(v, 2)),
                "Khối ngoại ròng": bang["nn"].map(lambda v: tien(v, dau=True)), "Số phiên": bang["so_phien"]}),
                hide_index=True, width="stretch", height=360)


def _bang_ky(ma: pd.DataFrame, dm: pd.DataFrame) -> pd.DataFrame:
    if ma is None or not len(ma):
        return pd.DataFrame()
    g = ma.sort_values("ngay").groupby("symbol")
    b = pd.DataFrame({
        "dau": g.apply(lambda x: (x["dong"].iloc[0] - (x["thay_doi"].iloc[0] or 0))),
        "cuoi": g["dong"].last(), "gt": g["gt_khop"].sum(), "gt_tb": g["gt_khop"].mean(),
        "dat": g["kl_dat_mua"].sum() / g["kl_dat_ban"].sum().replace(0, np.nan),
        "nn": g["nn_gt_mua"].sum() - g["nn_gt_ban"].sum(), "so_phien": g.size()}).reset_index()
    b["pct"] = 100 * (b["cuoi"] - b["dau"]) / b["dau"]
    nganh = dm.set_index("symbol")["nganh"] if len(dm) else pd.Series(dtype=object)
    b["nganh"] = b["symbol"].map(nganh).fillna("Khác")
    return b.replace([np.inf, -np.inf], np.nan)
