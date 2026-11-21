"""ĐĂNG NHẬP: tài khoản VPBankS (NEO API) hoặc KHÁCH. Mật khẩu không bao giờ hiển thị lại, không lưu, không ghi ra file.

Bảng giá trực tiếp không cần đăng nhập (bộ thu thập tự chạy, không có NEO thì lấy từ SSI). Đăng nhập để dùng các mục
khác và lưu nhật ký luyện tập: tài khoản VPBankS giữ lâu dài; khách giữ trên trình duyệt này đến khi đăng xuất.
"""

import streamlit as st

from src.giao_dien.thanh_phan import dang_nhap_neo as DN
from src.giao_dien.thanh_phan import khung as KG

GIAI_THICH = ("Bảng giá trực tiếp lấy từ SSI FastConnect (hoặc NEO API nếu máy có tài khoản), không cần đăng nhập. "
              "Đăng nhập để dùng sàn mô phỏng, xem lại, thị trường chuyên sâu, hồ sơ và lưu nhật ký luyện tập. "
              "Tài khoản VPBankS: nhật ký gắn với tài khoản, giữ lâu dài. Khách: không cần tài khoản, đầy đủ tính năng, "
              "bấm F5 vẫn giữ tiến trình; đăng xuất hoặc đóng hẳn trình duyệt là toàn bộ dữ liệu khách bị xóa.")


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
            st.markdown(f"<p class='kl-chu-y' style='margin-top:10px'>{GIAI_THICH}</p><p class='kl-chu-y'>Mật khẩu không "
                        "bao giờ hiển thị trên màn hình, không lưu, không gửi đi đâu ngoài máy chủ đăng nhập của "
                        "VPBankS. Hệ thống chỉ đọc dữ liệu, không đặt lệnh thật.</p>", unsafe_allow_html=True)


def _da_dang_nhap(ctx, dn) -> None:
    khach = dn["nguon"] == "khach"
    with st.container(border=True):
        st.markdown(f"<div style='font-size:13px;color:#7aa7ff;font-weight:600;letter-spacing:.06em'>"
                    f"{'ĐANG DÙNG TƯ CÁCH KHÁCH' if khach else 'ĐĂNG NHẬP THÀNH CÔNG'}</div><h1 style='margin:6px 0 12px;"
                    f"font-size:28px'>Xin chào, {dn['ten']}.</h1>", unsafe_allow_html=True)
        dong = [("Tài khoản", dn["mo_ta"])]
        if not khach:
            dong += [("Số lưu ký", f"<span class='kl-mono'>{dn['an']}</span>"),
                     ("Mật khẩu", "Không lưu và không hiển thị")]
        dong.append(("Bảng giá", "Trực tiếp" if ctx.che_do == "TRUC_TIEP" else
                     "Ngoài giờ giao dịch: hiển thị phiên gần nhất"))
        st.markdown("<div style='display:grid;grid-template-columns:auto 1fr;gap:8px 18px;font-size:14.5px'>"
                    + "".join(f"<span style='color:#9aa3b4'>{a}</span><span>{b}</span>" for a, b in dong) + "</div>",
                    unsafe_allow_html=True)
        if khach:
            st.caption("Nhật ký luyện tập, hồ sơ hành vi, mã ghim lưu trên máy chủ giao diện theo mã khách của trình duyệt "
                       "này: bấm F5 vẫn còn; đăng xuất hoặc đóng hẳn trình duyệt là mất.")
        elif dn["nguon"] == "env":
            st.caption("Tài khoản đọc từ file .env trên máy này. Muốn đổi tên hiển thị, thêm dòng NEO_TEN_HIEN_THI=Tên "
                       "vào .env.")
        c = st.columns(2)
        with c[0]:
            st.page_link(KG.TRANG["trang_chu"], label="Vào trang chủ →")
        if c[1].button("Đăng xuất" + (" (xóa dữ liệu khách)" if khach else ""), key="dn_dx", width="stretch"):
            DN.dang_xuat()
            st.rerun()
