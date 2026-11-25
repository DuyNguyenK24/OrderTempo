"""TRANG CHỦ: chỉ số thị trường (biểu đồ trong ngày, KL, GT, độ rộng) + bảng giá điện tử + hồ sơ mã đang chọn.

Nguồn: trực tiếp -> bộ ghi đang chạy, NEO nếu máy có IP đã đăng ký, không thì SSI (VN30 mỗi 2 giây). Không trực tiếp -> phiên mới nhất: nếu lịch sử SSI có phiên mới hơn file NEO
gần nhất thì dùng SSI (số liệu cuối ngày, không có sổ lệnh), ngược lại dùng file NEO (có sổ lệnh 3 bước giá).
Bấm vào một dòng của bảng giá để xem hồ sơ mã đó. Ô tìm kiếm lọc theo mã hoặc tên công ty.
"""

import math
import time as _time

import pandas as pd
import streamlit as st

from src import cau_hinh as CH
from src.du_lieu import phien_ssi as PS
from src.luat import hose as H
from src.phan_tich.mo_phong import dong_ho as DH

from src.giao_dien.thanh_phan import bang_gia as BG
from src.giao_dien.thanh_phan import bieu_do as BD
from src.giao_dien.thanh_phan import ho_so_ma as HSM
from src.giao_dien.thanh_phan import khung as KG
from src.giao_dien.thanh_phan import neo_trinh_duyet as NTD
from src.giao_dien.thanh_phan import tu_dong as TD
from src.giao_dien.thanh_phan import xu_huong as XH
from src.giao_dien.thanh_phan.chung import (CHAN_TRANG, GIAM, TANG, TC, cho, ghim_doi, ghim_ds, gian, mau_gia,
                                            nguon_ngay, so, the_tu_dia_chi, tien)


# Trang chủ kịch khung như bảng điện công ty chứng khoán: trang không cuộn, chỉ bảng giá cuộn (bảng tự đo phần màn hình
# còn lại, xem bang_dien.py). DUOI_BANG: chừa cho dòng chú thích dưới bảng và lề đáy.
DUOI_BANG = 36
RONG_CHUA_GIA = ("Chưa có giá cổ phiếu nào trong phiên hôm nay: bộ ghi vừa bật hoặc sàn đang nghỉ trưa. Bảng tự hiện "
                 "khi có lệnh khớp đầu tiên.")
_CSS_KHUNG = ("<style>.block-container{padding-bottom:0 !important;}"
              "[data-testid='stMain'] .block-container > [data-testid='stVerticalBlock']{gap:.6rem;}"
              # chân trang chung bị ẩn ở trang này: câu lưu ý đã nằm trong dòng chú thích ngay dưới bảng giá
              "[data-testid='stElementContainer']:has(.kl-chan){display:none;}"
              # màn hẹp: bỏ chú giải màu để tiêu đề, ô tìm và nút nhóm nằm một hàng (bảng có thêm hàng hiển thị)
              "@media (max-width:1500px){.st-key-tc_dk_bang [data-testid='stElementContainer']:has(.kl-chu-giai)"
              "{display:none;}}</style>")


def hien(ctx, dn) -> None:
    st.markdown(_CSS_KHUNG, unsafe_allow_html=True)
    ngay_ssi = None
    if ctx.dung_ssi and not (ctx.ds_ngay and TD.dang_tai_lich_su()):   # đang tải phiên mới: giữ phiên đã ghi tới khi xong
        # Phiên mới nhất bộ ghi không ghi (máy tắt cả phiên): bảng giá đầy đủ như phiên đã ghi, dựng từ nến 1 phút SSI
        # (giá, khối lượng thật; sổ lệnh 3 bước giá ước tính). Không dựng được thì bảng cuối phiên SSI.
        try:
            with cho(f"Đang dựng bảng giá phiên {ctx.ngay_ssi:%d/%m}"):
                ngay_ssi = ctx.ngay_ssi if PS.dam_bao(ctx.ngay_ssi, tat_ca=True) else None
        except Exception:  # noqa: BLE001
            ngay_ssi = None
        if ngay_ssi is None:
            _trang_ssi(ctx)
            return
    elif not ctx.ds_ngay:
        st.markdown("<div class='kl-hero'><div class='tag'>Chưa có dữ liệu</div><h1>Bảng giá sẽ hiện ở đây</h1>"
                    "<p>Cách bắt đầu: (1) điền khóa SSI FastConnect (SSI_API_KEY, SSI_API_SECRET) vào .env: trang tự tải "
                    "lịch sử và tự bật bảng giá trực tiếp trong giờ giao dịch (có tài khoản NEO API thì dùng NEO); "
                    "hoặc (2) thử ngay với dữ liệu giả lập: "
                    "<code>py cong_cu/phan_tich.py --tao-du-lieu-mau 10</code> rồi mở <code>windows/mo_giao_dien_mau.bat</code>.</p></div>",
                    unsafe_allow_html=True)
        return
    truc_tiep = ctx.che_do == DH.TRUC_TIEP
    if not truc_tiep and _truoc_phien():
        _trang_truoc_phien(ctx)
        return
    ngay = ctx.ngay if truc_tiep else (ngay_ssi or ctx.ds_ngay[-1])
    nguon = nguon_ngay(ngay)
    if ctx.gia_lap or nguon.gia_lap:
        st.markdown("<div class='kl-banner do'><b>DỮ LIỆU GIẢ LẬP</b> · số liệu sinh ngẫu nhiên để thử hệ thống, "
                    "không phải giá thật.</div>", unsafe_allow_html=True)

    lam_moi = CH.tham_so("giao_dien", "lam_moi_giay") if truc_tiep else None

    def bay_gio_fn() -> int:
        _, moi = nguon.ts_dau_cuoi()
        return min(DH.ms(DH.bay_gio_thuc()), moi or 0) if truc_tiep else (moi or 0)

    # Hai phần làm mới riêng: biểu đồ chỉ số (nến 1 phút) 3 giây một lần, bảng giá theo `lam_moi_giay`.
    # Vẽ lại hai biểu đồ mỗi giây là phần tốn nhất của trang và làm bảng giá bị khựng.
    @st.fragment(run_every=max(lam_moi, 3) if lam_moi else None)
    def chi_so():
        bay_gio = bay_gio_fn()
        phien = H.ten_phien(H.phien_luc(DH.tu_ms(bay_gio))) if truc_tiep else "Đóng cửa"
        _khung_dau(lambda ma: _the_chi_so(nguon, ma, ma, bay_gio, phien), ngay.isoformat(),
                   sau=lambda: XH.dai_chay(nguon, bay_gio))

    # Nhịp làm mới tự giãn theo máy: nếu một lượt mất gần hết nhịp, lượt sau sẽ cắt ngang lượt đang chạy và trang
    # không bao giờ vẽ xong (bảng khựng, bấm mã không mở được). Đo thời gian mỗi lượt, giãn nhịp khi máy chậm.
    # Bảng giá trực tiếp làm mới nhanh hơn phần còn lại (0,5 giây) để ô khớp sáng gần lúc có giao dịch, không dồn cục.
    lam_moi_bang = CH.thong_so()["giao_dien"].get("lam_moi_bang_gia_giay", lam_moi) if lam_moi else None
    nhip = max(lam_moi_bang, _nua_giay(1.5 * st.session_state.get("_tc_dt", 0))) if lam_moi else None

    @st.fragment(run_every=nhip)
    def bang():
        t0 = _time.monotonic()
        if truc_tiep:
            nguon.lam_moi()
        _bang_gia(nguon, bay_gio_fn(), truc_tiep)
        # Hộp chi tiết mở ngay trong phần bảng giá (chỉ chạy lại phần này, không chạy lại cả trang: mở nhanh);
        # phần này tự làm mới nên nội dung hộp cũng cập nhật theo.
        HSM.hop("tc_xem", nguon, "tc", bay_gio_fn)
        dt = _time.monotonic() - t0
        st.session_state["_tc_dt"] = 0.7 * st.session_state.get("_tc_dt", dt) + 0.3 * dt
        if nhip and _nua_giay(1.5 * st.session_state["_tc_dt"]) > nhip:
            st.rerun(scope="app")          # áp nhịp mới (hiếm khi xảy ra)

    chi_so()
    bang()
    # chú giải nằm NGOÀI phần tự làm mới: trong đó nó bị vẽ lại mỗi 0,5 giây và nhấp nháy
    st.caption(CHAN_TRANG)


def _nua_giay(x: float) -> float:
    """Làm tròn lên bội số 0,5 giây (nhịp làm mới)."""
    return math.ceil(2 * x) / 2


TY_LE = [2, 1.5]              # hai thẻ chỉ số + dòng tiền | bảng chỉ số


def _khung_dau(ve_the, ngay: str, sau=None) -> dict:
    """Phần đầu trang chủ, mỗi phần là một khối thật (không cắt, không đè): trái = hai thẻ chỉ số (số bên trái, biểu đồ
    bên phải như VPBS); phải = bảng chỉ số + hàng khối ngoại/tự doanh/thỏa thuận; `sau` (dải xu hướng) nằm dưới cùng.
    `ve_the(ma)` vẽ thẻ của một chỉ số và trả số liệu của nó (hoặc None)."""
    tk = {}
    with st.container(key="kp_tc_tong"):
        trai, phai = st.columns(TY_LE, gap=None)
        with trai:
            with st.container(key="tc_hang_the", horizontal=True, gap=None):
                for ma in ("VNINDEX", "VN30"):
                    t = ve_the(ma)
                    if t:
                        tk[ma] = t
        with phai:
            _bang_chi_so(ngay, tk)
            st.markdown(_dong_tien(ngay), unsafe_allow_html=True)
        if sau:
            sau()
    return tk


def _thanh_bang(phu: str = "") -> tuple[str, str]:
    """Hàng đầu của bảng giá: tên + chú giải màu bên trái, ô tìm mã và chọn nhóm bên phải. Trả (từ khóa, nhóm)."""
    if (t := the_tu_dia_chi(BG.NHOM)):        # từ mục lục
        st.session_state["tc_nhom"] = t
    nhom = st.session_state.get("tc_nhom") or "VN30"
    with st.container(key="tc_dk_bang", horizontal=True, vertical_alignment="center", gap="medium"):
        st.markdown(f"<h2 class='kl-h2' style='margin:0'>Bảng giá {nhom}"
                    + (f" <span class='kl-chu-y'>{phu}</span>" if phu else "") + "</h2>", unsafe_allow_html=True)
        BG.chu_giai()
        gian()
        q = st.text_input("Tìm mã", key="tc_tim", placeholder="Tìm mã hoặc tên công ty",
                          label_visibility="collapsed", width=240, icon=":material/search:")
        nhom = st.segmented_control("Nhóm", BG.NHOM, default="VN30", key="tc_nhom",
                                    label_visibility="collapsed") or "VN30"
    return q, nhom


THU = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")
KHUNG = {"1m": "1min", "3m": "3min", "5m": "5min", "15m": "15min"}


def _doi(ch, pc) -> tuple[str, str]:
    """Màu và chữ thay đổi kiểu bảng điện: '↘ 15,37 (0,88%)'."""
    ch, pc = ch or 0, pc or 0
    m = TANG if ch > 0 else GIAM if ch < 0 else TC
    return m, f"{'↗' if ch > 0 else '↘' if ch < 0 else '→'} {so(abs(ch), 2)} ({so(abs(pc), 2)}%)"


def _dau_cs(ten: str, gt, ch, pc) -> None:
    m, t = _doi(ch, pc)
    st.markdown(f"<div class='kl-cs-dau'><div class='ten'>{ten}</div><div class='gt kl-mono' style='color:{m}'>"
                f"{so(gt, 2)}<span class='doi'>{t}</span></div></div>", unsafe_allow_html=True)


# Bảng chỉ số kiểu bảng điện. VNINDEX/VN30 lấy số trực tiếp (thẻ ở trên); chỉ số khác từ tổng hợp ngày SSI
# (`lich_su.chi_so_phu` trong thong_so.json, tải khi chạy tai_lich_su).
TEN_CS = {"VNINDEX": "VNINDEX", "VN30": "VN30", "HNX30": "HNX30", "VNXALL": "VNXALL", "HNXIndex": "HNXINDEX",
          "HNXUpcomIndex": "HNXUPCOMINDEX"}


def _bang_chi_so(ngay: str, tk: dict | None = None) -> None:
    from src.du_lieu import lich_su as LS
    tk = tk or {}
    hang = []
    for cs, ten in TEN_CS.items():
        t = tk.get(cs)
        if t:
            r = (t["gia_tri"], t["thay_doi"], t["pct"], t["kl"], t["gt"], t["tang"], t["dung"], t["giam"], t["tran"], t["san"])
        else:
            d = LS.ngay_chi_so(cs, ngay, ngay)
            if not len(d):
                continue
            x = d.iloc[-1]
            r = (x["gia_tri"], x["thay_doi"], x["thay_doi_pct"], x["kl_khop"], x["gt_khop"], x["so_tang"], x["so_dung"],
                 x["so_giam"], x["so_tran"], x["so_san"])
        gt, ch, pc, kl, gtr, tang, dung, giam, tran, san = (None if pd.isna(v) else v for v in r)
        m = TANG if (ch or 0) > 0 else GIAM if (ch or 0) < 0 else TC
        n = lambda v: so(v) if v is not None else "–"  # noqa: E731
        hang.append(
            f"<tr><td class='t'>{ten}</td><td style='color:{m}'>{so(gt, 2)}</td><td style='color:{m}'>"
            f"{'+' if (ch or 0) > 0 else ''}{so(ch or 0, 2)}</td><td style='color:{m}'>{'+' if (pc or 0) > 0 else ''}"
            f"{so(pc or 0, 2)}%</td><td>{so((kl or 0) / 1e6, 3)}</td><td>{so((gtr or 0) / 1e9, 3)}</td>"
            + ("<td class='rong' style='color:#566074'>–</td></tr>" if not (tang or giam or dung) else  # sàn HNX: SSI không có
            f"<td class='rong'><span style='color:{TANG}'>↑ {n(tang)}</span>"
            + (f" <span style='color:#d77cff'>({n(tran)})</span>" if tran else "")
            + f" <span style='color:{TC}'>■ {n(dung)}</span> <span style='color:{GIAM}'>↓ {n(giam)}</span>"
            + (f" <span style='color:#4fc8e8'>({n(san)})</span>" if san else "") + "</td></tr>"))
    if hang:
        st.markdown("<div class='kl-bang-cs gon'><table><tr><th class='t'>Chỉ số</th><th>Điểm</th><th>+/-</th><th>%</th>"
                    "<th>KL (triệu)</th><th>GT (tỷ)</th><th title='Số mã tăng (trần) · đứng · giảm (sàn)'>Tăng/Giảm</th></tr>"
                    + "".join(hang) + "</table></div>", unsafe_allow_html=True)


def _dong_tien(ngay: str) -> str:
    """Dải dưới bảng chỉ số: khối ngoại, tự doanh, thỏa thuận toàn HOSE của phiên. Chỉ có SAU PHIÊN qua REST SSI:
    luồng SSI không gửi kênh room (khối ngoại) trong phiên; indexSummary trả giá trị khối ngoại = 0 nên khối ngoại ròng
    cộng từ tổng hợp từng mã (securitiesSummary) khi đã về đủ mã; tự doanh chỉ có trong indexSummary."""
    from datetime import datetime, time
    from src.du_lieu import lich_su as LS
    co = LS.co_lich_su()
    d = LS.ngay_chi_so("VNINDEX", ngay, ngay) if co else pd.DataFrame()
    x = d.iloc[-1] if len(d) else None
    tong = LS.tong_ngay_ma(ngay) if co else None
    g = lambda c: float(x[c]) if x is not None and pd.notna(x.get(c)) else None  # noqa: E731

    def rong(a, b, nguon):
        va, vb = nguon(a), nguon(b)
        return va - vb if va is not None and vb is not None and (va or vb) else None   # cả hai 0: SSI chưa có số
    nn = rong("nn_gt_mua", "nn_gt_ban", lambda c: tong[c] if tong else None)
    td = rong("td_gt_mua", "td_gt_ban", g)
    tt = g("gt_tt") if g("gt_tt") else (tong["gt_tt"] if tong and tong["gt_tt"] else None)
    from src.thu_thap import khoa as K
    now = datetime.now(CH.VN_TZ)
    trong_phien = ngay == now.date().isoformat() and now.time() < time(15, 0)
    # máy chủ vừa khởi động (gói dữ liệu chỉ có tới phiên trước) đang tự lấy phần còn thiếu: báo "đang tải", không "chưa có"
    dang_tai = not trong_phien and any(K.dang_chay(CH.data_dir(), t, 300) for t in ("tai_lich_su", "ssi_cuoi_ngay",
                                                                                     "mo_goi"))
    cho = "sau phiên" if trong_phien else "đang tải" if dang_tai else "chưa có"
    cho_y = ("Chỉ công bố sau phiên" if trong_phien else
             "Đang lấy số liệu cuối ngày từ FastConnect API, thường xong sau 1–2 phút" if dang_tai else
             "FastConnect API chưa trả số liệu này cho phiên đang xem")

    def o(ten, v, goi_y, dau=True):
        if v is None:
            return f"<div title='{goi_y}. {cho_y}'><span>{ten}</span><b style='color:#566074'>{cho}</b></div>"
        m = (TANG if v > 0 else GIAM if v < 0 else TC) if dau else "#e9ecf2"
        return (f"<div title='{goi_y}'><span>{ten}</span><b style='color:{m}'>{'+' if dau and v > 0 else ''}"
                f"{so(v / 1e9, 2)} tỷ</b></div>")
    # luôn đủ ba ô (khung không co giãn theo việc có số hay chưa); chưa có số thì ô ghi "đang tải" / "chưa có"
    o_td = o("Tự doanh ròng HOSE", td, "Giá trị mua − bán của khối tự doanh (công ty chứng khoán tự giao dịch bằng "
             "vốn của mình)")
    return ("<div class='kl-cs-dong' style='grid-template-columns:repeat(3,1fr)'>"
            + o("Khối ngoại ròng HOSE", nn, "Giá trị mua − bán của nhà đầu tư nước ngoài") + o_td
            + o("Giao dịch thỏa thuận", tt, "Giá trị khớp thỏa thuận (ngoài sổ lệnh)", dau=False) + "</div>")


def _the_chi_so(nguon, ma: str, ten: str, bay_gio: int, phien: str) -> dict | None:
    d = nguon.chi_so_idx(ma, bay_gio)
    tk = BD.thong_ke_chi_so(d)
    if tk is None:
        tc = _tc_chi_so(ma, nguon.ngay)          # chưa có khung chỉ số nào (ATO): điểm = tham chiếu
        if tc is None:
            with st.container(key=f"kp_cs_{ma}"):
                st.caption(f"Chưa có dữ liệu {ten}.")
            return None
        tk = _tk_rong(tc)
    uoc = "src" in d and len(d) and str(d["src"].iloc[-1]) == "ssi_uoc"
    _the(ten, ma, tk, d, nguon.ngay, phien, uoc)
    return tk


def _tk_rong(tc: float) -> dict:
    return {"gia_tri": tc, "thay_doi": 0.0, "pct": 0.0, "tham_chieu": tc, "kl": 0, "gt": 0, "tang": 0, "dung": 0,
            "giam": 0, "tran": 0, "san": 0}


def _tc_chi_so(ma: str, ngay) -> float | None:
    """Điểm tham chiếu của chỉ số cho phiên `ngay` = đóng cửa phiên liền trước (lịch sử SSI)."""
    from datetime import timedelta

    from src.du_lieu import lich_su as LS
    d = LS.ngay_chi_so(ma, den=(ngay - timedelta(days=1)).isoformat())
    return float(d.iloc[-1]["gia_tri"]) if len(d) else None


def _the(ten: str, ma: str, tk: dict, d, ngay, phien: str, uoc: bool = False) -> None:
    """Thẻ chỉ số gọn kiểu bảng điện: tên, điểm, ↗ thay đổi (%), đường trong phiên 09:00–15:00, KL · GT · phiên,
    số mã tăng (trần) · đứng · giảm (sàn)."""
    m, t = _doi(tk["thay_doi"], tk["pct"])
    n = lambda v: so(v) if v is not None and v == v else "0"  # noqa: E731
    with st.container(key=f"kp_cs_{ma}"):
        with st.container(key=f"tc_csh_{ma}", horizontal=True, gap="small", vertical_alignment="top"):
            st.markdown(f"<div class='kl-cs-the'><div class='ten'>{ten}<small>{phien}</small>"
                        + (" <span class='uoc' title='Máy chủ SSI không gửi điểm chỉ số: ước tính theo vốn hóa từ giá các "
                           "mã (sai số thường dưới 0,2%)'>ước tính</span>" if uoc else "")
                        + f"</div><div class='gt kl-mono' style='color:{m}'>{so(tk['gia_tri'], 2)}</div>"
                        f"<div class='doi kl-mono' style='color:{m}'>{t}</div></div>", unsafe_allow_html=True,
                        width="content")
            BD.chi_so_gon(d if d is not None and len(d) else None, tk["tham_chieu"], ngay, key=f"tc_bd_{ma}", cao=100)
        st.markdown(
            f"<div class='kl-cs-chan'><div>{n(tk['kl'])} CP <span>|</span> {so((tk['gt'] or 0) / 1e9, 2)} Tỷ "
            f"<span>|</span><b style='color:{TANG}'>↗ {n(tk['tang'])}</b> <i style='color:#d77cff'>"
            f"({n(tk['tran'])})</i> <b style='color:{TC}'>• {n(tk['dung'])}</b> <b style='color:{GIAM}'>↘ "
            f"{n(tk['giam'])}</b> <i style='color:#4fc8e8'>({n(tk['san'])})</i></div></div>", unsafe_allow_html=True)


def _truoc_phien() -> bool:
    """Hôm nay là ngày giao dịch, từ 08:00 đến khi phiên mở (09:00) mà chưa có dữ liệu trực tiếp: bảng điện trống
    như các công ty chứng khoán (chỉ tham chiếu/trần/sàn), không hiện phiên cũ."""
    from datetime import time

    from src.thu_thap.schedule import is_trading_weekday
    n = DH.bay_gio_thuc()
    return is_trading_weekday(n) and time(8, 0) <= n.time() < time(9, 0)


def _trang_truoc_phien(ctx) -> None:
    """Bảng điện trước giờ mở cửa: mã + tham chiếu/trần/sàn của phiên hôm nay, chỉ số đứng ở tham chiếu."""
    from src.du_lieu import lich_su as LS
    hom_nay = DH.bay_gio_thuc().date()
    truoc = nguon_ngay(ctx.ds_ngay[-1])
    def ve(ma):
        tc = _tc_chi_so(ma, hom_nay)
        if tc is None:
            x = BD.thong_ke_chi_so(truoc.chi_so_idx(ma, truoc.ts_dau_cuoi()[1] or 0))
            tc = x["gia_tri"] if x else None
        if tc is None:
            return None
        t = _tk_rong(tc)
        _the(ma, ma, t, None, hom_nay, "Chờ mở cửa")
        return t
    _khung_dau(ve, hom_nay.isoformat())
    # tham chiếu hôm nay: masterdata SSI nếu đã có, không thì giá đóng cửa phiên trước; trần/sàn ±7% theo bước giá
    cuoi = BG.du_lieu_bang(truoc, truoc.ts_dau_cuoi()[1] or 0, chi_vn30=False)
    ts = LS.tran_san_ngay(hom_nay.isoformat())
    hang = []
    for r in cuoi.itertuples():
        tc = tran = san = None
        if r.symbol in ts.index:
            tc, tran, san = ts.loc[r.symbol, ["tham_chieu", "tran", "san"]]
        elif r.last_price == r.last_price and r.last_price:
            tc = float(r.last_price)
            tran, san = H.tran_san_tu_tc(tc)
        hang.append({"symbol": r.symbol, "tc": tc, "tran": tran, "san": san})
    q, nhom = _thanh_bang()
    d = BG.loc_nhom(pd.DataFrame(hang, columns=["symbol", "tc", "tran", "san"]), truoc, q, nhom)
    BG.bang_dien(d, truoc, "tc_bang", None, cao=0, rong=BG.RONG_VN30 if nhom == "VN30" else BG.RONG_GHIM, duoi=DUOI_BANG, ngay_moc=DH.bay_gio_thuc().date())
    st.caption("Giá: nghìn đồng. Phiên mở cửa lúc 09:00 (ATO). Bảng giá tự chạy trực tiếp khi có dữ liệu. " + CHAN_TRANG)

    @st.fragment(run_every=20)
    def cho():                      # tới 09:00 hoặc có dữ liệu trực tiếp: vẽ lại cả trang
        if not _truoc_phien() or DH.nhan_biet_che_do()[0] == DH.TRUC_TIEP:
            st.rerun(scope="app")

    cho()




def moc_du_lieu(moi_ms: int | None, now_ms: int, hom_nay: bool, nguong_giay: float) -> tuple[str, bool]:
    """Nhãn giờ của bản ghi mới nhất và có bị trễ không. Chỉ báo trễ với file HÔM NAY trong phiên khớp liên tục
    (nghỉ trưa, ATO, ATC, sau giờ hay phát lại ngày cũ thì dữ liệu đứng yên là bình thường)."""
    if moi_ms is None:
        return "chưa có dữ liệu", hom_nay
    t = DH.tu_ms(int(moi_ms)).strftime("%H:%M:%S")
    tre = (now_ms - moi_ms) / 1000
    if hom_nay and H.phien_luc(DH.tu_ms(now_ms)) in H.PHIEN_LIEN_TUC and tre > nguong_giay:
        return (f"dữ liệu lúc {t}, trễ {int(tre // 60)} phút {int(tre % 60)} giây" if tre >= 60 else
                f"dữ liệu lúc {t}, trễ {int(tre)} giây"), True
    return (f"dữ liệu lúc {t}" if hom_nay else f"dữ liệu đến {t}"), False


def _neo_truoc_bang() -> tuple[pd.DataFrame | None, str]:
    """Tài khoản VPBankS đăng nhập trên form: trình duyệt tự lấy bảng giá NEO từ IP của người dùng (neo_trinh_duyet.py).
    Trả (bảng NEO hoặc None, chú thích nguồn cạnh tiêu đề). Phạm vi gọi theo nhóm đang chọn: VN30 hay toàn HOSE."""
    nhom = st.session_state.get("tc_nhom") or "VN30"
    tim = (st.session_state.get("tc_tim") or "").strip()
    neo = NTD.lay("vn30" if nhom == "VN30" and not tim else "hose")
    if neo is not None:
        return neo, "· Nguồn: NEO API"
    return None, ("· Nguồn: FastConnect API (NEO API từ chối IP hiện tại)" if NTD.bi_tu_choi() else "")


def _ve_bang_neo(neo: pd.DataFrame, q: str, nhom: str) -> None:
    hom_nay = DH.bay_gio_thuc().date()
    ten = NTD.TenMa(neo, hom_nay)
    d = BG.loc_nhom(neo, ten, q, nhom)
    rong = BG.RONG_VN30 if nhom == "VN30" else BG.RONG_GHIM
    moi = BG.bang_dien(d, ten, "tc_bang", st.session_state.get("tc_xem"), cao=0, rong=rong, duoi=DUOI_BANG,
                       ngay_moc=hom_nay)
    if moi:
        st.session_state["tc_xem"] = moi


def _bang_gia(nguon, bay_gio: int, truc_tiep: bool) -> None:
    neo, phu_neo = _neo_truoc_bang()
    if neo is not None:
        q, nhom = _thanh_bang(phu_neo)
        _ve_bang_neo(neo, q, nhom)
        return
    now = DH.bay_gio_thuc()
    moi = nguon.ts_dau_cuoi()[1]
    nhan, _ = moc_du_lieu(moi, DH.ms(now), nguon.ngay == now.date(), CH.tham_so("giao_dien", "canh_bao_tre_giay"))
    # chỉ báo khi có vấn đề thật (trễ khi bộ ghi vẫn chạy / bộ ghi dừng); nghỉ trưa, ATO/ATC, vừa mở đợt: im lặng
    tt = KG.trang_thai_du_lieu(moi) if nguon.ngay == now.date() else None
    if tt is not None and tt.co_van_de:
        st.markdown(f"<div class='kl-banner{' do' if tt.muc == 'loi' else ''}'><b>{tt.nhan}</b> · "
                    f"{tt.giai_thich}</div>", unsafe_allow_html=True)
    q, nhom = _thanh_bang(nhan if tt is not None and tt.co_van_de else phu_neo)   # giờ dữ liệu chỉ hiện khi có vấn đề
    d_all = BG.du_lieu_bang(nguon, bay_gio, chi_vn30=False)
    d = BG.loc_nhom(d_all, nguon, q, nhom)
    rong = (RONG_CHUA_GIA if not len(d_all) else BG.RONG_VN30 if nhom == "VN30" else BG.RONG_GHIM)
    moi = BG.bang_dien(d, nguon, "tc_bang", st.session_state.get("tc_xem"), cao=0, rong=rong, duoi=DUOI_BANG,
                       ngay_moc=DH.bay_gio_thuc().date())
    if moi:
        st.session_state["tc_xem"] = moi


# ---------------------------------------------------------------- phiên chỉ có SSI
def _trang_ssi(ctx) -> None:
    from src.du_lieu import lich_su as LS
    ngay = ctx.ngay_ssi.isoformat()
    if LS.la_gia_lap():
        st.markdown("<div class='kl-banner do'><b>LỊCH SỬ GIẢ LẬP</b> · không phải giá thật.</div>", unsafe_allow_html=True)
    def ve(ma):
        d = LS.chi_so_trong_ngay(ma, ngay)
        if len(d):
            return _the_chi_so_df(d, ma, ma, ctx.ngay_ssi)
        with st.container(key=f"kp_cs_{ma}"):
            _the_chi_so_ngay(ma, ma, ngay)
        return None
    _khung_dau(ve, ngay)
    _bang_ssi_phan(ctx, ngay)


@st.fragment
def _bang_ssi_phan(ctx, ngay: str) -> None:
    """Phần bảng giá của trang SSI, chạy lại riêng mỗi khi trình duyệt nhận bảng NEO mới (không vẽ lại biểu đồ)."""
    from src.du_lieu import lich_su as LS
    neo, phu_neo = _neo_truoc_bang()
    if neo is not None:
        q, nhom = _thanh_bang(phu_neo)
        _ve_bang_neo(neo, q, nhom)
        st.caption("Bấm vào một mã để mở chi tiết. Giá: nghìn đồng. " + NTD.GHI_CHU_OK + " " + CHAN_TRANG)
        HSM.hop("tc_xem", None, "tc", None, ssi_ngay=ngay)
        return
    q, nhom = _thanh_bang(phu_neo)
    b = LS.bang_ngay(ngay)
    if q:
        qq = q.strip().upper()
        b = b[b["symbol"].str.contains(qq, regex=False) | b["ten"].fillna("").str.upper().str.contains(qq, regex=False)]
    elif nhom == "Danh mục của tôi":
        b = b[b["symbol"].isin(ghim_ds())]
    elif nhom == "VN30" and LS.vn30():
        b = b[b["symbol"].isin(LS.vn30())]
    moi = _bang_ssi(b.reset_index(drop=True), ctx.ngay_ssi)
    st.caption("Bấm vào một mã để mở chi tiết; rê chuột vào mã để xem tên công ty và sự kiện quyền. Giá: nghìn đồng. "
               "Nguồn: FastConnect API. " + CHAN_TRANG)
    if moi:
        st.session_state["tc_xem"] = moi
    HSM.hop("tc_xem", None, "tc", None, ssi_ngay=ngay)


def _bang_ssi(b: pd.DataFrame, ngay) -> str | None:
    """Bảng cuối phiên từ SSI, cùng kiểu bảng điện HTML với phiên NEO. Trả mã vừa bấm."""
    from src.du_lieu import lich_su as LS
    from src.giao_dien.thanh_phan import bang_dien as BDN
    if not BDN.co_san():
        st.dataframe(b[["symbol", "tc", "dong", "kl_khop"]], hide_index=True)
        return None
    ngay = DH.bay_gio_thuc().date()          # "còn N ngày / hôm nay" tính theo ngày thật, không theo phiên đang xem
    sk = BG.su_kien_sap(ngay.isoformat(), LS.moc_doi())
    ghim = set(ghim_ds())
    g = lambda x: "" if pd.isna(x) or not x else f"{x / 1000:.2f}"  # noqa: E731
    hang = []
    for _, r in b.iterrows():
        tc, tran, san = r["tc"], r["tran"], r["san"]
        m = mau_gia(r["dong"], tc, tran, san)
        doi = r["dong"] - tc if pd.notna(r["dong"]) and pd.notna(tc) else None
        nn = (r["nn_gt_mua"] or 0) - (r["nn_gt_ban"] or 0) if pd.notna(r["nn_gt_mua"]) or pd.notna(r["nn_gt_ban"]) else None
        tip, chuong = BG.chu_thich_ma(r["symbol"], str(r["ten"]) if pd.notna(r.get("ten")) else "", ngay, sk)
        hang.append({"ma": r["symbol"], "chon": r["symbol"] == st.session_state.get("tc_xem"), "tong": None, "gia": None,
                     "o": [("★" if r["symbol"] in ghim else "☆", None, "Ghim / bỏ ghim"),
                           (r["symbol"] + (" 🔔" if chuong else ""), m, tip), (g(tc), TC, None), (g(tran), "#d77cff", None),
                           (g(san), "#4fc8e8", None), (g(r["dong"]), m, None),
                           ("" if doi is None else f"{doi / 1000:+.2f}", m, None),
                           ("" if doi is None or not tc else f"{100 * doi / tc:+.2f}%", m, None),
                           (g(r["mo"]), mau_gia(r["mo"], tc, tran, san), None), (g(r["cao"]), mau_gia(r["cao"], tc, tran, san), None),
                           (g(r["thap"]), mau_gia(r["thap"], tc, tran, san), None), (g(r["tb"]), mau_gia(r["tb"], tc, tran, san), None),
                           (so(r["kl_khop"]), None, None), (so(r["gt_khop"] / 1e9, 1) if pd.notna(r["gt_khop"]) else "", None, None),
                           ("" if nn is None else ("+" if nn > 0 else "") + so(nn / 1e9, 1), TANG if (nn or 0) > 0 else
                            GIAM if (nn or 0) < 0 else None, None)]})
    cot = [("", "", "sao"), ("Mã", "trai", "ma"), ("TC", "", ""), ("Trần", "", ""), ("Sàn", "", ""), ("Đóng cửa", "", "k"),
           ("+/-", "", "k"), ("%", "", "k"), ("Mở", "", ""), ("Cao", "", ""), ("Thấp", "", ""), ("TB", "", ""),
           ("Tổng KL", "", ""), ("Tổng GT (tỷ)", "", ""), ("NN ròng (tỷ)", "", "")]
    moi, ghim_moi = BDN.ve([("", 5, ""), ("KHỚP LỆNH", 3, "khop"), ("THỐNG KÊ PHIÊN", 7, "")], cot, hang, "tc_bang_ssi",
                           cao=0, rong=BG.RONG_GHIM, duoi=DUOI_BANG)
    if ghim_moi:
        ghim_doi(ghim_moi)
        st.rerun()
    return moi


def _the_chi_so_df(d, ma: str, ten: str, ngay) -> dict | None:
    tk = BD.thong_ke_chi_so(d) if len(d) else None
    if tk is None:
        st.caption(f"Chưa có dữ liệu {ten} trong lịch sử SSI.")
        return None
    _the(ten, ma, tk, d, ngay, "Đóng cửa")
    return tk


def _the_chi_so_ngay(ma: str, ten: str, ngay: str) -> None:
    """Không có nến phút của chỉ số: thẻ dùng tổng hợp cuối ngày + nến ngày 3 tháng gần nhất."""
    from src.du_lieu import lich_su as LS
    cs = LS.ngay_chi_so(ma, den=ngay)
    if not len(cs):
        st.caption(f"Chưa có dữ liệu {ten} trong lịch sử SSI.")
        return
    r = cs.iloc[-1]
    ch, pc = r["thay_doi"] or 0, r["thay_doi_pct"] or 0
    _dau_cs(ten, r["gia_tri"], ch, pc)
    nen = LS.nen_ngay(ma, so_ngay=60, den=ngay)
    if len(nen):
        BD.nen_ngay(nen, key=f"tc_bdn_{ma}", cao=230, don_vi=1)
    else:
        BD.duong_lich_su(cs.tail(60), "gia_tri", key=f"tc_bdn_{ma}", ten=ten, cao=230)
    st.markdown(
        "<div class='kl-o-luoi nam'>"
        + "".join(f"<div class='kl-o'><span>{a}</span><b>{b}</b></div>" for a, b in [
            ("Tham chiếu", so(r["gia_tri"] - ch, 2)), ("KL khớp", f"{so((r['kl_khop'] or 0) / 1e6, 1)} tr cp"),
            ("GT khớp", tien(r["gt_khop"])), ("Khối ngoại ròng", tien((r["nn_gt_mua"] or 0) - (r["nn_gt_ban"] or 0), dau=True)),
            ("Tự doanh ròng", tien((r["td_gt_mua"] or 0) - (r["td_gt_ban"] or 0), dau=True)),
            ("Thỏa thuận", tien(r["gt_tt"]))])
        + "</div>" + BD.thanh_do_rong(r["so_tang"], r["so_dung"], r["so_giam"], r["so_tran"], r["so_san"]),
        unsafe_allow_html=True)
    st.caption("Nến ngày 3 tháng (chưa có nến phút của chỉ số trong lịch sử SSI).")
