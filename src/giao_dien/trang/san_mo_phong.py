"""
Trang SÀN MÔ PHỎNG.

  Chưa mở sàn:  giới thiệu (là gì, hoạt động thế nào) + nhật ký huấn luyện (tổng kết mọi lần tập, radar, kết luận,
                nhận xét, đề xuất, sự thay đổi theo ngày, thông tin tài chính, danh sách các lần mô phỏng).
                Sàn KHÔNG tự chạy: phải bấm "Mở sàn mô phỏng".
  Mở sàn:       chọn phiên đã qua (phiên NEO có sổ lệnh thật, hoặc bất kỳ phiên nào trong 1 năm từ nến 1 phút SSI với
                sổ lệnh ước tính) hoặc thời điểm hiện tại, vốn ảo, danh mục ban đầu, Điều chỉnh (phí, khớp, cảnh báo).
  Đang mở:      màn hình giao dịch (san_lam_viec.py): lệnh thường, lệnh điều kiện, sang phiên kế tiếp.
"""

from datetime import date, time

from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import cau_hinh as CH
from src.du_lieu import lich_su as LS
from src.du_lieu import phien_ssi as PS
from src.phan_tich.mo_phong import dong_ho as DH
from src.phan_tich.huan_luyen import nhan_xet as HL
from src.phan_tich.mo_phong import san_ao as SA
from src.phan_tich.huan_luyen import tien_trien as TT

from src.giao_dien.thanh_phan import bieu_do as BD
from src.giao_dien.thanh_phan import khung as KG
from src.giao_dien.thanh_phan import radar as RD
from src.giao_dien.trang import san_lam_viec as SL
from src.giao_dien.thanh_phan.chung import cho, khoa_the, la_khach, the_tu_dia_chi, ve_bieu_do, gian, CHU, CHU_PHU, GIAM, MAU, TANG, TC, conn_th, gio, luoi_the, nguon_ngay, nhat_ky, pct, so, the, tien

GIO_MO = [(time(9, 0), "09:00 · từ phiên ATO"), (time(9, 15), "09:15 · đầu phiên liên tục"), (time(10, 0), "10:00"),
          (time(10, 30), "10:30"), (time(11, 0), "11:00"), (time(13, 0), "13:00 · đầu phiên chiều"),
          (time(13, 30), "13:30"), (time(14, 0), "14:00"), (time(14, 30), "14:30 · phiên ATC")]
MAC_DINH = {"von": 500_000_000, "co_cp": 0, "kich_ban": "TT", "do_tre": 1, "nguong": "mac_dinh", "hien_phieu": True,
            "hoi_dong": True}
TEN_NGUONG = {"mac_dinh": "Vàng từ 75, đỏ từ 90 (mặc định)", "nhay_hon": "Nhạy hơn: 70 / 85",
              "it_hon": "Ít hơn: 80 / 95"}


@st.cache_data(show_spinner=False, ttl=300)
def _phien(thu_muc: str, m: float) -> dict:
    return SA.cac_phien()


def cac_phien() -> dict:
    """{ngày: 'NEO' | 'SSI'} mọi phiên mở được sàn (đệm 5 phút, làm mới khi lịch sử SSI đổi)."""
    return _phien(str(CH.data_dir()), LS.moc_doi())


def mac_dinh(nk) -> dict:
    return {**MAC_DINH, "von": CH.tham_so("mo_phong", "von_mac_dinh"), **(nk.lay("mac_dinh_mo_phong", {}) or {}),
            "phi": nk.phi_pct()}


# ---------------------------------------------------------------- kết quả ảo từng lần (có bộ nhớ đệm)
_KQ_BUOI: dict = {}     # (nhật ký, lần tập, giờ đóng, số lệnh) -> tổng kết; khóa đổi khi lần tập đổi


def ket_qua_buoi(nk, b) -> dict:
    """Tổng kết một lần mô phỏng, đệm theo (id, giờ đóng, số lệnh) trong phiên trình duyệt."""
    so_lenh = int(nk.conn.execute("SELECT COUNT(*) FROM lenh WHERE buoi_tap_id=?", (int(b["id"]),)).fetchone()[0])
    k = (str(nk.path), int(b["id"]), b.get("ket_thuc_ms"), so_lenh)
    dem = _KQ_BUOI          # dùng chung mọi phiên trình duyệt: mở lại trang không phải tính lại từng lần tập
    if k not in dem:
        ngay = date.fromisoformat(b["ngay_du_lieu"])
        den = b.get("ket_thuc_ms") or b.get("dong_ho_ms") or b["bat_dau_ms"]

        def gia_cuoi(sym):
            a = nguon_ngay(ngay).anh_cuoi(sym, int(den))
            return None if a is None else a.get("last_price")
        try:
            dem[k] = TT.tong_ket_buoi(nk, int(b["id"]), conn_th(), gia_cuoi)
        except FileNotFoundError:
            dem[k] = TT.tong_ket_buoi(nk, int(b["id"]), conn_th(), None)
    return dem[k]


def ket_qua_lan(nk, r) -> dict:
    """Tổng kết một LẦN TẬP (gộp các phiên của chuỗi): lãi/lỗ, phí, thuế cộng các phiên; nhận xét các phiên."""
    from types import SimpleNamespace
    ds = [ket_qua_buoi(nk, nk.buoi(i)) for i in r["buoi_ids"]]
    ll = sum(x["tai_khoan"].lai_lo for x in ds)
    von = float(r.get("von_ao") or CH.tham_so("mo_phong", "von_mac_dinh"))
    nx, thay = [], set()
    for x in ds:
        for y in x["nhan_xet"]:
            if y["cau"] not in thay:
                thay.add(y["cau"])
                nx.append(y)
    return {"buoi": {"id": int(r["id"])}, "nhan_xet": nx,
            "tai_khoan": SimpleNamespace(lai_lo=ll, lai_lo_pct=100 * ll / von if von else 0.0,
                                         phi=sum(x["tai_khoan"].phi for x in ds), thue=sum(x["tai_khoan"].thue for x in ds)),
            "phan_bo": {k: sum(((x.get("phan_bo") or {}).get(k, []) for x in ds), []) for k in ("all_in", "chia_mua")}}


def so_thu_tu(nk) -> dict[int, int]:
    """Mã lần tập -> số thứ tự hiển thị 1, 2, 3… (mã nội bộ không liên tiếp vì mỗi phiên có một mã)."""
    return {int(i): n for n, i in enumerate(sorted(set(TT.lan_cua(nk).values())), 1)}


def hien(ctx, dn) -> None:
    t = the_tu_dia_chi(KG.CON["san"])
    if t and not st.session_state.get("san"):           # từ mục lục: mở sàn hoặc tới thẻ nhật ký
        if t == KG.CON["san"][0]:
            st.session_state["mo_san"] = {}
        else:
            st.session_state.pop("mo_san", None)
            st.session_state["_nk_toi"] = t
    if st.session_state.get("san"):
        SL.hien(ctx, dn)
    elif st.session_state.get("mo_san") is not None:
        _mo_san(ctx)
    else:
        _gioi_thieu(ctx)


# ---------------------------------------------------------------- giới thiệu + nhật ký
# Hình trang trí đầu trang (không phải dữ liệu): đường giá phát sáng, giá quyết định và hai điểm mua (M) / bán (B)
HINH_HERO = """<div class='kl-hero-hinh' aria-hidden='true'><svg viewBox='0 0 520 280' role='presentation'>
<defs><linearGradient id='hhv' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#4f8cff' stop-opacity='.28'/>
<stop offset='1' stop-color='#4f8cff' stop-opacity='0'/></linearGradient>
<filter id='hhs' x='-20%' y='-20%' width='140%' height='140%'><feGaussianBlur stdDeviation='6'/></filter>
</defs>
<g stroke='#1c2333' stroke-width='1'><line x1='10' y1='60' x2='510' y2='60'/><line x1='10' y1='120' x2='510' y2='120'/>
<line x1='10' y1='180' x2='510' y2='180'/></g>
<g fill='#1f2a40'>""" + "".join(f"<rect x='{18 + 19 * i}' y='{270 - h}' width='11' height='{h}' rx='2'/>" for i, h in enumerate(
    [14, 22, 12, 30, 18, 26, 40, 20, 16, 34, 24, 18, 46, 28, 20, 14, 36, 22, 30, 52, 26, 18, 24, 32, 20, 28])) + """</g>
<path d='M20,200 L50,178 L80,190 L110,158 L140,168 L170,134 L200,146 L230,116 L260,128 L290,100 L320,110 L350,82 L380,96
L410,72 L440,86 L470,60 L500,68 L500,250 L20,250 Z' fill='url(#hhv)'/>
<polyline class='sang' points='20,200 50,178 80,190 110,158 140,168 170,134 200,146 230,116 260,128 290,100 320,110 350,82
380,96 410,72 440,86 470,60 500,68' fill='none' stroke='#4f8cff' stroke-width='7' filter='url(#hhs)' opacity='.75'/>
<polyline class='ve' points='20,200 50,178 80,190 110,158 140,168 170,134 200,146 230,116 260,128 290,100 320,110 350,82
380,96 410,72 440,86 470,60 500,68' fill='none' stroke='#8fb6ff' stroke-width='2.4' stroke-linejoin='round'/>
<line x1='170' y1='134' x2='505' y2='134' stroke='#e6c35c' stroke-width='1.2' stroke-dasharray='5 5' opacity='.7'/>
<text x='505' y='150' text-anchor='end' fill='#c9b77a' font-size='12'>giá quyết định</text>
<circle cx='170' cy='134' r='13' fill='#3ccf91' opacity='.18'/><circle cx='170' cy='134' r='6' fill='#3ccf91'/>
<text x='170' y='112' text-anchor='middle' fill='#8fe3bd' font-size='13' font-weight='600'>M</text>
<circle cx='410' cy='72' r='13' fill='#ff7a6b' opacity='.18'/><circle cx='410' cy='72' r='6' fill='#ff7a6b'/>
<text x='410' y='50' text-anchor='middle' fill='#ffb0a6' font-size='13' font-weight='600'>B</text>
</svg></div>"""


def _gioi_thieu(ctx) -> None:
    nk = nhat_ky()
    if la_khach():
        st.markdown("<div class='kl-goi-y'><span>ⓘ Bạn đang dùng <b>tài khoản khách</b>: nhật ký luyện tập giữ trên trình "
                    "duyệt này (bấm F5 vẫn còn), mất khi đăng xuất hoặc đóng hẳn trình duyệt. Đăng nhập tài khoản VPBankS "
                    "để lưu lâu dài.</span></div>", unsafe_allow_html=True)
    phien = cac_phien()
    trai, phai = st.columns([3, 2], gap="large", vertical_alignment="center")
    with trai:
        st.markdown(
            "<div class='kl-hero'><div class='tag'>Sàn mô phỏng</div><h1>Tập đặt lệnh trên vốn ảo, dữ liệu thật</h1>"
            "<p>Thực hành giao dịch với vốn ảo trên dữ liệu sổ lệnh thực tế (có thể tua nhanh phiên quá khứ hoặc chạy trực "
            "tiếp phiên hiện tại). Mọi lệnh đều đi qua phiếu kiểm tra rủi ro, hỗ trợ đầy đủ lệnh <b>dừng lỗ, chốt lời, "
            "trailing stop</b>, đồng thời đảm bảo mọi nguyên tắc đặt lệnh đều tương ứng hoàn toàn với quy định của sàn HOSE. "
            "Hệ thống chỉ chấm <b>kỹ năng đặt lệnh và kỷ luật thoát lệnh</b>, không chấm việc chọn mã.</p></div>",
            unsafe_allow_html=True)
        with st.container(horizontal=True, gap="small"):
            if st.button("Mở sàn mô phỏng", type="primary", icon=":material/play_circle:", key="gt_mo",
                         disabled=not phien and ctx.che_do != DH.TRUC_TIEP):
                st.session_state["mo_san"] = {}
                st.rerun()
            st.markdown("<a class='kl-nut-phu' href='#nhat-ky-huan-luyen'>Xem nhật ký huấn luyện</a>",
                        unsafe_allow_html=True)
        if phien:
            st.caption(f"Sẵn sàng {len(phien)} phiên dữ liệu.")
        else:
            st.caption("Chưa có phiên nào: thêm khóa SSI vào .env để tải lịch sử 1 năm (trang tự tải khi mở), hoặc để bộ thu "
                       "thập NEO chạy một phiên giao dịch.")
    with phai:
        st.markdown(HINH_HERO, unsafe_allow_html=True)
    st.markdown("<div class='kl-luoi' style='grid-template-columns:repeat(auto-fit,minmax(230px,1fr));margin-top:14px'>"
                + "".join(f"<div class='kl-buoc'><span class='so'>{i}</span><div><b>{t}</b><div style='font-size:14px;"
                          f"color:#b6bdcb;line-height:1.6;margin-top:4px'>{m}</div></div></div>" for i, t, m in [
                              (1, "Mở sàn", "Chọn một phiên đã qua để tua nhanh hoặc phiên đang diễn ra để tập trực "
                                            "tiếp, rồi nhập vốn ảo và mức phí giao dịch."),
                              (2, "Đặt lệnh ảo", "Nhập lệnh ở thẻ Lệnh thường hoặc Lệnh nhanh. Phiếu kiểm tra cho biết "
                                                 "lệnh có hợp lệ theo quy định HOSE, mức rủi ro trên sáu trục và chi phí "
                                                 "ước tính."),
                              (3, "Đặt sẵn mức cắt lỗ, chốt lời", "Với cổ phiếu đang nắm giữ, mở thẻ Lệnh điều kiện để "
                                                                  "đặt sẵn mức cắt lỗ, chốt lời hoặc dừng lỗ theo đỉnh "
                                                                  "giá. Khi giá chạm mức đã đặt, hệ thống tự đặt lệnh "
                                                                  "bán."),
                              (4, "Sang phiên kế tiếp", "Tiền và cổ phiếu được giữ sang phiên sau. Cổ phiếu mua về tài "
                                                         "khoản lúc 13:00 ngày T+2 và chỉ bán được từ thời điểm đó."),
                              (5, "Nhận đánh giá", "Xem chi phí thực hiện của từng lệnh, điểm kỷ luật thoát lệnh theo "
                                                   "sáu tiêu chí, radar thói quen và tiến triển qua các lần tập.")]) + "</div>",
                unsafe_allow_html=True)
    bang = TT.bang_buoi(nk)
    _nhat_ky(nk, bang[bang["ket_thuc_ms"].notna()] if len(bang) else bang)


def _khoang_ngay(a, b) -> str:
    a, b = _ngay(a), _ngay(b)
    return a if a == b else f"{a} – {b}"


def _loc(xong: pd.DataFrame) -> pd.DataFrame:
    """Tiêu đề nhật ký + bộ lọc chung cho cả 3 thẻ (bên phải tiêu đề): chỉ các lần có đặt lệnh, phạm vi
    (toàn bộ / 10 / 20 lần gần nhất). Dòng phụ dưới tiêu đề cho biết đang xem bao nhiêu lần."""
    n = len(xong)
    lua = ["tat_ca", 10, 20]
    trai, phai = st.columns([1, 1], vertical_alignment="bottom")
    with phai, st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", gap="medium",
                            key="nk_loc"):
        chi_lenh = st.toggle("Chỉ tính các lần có đặt lệnh", value=True, key="nk_loc_lenh")
        k = st.selectbox("Phạm vi", lua, key="nk_loc_pv", width=200, label_visibility="collapsed",
                         format_func=lambda x: "Toàn bộ các lần" if x == "tat_ca" else f"{x} lần gần nhất")
    if chi_lenh:
        xong = xong[xong["so_lenh"].fillna(0) > 0]
    if isinstance(k, int):
        xong = TT.gan_nhat(xong, k)
    with trai:
        KG.tieu_de("Nhật ký huấn luyện",
                   f"Đang xem {len(xong)} trên {n} lần tập" + (" (chỉ các lần có đặt lệnh)" if chi_lenh else "")
                   + (f" · {_khoang_ngay(xong['ngay_tap'].min(), xong['ngay_tap'].max())}" if len(xong) else ""))
    return xong


def _nhat_ky(nk, xong: pd.DataFrame) -> None:
    st.markdown("<div id='nhat-ky-huan-luyen'></div>", unsafe_allow_html=True)
    toi = st.session_state.pop("_nk_toi", None)
    if toi:          # từ mục lục: trang mở ở đầu, cuộn xuống nhật ký. Không viết thẻ HTML trong mã (DOMPurify xóa)
        st.html("<span class='kl-an'></span><script>setTimeout(()=>{const a=document.getElementById("
                "'nhat-ky-huan-luyen');if(a)a.scrollIntoView({behavior:'smooth'})},500)</script>",
                unsafe_allow_javascript=True)
    if xong.empty:
        KG.tieu_de("Nhật ký huấn luyện", "Chưa có lần tập nào. Mở sàn mô phỏng để bắt đầu; sau mỗi lần, kết quả sẽ "
                                         "được tổng kết ở đây.")
        return
    xong = _loc(xong)
    if xong.empty:
        st.markdown("<div class='kl-mong'>Không có lần tập nào khớp bộ lọc. Tắt \"Chỉ tính các lần có đặt lệnh\" "
                    "hoặc chọn phạm vi khác.</div>", unsafe_allow_html=True)
        return
    tong = TT.tong_hop(nk, xong)
    kq = {int(r["id"]): ket_qua_lan(nk, r) for _, r in xong.iterrows()}
    tong["so_all_in"] = sum(len((x.get("phan_bo") or {}).get("all_in", [])) for x in kq.values())
    tong["so_chia_mua"] = sum(len((x.get("phan_bo") or {}).get("chia_mua", [])) for x in kq.values())
    t1, t2, t3 = st.tabs(KG.CON["san"][1:], key=khoa_the("nk_the", bool(toi)), default=toi)
    with t1:
        _tong_quan(nk, tong, kq, xong)
    with t2:
        _bieu_do_buoi(xong, kq)
        _thay_doi(xong)
    with t3:
        _danh_sach(xong, kq)


def _tong_quan(nk, tong: dict, kq: dict, xong: pd.DataFrame) -> None:
    if tong.get("it_du_lieu"):
        st.markdown(f"<div class='kl-mong'>ⓘ Mới có {tong['so_buoi']} lần tập nên các đánh giá dưới đây còn mang tính "
                    "tham khảo; từ 3 lần trở lên radar, kết luận và đề xuất sẽ ổn định hơn.</div>", unsafe_allow_html=True)
    st.markdown(luoi_the([
        the("Lệnh ảo đã đặt", so(tong["so_lenh"]), f"{tong['khop_du']} khớp đủ · {tong['mot_phan']} một phần · "
                                                   f"{tong['huy']} hủy"),
        the("Chi phí thực hiện trung vị", pct(tong["chi_phi_tv"]), "mỗi lệnh, so với giá quyết định", TC),
        the("Tỷ lệ khớp", pct(tong.get("ty_le_khop"), 0), "khối lượng khớp / khối lượng đặt"),
        the("Chi phí do cách đặt lệnh", tien(tong["chi_phi_dong"], dau=True), "cộng mọi lệnh; dương là tốn thêm, âm là có lợi",
            "#ff7a6b" if tong["chi_phi_dong"] > 0 else MAU["xanh"])], rong=200), unsafe_allow_html=True)

    c1, c2 = st.columns([5, 5], gap="medium")
    with c1, st.container(key="kp_nk_radar"):
        st.markdown("<div class='kl-h3'>Radar thói quen</div><p class='kl-h2-phu'>Điểm càng cao càng đáng lo, cần xem "
                    "xét điều chỉnh.</p>", unsafe_allow_html=True)
        if tong.get("radar"):
            r, r0 = tong["radar"], tong.get("radar_dau")
            RD.ve([{"ten": TT.TEN_HL[k], "diem": r.get(k), "mota": TT.MO_TA_HL[k]} for k, _ in HL.TRUC_HL], TT.NAC_HL,
                  key="nk_radar", so_sanh=[r0.get(k) for k, _ in HL.TRUC_HL] if r0 else None,
                  nhan_so_sanh="Nửa đầu các lần tập", nhan_chinh="Toàn bộ", cao=380)
            RD.cach_tinh(HL.TRUC_HL, tong.get("can_cu"), "nk")
        else:
            st.markdown("<div class='kl-mong'>Các lệnh của bạn chưa kết thúc nên chưa vẽ được radar.</div>",
                        unsafe_allow_html=True)
    with c2:
        with st.container(key="kpn_nk_kl"):
            st.markdown(f"<div class='kl-nho-tieu'>Kết luận</div><div style='font-size:15px;line-height:1.75;"
                        f"color:#d6dbe5'>{_ket_luan_chung(tong, xong)}</div>", unsafe_allow_html=True)
        with st.container(key="kp_nk_nx"):
            st.markdown("<div class='kl-h3'>Nhận xét có bằng chứng</div>", unsafe_allow_html=True)
            nx = [{"cau": x["cau"] + f" <span style='color:#8a93a5'>(lệnh "
                   f"{', '.join('#' + str(i) for i in sorted(x['lenh_ids'])[:8])}{'…' if len(x['lenh_ids']) > 8 else ''})"
                   "</span>", "loai": "vang"} for x in tong.get("nhan_xet") or []]
            if not nx:      # chưa đủ bằng chứng cộng dồn: dùng nhận xét của lần tập gần nhất có nhận xét
                stt = so_thu_tu(nk)
                for bid in sorted(kq, reverse=True):
                    if kq[bid]["nhan_xet"]:
                        nx = [{"cau": f"Lần #{stt.get(bid, bid)}: " + x["cau"], "loai": x["loai"]}
                              for x in kq[bid]["nhan_xet"]]
                        break
            st.markdown(_ds_nx(nx) or "<span class='kl-chu-y'>Chưa có nhận xét.</span>", unsafe_allow_html=True)
        with st.container(key="kp_nk_dx"):
            st.markdown("<div class='kl-h3'>Đề xuất cho các lần tập tới</div>", unsafe_allow_html=True)
            st.markdown(_ds_nx([{"cau": x, "loai": "tot"} for x in _de_xuat(tong.get("radar"), tong["so_all_in"])]),
                        unsafe_allow_html=True)

    vong = _vong(nk, xong)
    c1, c2 = st.columns([6, 4], gap="medium")
    with c1, st.container(key="kp_tc_tp"):
        st.markdown("<div class='kl-h3'>Chi phí thực hiện theo thành phần</div><p class='kl-h2-phu'>Đơn vị triệu đồng, "
                    "cộng dồn mọi lệnh, tách theo Perold (1988). Giá trị dương: lệnh tốn thêm so với giá lúc quyết định. "
                    "Giá trị âm: lệnh có lợi hơn giá lúc quyết định.</p>", unsafe_allow_html=True)
        tp = tong.get("thanh_phan") or {}
        if tp:
            ten = {"cham_tre": "Chậm trễ", "khop_lenh": "Khớp lệnh", "co_hoi": "Cơ hội", "phi": "Phí", "thue": "Thuế"}
            v = [tp[k] / 1e6 for k in tp]
            fig = go.Figure(go.Bar(y=[ten[k] for k in tp], x=v, orientation="h", marker_line_width=0,
                                   marker_color=["#ff7a6b" if x > 0 else "#8fd18a" for x in v],
                                   text=[f"{x:+.2f}".replace(".", ",") for x in v], textposition="outside",
                                   textfont=dict(color=CHU_PHU, size=11), hovertemplate="%{y}: %{x:+.3f} tr<extra></extra>"))
            BD.bo_cuc(fig, 230)
            fig.update_layout(hovermode="closest")
            fig.update_yaxes(autorange="reversed")
            fig.update_layout(separators=",.")
            ve_bieu_do(fig, "nk_tp")
        else:
            st.markdown("<div class='kl-mong'>Chưa có lệnh khớp nên chưa tách được chi phí.</div>", unsafe_allow_html=True)
    with c2, st.container(key="kp_tc_tom"):
        st.markdown("<div class='kl-h3'>Tóm tắt tài chính ảo</div><p class='kl-h2-phu'>Tiền và lệnh đều là ảo, chỉ để "
                    "ước lượng</p>", unsafe_allow_html=True)
        ll = sum(x["tai_khoan"].lai_lo for x in kq.values())
        tot = max(kq.values(), key=lambda x: x["tai_khoan"].lai_lo_pct)
        von_tb = float(xong["von_ao"].fillna(CH.tham_so("mo_phong", "von_mac_dinh")).mean())
        dong = [("Kết quả ảo", tien(ll, dau=True), TANG if ll > 0 else GIAM if ll < 0 else CHU),
                ("Vốn ảo TB mỗi lần", tien(von_tb), CHU),
                ("Giá trị giao dịch", tien(tong.get("gt_giao_dich")), CHU),
                ("Phí giao dịch", tien(sum(x["tai_khoan"].phi for x in kq.values())), CHU),
                ("Thuế bán", tien(sum(x["tai_khoan"].thue for x in kq.values())), CHU),
                ("Thời gian tập", _gio_phut(tong["gio_san_ao"]), CHU),
                ("Lần tốt nhất", f"#{so_thu_tu(nk).get(tot['buoi']['id'], tot['buoi']['id'])} · "
                                 f"{'+' if tot['tai_khoan'].lai_lo_pct > 0 else ''}{pct(tot['tai_khoan'].lai_lo_pct)}", CHU)]
        if len(vong):
            kv = float(vong["ket_qua"].sum())
            dong.append(("Trọn vòng mua–bán", f"{len(vong)} vòng · {tien(kv, dau=True)}",
                         TANG if kv > 0 else GIAM if kv < 0 else CHU))
        st.markdown("".join(f"<div class='kl-tt-dong'><span>{t}</span><b style='color:{m}'>{v}</b></div>"
                            for t, v, m in dong), unsafe_allow_html=True)
        if not len(vong):
            st.markdown("<div class='kl-mong'>Chưa có trọn vòng mua–bán. Chọn \"Tiền + cổ phiếu sẵn có\" khi mở sàn để "
                        "tập chiều bán.</div>", unsafe_allow_html=True)
    if len(vong):
        with st.expander(f"Chi tiết {len(vong)} trọn vòng mua–bán"):
            st.dataframe(pd.DataFrame({"Mã": vong["symbol"], "KL": vong["kl"].map(so),
                                       "Mua → Bán": [f"{a / 1000:.2f} → {b / 1000:.2f}" for a, b in
                                                     zip(vong["gia_mua"], vong["gia_ban"])],
                                       "Phần quyết định": vong["phan_quyet_dinh"].map(so),
                                       "Phần thực hiện": vong["phan_thuc_hien"].map(so),
                                       "Phí thuế": vong["phi_thue"].map(lambda x: so(-x)),
                                       "Kết quả": vong["ket_qua"].map(so)}), hide_index=True, width="stretch")


def _vong(nk, xong: pd.DataFrame) -> pd.DataFrame:
    """Trọn vòng mua–bán của các lần tập đang xem (lệnh bán thuộc một phiên của các lần đó)."""
    v = nk.ds_vong()
    ids = [int(i) for b in xong["buoi_ids"] for i in b]
    if not len(v) or not ids:
        return v.iloc[0:0]
    ban = pd.read_sql_query(f"SELECT id FROM lenh WHERE buoi_tap_id IN ({','.join('?' * len(ids))})", nk.conn,
                            params=ids)["id"]
    return v[v["lenh_ban_id"].isin(ban)]


PHAM_VI = [0, 10, 20, 50]          # 0 = toàn bộ (mặc định)


def chon_pham_vi(xong: pd.DataFrame, key: str) -> pd.DataFrame:
    """Đánh giá theo toàn bộ các lần tập (mặc định) hoặc 10, 20, 50 lần gần nhất (ô thả xuống): chọn số lần gần nhất
    khi muốn xem trình độ hiện tại, không bị các lần rất cũ kéo xuống."""
    n = len(xong)
    if n <= 10:
        return xong
    k = st.selectbox(f"Đánh giá theo ({n} lần đã tập)", PHAM_VI, key=key, width=230,
                     format_func=lambda x: "Toàn bộ" if x == 0 else f"{x} lần gần nhất")
    return TT.gan_nhat(xong, k)


def _ds_nx(ds: list[dict]) -> str:
    mau = {"tot": MAU["xanh"], "xanh": "#7ab8d9", "vang": MAU["vang"]}
    return "".join(f"<div class='kl-nx'><i style='background:{mau.get(x['loai'], MAU['vang'])}'></i>"
                   f"<span>{x['cau']}</span></div>" for x in ds)


def _bieu_do_buoi(xong: pd.DataFrame, kq: dict) -> None:
    """Chi phí thực hiện và kết quả ảo của từng lần tập (hai biểu đồ riêng, không chung trục)."""
    stt = so_thu_tu(nhat_ky())
    x = [f"Lần #{stt.get(int(i), int(i))}" for i in xong["id"]]
    cp = list(xong["chi_phi_tv"])
    ll = [kq[int(i)]["tai_khoan"].lai_lo / 1e6 for i in xong["id"]]
    c1, c2 = st.columns(2, gap="medium")
    with c1, st.container(key="kp_nk_cp"):
        st.markdown("<div class='kl-h3'>Chi phí thực hiện mỗi lần tập</div><p class='kl-h2-phu'>Trung vị mỗi lệnh, % so "
                    "với giá quyết định · thấp hơn là tốt hơn</p>", unsafe_allow_html=True)
        fig = go.Figure(go.Bar(x=x, y=cp, marker_color="#4f8cff", marker_line_width=0,
                               text=[pct(v) if v == v and v is not None else "" for v in cp], textposition="outside",
                               textfont=dict(color=CHU_PHU, size=11), hovertemplate="%{x}: %{y:.3f}%<extra></extra>"))
        tb = xong["chi_phi_tv"].mean()
        if tb == tb:
            fig.add_hline(y=tb, line=dict(color="#9aa3b4", dash="dot", width=1),
                          annotation_text=f"trung bình {pct(tb)}", annotation_font_color=CHU_PHU)
        BD.bo_cuc(fig, 240)
        fig.update_layout(hovermode="closest")
        fig.update_yaxes(ticksuffix="%")
        fig.update_xaxes(type="category", showspikes=False)
        fig.update_layout(separators=",.")
        ve_bieu_do(fig, "nk_cp")
    with c2, st.container(key="kp_nk_ll"):
        st.markdown("<div class='kl-h3'>Kết quả ảo mỗi lần tập</div><p class='kl-h2-phu'>Triệu đồng · gồm cả phần chọn "
                    "mã/thời điểm (không được chấm)</p>", unsafe_allow_html=True)
        fig = go.Figure(go.Bar(x=x, y=ll, marker_color=[TANG if v > 0 else GIAM for v in ll], marker_line_width=0,
                               text=[f"{v:+.2f}".replace(".", ",") for v in ll], textposition="outside",
                               textfont=dict(color=CHU_PHU, size=11), hovertemplate="%{x}: %{y:+.2f} tr<extra></extra>"))
        BD.bo_cuc(fig, 240)
        fig.update_layout(hovermode="closest")
        fig.add_hline(y=0, line=dict(color="#566074", width=1))
        fig.update_xaxes(type="category", showspikes=False)
        fig.update_layout(separators=",.")
        ve_bieu_do(fig, "nk_ll")


def _yeu(k: str, v: float, dem: dict) -> str:
    """Một thói quen cần sửa, bằng lời thường: bạn đã làm gì (mấy lần), vì sao tốn tiền, lần sau làm gì."""
    a, n = dem.get(k, (None, None))
    lan = f"<b>{a}/{n}</b> " if a is not None and n else ""
    return {
        "H1": f"<b>Đuổi giá</b>: {lan}lệnh bạn mua ngay sau khi giá vừa tăng mạnh (hoặc bán ngay sau khi giá vừa giảm "
              "mạnh), nên thường mua đắt hơn / bán rẻ hơn so với chờ thêm vài phút. Lần sau: thấy giá vừa chạy mạnh "
              "thì chờ 1–2 phút cho giá ổn định rồi mới đặt.",
        "H2": f"<b>Bỏ qua cảnh báo</b>: {lan}lệnh bạn vẫn đặt dù phiếu kiểm tra hiện ra trước khi đặt đã có mục báo "
              "đỏ (ví dụ sổ lệnh mỏng, chênh lệch giá mua–bán rộng, giá đang biến động mạnh). Lần sau: khi có mục đỏ, "
              "đọc lý do rồi giảm khối lượng, đổi sang lệnh LO chờ, hoặc đợi lúc khác.",
        "H3": f"<b>Khớp ngay khi không cần</b>: {lan}lần khoảng cách giữa giá mua và giá bán đang rộng hơn "
              "bình thường, bạn vẫn dùng lệnh khớp ngay (MTL hoặc LO đặt chạm giá bên kia), tức là trả trọn phần "
              "chênh lệch đó. Lần sau: những lúc này đặt LO ở giá bên mình (mua ở giá mua tốt nhất, bán ở giá bán tốt "
              "nhất) và chờ khớp.",
        "H4": "<b>Chọn cách đặt tốn kém</b>: so với 4 cách đặt khác ở cùng thời điểm, cách bạn chọn thường tốn hơn. "
              "Lần sau: xem phần so sánh cách đặt trong phiếu kiểm tra trước khi bấm.",
        "H5": f"<b>Lỡ cơ hội</b>: {lan}lệnh bạn đặt LO xa giá nên không khớp (hoặc khớp thiếu), sau đó giá chạy mất; "
              f"phần lỡ này chiếm khoảng {v:.0f}% tổng chi phí. Lần sau: đặt gần giá khớp hơn, hoặc cho một phần "
              "khớp ngay và phần còn lại chờ.",
        "H6": f"<b>Đặt vào giờ vắng</b>: khoảng {v:.0f}% giá trị lệnh bạn đặt vào 2 khung giờ mã đó giao dịch thưa nhất "
              "nên dễ trượt giá. Lần sau: ưu tiên khung giờ sôi động hơn (xem tab Khung giờ thanh khoản).",
    }[k]


def _tot(k: str, v: float, dem: dict) -> str:
    """Một thói quen bạn làm tốt, bằng lời thường kèm căn cứ."""
    a, n = dem.get(k, (None, None))
    lan = f"chỉ {a}/{n}" if a is not None and n else "rất ít"
    return {
        "H1": f"<b>Không đuổi giá</b>: {lan} lệnh đặt ngay sau khi giá vừa chạy mạnh; bạn thường chờ giá ổn định rồi "
              "mới vào.",
        "H2": f"<b>Tôn trọng cảnh báo</b>: {lan} lệnh đặt khi phiếu kiểm tra báo đỏ; khi có mục đỏ bạn thường dừng "
              "lại hoặc điều chỉnh lệnh.",
        "H3": f"<b>Kiên nhẫn khi chênh lệch giá rộng</b>: {lan} lần dùng lệnh khớp ngay lúc giá mua–bán cách xa; bạn "
              "thường đặt LO ở giá bên mình và chờ.",
        "H4": "<b>Chọn cách đặt rẻ</b>: cách bạn đặt thường thuộc nhóm ít tốn nhất so với 4 cách khác cùng lúc.",
        "H5": f"<b>Ít lỡ cơ hội</b>: phần lệnh không khớp rồi giá chạy mất chỉ chiếm khoảng {v:.0f}% chi phí; giá bạn "
              "đặt đủ sát để khớp.",
        "H6": "<b>Chọn giờ tốt</b>: bạn ít đặt lệnh vào những khung giờ mã giao dịch thưa.",
    }[k]


def _ket_luan_chung(tong: dict, xong: pd.DataFrame) -> str:
    r = tong.get("radar")
    cau = [f"Qua {tong['so_buoi']} lần tập, mỗi lệnh của bạn tốn thêm trung bình (trung vị) <b>{pct(tong['chi_phi_tv'])}"
           "</b> giá trị lệnh so với giá lúc bạn quyết định đặt (gồm trượt giá, phần lỡ không khớp, phí và thuế)."]
    if len(xong) >= 2 and xong["chi_phi_tv"].notna().sum() >= 2:
        a, b = xong["chi_phi_tv"].dropna().iloc[0], xong["chi_phi_tv"].dropna().iloc[-1]
        cau.append(f"Lần đầu {pct(a)}, lần gần nhất {pct(b)}"
                   + (" (đã giảm)." if b < a else " (đã tăng)." if b > a else "."))
    ds = ""
    if r:
        dem = tong.get("dem_hl") or {}
        cao = sorted([(v, k) for k, v in r.items() if v is not None and v >= 50], reverse=True)[:2]
        thap = [(v, k) for k, v in r.items() if v is not None and v < 25]
        li = lambda xs: "<ul style='margin:4px 0 8px 18px;padding:0'>" + "".join(  # noqa: E731
            f"<li style='margin:3px 0'>{x}</li>" for x in xs) + "</ul>"
        if cao:
            ds += "<div style='margin-top:8px;color:#f0b4b4'>Cần sửa</div>" + li(_yeu(k, v, dem) for v, k in cao)
        if thap:
            ds += "<div style='margin-top:4px;color:#9ad8b0'>Làm tốt</div>" + li(_tot(k, v, dem) for v, k in thap)
    if tong.get("so_all_in"):
        cau.append(f"Có <b>{tong['so_all_in']} lệnh all-in</b> (dồn từ một nửa tài sản ảo trở lên vào một lần mua): "
                   "nên chia nhỏ thành 3–5 phần để giảm tác động giá và rủi ro thời điểm.")
    elif tong.get("so_chia_mua"):
        cau.append(f"Có {tong['so_chia_mua']} vị thế bạn chia mua thành nhiều lần thay vì dồn vốn một lần: đúng cách "
                   "giải ngân của nhà đầu tư chuyên nghiệp.")
    if tong.get("it_du_lieu"):
        cau.append("<span style='color:#c9b77a'>Số lần tập còn ít nên kết luận này mang tính tham khảo.</span>")
    return " ".join(cau) + ds


def _de_xuat(radar: dict | None, so_all_in: int = 0) -> list[str]:
    dau = [TT.DE_XUAT_CHIA] if so_all_in else []
    return dau + _de_xuat_radar(radar)


def _de_xuat_radar(radar: dict | None) -> list[str]:
    if not radar:
        return ["Tập thêm vài lần (mỗi lần 5–10 lệnh) để hệ thống nhận diện thói quen.",
                "Thử cả lệnh LO chờ ở giá mua 1/bán 1 và lệnh MTL để so sánh chi phí."]
    cao = sorted([(v, k) for k, v in radar.items() if v is not None and v >= 40], reverse=True)
    out = [TT.DE_XUAT[k] for _, k in cao[:3]]
    if not out:
        out.append("Giữ thói quen hiện tại; thử tập với mã thanh khoản thấp hoặc khung 11:00–11:30 để quen sổ lệnh mỏng.")
    return out


COT_LAN = [("K1", "Khớp ngay", "% lệnh"), ("K4", "Lệnh so với độ sâu", "% độ sâu"), ("K5", "Lệnh chờ tự hủy", "%"),
           ("K7", "Lệnh mua lớn nhất", "% tài sản"), ("H2", "Đặt khi có trục đỏ", "% lệnh"),
           ("H1", TT.TEN_HL["H1"], "điểm"), ("H3", TT.TEN_HL["H3"], "điểm"), ("H5", TT.TEN_HL["H5"], "điểm")]


def bang_lan(moc: list[dict], so_lenh: dict, so_ket_thuc: dict, stt: dict) -> str:
    """Bảng "Theo từng lần tập": mỗi lần một dòng, mỗi cột một chỉ số; dưới giá trị là mức đổi so với lần trước khi đổi
    từ 10 trở lên. Mọi chỉ số ở đây thấp hơn là tốt hơn: giảm = xanh, tăng = vàng."""
    cfg = CH.thong_so()["tien_trien"]

    def gt(m, k):
        return m["cach"].get(k) if k in m["cach"] else m["tb"].get(k)
    cot = [c for c in COT_LAN if any(gt(m, c[0]) is not None for m in moc)]
    dau = ("<tr><th>Lần</th><th>Số lệnh</th><th>Chi phí TV</th>"
           + "".join(f"<th>{t}<small>{dv}</small></th>" for _, t, dv in cot) + "<th class='trai'>Ghi chú</th></tr>")
    dong, truoc = [], None
    for m in moc:
        i = m["ids"][0]
        cp, cp0 = m["tb"].get("chi_phi_tv"), (truoc["tb"].get("chi_phi_tv") if truoc else None)
        mui = ("" if cp is None or cp0 is None or cp == cp0 else
               "<span class='d tot'>▼</span>" if cp < cp0 else "<span class='d xau'>▲</span>")
        o = []
        for k, _, _ in cot:
            v, v0 = gt(m, k), (gt(truoc, k) if truoc else None)
            d = "" if v is None or v0 is None or abs(v - v0) < 10 else \
                f"<span class='d {'tot' if v < v0 else 'xau'}'>{'▼' if v < v0 else '▲'} {abs(v - v0):.0f}</span>"
            o.append(f"<td>{'—' if v is None else f'{v:.0f}'}{d}</td>")
        it = so_ket_thuc.get(i, 0) < cfg["toi_thieu_lenh_buoi"]
        ghi = " · ".join(x for x in ["Lần đầu" if truoc is None else "",
                                     f"Ít lệnh ({so_ket_thuc.get(i, 0)} lệnh), chỉ tham khảo" if it else ""] if x)
        dong.append(f"<tr{' class=it' if it else ''}><td class='lan'>#{stt.get(i, i)}</td><td>{so_lenh.get(i, 0)}</td>"
                    f"<td>{pct(cp) if cp is not None else '—'}{mui}</td>{''.join(o)}<td class='trai ghi'>{ghi}</td></tr>")
        truoc = m
    return f"<div class='kl-bang-lan'><table>{dau}{''.join(dong)}</table></div>"


def _thay_doi(xong: pd.DataFrame) -> None:
    cfg = CH.thong_so()["tien_trien"]
    tt = TT.tien_trien(xong)
    stt = so_thu_tu(nhat_ky())          # cùng số "#" với danh sách Các lần mô phỏng
    with st.container(key="kp_td_bd"):
        st.markdown("<div class='kl-h3'>Cách đặt lệnh qua các lần tập</div><p class='kl-h2-phu'>Xếp theo thứ tự các "
                    "lần tập có đặt lệnh (độc lập với ngày dữ liệu) · thấp hơn là tốt hơn</p>", unsafe_allow_html=True)
        ch = tt["chuoi"]
        if len(ch):
            x = [f"Lần #{stt.get(int(i), int(i))}" for i in ch["id"]]
            fig = go.Figure()
            loai = [("K1", "Khớp ngay (% lệnh)"), ("K5", "Hủy lệnh chờ (%)"), ("H2", "Đặt khi có trục đỏ (%)"),
                    ("H1", TT.TEN_HL["H1"]), ("H5", TT.TEN_HL["H5"])]
            for (k, ten), mau in zip([(k, t) for k, t in loai if k in ch], BD.CHUOI):
                fig.add_scatter(x=x, y=ch[k], name=ten, mode="lines+markers", line=dict(color=mau, width=2),
                                marker=dict(size=8, line=dict(color="#11151d", width=2)),
                                hovertemplate=ten + ": %{y:.0f}<extra></extra>")
            BD.bo_cuc(fig, 300, chu_thich=True, le=dict(l=8, r=8, t=50, b=8))
            fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.08, xanchor="left", x=0))
            fig.update_yaxes(range=[0, 100])
            fig.update_xaxes(type="category")
            ve_bieu_do(fig, "nk_tien_trien")
        else:
            st.markdown(f"<p class='kl-chu-y'>{tt['ly_do']}</p>", unsafe_allow_html=True)
    if not tt["moc"]:
        return
    with st.container(key="kp_td_moc"):
        st.markdown("<div class='kl-h3'>Theo từng lần tập</div><p class='kl-h2-phu'>Thấp hơn là tốt hơn · "
                    "▼ xanh: giảm so với lần trước, ▲ vàng: tăng (chỉ ghi khi đổi từ 10 trở lên). Kết luận chung cần ít nhất "
                    f"{cfg['toi_thieu_buoi']} lần đủ lệnh.</p>", unsafe_allow_html=True)
        r = xong.set_index(xong["id"].astype(int))
        st.markdown(bang_lan(tt["moc"], r["so_lenh"].fillna(0).astype(int).to_dict(),
                             r["so_ket_thuc"].fillna(0).astype(int).to_dict(), stt), unsafe_allow_html=True)
        if tt["du"]:
            st.markdown(f"<div class='kl-ket-luan' style='margin-top:12px'><div class='nhan'>KẾT LUẬN VỀ SỰ THAY ĐỔI</div>"
                        f"<p>{tt['tom_tat']}</p></div>", unsafe_allow_html=True)
        elif tt["ly_do"]:
            st.markdown(f"<p class='kl-chu-y' style='margin-top:10px'>{tt['ly_do']}</p>", unsafe_allow_html=True)


COT_DS = [0.45, 0.95, 1.6, 1.15, 0.9, 0.55, 0.85, 1.0, 2.7, 1.05]


def tim_lan(ds: pd.DataFrame, q: str) -> pd.DataFrame:
    """Lọc lần tập theo mã (một phần tên mã) hoặc ngày tập/ngày dữ liệu (dd/mm, dd/mm/yyyy hoặc yyyy-mm-dd)."""
    q = (q or "").strip().upper()
    if not q:
        return ds
    def khop(r):
        chu = " ".join([str(r.get("ma") or ""), _ngay(r.get("ngay_tap")), _ngay(r.get("ngay_du_lieu")),
                        _ngay(r.get("den_ngay")), str(r.get("ngay_tap") or "")[:10],
                        str(r.get("ngay_du_lieu") or "")[:10]]).upper()
        return q in chu
    return ds[ds.apply(khop, axis=1)] if len(ds) else ds


def _danh_sach(xong: pd.DataFrame, kq: dict) -> None:
    with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
        q = st.text_input("Tìm", placeholder="Tìm theo mã hoặc ngày", key="nk_tim", width=280,
                          label_visibility="collapsed")
        st.markdown("<span class='kl-chu-y'>Bấm \"Xem lại\" ở cuối dòng để xem chi tiết lần đó.</span>",
                    unsafe_allow_html=True, width="content")
    ds = tim_lan(xong, q).sort_values("id", ascending=False)
    if ds.empty:
        st.markdown("<div class='kl-mong'>Không có lần tập nào khớp từ khóa.</div>", unsafe_allow_html=True)
        return
    stt = so_thu_tu(nhat_ky())
    hien_het = st.session_state.get("nk_het", False) or bool(q)
    with st.container(key="kp_ds"):
        dau = st.columns(COT_DS, vertical_alignment="center")
        for c, t in zip(dau, ["#", "Ngày tập", "Phiên dữ liệu", "Sàn ảo mở – đóng", "Mã", "Lệnh", "Chi phí TV", "Kết quả ảo",
                              "Nhận xét chính", ""]):
            c.markdown(f"<span class='kl-chu-y' style='font-weight:600'>{t}</span>", unsafe_allow_html=True)
        for _, r in (ds if hien_het else ds.head(10)).iterrows():
            bid = int(r["id"])
            k = kq[bid]
            nx = next((x["cau"] for x in k["nhan_xet"] if x["loai"] == "vang"), None) or \
                (k["nhan_xet"][0]["cau"] if k["nhan_xet"] else "—")
            ll = k["tai_khoan"].lai_lo
            with st.container(key=f"dong_{bid}"):
                c = st.columns(COT_DS, vertical_alignment="center")
                c[0].markdown(f"**#{stt.get(bid, bid)}**")
                c[1].markdown(_ngay(r["ngay_tap"]))
                c[2].markdown((f"Trực tiếp ({_ngay(r['ngay_du_lieu'])[:5]})" if r["kieu"] != SA.QUA_KHU else
                               f"{_ngay(r['ngay_du_lieu'])[:5]}" + (f" → {_ngay(r['den_ngay'])[:5]} · {r['so_phien']} phiên"
                                                                    if r["so_phien"] > 1 else "")))
                c[3].markdown(f"<span class='kl-mono'>{gio(r['bat_dau_ms'], False)}–{gio(r['ket_thuc_ms'], False)}</span>",
                              unsafe_allow_html=True)
                c[4].markdown(r["ma"] or "—")
                c[5].markdown(str(int(r["so_lenh"])))
                c[6].markdown(f"<span class='kl-mono'>{pct(r['chi_phi_tv'])}</span>", unsafe_allow_html=True)
                c[7].markdown(f"<span class='kl-mono' style='color:{TANG if ll > 0 else GIAM if ll < 0 else CHU}'>"
                              f"{tien(ll, dau=True)}</span>", unsafe_allow_html=True)
                c[8].markdown(f"<span class='kl-hai-dong' title='{escape(nx)}'>{nx}</span>", unsafe_allow_html=True)
                if c[9].button("Xem lại", key=f"nk_xem_{bid}", width="stretch", type="secondary"):
                    st.session_state["xem_buoi"] = int(r["buoi_ids"][-1])
                    KG.di("xem_lai")
    if len(ds) > 10 and not hien_het:
        if st.button(f"Hiện tất cả {len(ds)} lần", key="nk_het_btn"):
            st.session_state["nk_het"] = True
            st.rerun()


# ---------------------------------------------------------------- mở sàn
def _mo_san(ctx) -> None:
    nk = nhat_ky()
    pre = st.session_state.get("mo_san") or {}
    md = mac_dinh(nk)
    c = st.columns([4, 1])
    c[0].markdown("<h1 style='margin:6px 0 4px;font-size:26px'>Mở sàn mô phỏng</h1>", unsafe_allow_html=True)
    if c[1].button("Quay lại", width="stretch", key="ms_lai"):
        st.session_state.pop("mo_san", None)
        st.rerun()
    trong_gio = SA.trong_gio_truc_tiep(DH.bay_gio_thuc())
    truc_tiep = ctx.che_do == DH.TRUC_TIEP and trong_gio
    kieu = st.radio("Chế độ", [SA.QUA_KHU, SA.HIEN_TAI], horizontal=True, key="ms_kieu",
                    index=1 if pre.get("kieu") == SA.HIEN_TAI and truc_tiep else 0, label_visibility="collapsed",
                    format_func={SA.QUA_KHU: "Phiên đã qua", SA.HIEN_TAI: "Thời điểm hiện tại"}.get,
                    captions=["Phát lại một ngày trong tập dữ liệu. Tua 1×, 2×, 3×, 5×. Màn hình chỉ hiện dữ liệu đến giờ "
                              "của sàn ảo, không nhìn trước được.",
                              "Giao dịch ảo trên bảng giá đang chạy trực tiếp; đồng hồ sàn ảo trùng giờ thật. "
                              + ("● Dữ liệu trực tiếp đang có." if truc_tiep else
                                 "Chỉ mở được trong giờ giao dịch 09:00–14:45, thứ Hai đến thứ Sáu.")])
    if kieu == SA.HIEN_TAI and not truc_tiep:
        st.warning("Hiện đang ngoài phiên giao dịch, vui lòng thử lại trong khung giờ 09:00–14:45 các ngày trong tuần "
                   "(thứ Hai đến thứ Sáu, trừ ngày nghỉ lễ)." if not trong_gio else
                   "Chưa nhận được dữ liệu trực tiếp của phiên hôm nay. Mở Trang chủ để bảng giá trực tiếp tự bật, rồi "
                   "thử lại.")
    with st.container(border=True):
        cc = st.columns(4 if kieu == SA.QUA_KHU else 2)
        i = 0
        if kieu == SA.QUA_KHU:
            phien = cac_phien()
            ds = list(reversed(phien))
            thu = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")
            # * = phiên không có đủ dữ liệu từng giây cả phiên (bộ ghi không chạy hoặc tắt giữa chừng)
            nhan = {d: f"{d:%d/%m/%Y} · {thu[d.weekday()]}{' *' if SA.phien_thieu(d) else ''}" for d in ds}
            ngay0 = pre.get("ngay")
            ngay = cc[0].selectbox("Ngày dữ liệu", ds, index=ds.index(ngay0) if ngay0 in ds else 0,
                                   format_func=nhan.get, key="ms_ngay",
                                   help="Ngày có dấu * là phiên chưa đủ dữ liệu chi tiết từng giây.")
            g0 = pre.get("gio") or time(9, 15)
            ds_gio = [g for g, _ in GIO_MO]
            g = cc[1].selectbox("Giờ mở sàn ảo", ds_gio, index=ds_gio.index(g0) if g0 in ds_gio else 1,
                                format_func=dict(GIO_MO).get, key="ms_gio")
            i = 2
        else:
            ngay, g = (ctx.ngay or date.today()), None
        vons = CH.tham_so("mo_phong", "von_ao")
        von = cc[i].selectbox("Vốn ảo được cấp", vons, index=vons.index(md["von"]) if md["von"] in vons else 1,
                              format_func=lambda v: f"{so(v)} đ", key="ms_von")
        cp = CH.tham_so("mo_phong", "cp_san_moi_ma")
        co_cp = cc[i + 1].selectbox("Danh mục ban đầu (để tập bán)", [0, cp], index=1 if md["co_cp"] else 0,
                                    format_func=lambda v: "Chỉ tiền mặt" if not v else f"Tiền + {so(v)} cp mỗi mã",
                                    key="ms_cp", help="Cổ phiếu mua trong phiên về sau T+2 nên không bán được trong cùng "
                                                      "lần mô phỏng. Muốn tập bán, chọn có cổ phiếu sẵn.")
    with st.expander("Điều chỉnh · phí, khớp lệnh, cảnh báo", expanded=bool(pre.get("dieu_chinh"))):
        d = st.columns(3)
        phi = d[0].number_input("Phí giao dịch mỗi chiều (%)", min_value=0.0, max_value=1.0, step=0.01,
                                value=float(md["phi"]), format="%.3f", key="ms_phi",
                                help="Mặc định 0,15% là giả định; sửa theo biểu phí thật của bạn")
        d[1].text_input("Thuế bán", value=f"{so(CH.luat()['thue_ban_pct'], 1)}% giá trị bán (theo luật)",
                        disabled=True, key="ms_thue")
        kb = d[2].selectbox("Kịch bản khớp dùng để chấm", ["TT", "LQ"], index=0 if md["kich_ban"] == "TT" else 1,
                            format_func={"TT": "Thận trọng (mặc định)", "LQ": "Lạc quan"}.get, key="ms_kb",
                            help="Kết quả luôn hiện cả hai; đây là số dùng để chấm điểm")
        d = st.columns(3)
        do_tre = d[0].selectbox("Độ trễ hiệu lực lệnh", [1, 0, 3], index=[1, 0, 3].index(md["do_tre"])
                                if md["do_tre"] in (0, 1, 3) else 0,
                                format_func=lambda x: f"{x} ảnh chụp" + (" (mặc định)" if x == 1 else ""), key="ms_tre")
        ng = d[1].selectbox("Ngưỡng cảnh báo trên radar", list(TEN_NGUONG), index=list(TEN_NGUONG).index(md["nguong"])
                            if md["nguong"] in TEN_NGUONG else 0, format_func=TEN_NGUONG.get, key="ms_ng")
        with d[2]:
            hien_phieu = st.checkbox("Hiện phiếu kiểm tra trước mỗi lệnh", value=md["hien_phieu"], key="ms_hp")
            hoi_dong = st.checkbox("Hỏi lại khi đóng trang lúc sàn đang mở", value=md["hoi_dong"], key="ms_hd")
    co_the = (kieu == SA.QUA_KHU and bool(cac_phien())) or (kieu == SA.HIEN_TAI and truc_tiep)
    with st.container(key="ms_chan", horizontal=True, vertical_alignment="center"):
        st.markdown("<span style='font-size:13.5px;color:#c9cfdb'>Vốn và lệnh trên sàn mô phỏng đều là ảo, chỉ để ước "
                    "lượng. Không lệnh nào được gửi đến sàn, không dùng tiền thật.</span>", unsafe_allow_html=True)
        gian()
        vao = st.button("Vào sàn mô phỏng", type="primary", disabled=not co_the, key="ms_vao")
    if vao:
        nk.dat("phi_pct", phi)
        nk.dat("mac_dinh_mo_phong", {"von": von, "co_cp": co_cp, "kich_ban": kb, "do_tre": do_tre, "nguong": ng,
                                     "hien_phieu": hien_phieu, "hoi_dong": hoi_dong})
        if kieu == SA.QUA_KHU:
            bat_dau_ms = DH.ms_luc(ngay, g)
            if cac_phien().get(ngay) == "SSI":
                with cho("Đang tải"):
                    PS.dam_bao(ngay)
        else:
            nguon = nguon_ngay(ngay)
            nguon.lam_moi()
            bat_dau_ms = min(DH.ms(DH.bay_gio_thuc()), nguon.ts_dau_cuoi()[1] or 0)
        SL.bat_dau(nk, {"kieu": kieu, "ngay": ngay, "bat_dau_ms": bat_dau_ms, "von": von, "phi": phi, "co_cp": co_cp,
                        "do_tre": do_tre, "kich_ban": kb, "nguong": tuple(CH.tham_so("mo_phong", "nguong_radar")[ng]),
                        "hien_phieu": hien_phieu, "hoi_dong": hoi_dong, "symbol": pre.get("symbol")})
        st.rerun()


def _ngay(s) -> str:
    if s is None or (isinstance(s, float) and s != s):
        return "—"
    s = str(s)[:10]
    try:
        return f"{date.fromisoformat(s):%d/%m/%Y}"
    except ValueError:
        return s


def _gio_phut(h: float) -> str:
    p = int(round((h or 0) * 60))
    return f"{p // 60} giờ {p % 60} phút" if p >= 60 else f"{p} phút"
