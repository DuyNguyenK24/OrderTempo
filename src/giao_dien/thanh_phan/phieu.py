"""
Thành phần dùng lại trên sàn mô phỏng: phiếu kiểm tra (radar + ước tính + chi tiết), biểu đồ giá có đánh dấu lệnh.

Giao diện không chứa công thức tài chính: phiếu do src/phan_tich/lenh/phieu.py lập, so sánh 4 cách đặt do du_bao.py.
"""

import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import cau_hinh as CH
from src.phan_tich.thi_truong import du_bao as DB
from src.phan_tich.mo_phong.dong_ho import NguonNgay

from src.giao_dien.thanh_phan import radar as RD
from src.giao_dien.thanh_phan.chung import ve_bieu_do, GIAM, MAU, NHAN_MAU, TANG, nhan, pct, so

MO_TA_R = {"R1": "Spread hiện tại so với mức bình thường của chính mã. Chênh 1 bước giá (thường gặp ở mã thanh khoản "
                 "cao) là nhỏ nhất có thể nên 0 điểm; chỉ tăng khi spread rộng hơn thường lệ.",
           "R2": "Độ sâu 3 bước giá phía đối ứng so với thường lệ của chính mã (lịch sử nhiều phiên, hoặc các phút đã qua "
                 "hôm nay); và lệnh của bạn chiếm bao nhiêu độ sâu đó (≥ 20% từ 75 điểm). Lấy mức cao hơn.",
           "R3": "Theo luật: LO chờ = 0, LO trong khoảng chênh lệch = 25, khớp ngay bước tốt nhất = 50, ăn sang nhiều "
                 "bước = 75, MTL ăn quá 3 bước = 100. Tăng khi bạn đặt lệnh khớp ngay.",
           "R4": "Dao động của giá giữa trong 5 phút qua so với thường lệ của chính mã. Trống trong 15 phút đầu ngày "
                 "khi chưa có lịch sử nhiều phiên.",
           "R5": "Theo luật: cách trần (mua) / sàn (bán) từ nửa biên độ (~3,5%) trở lên = 0, càng sát càng cao, còn ≤ 3 "
                 "bước giá = 90, phía đối ứng đã trắng = 100.",
           "R6": "Theo luật: ATO/ATC (không hủy được) = 75; 15 phút đầu phiên liên tục = 50; LO chờ khi còn ≤ 5 phút đến "
                 "nghỉ = 75; khung giờ thanh khoản kém nhất theo dự báo. Ngoài các lúc đó = 0."}


def to_mau(p: dict, nguong: tuple | list | None) -> dict:
    """Tô lại màu trục theo ngưỡng cảnh báo của lần mô phỏng (Điều chỉnh > Ngưỡng cảnh báo trên radar)."""
    if not nguong or not p.get("truc"):
        return p
    vang, do = nguong
    for t in p["truc"]:
        d = t.get("diem")
        t["mau"] = "xam" if d is None else "do" if d >= do else "vang" if d >= vang else "xanh"
    return p


def mau_diem_fn(nguong):
    vang, do = nguong or (75, 90)
    return lambda d: MAU["xam"] if d is None else MAU["do"] if d >= do else MAU["vang"] if d >= vang else MAU["xanh"]


def hien_phieu(p: dict, key: str, conn_th=None, nguon: NguonNgay | None = None, nguong=None,
               day_du: bool = True, gon: bool = False) -> None:
    """`gon=True`: bản gọn cạnh khung đặt lệnh (radar nhỏ, ước tính một dòng, chi tiết thu vào mục mở rộng)."""
    loi = [x for x in p["loi"] if x["ma"].startswith("L")]
    canh = [x for x in p["loi"] if x["ma"].startswith("C")]
    for x in loi:
        st.error(f"**{x['ma']}** · {x['thong_diep']}" + (f"  \n{'; '.join(v if isinstance(v, str) else 'Gợi ý: ' + so(v) for v in x['goi_y'])}"
                                                            if x.get("goi_y") else ""))
    for x in canh:
        st.warning(f"**{x['ma']}** · {x['thong_diep']}")
    if not p["hop_le"] or not p["truc"]:
        if p.get("tom_tat") and p["hop_le"]:
            st.info(p["tom_tat"])
        return
    if day_du:
        vang, do = nguong or (75, 90)
        RD.ve([{"ten": t["ten_hien_thi"], "diem": t.get("diem"),
                "mota": MO_TA_R.get(t["ma"], "") + (f" Hiện: {t['phu']}." if t.get("phu") else "")} for t in p["truc"]],
              RD.nac_phieu(vang, do), key=f"radar_{key}", cao=240 if gon else 300, mau_diem=mau_diem_fn(nguong),
              chu_thich=False)
        canh_truc = [t for t in p["truc"] if t["mau"] in ("vang", "do")]
        if gon and canh_truc:       # bảng gọn kiểu bảng điện: chấm màu · tên trục · điểm · mức
            diem = lambda t: "" if t.get("diem") is None else f"{t['diem']:.0f}"  # noqa: E731
            st.markdown("<div class='kl-pk-truc'>" + "".join(
                f"<div><i style='background:{MAU[t['mau']]}'></i><span>{t['ten_hien_thi']}</span>"
                f"<b class='kl-mono'>{diem(t)}</b><em style='color:{MAU[t['mau']]}'>{NHAN_MAU[t['mau']]}</em></div>"
                for t in canh_truc) + "</div>", unsafe_allow_html=True)
        elif canh_truc:
            st.markdown(" ".join(nhan(f"{t['ten_hien_thi']}: {NHAN_MAU[t['mau']]}", t["mau"]) for t in canh_truc),
                        unsafe_allow_html=True)
    st.markdown(f"<div style='font-size:{13 if gon else 14.5}px;line-height:1.6;margin:6px 0;color:#c9cfdb'>"
                f"{p['tom_tat']}</div>", unsafe_allow_html=True)
    _dong_thoat(p.get("thoat"), gon)
    uoc = p["uoc_tinh"] or {}
    cd = uoc.get("chu_dong")
    if gon and cd and cd.get("kl_khop"):
        cp = cd.get("chi_phi_pct")
        o = [("Khớp ngay ≈", f"{so(cd['kl_khop'])} cp"), ("Giá khớp TB", f"{so(cd['gia_tb'])} đ")]
        o += [("Chi phí khớp", pct(cp))] if cp is not None and cp == cp else []
        o += [("Phí + thuế", f"{so((uoc.get('phi') or 0) + (uoc.get('thue') or 0))} đ")]
        st.markdown("<div class='kl-dk-tt hai'>" + "".join(f"<div><span>{a}</span><b class='kl-mono'>{b}</b></div>"
                                                       for a, b in o) + "</div>", unsafe_allow_html=True)
    elif cd and cd.get("kl_khop"):
        o = [("Khớp ngay (ước tính)", so(cd["kl_khop"])), ("Giá bình quân", so(cd["gia_tb"])),
             ("Chi phí khớp so với giá giữa", f"{pct(cd.get('chi_phi_pct'))} · {so(cd.get('chi_phi_dong'))} đ"),
             ("Phí + thuế", f"{so((uoc.get('phi') or 0) + (uoc.get('thue') or 0))} đ")]
        st.markdown("<div class='kl-luoi' style='grid-template-columns:repeat(2,minmax(0,1fr))'>" + "".join(
            f"<div class='kl-the' style='padding:8px 10px'><span class='kl-the-ten'>{a}</span><b class='kl-mono' "
            f"style='font-size:15px'>{b}</b></div>" for a, b in o) + "</div>", unsafe_allow_html=True)
        if cd.get("con_lai"):
            st.caption(f"Còn {so(cd['con_lai'])} cổ phiếu chưa khớp ngay: {cd.get('sau_do')}.")
        if cd.get("lenh_lon"):
            st.caption("Lệnh lớn so với khối lượng ở bước giá tốt nhất: mô phỏng có thể đánh giá thấp chi phí.")
    cho = uoc.get("cho")
    if cho and cho.get("xac_suat"):
        xs = cho["xac_suat"]
        st.markdown("Xác suất khớp đủ (mô hình khớp thận trọng): " +
                    " · ".join(f"{h} phút **{pct((v or 0) * 100, 0)}**" for h, v in xs.items()))
    if gon:     # cạnh khung đặt lệnh (cột hẹp): mở hộp rộng để các bảng nằm ngang, khỏi bị cắt cột
        if st.button("Xem chi tiết phiếu kiểm tra", key=f"ct_{key}", width="stretch", icon=":material/table_chart:",
                     help="Điểm từng trục so với mức bình thường, xác suất khớp, và chi phí nếu đặt lệnh này theo cách "
                          "khác"):
            _hop_chi_tiet(p, key, conn_th, nguon, cho)
    else:
        with st.expander("Chi tiết phiếu kiểm tra"):
            _chi_tiet(p, key, conn_th, nguon, cho)


def _dong_thoat(t: dict | None, gon: bool) -> None:
    """Số phiên cần để thoát hết khối lượng này nếu chỉ chiếm một phần nhỏ thanh khoản mỗi phiên."""
    if not t:
        return
    if t.get("so_phien") is None:
        st.caption("Thoát vị thế: chưa đủ 20 phiên lịch sử của mã này để ước tính.")
        return
    n, (vua, lau) = t["so_phien"], CH.tham_so("phieu", "thoat_nguong_phien")
    mau = MAU["xanh"] if n <= vua else MAU["vang"] if n <= lau else MAU["do"]
    chu = "dưới 1 phiên" if n < 1 else f"≈ {n:.1f} phiên".replace(".", ",")
    st.markdown(f"<div style='font-size:{12.5 if gon else 13.5}px;color:#9aa3b4;margin:2px 0 6px'>Thoát hết khối lượng "
                f"này: <b style='color:{mau}'>{chu}</b> · lệnh = {pct(t['pct_tb20'])} KL khớp bình quân 20 phiên "
                f"({so(t['kl_tb20'])} cp), giả định mỗi phiên chỉ chiếm {t['ty_le_pct']:.0f}% KL khớp</div>",
                unsafe_allow_html=True)


def _chi_tiet(p: dict, key: str, conn_th, nguon, cho) -> None:
    """Bảng trục (hạng M1/M2/M3), xác suất khớp theo khoảng cách giá, so sánh 4 cách đặt lệnh (C2)."""
    bang = []
    for t in p["truc"]:
        h = t.get("hang") or {}
        f = lambda m: (f"{h[m][0]:.0f} (n={h[m][1]})" if m in h else "—")  # noqa: E731
        bang.append({"Trục": t["ten_hien_thi"], "Giá trị": so(t["gia_tri"], 3 if t.get("don_vi") == "%" else 0),
                     "Đơn vị": t.get("don_vi", ""), "Hạng M1": f("M1"), "Hạng M2": f("M2"), "Hạng M3": f("M3"),
                     "Điểm": so(t["diem"]), "Mốc dùng": t.get("moc_dung") or "—",
                     "Ghi chú": "; ".join(x for x in (t.get("phu"), t.get("ghi_chu")) if x)})
    st.dataframe(pd.DataFrame(bang), hide_index=True, width="stretch")
    st.caption("Điểm 0 là thuận lợi, 100 là bất lợi cho người đặt lệnh. M1: cùng mã, cùng khung giờ, các phiên ĐẠT trước; M2: các phút "
               "đã qua hôm nay; M3: các mã khác cùng lúc. Không có điểm tổng.")
    if cho and cho.get("bang"):
        st.markdown("**Xác suất khớp đủ theo khoảng cách giá (k bước giá lùi so với giá tốt nhất cùng phía)**")
        b = pd.DataFrame(cho["bang"])
        hien = pd.DataFrame({"k (bước giá lùi)": b["k"]})
        for c in [c for c in b.columns if c.startswith("p_")]:
            hien[c.replace("p_", "") + " phút"] = [pct(v * 100, 0) if v == v else "—" for v in b[c]]
        st.dataframe(hien, hide_index=True)
        st.caption(f"Nguồn: {cho['nguon']}.")
    if conn_th is not None and nguon is not None and p.get("khung"):
        st.caption("Chi phí nếu đặt cùng lệnh này theo cách khác: MTL ngay · LO ở giá đối ứng tốt nhất · LO chờ ở giá tốt nhất cùng phía, hết giờ chuyển MTL · chia nhỏ MTL.")
        if st.button("Ước tính chi phí các cách đặt khác", key=f"c2_{key}", icon=":material/calculate:",
                     help="Mô phỏng từng cách tại những thời điểm quá khứ có điều kiện tương tự. Mất vài giây."):
            with st.spinner("Đang mô phỏng..."):
                gia_tri = p["kl"] * (p.get("gia") or p.get("gia_quyet_dinh") or 0)
                bang = DB.so_sanh_cach_dat(conn_th, p["symbol"], p["chieu"], gia_tri, nguon.ngay, p["khung"],
                                           p.get("spread_pct"), nguon.thu_muc)
            mh = DB.mo_hinh_moi_nhat(conn_th, "C2", chi_thang=False)
            if bang is None:
                st.info("Chưa đủ thời điểm tương tự trong lịch sử để so sánh.")
            else:
                bang = bang.rename(columns={"ten": "Cách đặt", "trung_vi_pct": "Chi phí trung vị %",
                                            "p10_pct": "P10 %", "p90_pct": "P90 %",
                                            "ty_le_khop_du": "Tỷ lệ khớp đủ", "phut_tv": "Phút khớp (trung vị)",
                                            "so_thoi_diem": "Số thời điểm"})
                st.dataframe(bang.drop(columns=["cach", "khop_lenh_pct", "co_hoi_pct"], errors="ignore"),
                             hide_index=True, width="stretch")
                if not (mh and mh["thang_moc"]):
                    st.caption("Ước tính đơn giản: kiểm chứng ngoài mẫu chưa đạt tiêu chí độ phủ 70–90%.")


@st.dialog("Chi tiết phiếu kiểm tra", width="large")
def _hop_chi_tiet(p: dict, key: str, conn_th, nguon, cho) -> None:
    _chi_tiet(p, key, conn_th, nguon, cho)


def bieu_do_gia(nguon: NguonNgay, symbol: str, den_ms: int, diem_dat: list | None = None, tu_ms: int | None = None,
                key: str = "gia", cao: int = 300) -> None:
    from src.giao_dien.thanh_phan import bieu_do as BD
    BD.gia_ma(nguon, symbol, den_ms, diem_dat, tu_ms, key, cao)


def mau_phieu(phieu_json) -> str:
    """Màu xấu nhất trên phiếu lúc đặt: 'do' / 'vang' / 'xanh' / 'xam'."""
    import json
    try:
        p = json.loads(phieu_json) if isinstance(phieu_json, str) else (phieu_json or {})
    except ValueError:
        return "xam"
    m = [t.get("mau") for t in p.get("truc") or []]
    return "do" if "do" in m else "vang" if "vang" in m else "xanh" if m else "xam"


def _nan(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


# ---------------------------------------------------------------- bối cảnh lịch sử dưới phiếu (SSI)
@st.cache_data(show_spinner=False, ttl=900, max_entries=256)
def _cham(symbol: str, ngay: str, hhmm: str, chieu: str, gia: float, gia_hien: float) -> dict:
    from src.phan_tich.thi_truong import boi_canh as BC
    return BC.xac_suat_cham(symbol, ngay, hhmm, chieu, gia, gia_hien)


def boi_canh_lenh(yd, nguon: NguonNgay, bay_gio: int, anh) -> None:
    """Hai dòng bối cảnh dưới phiếu kiểm tra, từ lịch sử SSI của chính mã:
    khả năng giá chạm mức LO trong 15/30/60 phút, và khối lượng/biến động so với cùng giờ các phiên trước."""
    from src.du_lieu import lich_su as LS
    from src.phan_tich.thi_truong import boi_canh as BC
    if not LS.co_lich_su() or anh is None or not yd.kl:
        return
    ngay, hhmm = nguon.ngay.isoformat(), BC.hhmm_cua(bay_gio)
    dong = []
    mua = yd.chieu == "MUA"
    if yd.loai == "LO" and yd.gia:
        doi_ung = anh.get("ask_price1") if mua else anh.get("bid_price1")
        gia_hien = doi_ung if doi_ung and doi_ung == doi_ung else anh.get("last_price")
        if gia_hien and gia_hien == gia_hien:
            kq = _cham(yd.symbol, ngay, hhmm, yd.chieu, float(yd.gia), float(gia_hien))
            if kq.get("co_du_lieu"):
                dong.append(BC.cau_cham(kq, yd.chieu))
    bt = BC.bat_thuong(yd.symbol, ngay, hhmm, anh.get("total_vol"),
                       BC.bien_dong_30p(nguon.anh(yd.symbol, bay_gio), bay_gio))
    if bt.get("cau"):
        dong.append(bt["cau"])
    if not dong:
        return
    # thu gọn: radar "Đánh giá lệnh" ngay dưới nút Đặt, không bị đẩy khuất
    with st.expander(f"Bối cảnh lịch sử · {len(dong)} ghi chú"):
        st.markdown("".join(f"<div class='kl-nx'><i style='background:#3987e5'></i><span>{x}</span></div>" for x in dong),
                    unsafe_allow_html=True)
