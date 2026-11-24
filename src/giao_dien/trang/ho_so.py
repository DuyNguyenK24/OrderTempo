"""HỒ SƠ CỦA TÔI: thông tin người dùng (không bao giờ hiện mật khẩu), radar hồ sơ hành vi đặt lệnh + kết luận, mặc định."""

import io
import tempfile
import zipfile
from pathlib import Path

import streamlit as st

from src.phan_tich.huan_luyen import tien_trien as TT

from src.giao_dien.thanh_phan import dang_nhap_neo as DN
from src.giao_dien.thanh_phan import khung as KG
from src.giao_dien.thanh_phan import radar as RD
from src.giao_dien.thanh_phan.chung import la_khach, luoi_the, nhat_ky, pct, so, the, tien, xoa_bo_nho_dem
from src.giao_dien.trang.san_mo_phong import TEN_NGUONG, chon_pham_vi, mac_dinh


def hien(ctx, dn) -> None:
    nk = nhat_ky()
    bang = TT.bang_buoi(nk)
    xong = bang[bang["ket_thuc_ms"].notna()] if len(bang) else bang
    so_lenh = int(xong["so_lenh"].sum()) if len(xong) else 0
    ten = dn["ten"] if dn else "Khách"
    tu_ngay = f" · dùng từ {xong['ngay_tap'].min()[8:10]}/{xong['ngay_tap'].min()[5:7]}/{xong['ngay_tap'].min()[:4]}" \
        if len(xong) else ""
    khach = dn is None or la_khach()
    tai_khoan = ("Tài khoản khách (dùng một lần, mất dữ liệu khi đăng xuất)" if khach else
                 "Tài khoản đã đăng ký VPBankS" + (" (file .env trên máy này)" if dn.get("nguon") == "env" else ""))
    tt = KG.trang_thai_du_lieu()
    ket_noi = f"<span style='color:{KG.MAU_MUC[tt.muc]}' title='{tt.giai_thich}'>{tt.nhan}</span>"
    if DN.thu_thap_dang_chay():
        ket_noi += " · bộ thu thập đang chạy"
    st.markdown(
        f"<div class='kl-panel' style='display:flex;flex-wrap:wrap;gap:20px;align-items:center'>"
        f"<span style='width:72px;height:72px;border-radius:50%;background:#1c2c4d;display:flex;align-items:center;"
        f"justify-content:center;font-size:30px;font-weight:700;color:#cfe0ff'>{ten[0].upper() if ten[:1].isalpha() else '◉'}</span>"
        f"<div style='flex:1 1 280px'><h1 style='margin:0;font-size:26px'>{ten}</h1><span style='font-size:14px;"
        f"color:#9aa3b4'>{len(xong)} lần tập · {so_lenh} lệnh ảo{tu_ngay}</span></div>"
        f"<div style='flex:1 1 420px;display:grid;grid-template-columns:max-content minmax(0,1fr);gap:8px 24px;"
        f"font-size:14px;align-items:baseline'>"
        + ("" if khach else f"<span style='color:#9aa3b4'>Số lưu ký</span><span class='kl-mono'>{dn['an']}</span>")
        + f"<span style='color:#9aa3b4'>Tài khoản</span><span>{tai_khoan}</span>"
        f"<span style='color:#9aa3b4'>Bảng giá</span><span>{ket_noi}</span></div></div>",
        unsafe_allow_html=True)

    kv = TT.khau_vi(nk, chon_pham_vi(xong, "hs_pham_vi") if len(xong) else xong)
    c1, c2 = st.columns([1, 1.15], gap="large")
    with c1:
        KG.tieu_de("Hồ sơ hành vi đặt lệnh", "Rê chuột lên trục để xem điểm và ý nghĩa từng mức")
        if kv["truc"] and kv.get("it_du_lieu"):
            st.markdown(f"<div class='kl-goi-y'>ⓘ Mới có {kv['so_buoi']} lần tập ({kv['so_lenh']} lệnh) nên hồ sơ "
                        "rủi ro dưới đây còn mang tính tham khảo. Từ 3 lần tập trở lên, kết quả sẽ đáng tin hơn.</div>",
                        unsafe_allow_html=True)
        if kv["truc"]:
            RD.ve([{"ten": t, "diem": kv["truc"].get(k), "mota": m} for k, t, m in TT.TRUC_KV], TT.NAC_KV, key="hs_kv",
                  so_sanh=[kv["truc_dau"].get(k) for k, _, _ in TT.TRUC_KV] if kv["truc_dau"] else None,
                  nhan_chinh="Hiện tại", nhan_so_sanh="Khi mới dùng", cao=420)
            RD.cach_tinh([(k, t) for k, t, _ in TT.TRUC_KV], kv.get("can_cu"), "kv")
        else:
            st.info(kv["ket_luan"])
            if len(xong):      # chưa có lệnh: cột phải trống -> để đường dẫn ngay dưới thông báo, không lơ lửng bên phải
                st.page_link(KG.TRANG["san"], label="Xem nhật ký huấn luyện đầy đủ", icon=":material/arrow_forward:",
                             query_params={"the": "tong-quan-thoi-quen"})
    with c2:
        if kv["truc"]:
            st.markdown(f"<div class='kl-ket-luan' style='margin-top:18px'><div class='nhan'>KẾT LUẬN</div>"
                        f"<div style='font-size:26px;font-weight:700;margin-top:4px'>Rủi ro thực hiện {kv['muc'].lower()}, nghiêng về "
                        f"{kv['nghieng']}</div><p>{kv['ket_luan']}</p><p style='font-size:12.5px;color:#9aa3b4'>Đây là "
                        f"hồ sơ hành vi trong <b>cách đặt lệnh</b>, rút ra từ các lần tập; không đo khẩu vị rủi ro đầu tư, không "
                        f"đánh giá việc chọn cổ phiếu. Mức chung là trung bình 7 trục khác đơn vị nên chỉ để định hướng; "
                        f"điểm cao là phong cách, không tự động là lỗi.</p></div>", unsafe_allow_html=True)
            cs = kv["chi_so"]
            tg = cs.get("thoi_gian_khop_lo_giay")
            st.markdown(luoi_the([
                the("Chi phí thực hiện TV", pct(cs.get("chi_phi_tv")),
                    f"{pct(cs['chi_phi_tv_dau'])} lúc mới dùng" if cs.get("chi_phi_tv_dau") is not None else "", nho=True),
                the("Tỷ lệ lệnh chủ động", pct(cs.get("ty_le_chu_dong"), 0),
                    f"{pct(cs['ty_le_chu_dong_dau'], 0)} lúc mới dùng" if cs.get("ty_le_chu_dong_dau") is not None
                    else "", nho=True),
                the("Thời gian khớp TV (LO)", "—" if tg is None else (f"{int(tg // 60)} phút {int(tg % 60)} giây"
                                                                        if tg >= 60 else f"{int(tg)} giây"),
                    "lệnh chờ khớp đủ", nho=True)], rong=200), unsafe_allow_html=True)
        if len(xong) and kv["truc"]:      # nằm dưới các thẻ chỉ số của cột phải
            st.page_link(KG.TRANG["san"], label="Xem nhật ký huấn luyện đầy đủ", icon=":material/arrow_forward:",
                         query_params={"the": "tong-quan-thoi-quen"})

    md = mac_dinh(nk)
    c = st.columns(3, gap="medium")
    with c[0]:
        with st.container(border=True, height="stretch"):
            st.markdown("**Điều chỉnh mặc định**")
            st.markdown(f"<span style='font-size:14px;color:#c9cfdb;line-height:1.7'>Phí giao dịch {so(md['phi'], 3)}%/chiều"
                        f" · vốn ảo {tien(md['von'])} · kịch bản khớp {'thận trọng' if md['kich_ban'] == 'TT' else 'lạc quan'}"
                        f" · cảnh báo {TEN_NGUONG.get(md['nguong'], '').lower()}</span>", unsafe_allow_html=True)
            if st.button("Sửa trong Điều chỉnh", key="hs_dc"):
                st.session_state["mo_san"] = {"dieu_chinh": True}
                KG.di("san")
    with c[1]:
        with st.container(border=True, height="stretch"):
            st.markdown("**Dữ liệu của bạn**")
            from src.du_lieu import ket_nhat_ky as KET
            noi = ("Nhật ký lệnh ảo được cất trong két mã hóa riêng của tài khoản này: đăng nhập ở máy nào cũng có, "
                   "người khác không đọc được." if KET.bat() and not la_khach() else "Nhật ký lệnh ảo chỉ lưu trên máy này.")
            st.markdown(f"<span style='font-size:14px;color:#c9cfdb;line-height:1.7'>{noi} "
                        "Có thể xuất ra CSV để mở bằng Excel.</span>", unsafe_allow_html=True)
            st.download_button("Xuất nhật ký (.zip CSV)", data=_zip_csv(nk), file_name="nhat_ky_lenh_ao.zip",
                               mime="application/zip", key="hs_xuat")
            with st.popover("Xóa nhật ký"):
                st.markdown("Xóa **toàn bộ** lần mô phỏng, lệnh ảo và phiếu kiểm tra trên máy này. Không hoàn tác được.")
                if st.button("Xóa vĩnh viễn", type="primary", key="hs_xoa"):
                    if st.session_state.get("san"):
                        st.warning("Đang có sàn mô phỏng mở: hãy kết thúc trước.")
                    else:
                        nk.xoa_tat_ca()
                        from src.giao_dien.trang.san_mo_phong import _KQ_BUOI
                        for k in [k for k in _KQ_BUOI if k[0] == str(nk.path)]:
                            _KQ_BUOI.pop(k, None)
                        st.session_state.pop("xem_buoi", None)
                        xoa_bo_nho_dem()
                        st.toast("Đã xóa nhật ký.")
                        st.rerun()
    with c[2]:
        with st.container(border=True, height="stretch"):
            st.markdown("**Tài khoản**")
            st.markdown("<span style='font-size:14px;color:#c9cfdb;line-height:1.7'>"
                        + ("Tài khoản khách: đăng xuất là xóa toàn bộ nhật ký, hồ sơ hành vi, mã ghim của khách."
                           if dn and dn["nguon"] == "khach" else
                           "Đăng xuất chỉ xóa phiên đăng nhập trong ứng dụng; file .env trên máy không bị sửa.")
                        + "</span>", unsafe_allow_html=True)
            if dn:
                if st.button("Đăng xuất", key="hs_dx"):
                    DN.dang_xuat()
                    st.rerun()
            else:
                st.page_link(KG.TRANG["dang_nhap"], label="Đăng nhập", icon=":material/login:")


def _zip_csv(nk) -> bytes:
    buf = io.BytesIO()
    with tempfile.TemporaryDirectory() as td:
        files = nk.xuat_csv(Path(td))
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for f in files:
                z.write(f, f.name)
    return buf.getvalue()
