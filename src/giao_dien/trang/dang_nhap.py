"""ĐĂNG NHẬP: tài khoản VPBankS (NEO API) hoặc KHÁCH. Mật khẩu không bao giờ hiển thị lại, không lưu, không ghi ra file.

Bảng giá trực tiếp không cần đăng nhập (bộ thu thập tự chạy: NEO API, không có thì FastConnect API). Đăng nhập để dùng các mục
khác và lưu nhật ký luyện tập: tài khoản VPBankS giữ lâu dài; khách giữ trên trình duyệt này đến khi đăng xuất.
"""

import streamlit as st

from src.giao_dien.thanh_phan import dang_nhap_neo as DN
from src.giao_dien.thanh_phan import khung as KG

GIAI_THICH = ("<p class='kl-chu-y' style='margin-top:10px'>Các thông tin trực tiếp được lấy từ FastConnect API của SSI "
              "(hoặc từ NEO API của VPBankS nếu tài khoản có đăng ký API hợp lệ theo điều khoản của công ty). Đăng nhập "
              "để dùng nhiều tính năng hơn.</p>"
              "<p class='kl-chu-y'><b>Tài khoản VPBankS:</b> lưu lâu dài lịch sử hoạt động trên web.<br>"
              "<b>Tài khoản khách:</b> dùng đầy đủ tính năng, nhưng lịch sử chỉ giữ tạm và sẽ mất khi đăng xuất.</p>"
              "<p class='kl-chu-y'>Mật khẩu không bao giờ hiển thị trên màn hình, không lưu, không gửi đi đâu ngoài máy chủ "
              "đăng nhập của VPBankS. Hệ thống chỉ đọc dữ liệu, không đặt lệnh thật.</p>")


def nguon_bang_gia(ctx) -> str:
    """Máy có tài khoản NEO và phiên gần nhất ghi bằng NEO thì NEO API; còn lại (kể cả bản chạy trên mạng, không có
    tài khoản NEO) là FastConnect API. Bản ghi mang src ssi_* là FastConnect API."""
    from src.du_lieu import reader as R
    from src.giao_dien.thanh_phan import neo_trinh_duyet as NTD
    from src.giao_dien.thanh_phan.tu_dong import _co_neo
    if NTD.dang_dung():
        return "NEO API (lấy trực tiếp từ trình duyệt của bạn)"
    if NTD.bi_tu_choi():
        return "FastConnect API (NEO API từ chối địa chỉ IP hiện tại của bạn)"
    if not ctx.ds_ngay or not _co_neo():
        return "FastConnect API"
    try:
        c = R.mo(ctx.ds_ngay[-1])
        r = c.execute("SELECT src FROM quote WHERE src!='eod' ORDER BY id DESC LIMIT 1").fetchone()
        c.close()
    except Exception:  # noqa: BLE001
        r = None
    return "NEO API" if r and not str(r[0]).startswith("ssi") else "FastConnect API"


def hien(ctx, dn, can: bool = False) -> None:
    _, giua, _ = st.columns([1, 2.2, 1])
    with giua:
        if dn:
            _da_dang_nhap(ctx, dn)
            return
        with st.container(border=True):
            st.markdown(
                "<h1 style='margin:0 0 6px;font-size:26px'>"
                + ("Cần đăng nhập để dùng mục này" if can else "Đăng nhập") + "</h1><div style='font-size:14.5px;"
                "color:#c9cfdb'>Đăng nhập bằng tài khoản NEO API của VPBankS, hoặc dùng ngay với tư cách khách.</div>",
                unsafe_allow_html=True)
            if st.button("Tiếp tục với tư cách khách", type="primary", width="stretch", key="dn_khach",
                         icon=":material/person:"):
                DN.vao_khach()
                st.rerun()
            st.markdown("<div style='text-align:center;color:#8a93a5;font-size:13px;margin:6px 0'>hoặc tài khoản "
                        "VPBankS</div>", unsafe_allow_html=True)
            with st.form("form_dang_nhap", clear_on_submit=True, border=False):
                u = st.text_input("Số lưu ký / tên đăng nhập", autocomplete="username")
                p = st.text_input("Mật khẩu", type="password", autocomplete="current-password",
                                  help="Chỉ dùng trong phiên này: không lưu mật khẩu, không ghi ra file hay nhật ký")
                ten = st.text_input("Tên hiển thị (tùy chọn)", placeholder="Ví dụ: Duy")
                ok = st.form_submit_button("Đăng nhập", width="stretch")
            if ok:
                with st.spinner("Đang kiểm tra với máy chủ đăng nhập của VPBankS..."):
                    thanh_cong, msg = DN.dang_nhap(u, p, ten)
                del p
                if thanh_cong:
                    st.rerun()
                else:
                    st.error(msg)
            st.page_link(KG.TRANG["trang_chu"], label="Về trang chủ (xem bảng giá, không cần đăng nhập)",
                         icon=":material/home:")
            st.markdown(GIAI_THICH, unsafe_allow_html=True)


def _da_dang_nhap(ctx, dn) -> None:
    khach = dn["nguon"] == "khach"
    with st.container(border=True):
        st.markdown(f"<div style='font-size:13px;color:#7aa7ff;font-weight:600;letter-spacing:.06em'>"
                    f"{'ĐANG DÙNG TƯ CÁCH KHÁCH' if khach else 'ĐĂNG NHẬP THÀNH CÔNG'}</div><h1 style='margin:6px 0 12px;"
                    f"font-size:28px'>Xin chào, {dn['ten']}.</h1>", unsafe_allow_html=True)
        if khach:
            dong = [("Tài khoản", "Tài khoản khách (tài khoản dùng một lần, mất dữ liệu khi đăng xuất)")]
        else:
            dong = [("Tài khoản", "Tài khoản đã đăng ký VPBankS" + (" (file .env trên máy này)" if dn["nguon"] == "env"
                                                                     else "")),
                    ("Số lưu ký", f"<span class='kl-mono'>{dn['an']}</span>"),
                    ("Mật khẩu", "Không lưu lại ở bất kỳ đâu (không ghi file, không giữ trong phiên đăng nhập)")]
        dong.append(("Bảng giá", f"Sử dụng nguồn dữ liệu từ {nguon_bang_gia(ctx)}"))
        st.markdown("<div style='display:grid;grid-template-columns:auto 1fr;gap:8px 18px;font-size:14.5px'>"
                    + "".join(f"<span style='color:#9aa3b4'>{a}</span><span>{b}</span>" for a, b in dong) + "</div>",
                    unsafe_allow_html=True)
        if khach:
            st.caption("Các dữ liệu về nhật ký luyện tập, hồ sơ hành vi, mã ghim... sẽ mất khi đăng xuất khỏi tài khoản "
                       "hoặc đóng hẳn trình duyệt. Hãy đăng nhập bằng tài khoản VPBankS để có trải nghiệm tốt nhất.")
        elif dn["nguon"] == "env":
            st.caption("Tài khoản đọc từ file .env trên máy này. Muốn đổi tên hiển thị, thêm dòng NEO_TEN_HIEN_THI=Tên "
                       "vào .env.")
        c = st.columns(2)
        with c[0]:
            st.page_link(KG.TRANG["trang_chu"], label="Vào trang chủ →")
        if c[1].button("Đăng xuất" + (" (xóa dữ liệu khách)" if khach else ""), key="dn_dx", width="stretch"):
            DN.dang_xuat()
            st.rerun()
