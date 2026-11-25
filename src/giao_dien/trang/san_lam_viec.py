"""
Màn hình ĐANG GIAO DỊCH trên sàn mô phỏng (bố cục kiểu bảng điện công ty chứng khoán):
  thanh sàn ảo -> dải VN-Index/VN30/tài khoản ảo -> bảng giá 3 bước giá -> [đặt lệnh | độ sâu + phiếu kiểm tra |
  Sổ lệnh thường / Sổ lệnh điều kiện / Danh mục / Tài sản]. Bấm vào mã trên bảng giá: hộp chi tiết mã. Mọi lệnh là lệnh ẢO: chỉ ghi vào nhật ký trên máy, không gửi đến sàn, không dùng tiền thật.

  Phiên đã qua:      đồng hồ tua 1×/2×/3×/5×, tạm dừng được, chỉ tiến (không tua lùi, không nhìn trước dữ liệu).
  Thời điểm hiện tại: đồng hồ = giờ thật, dữ liệu trực tiếp từ bộ thu thập.
  Nhiều phiên:       "Sang phiên kế tiếp" đóng phiên này và mở phiên giao dịch sau, giữ tiền mặt và cổ phiếu (T+2).
  Lệnh điều kiện:    dừng lỗ, chốt lời, OCO, trailing stop cho cổ phiếu đang nắm; tự sinh lệnh bán ảo khi giá chạm.
"""

from datetime import date, time, timedelta

import pandas as pd
import streamlit as st

from src import cau_hinh as CH
from src.luat import hose as H
from src.phan_tich.mo_phong import danh_muc as DM
from src.phan_tich.mo_phong import rui_ro as RR
from src.phan_tich.mo_phong import dong_ho as DH
from src.phan_tich.lenh import lenh_ao as LA
from src.phan_tich.mo_phong import san_ao as SA
from src.phan_tich.lenh import lenh_dieu_kien as LD
from src.phan_tich.lenh.phieu import lap_phieu
from src.phan_tich.huan_luyen import tien_trien as TT
from src.phan_tich.mo_phong import lenh_dk as LDK
from src.phan_tich.thi_truong import boi_canh as BC
from src.du_lieu import phien_ssi as PS

from src.giao_dien.thanh_phan import bang_gia as BG
from src.giao_dien.thanh_phan import bieu_do as BD
from src.giao_dien.thanh_phan import ho_so_ma as HSM
from src.giao_dien.thanh_phan import khung as KG
from src.giao_dien.thanh_phan import phieu as TP
from src.giao_dien.thanh_phan import the_ma as TM
from src.giao_dien.thanh_phan.chung import cho, chon_mot, moc_the, CHU, GIAM, MAU, SAN, TANG, TC, TRAN, TRANG_THAI_VN, conn_th, gia_k, gio, mau_gia, nguon_ngay, nhat_ky, pct, so, tien

KL_NHANH = [100, 500, 1000, 5000, 10000]


# ---------------------------------------------------------------- mở / đóng
def bat_dau(nk, cau_hinh: dict) -> None:
    """cau_hinh: kieu, ngay, bat_dau_ms, von, phi, co_cp, do_tre, kich_ban, nguong, hien_phieu, hoi_dong, symbol;
    phiên nối tiếp thêm chuoi_id, dau (tiền + cổ phiếu mang sang)."""
    buoi = SA.mo_san(nk, cau_hinh["kieu"], cau_hinh["ngay"], cau_hinh["bat_dau_ms"], cau_hinh["von"],
                     cau_hinh["phi"], cau_hinh["co_cp"], cau_hinh["do_tre"], cau_hinh["kich_ban"], cau_hinh["nguong"],
                     cau_hinh.get("chuoi_id"), cau_hinh.get("dau"))
    dh = None
    if cau_hinh["kieu"] == SA.QUA_KHU:
        dh = DH.DongHoPhatLai(cau_hinh["ngay"], cau_hinh["bat_dau_ms"])
        dh.chay()
    st.session_state["san"] = {**cau_hinh, "buoi": buoi, "chuoi": cau_hinh.get("chuoi_id") or buoi, "dh": dh,
                               "chon": cau_hinh.get("symbol"), "toc_max": 1.0}
    st.session_state.pop("mo_san", None)


def sang_phien_ke(nk, buoi_id: int) -> date | None:
    """Đóng phiên `buoi_id` (nếu còn mở) và mở phiên giao dịch kế tiếp, giữ tiền mặt và cổ phiếu (lô mua hôm nay
    về tài khoản 13:00 phiên T+2). Lệnh điều kiện còn hiệu lực đi theo cả chuỗi. Trả ngày phiên mới hoặc None."""
    b = nk.buoi(buoi_id)
    if b is None or b["kieu"] != SA.QUA_KHU:
        return None
    ngay = date.fromisoformat(b["ngay_du_lieu"])
    ke = SA.phien_ke_tiep(ngay)
    if ke is None:
        return None
    san = st.session_state.get("san")
    if san and san.get("buoi") == buoi_id:
        ket_thuc("hết phiên, sang phiên kế tiếp", den_ms=chay_het_phien(san, nk))
    l = nk.ds_lenh(buoi_tap_id=buoi_id)
    if len(l):          # báo lại lệnh của phiên vừa chạy hết (hiện ở phiên mới)
        khop = int((l["kl_khop_tt"].fillna(0) > 0).sum())
        st.session_state["_bao_phien"] = (f"Phiên {ngay:%d/%m} đã chạy hết: {khop}/{len(l)} lệnh có khớp"
                                          + (f", {len(l) - khop} lệnh không khớp (hết hiệu lực cuối phiên)"
                                             if khop < len(l) else "") + ".")
    b = nk.buoi(buoi_id)
    den = int(b.get("ket_thuc_ms") or b.get("dong_ho_ms") or b["bat_dau_ms"])

    def gia_cuoi(sym):
        a = nguon_ngay(ngay).anh_cuoi(sym, den)
        return None if a is None else a.get("last_price")
    tk = TT.ket_qua_ao(nk, b, gia_cuoi)
    ve = DH.ms_luc(date.fromisoformat(LD.ts_ban_duoc(f"{ngay.isoformat()} 10:00")[:10]), time(13, 0))
    dau = DM.dau_ke_tiep(tk, ve)
    PS.dam_bao(ke)
    from src.giao_dien.trang.san_mo_phong import mac_dinh
    md = mac_dinh(nk)
    bat_dau(nk, {"kieu": SA.QUA_KHU, "ngay": ke, "bat_dau_ms": DH.ms_luc(ke, time(9, 0)), "von": tk.tien,
                 "phi": float(b.get("phi_pct") or md["phi"]), "co_cp": 0, "do_tre": int(b.get("do_tre") or 0),
                 "kich_ban": b.get("kich_ban") or "TT",
                 "nguong": tuple(b["nguong"] or CH.tham_so("mo_phong", "nguong_radar")["mac_dinh"]),
                 "hien_phieu": md["hien_phieu"], "hoi_dong": md["hoi_dong"], "symbol": None,
                 "chuoi_id": b["chuoi_id"], "dau": dau})
    return ke


def sang_phien(nk, buoi_id: int, dich: date) -> date | None:
    """Đi thẳng tới phiên `dich` trong cùng lần tập: lần lượt chốt từng phiên ở giữa (chạy hết phiên để lệnh điều kiện,
    T+2 vẫn đúng như bấm "Sang phiên kế tiếp" từng lần). Trả ngày phiên cuối cùng mở được."""
    ngay = None
    while True:
        moi = sang_phien_ke(nk, buoi_id)
        if moi is None:
            return ngay
        ngay, buoi_id = moi, st.session_state["san"]["buoi"]
        if moi >= dich:
            return ngay


def cac_phien_sau(ngay: date) -> list[date]:
    return [d for d in SA.cac_phien() if d > ngay]


def bay_gio_san(san: dict, nguon) -> int:
    if san.get("dh") is not None:
        return san["dh"].bay_gio_ms()
    nguon.lam_moi()
    _, moi = nguon.ts_dau_cuoi()
    return min(DH.ms(DH.bay_gio_thuc()), moi or 0)


def tai_khoan(san: dict, nguon, lenh: pd.DataFrame, bay_gio: int, d: pd.DataFrame | None = None) -> DM.TaiKhoan:
    """Tài khoản ảo của phiên đang mở tại giờ sàn ảo `bay_gio` (giá hiện tại theo ảnh chụp mới nhất)."""
    gia_hien = dict(zip(d["symbol"], d["last_price"])) if d is not None and len(d) else {}
    dau = san.get("dau")
    can = set(lenh["symbol"]) | ({san["chon"]} if san.get("chon") else set()) \
        | {x["symbol"] for x in (dau or {}).get("vi_tri", [])}
    for s in can - set(gia_hien):
        a = nguon.anh_cuoi(s, bay_gio)
        gia_hien[s] = None if a is None else a.get("last_price")
    tc = {s: (nguon.thong_tin_ma(s).tham_chieu if nguon.thong_tin_ma(s) else None) for s in can}
    return DM.tinh(lenh, san["von"], san["phi"], san["co_cp"], gia_hien, tc,
                   [san["chon"]] if san["co_cp"] and san.get("chon") and not dau else [], dau=dau, bay_gio_ms=bay_gio)


def _dat_tu_dong(san: dict, nk, nguon, bay_gio: int):
    """Hàm đặt lệnh bán ảo cho lệnh điều kiện vừa kích hoạt (đi qua phiếu kiểm tra và máy khớp như lệnh tay)."""
    def dat(yd: H.YDinh) -> int:
        a = nguon.anh_cuoi(yd.symbol, bay_gio)
        p_ = lap_phieu(yd, nguon, bay_gio, conn_th(), san["phi"], None if a is None else a.get("last_price"), [])
        return LA.dat_lenh(nk, nguon, yd, p_, bay_gio, SA.che_do_cua(san["kieu"]), san["buoi"], san["phi"],
                           san["do_tre"]).id
    return dat


def chay_het_phien(san: dict, nk) -> int:
    """Chạy nốt phiên đến giờ đóng cửa (lệnh chờ vẫn được khớp, lệnh điều kiện vẫn kích hoạt theo từng phút) và trả giờ
    đóng cửa: "Sang phiên kế tiếp" giữa phiên coi như người dùng ở lại đến hết phiên."""
    nguon = nguon_ngay(san["ngay"])
    dong = DH.ms_luc(san["ngay"], time(14, 46))
    t = san["dh"].bay_gio_ms() if san.get("dh") else bay_gio_san(san, nguon)
    if san.get("dh"):
        san["dh"].dung()
    dk = nk.ds_lenh_dk(san["chuoi"])
    co_dk = len(dk) and dk["trang_thai"].isin(LDK.CON_HIEU_LUC).any()
    che_do = SA.che_do_cua(san["kieu"])
    while co_dk and t < dong:
        t = min(dong, t + 60_000)
        LA.cap_nhat(nk, nguon, che_do, t, san["buoi"])
        tk = tai_khoan(san, nguon, nk.ds_lenh(buoi_tap_id=san["buoi"]), t)
        LDK.xu_ly(nk, nguon, san["chuoi"], tk, t, _dat_tu_dong(san, nk, nguon, t))
    return max(t, dong)


def ket_thuc(ly_do: str = "người dùng kết thúc", den_ms: int | None = None) -> int:
    san = st.session_state.get("san")
    if not san:
        return 0
    nguon = nguon_ngay(san["ngay"])
    t = den_ms or (san["dh"].bay_gio_ms() if san.get("dh") else bay_gio_san(san, nguon))
    if san.get("dh"):
        san["dh"].dung()
    # phiên quá khứ: người dùng rời sàn nhưng lệnh vẫn nằm trên sổ (như sàn thật) -> lệnh thường và lệnh điều kiện
    # chạy tiếp tới hết phiên rồi mới chấm; giờ đóng sàn ghi lại vẫn là lúc bấm
    het = chay_het_phien(san, nhat_ky()) if den_ms is None and san["kieu"] == SA.QUA_KHU else None
    SA.ket_thuc(nhat_ky(), san["buoi"], t, ly_do, nguon=nguon, toc_do_max=san.get("toc_max"), lenh_den_ms=het)
    st.session_state["xem_buoi"] = san["buoi"]
    st.session_state.pop("san", None)
    return san["buoi"]


def _bo_hoi() -> None:
    """Đóng hộp thoại bằng nút X: coi như Tiếp tục tập."""
    san = st.session_state.get("san")
    if san:
        san.pop("hoi_ket_thuc", None)
        if san.get("chay_truoc") and san.get("dh"):
            san["dh"].chay()


def _hop_dialog(ham):
    """st.dialog(on_dismiss=...) chỉ có từ Streamlit bản mới; bản cũ thì bỏ tham số này."""
    try:
        return st.dialog("Kết thúc sàn mô phỏng?", on_dismiss=_bo_hoi)(ham)
    except TypeError:
        return st.dialog("Kết thúc sàn mô phỏng?")(ham)


@_hop_dialog
def _hop_ket_thuc() -> None:
    san = st.session_state.get("san")
    if not san:
        st.rerun()
    t = san["dh"].bay_gio_ms() if san.get("dh") else DH.ms(DH.bay_gio_thuc())
    st.markdown(f"Sàn sẽ đóng tại giờ sàn ảo **{gio(t)}**. "
                + ("Như sàn thật, lệnh còn chờ vẫn nằm trên sổ và được khớp tiếp tới hết phiên (phần chưa khớp hết hiệu "
                   "lực sau ATC); muốn bỏ lệnh nào thì hủy trước khi kết thúc. " if san["kieu"] == SA.QUA_KHU else
                   "Lệnh còn chờ sẽ bị hủy. ")
                + "Kết quả được chấm và lưu vào nhật ký huấn luyện.")
    st.caption("Nếu bạn đóng tab hoặc trình duyệt, trình duyệt cũng sẽ hỏi lại: \"Sàn mô phỏng sẽ kết thúc ngay thời "
               "điểm tắt, bạn có muốn tắt không\".")
    c = st.columns(2)
    if c[0].button("Tiếp tục tập", width="stretch", key="hop_tiep"):
        _bo_hoi()
        st.rerun()
    if c[1].button("Kết thúc và xem kết quả", type="primary", width="stretch", key="hop_ket_thuc"):
        ket_thuc()
        KG.di("xem_lai")


@st.dialog("Hết phiên giao dịch")
def _hop_het_phien() -> None:
    san = st.session_state.get("san")
    if not san:
        st.rerun()
    sau = cac_phien_sau(san["ngay"])
    st.markdown(f"Phiên **{san['ngay']:%d/%m/%Y}** đã đóng cửa. Lần tập vẫn tiếp tục với tiền mặt, cổ phiếu và lệnh dừng "
                "lỗ/chốt lời hiện có, hoặc kết thúc lần tập để xem kết quả.")
    dich = st.selectbox("Sang phiên", sau, format_func=lambda d: f"{d:%d/%m/%Y}", key="hp_dich",
                        help="Chọn phiên xa hơn để đi thẳng tới đó (các phiên ở giữa vẫn được tính: T+2, lệnh điều kiện)")
    c = st.columns(2)
    if c[0].button(f"Sang phiên {dich:%d/%m}", type="primary", width="stretch", key="hp_ke"):
        with cho("Đang tải"):
            sang_phien(nhat_ky(), san["buoi"], dich)
        st.rerun()
    if c[1].button("Kết thúc lần tập", width="stretch", key="hp_het"):
        ket_thuc("hết phiên giao dịch")
        KG.di("xem_lai")


# ---------------------------------------------------------------- màn hình chính
def hien(ctx, dn) -> None:
    san = st.session_state["san"]
    nk = nhat_ky()
    if st.session_state.get("_bao_phien"):
        st.toast(st.session_state.pop("_bao_phien"), duration="long")
    b = nk.buoi(san["buoi"])
    if b is None or b.get("ket_thuc_ms"):
        st.session_state.pop("san", None)
        st.rerun()
    nguon = nguon_ngay(san["ngay"])
    qua_khu = san["kieu"] == SA.QUA_KHU
    dh: DH.DongHoPhatLai | None = san.get("dh")
    so_lan = sorted(set(TT.lan_cua(nk).values())).index(san["chuoi"]) + 1

    # ---- thanh điều khiển sàn ảo
    nhan_phien = f"Phiên {san['ngay']:%d/%m/%Y}" if qua_khu else "Thời điểm hiện tại"
    so_phien = len(nk.chuoi(san["chuoi"]))
    if so_phien > 1:
        nhan_phien += f" · phiên thứ {so_phien}"
    with st.container(key="sanbar", horizontal=True, vertical_alignment="center", gap="medium"):
        st.markdown(f"<div style='white-space:nowrap'><div class='kl-sb-nhan' style='color:#7aa7ff'>SÀN MÔ PHỎNG</div>"
                    f"<div style='font-size:14px;line-height:1.45;color:#c9cfdb'>{nhan_phien} · lần tập #{so_lan}</div></div>",
                    unsafe_allow_html=True)

        @st.fragment(run_every=1 if (dh is None or dh.dang_chay) else None)
        def dong_ho():
            t = dh.bay_gio_ms() if dh else DH.ms(DH.bay_gio_thuc())
            ph = H.ten_phien(H.phien_luc(DH.tu_ms(t)))
            trang_thai = ("đang chạy " + f"{dh.toc_do:g}×" if dh.dang_chay else "tạm dừng") if dh else "giờ thật"
            st.markdown(f"<div style='display:flex;gap:14px;align-items:center;white-space:nowrap'><div><div "
                        f"class='kl-sb-nhan'>GIỜ SÀN ẢO</div><div class='kl-dong-ho'>{gio(t)}</div></div><div "
                        f"style='font-size:13px;line-height:1.45;color:#c9cfdb'>{ph}<br><span style='color:#8a93a5'>"
                        f"{trang_thai}</span></div></div>", unsafe_allow_html=True)

        dong_ho()
        if qua_khu:
            toc = chon_mot("Tốc độ", CH.tham_so("giao_dien", "toc_do_phat_lai"), int(dh.toc_do),
                           format_func=lambda x: f"{x}×", key=f"toc_{san['buoi']}", label_visibility="collapsed")
            if toc and toc != dh.toc_do:
                dh.doi_toc_do(toc)
                san["toc_max"] = max(san.get("toc_max", 1), toc)
                nk.cap_nhat_dong_ho(san["buoi"], dh.bay_gio_ms(), toc)
                st.rerun()
            if dh.dang_chay:
                if st.button("Tạm dừng", icon=":material/pause:", key="ws_dung"):
                    dh.dung()
                    st.rerun()
            elif st.button("Chạy", icon=":material/play_arrow:", type="primary", key="ws_chay"):
                dh.chay()
                st.rerun()
            if st.button("+5 phút", key="ws_tua", help="Tua sàn ảo tới 5 phút (chỉ đi tới)"):
                dh.nhay_toi(dh.bay_gio_ms() + 300_000)
                nk.cap_nhat_dong_ho(san["buoi"], dh.bay_gio_ms(), dh.toc_do)
                st.rerun()
        # nhóm nút bên phải đi cùng nhau: thiếu chỗ thì cả nhóm xuống hàng và dạt phải, không tách lẻ một nút
        with st.container(key="sb_phai", horizontal=True, vertical_alignment="center", gap="small"):
            sau = cac_phien_sau(san["ngay"]) if qua_khu else []
            if qua_khu and st.button("Sang phiên kế tiếp", icon=":material/skip_next:", key="ws_ke", disabled=not sau,
                                     help="Đây là phiên mới nhất có dữ liệu." if not sau else
                                          f"Mở phiên {sau[0]:%d/%m/%Y}. Lệnh còn chờ của phiên này được khớp tiếp tới hết phiên (như sàn thật), phần chưa khớp hết hiệu lực sau ATC; rồi mở phiên giao dịch sau. Giữ tiền mặt, cổ phiếu "
                                          "và lệnh điều kiện; cổ phiếu mua hôm nay về tài khoản 13:00 phiên T+2."):
                with cho("Đang chuẩn bị phiên kế tiếp"):
                    sang_phien_ke(nk, san["buoi"])
                st.rerun()
            if len(sau) > 1:
                with st.popover("Tua đến ngày", icon=":material/calendar_month:",
                                help="Đi thẳng tới một phiên sau trong cùng lần tập, khỏi bấm từng phiên"):
                    dich = st.selectbox("Phiên muốn tới", sau, format_func=lambda d: f"{d:%d/%m/%Y}", key="ws_dich",
                                        index=min(4, len(sau) - 1))
                    st.caption(f"Các phiên ở giữa ({len([d for d in sau if d < dich])} phiên) được chạy hết: lệnh chờ hủy cuối "
                               "mỗi phiên, cổ phiếu về T+2 và lệnh dừng lỗ/chốt lời vẫn tính như thật.")
                    if st.button(f"Tới phiên {dich:%d/%m/%Y}", type="primary", key="ws_toi", width="stretch"):
                        with cho(f"Đang chạy tới phiên {dich:%d/%m/%Y}"):
                            sang_phien(nk, san["buoi"], dich)
                        st.rerun()
            if st.button("Kết thúc mô phỏng", icon=":material/stop_circle:", key="ws_ket_thuc"):
                san["chay_truoc"] = bool(dh and dh.dang_chay)
                san["hoi_ket_thuc"] = True
                if dh:
                    dh.dung()
                st.rerun()
    if qua_khu:
        @st.fragment(run_every=1 if dh.dang_chay else None)
        def thanh_tua():                    # chạy theo đồng hồ sàn ảo: con trượt luôn ở đúng giờ hiện tại
            _thanh_tua(san, nk, dh)
        thanh_tua()
    if san.get("hoi_ket_thuc"):
        _hop_ket_thuc()
    elif san.get("het_phien"):
        _hop_het_phien()

    chay = (dh is None) or dh.dang_chay

    def diem(bay_gio: int) -> list:
        """Lệnh của người dùng trên biểu đồ giá trong hộp chi tiết mã."""
        sym = st.session_state.get(f"ws{san['buoi']}_xem")
        l = nk.ds_lenh(buoi_tap_id=san["buoi"])
        return [{"t": DH.tu_ms(int(r["ts_dat_ms"])).replace(tzinfo=None), "gia": r["gia_tb_tt"] or r["p_d"],
                 "mua": r["chieu"] == "MUA", "nhan": f"#{r['id']}"} for _, r in l.iterrows()
                if r["symbol"] == sym and r["ts_dat_ms"] <= bay_gio and (r["gia_tb_tt"] or r["p_d"])]

    nhip = (1 if qua_khu else CH.tham_so("giao_dien", "lam_moi_giay")) if chay else None

    # Ba phần tách riêng để thao tác không bị nhịp làm mới cắt ngang:
    #  - phần TRÊN (tự làm mới theo nhịp): khớp lệnh ảo, dải chỉ số + tài khoản, bảng giá, hộp chi tiết mã;
    #  - khung ĐẶT LỆNH + phiếu (chỉ chạy lại khi người dùng thao tác trong đó; độ sâu bên trong vẫn tự làm mới);
    #  - SỔ LỆNH (chỉ chạy lại khi thao tác; bảng trong thẻ đang mở tự làm mới).
    # Phần trên báo chạy lại cả trang khi có thay đổi mà hai khung kia phải thấy (đổi mã, lệnh khớp/hết hiệu lực...).
    @st.fragment(run_every=nhip)
    def tren():
        if san.pop("_doi_ma", False) and not st.session_state.get("_ws_ca_trang"):
            st.rerun(scope="app")      # vừa bấm mã trên bảng: vẽ lại cả trang một lượt, bỏ qua lượt riêng phần trên
        _than(san, nk, nguon, qua_khu)
        # hộp chi tiết mã mở ngay trong phần tự làm mới: mở nhanh, nội dung chạy theo đồng hồ sàn ảo
        HSM.hop(f"ws{san['buoi']}_xem", nguon, f"ws{san['buoi']}", lambda: bay_gio_san(san, nguon),
                dat=lambda sym: san.update(chon=sym), diem_fn=diem)
        if not st.session_state.get("_ws_ca_trang") and (
                ("_f_chon" in san and san.get("chon") != san["_f_chon"])
                or ("_so_sig" in san and _chu_ky_so(nk, san) != san["_so_sig"])):
            st.rerun(scope="app")      # chỉ khi phần trên tự chạy riêng; lượt chạy cả trang thì hai khung dưới tự vẽ lại

    # Bố cục kiểu bảng giá VPBS: trái = chỉ số, bảng giá / thẻ thông tin mã, dưới là sổ lệnh; phải = đặt lệnh + các thẻ
    # Đánh giá lệnh · Khớp lệnh · Giao dịch · Thống kê
    c_trai, c_phai = st.columns([3, 1.12], gap="small")

    @st.fragment(run_every=nhip if st.session_state.get(f"ws{san['buoi']}_gia_tu") else None)
    def dat_lenh():
        _dat_lenh(san, nk, nguon, nhip)

    @st.fragment
    def so_lenh():
        _so_lenh(san, nk, nguon, nhip)

    with c_trai:
        st.session_state["_ws_ca_trang"] = True
        tren()
        st.session_state["_ws_ca_trang"] = False
        if san.get("chon"):
            so_lenh()
    if san.get("chon"):
        with c_phai:
            dat_lenh()


MOC_TUA = [time(h, m) for h in range(9, 15) for m in range(0, 60, 5)
           if time(9, 0) <= time(h, m) <= time(14, 45) and not (time(11, 30) < time(h, m) < time(13, 0))]


def _thanh_tua(san: dict, nk, dh) -> None:
    """Thanh kéo để tua nhanh đến một giờ trong phiên (mốc 5 phút). Chỉ đi tới: kéo lùi thì giữ nguyên giờ."""
    k = f"ws{san['buoi']}_tua"
    bay = DH.tu_ms(dh.bay_gio_ms()).time()
    st.session_state[k] = max([m for m in MOC_TUA if m <= bay] or [MOC_TUA[0]])

    def tua():
        dich = DH.ms_luc(san["ngay"], st.session_state[k])
        if dich > dh.bay_gio_ms():
            dh.nhay_toi(dich)
            nk.cap_nhat_dong_ho(san["buoi"], dh.bay_gio_ms(), dh.toc_do)
            san["_vua_tua"] = True
        else:
            st.toast("Sàn ảo chỉ tua tới, không quay lại quá khứ.")
    st.select_slider("Tua thời gian (chỉ tua tới)", MOC_TUA, key=k, on_change=tua,
                     format_func=lambda m: m.strftime("%H:%M"))
    if san.pop("_vua_tua", False):      # khung đặt lệnh, sổ lệnh không tự làm mới: vẽ lại cả trang theo giờ mới
        st.rerun(scope="app")


def _than(san: dict, nk, nguon, qua_khu: bool) -> None:
    dh = san.get("dh")
    bay_gio = bay_gio_san(san, nguon)
    che_do = SA.che_do_cua(san["kieu"])
    nk.cap_nhat_dong_ho(san["buoi"], bay_gio, dh.toc_do if dh else 1)
    for l in LA.cap_nhat(nk, nguon, che_do, bay_gio, san["buoi"]):
        st.toast(f"Lệnh #{l.id}: {TRANG_THAI_VN.get(l.tt.trang_thai, l.tt.trang_thai).lower()}, khớp "
                 f"{so(l.tt.kl_khop)}/{so(l.kl)}.")
    het = (dh.het if dh else bay_gio >= DH.ms_luc(san["ngay"], time(14, 45, 30)))
    if het and not san.get("het_phien"):
        if qua_khu and SA.phien_ke_tiep(san["ngay"]):      # hết ngày nhưng lần tập chưa kết thúc: hỏi đi tiếp
            san["het_phien"] = True
            if dh:
                dh.dung()
            st.rerun(scope="app")
        ket_thuc("hết phiên giao dịch")
        KG.di("xem_lai")

    lenh = nk.ds_lenh(buoi_tap_id=san["buoi"])
    d = BG.du_lieu_bang(nguon, bay_gio, chi_vn30=False)
    ds_ma = nguon.ds_ma()
    if not san.get("chon") or san["chon"] not in ds_ma:
        san["chon"] = (nguon.vn30[0] if nguon.vn30 else (ds_ma[0] if ds_ma else None))
    tk = tai_khoan(san, nguon, lenh, bay_gio, d)
    for m in LDK.xu_ly(nk, nguon, san["chuoi"], tk, bay_gio, _dat_tu_dong(san, nk, nguon, bay_gio)):
        st.toast(m)

    st.session_state[f"_ws_song_{san['buoi']}"] = {"bay_gio": bay_gio, "tk": tk}   # khung khác đọc, khỏi tính lại
    _dai_tren(nguon, bay_gio, tk, san, lenh)
    k_tm = f"ws{san['buoi']}_the_ma"
    st.tabs(TM.THE, key=k_tm, on_change="rerun")
    the = st.session_state.get(k_tm) or TM.THE[0]
    if the == "Bảng giá":
        _bang(d, san, nguon)
    elif san["chon"]:
        _the_ma(the, san, nguon, bay_gio, d)
    if not san["chon"]:
        st.warning("Ngày này chưa có dữ liệu cổ phiếu.")
    moc_the(k_tm, the)


def _the_ma(the: str, san: dict, nguon, bay_gio: int, d: pd.DataFrame) -> None:
    """Thẻ thông tin của mã đang chọn. Số liệu ngày lấy tới hết phiên TRƯỚC ngày đang tập (không nhìn trước)."""
    sym = san["chon"]
    r = d[d["symbol"] == sym]
    gia = r["last_price"].iloc[0] if len(r) else None
    tc = r["tc"].iloc[0] if len(r) else None
    m = TANG if gia and tc and gia > tc else GIAM if gia and tc and gia < tc else TC
    st.markdown(f"<div style='display:flex;gap:10px;align-items:center;margin:2px 0 8px'><span class='kl-ma-o'>"
                f"{sym} <b style='color:{m}'>{gia_k(gia)}</b></span><span class='kl-chu-y'>{nguon.ten_ma(sym)}</span>"
                "</div>", unsafe_allow_html=True)
    den = (san["ngay"] - timedelta(days=1)).isoformat()
    k = f"ws{san['buoi']}_tm"
    if the == "Biểu đồ":
        BD.gia_ma(nguon, sym, bay_gio, key=f"{k}_bd", cao=420)
    elif the == "Thống kê":
        TM.thong_ke(sym, den, k)
    elif the == "Hồ sơ":
        TM.ho_so(sym, den)
    elif the == "Cổ đông":
        TM.co_dong(sym, den, k)
    elif the == "Biến động":
        TM.bien_dong(sym, den, k)
    elif the == "Xếp hạng":
        TM.xep_hang(sym, den, k)


def _song(san: dict, nguon, nk) -> tuple[int, DM.TaiKhoan]:
    """Giờ sàn ảo và tài khoản do phần trên vừa tính (khung khác dùng lại); chưa có thì tự tính."""
    x = st.session_state.get(f"_ws_song_{san['buoi']}")
    if x:
        return x["bay_gio"], x["tk"]
    bg = bay_gio_san(san, nguon)
    return bg, tai_khoan(san, nguon, nk.ds_lenh(buoi_tap_id=san["buoi"]), bg)


def _chu_ky_so(nk, san: dict) -> tuple:
    """Dấu hiệu sổ lệnh: lệnh nào đang chờ, lệnh điều kiện nào ở trạng thái nào. Đổi thì khung sổ lệnh phải vẽ lại."""
    lenh = nk.ds_lenh(buoi_tap_id=san["buoi"])
    dk = nk.ds_lenh_dk(san["chuoi"])
    return (len(lenh), tuple(lenh.loc[lenh["ts_ket_thuc_ms"].isna(), "id"]) if len(lenh) else (),
            tuple(zip(dk["id"], dk["trang_thai"])) if len(dk) else ())


def _dat_lenh(san: dict, nk, nguon, nhip) -> None:
    """Khung đặt lệnh + độ sâu + phiếu kiểm tra. Không tự làm mới (gõ giá/khối lượng không bị cắt ngang); phiếu tính lại
    mỗi lần sửa lệnh, và tính lại đúng giờ sàn ảo lúc bấm Đặt."""
    symbol = san["chon"]
    san["_f_chon"] = symbol
    bay_gio, tk = _song(san, nguon, nk)
    che_do = SA.che_do_cua(san["kieu"])
    anh = nguon.anh_cuoi(symbol, bay_gio)
    tt = nguon.thong_tin_ma(symbol)
    phien = H.phien_luc(DH.tu_ms(bay_gio))
    k_ll = f"ws{san['buoi']}_loai_lenh"
    with st.container(key="ws_the_lenh"):
        ll = _the_ca_trang(LOAI_KHUNG, k_ll, {"Lệnh nhanh"})
    if ll == "Lệnh nhanh":
        with st.container(key="ws_khung_nhanh"):
            @st.fragment(run_every=nhip)
            def thang():                    # bậc giá, dư mua/bán chạy theo đồng hồ sàn ảo
                bg = _song(san, nguon, nk)[0]
                _lenh_nhanh(san, symbol, nguon.anh_cuoi(symbol, bg), tt, k_ll)
            thang()
        moc_the(k_ll, ll)
        return
    if ll == "Lệnh điều kiện":
        with st.container(key="ws_khung_dk"):
            _lenh_dk(san, nk, tk, nguon, bay_gio, symbol, nk.ds_lenh_dk(san["chuoi"]), hep=True)
        moc_the(k_ll, ll)
        return
    khung_lenh = st.container(key="ws_khung_lenh")
    with khung_lenh:
        yd = _form(san, symbol, phien, anh, tk, nguon)
    # Giá quyết định = giá giữa lúc người dùng chốt ý định (lần sửa cuối trước khi bấm Đặt)
    k_qd = f"ws{san['buoi']}_qd"
    chu_ky = (symbol, yd.chieu, yd.kl, yd.loai, yd.gia)
    if st.session_state.get(f"{k_qd}_ck") != chu_ky:
        st.session_state[f"{k_qd}_ck"] = chu_ky
        mid = None
        if anh is not None:
            b1, a1 = anh.get("bid_price1"), anh.get("ask_price1")
            if b1 == b1 and a1 == a1 and b1 and a1 and a1 > b1:
                mid = (b1 + a1) / 2
        st.session_state[k_qd] = mid or (anh.get("last_price") if anh is not None else None)

    def phieu(bg, a, t):
        gia_uoc = yd.gia or (a.get("ask_price1") if a is not None and yd.chieu == H.MUA else
                             a.get("bid_price1") if a is not None else None)
        them = DM.kiem_tra(yd, t, gia_uoc, san["phi"], tt.tran if tt else None)
        return TP.to_mau(lap_phieu(yd, nguon, bg, conn_th(), san["phi"], st.session_state.get(k_qd), them), san["nguong"])

    p = phieu(bay_gio, anh, tk)
    with khung_lenh:
        # Đặt lại đúng lệnh vừa đặt vẫn được (mua thêm cùng mã, cùng giá, cùng khối lượng): phiếu đã tính với sức mua
        # còn lại sau lệnh trước, nên hết tiền thì phiếu tự chặn.
        vua = st.session_state.get(f"{k_qd}_vua_dat")
        vua_dat = vua is not None and vua[0] == chu_ky
        cho_dat = p["hop_le"] and yd.kl > 0
        mua = yd.chieu == H.MUA
        if st.button("Đặt mua" if mua else "Đặt bán", type="primary", disabled=not cho_dat,
                     key="ws_dat_mua" if mua else "ws_dat_ban", width="stretch",
                     help="Lệnh ảo: chỉ mô phỏng trên máy này, không gửi đến sàn, không dùng tiền thật"):
            # sàn ảo đã chạy tiếp từ lúc soạn lệnh: kiểm tra lại đúng giờ bấm
            bay_gio = bay_gio_san(san, nguon)
            tk = tai_khoan(san, nguon, nk.ds_lenh(buoi_tap_id=san["buoi"]), bay_gio)
            p = phieu(bay_gio, nguon.anh_cuoi(symbol, bay_gio), tk)
            if p.get("du_lieu_cham"):
                st.toast("Chưa có dữ liệu mới cho mã này — tạm khóa đặt lệnh.")
            elif not p["hop_le"]:
                st.toast("Thị trường vừa thay đổi, lệnh không còn hợp lệ: xem lại phiếu kiểm tra.")
            else:
                l = LA.dat_lenh(nk, nguon, yd, p, bay_gio, che_do, san["buoi"], san["phi"], san["do_tre"])
                st.session_state[f"{k_qd}_vua_dat"] = (chu_ky, l.id)
                vua_dat, vua = True, (chu_ky, l.id)
                st.session_state.pop(f"{k_qd}_ck", None)
                st.toast(f"Đã đặt lệnh ảo #{l.id}: {'mua' if yd.chieu == 'MUA' else 'bán'} {so(yd.kl)} {yd.symbol}"
                         + (f" giá {so(yd.gia)}" if yd.gia else f" ({yd.loai})")
                         + ". Lệnh được đưa vào sổ và bắt đầu khớp từ giây kế tiếp của sàn ảo.")
                tk = tai_khoan(san, nguon, nk.ds_lenh(buoi_tap_id=san["buoi"]), bay_gio)    # sức mua sau lệnh vừa đặt
                p = phieu(bay_gio, nguon.anh_cuoi(symbol, bay_gio), tk)
        st.markdown("<div class='kl-chu-y' style='text-align:center'>Lệnh ảo · không gửi đến sàn · không dùng tiền thật"
                    "</div>", unsafe_allow_html=True)
        TP.boi_canh_lenh(yd, nguon, bay_gio, anh)
    moc_the(k_ll, ll)
    with st.container(key="ws_khung_phieu"):
        k_tp = f"ws{san['buoi']}_the_phai"
        tp = _the_ca_trang(THE_PHAI, k_tp, set(THE_PHAI[1:]))
        if tp == "Đánh giá lệnh":          # tính năng riêng: phiếu kiểm tra lệnh đứng đầu, cạnh Khớp lệnh như VPBS
          with st.container(key="ws_tp_danh_gia"):
            if vua_dat:
                st.success(f"Đã đặt lệnh ảo #{vua[1]}. Theo dõi ở thẻ Sổ lệnh. Bấm Đặt lần nữa để đặt thêm một lệnh "
                           "giống hệt; phiếu dưới đây đã tính với sức mua còn lại.")
            TP.hien_phieu(p, f"ws{san['buoi']}", conn_th(), nguon, san["nguong"], day_du=san.get("hien_phieu", True),
                          gon=True)
        else:
          with st.container(key=f"ws_tp_{THE_PHAI.index(tp)}"):
            @st.fragment(run_every=nhip)
            def the_phai():
                bg = _song(san, nguon, nk)[0]
                if tp == "Khớp lệnh":
                    HSM._khop_lenh(nguon, symbol, bg, tt, n=80)
                elif tp == "Giao dịch":
                    HSM.do_sau(nguon.anh_cuoi(symbol, bg), tt)
                else:
                    _kl_theo_gia(nguon, symbol, bg, tt)
            the_phai()
        moc_the(k_tp, tp)


THE_PHAI = ["Đánh giá lệnh", "Khớp lệnh", "Giao dịch", "Thống kê"]


def _the_ca_trang(ds: list[str], key: str, tu_lam_moi: set[str]) -> str:
    """Đổi thẻ từ/sang thẻ có phần tự làm mới (`tu_lam_moi`): vẽ lại CẢ TRANG. Chỉ chạy lại khung chứa thì Streamlit chưa
    dọn bộ hẹn giờ của phần tự làm mới cũ; máy chủ chậm là hai thẻ cùng hiện và kẹt tới lượt vẽ lại cả trang (đo với máy
    chủ chạy 30% CPU: 3/10 lần sang Lệnh nhanh kẹt quá 15 giây). Hai thẻ tĩnh với nhau thì chỉ chạy lại khung (nhanh hơn)."""
    cu = st.session_state.get(key) or ds[0]

    def doi():
        if cu in tu_lam_moi or (st.session_state.get(key) or ds[0]) in tu_lam_moi:
            st.session_state["_ws_doi_the"] = True
    st.tabs(ds, key=key, on_change=doi)
    if st.session_state.pop("_ws_doi_the", False):
        st.rerun(scope="app")
    return st.session_state.get(key) or ds[0]
LOAI_KHUNG = ["Lệnh thường", "Lệnh nhanh", "Lệnh điều kiện"]


def _lenh_nhanh(san: dict, symbol: str, anh, tt, k_ll: str) -> None:
    """Lệnh nhanh kiểu VPBS: bậc giá quanh giá hiện tại với dư mua / dư bán. Bấm Mua hoặc Bán ở một bậc: điền chiều và
    giá vào Lệnh thường để xem phiếu kiểm tra rồi mới đặt (thói quen cần luyện: xem kỹ trước khi đặt)."""
    k = f"ws{san['buoi']}"
    if anh is None or not tt:
        st.caption("Chưa có dữ liệu giá của mã này tại giờ sàn ảo.")
        return
    v = lambda x: None if x is None or x != x else x  # noqa: E731
    du_mua = {int(v(anh.get(f"bid_price{i}"))): v(anh.get(f"bid_vol{i}")) for i in (1, 2, 3) if v(anh.get(f"bid_price{i}"))}
    du_ban = {int(v(anh.get(f"ask_price{i}"))): v(anh.get(f"ask_vol{i}")) for i in (1, 2, 3) if v(anh.get(f"ask_price{i}"))}
    giua = int(v(anh.get("last_price")) or tt.tham_chieu)
    tren = min(int(tt.tran), H.them_buoc(giua, 7))
    bac, g = [], tren
    while g >= int(tt.san) and len(bac) < 15:
        bac.append(g)
        g = H.them_buoc(g, -1)

    def chon(chieu: str, gia: int):
        st.session_state[f"{k}_chieu"] = chieu
        st.session_state[f"{k}_gia"] = gia
        st.session_state[f"{k}_gia_ma"] = symbol
        st.session_state[f"{k}_gia_tu"] = False
        st.session_state[k_ll] = LOAI_KHUNG[0]
        san["_ve_lai"] = True
    st.markdown(f"<div class='kl-chu-y' style='margin:2px 0 6px'><b>{symbol}</b> · bấm Mua / Bán ở một bậc giá để điền "
                "vào Lệnh thường, xem phiếu kiểm tra rồi đặt</div>", unsafe_allow_html=True)
    dau = st.columns([0.8, 1.15, 1, 1.15, 0.8], gap=None)
    for c, t in zip(dau, ["", "Dư mua", "Giá", "Dư bán", ""]):
        c.markdown(f"<div class='kl-thang-dau'>{t}</div>", unsafe_allow_html=True)
    for g in bac:
        c = st.columns([0.8, 1.15, 1, 1.15, 0.8], gap=None, vertical_alignment="center")
        c[0].button("Mua", key=f"{k}_nh_m_{g}", on_click=chon, args=("MUA", g), width="stretch")
        c[1].markdown(f"<div class='kl-thang-o'>{so(du_mua[g]) if du_mua.get(g) else ''}</div>", unsafe_allow_html=True)
        m = mau_gia(g, tt.tham_chieu, tt.tran, tt.san)
        c[2].markdown(f"<div class='kl-thang-o gia{' khop' if g == giua else ''}' style='color:{m}'>{gia_k(g)}</div>",
                      unsafe_allow_html=True)
        c[3].markdown(f"<div class='kl-thang-o'>{so(du_ban[g]) if du_ban.get(g) else ''}</div>", unsafe_allow_html=True)
        c[4].button("Bán", key=f"{k}_nh_b_{g}", on_click=chon, args=("BAN", g), width="stretch")
    if san.pop("_ve_lai", False):       # bấm trong phần tự làm mới: vẽ lại khung đặt lệnh sang Lệnh thường
        st.rerun(scope="app")


def _kl_theo_gia(nguon, symbol: str, bay_gio: int, tt) -> None:
    """Thống kê khối lượng khớp theo từng mức giá trong phiên (tới giờ sàn ảo): mua chủ động / bán chủ động / khớp
    định kỳ (ATO/ATC) hoặc không xác định."""
    from src.phan_tich.thi_truong import chi_so as CS
    a = nguon.anh(symbol, bay_gio)
    if a.empty:
        st.caption("Chưa có giao dịch.")
        return
    a = CS.chieu_giao_dich(CS.chuan_hoa_anh(a.reset_index(drop=True)))
    a = a[(a["dkl"] > 0) & (a["last_price"] > 0)]
    if a.empty:
        st.caption("Chưa có giao dịch.")
        return
    g = a.groupby("last_price").agg(m=("kl_mua_cd", "sum"), b=("kl_ban_cd", "sum"), t=("dkl", "sum")).sort_index(
        ascending=False)
    g["k"] = (g["t"] - g["m"] - g["b"]).clip(lower=0)
    vmax = float(g["t"].max()) or 1.0
    tc, tran, san_ = (tt.tham_chieu, tt.tran, tt.san) if tt else (None, None, None)
    hang = "".join(
        f"<div class='kl-tkg'><span style='color:{mau_gia(p, tc, tran, san_)}'>{gia_k(p)}</span><div class='t'>"
        f"<i style='width:{100 * r.m / vmax:.1f}%;background:{TANG}'></i><i style='width:{100 * r.b / vmax:.1f}%;"
        f"background:{GIAM}'></i><i style='width:{100 * r.k / vmax:.1f}%;background:#687286'></i></div>"
        f"<b>{so(r.t)}</b></div>" for p, r in g.iterrows())
    st.markdown(f"<div class='kl-tkg-chu'><span style='color:{TANG}'>■ Mua chủ động {so(g['m'].sum())}</span>"
                f"<span style='color:{GIAM}'>■ Bán chủ động {so(g['b'].sum())}</span><span style='color:#9aa3b4'>■ ATO/ATC, "
                f"không rõ {so(g['k'].sum())}</span></div>{hang}", unsafe_allow_html=True)


THE_SO = ["Sổ lệnh thường", "Sổ lệnh điều kiện", "Danh mục", "Tài sản"]


def _so_lenh(san: dict, nk, nguon, nhip) -> None:
    """Sổ lệnh / lệnh điều kiện / danh mục / tài sản. Chỉ vẽ thẻ đang mở; phần bảng của thẻ tự làm mới, phần có ô nhập
    (hủy lệnh, đặt/sửa lệnh điều kiện) không tự làm mới nên bấm, gõ không bị cắt ngang."""
    san["_so_sig"] = _chu_ky_so(nk, san)
    with st.container(key="ws_khung_so"):
        k_the = f"ws{san['buoi']}_the"
        the = _the_ca_trang(THE_SO, k_the, set(THE_SO) - {THE_SO[1]})
        if the == THE_SO[0]:
            @st.fragment(run_every=nhip)
            def bang_lenh():
                _bang_lenh(nk.ds_lenh(buoi_tap_id=san["buoi"]))

            bang_lenh()
            _huy_lenh(nk.ds_lenh(buoi_tap_id=san["buoi"]), nk, san, nguon)
        elif the == THE_SO[1]:
            bay_gio, tk = _song(san, nguon, nk)
            _lenh_dk(san, nk, tk, nguon, bay_gio, san["chon"], nk.ds_lenh_dk(san["chuoi"]), dat=False)
        else:
            @st.fragment(run_every=nhip)
            def tai_san():
                tk = _song(san, nguon, nk)[1]
                if the == THE_SO[2]:
                    _danh_muc(tk, san)
                else:
                    _tai_san(tk, san, nk.ds_lenh(buoi_tap_id=san["buoi"]))

            tai_san()
        moc_the(k_the, the)


def _dai_tren(nguon, bay_gio: int, tk: DM.TaiKhoan, san: dict, lenh: pd.DataFrame) -> None:
    """Dải trên cùng kiểu bảng điện: đường VN-Index, VN30 trong ngày (rê chuột có cột chỉ giờ), bảng chỉ số như trang
    chủ (tính tới giờ sàn ảo, không nhìn trước) và tài khoản ảo."""
    c = st.columns([1, 1, 1.15], gap="small")
    for i, (ma, ten) in enumerate((("VNINDEX", "VN-Index"), ("VN30", "VN30"))):
        d = nguon.chi_so_idx(ma, bay_gio)
        tk_cs = BD.thong_ke_chi_so(d)
        with c[i], st.container(key=f"ws_cs_{ma}"):
            if tk_cs is None:
                st.markdown(f"<div class='kl-cs-mini'><b>{ten}</b><span class='kl-chu-y'>chưa có dữ liệu</span></div>",
                            unsafe_allow_html=True)
                continue
            m = TANG if tk_cs["thay_doi"] > 0 else GIAM if tk_cs["thay_doi"] < 0 else TC
            st.markdown(f"<div class='kl-cs-mini'><div><b>{ten}</b><span class='v kl-mono' style='color:{m}'>"
                        f"{so(tk_cs['gia_tri'], 2)}</span></div><div class='phai kl-mono'><span style='color:{m}'>"
                        f"{'+' if tk_cs['thay_doi'] > 0 else ''}{so(tk_cs['thay_doi'], 2)} "
                        f"({'+' if tk_cs['pct'] > 0 else ''}{so(tk_cs['pct'], 2)}%)</span>"
                        f"<span>GT {so((tk_cs['gt'] or 0) / 1e9, 0)} tỷ</span></div></div>", unsafe_allow_html=True)
            BD.chi_so_gon(d, tk_cs["tham_chieu"], nguon.ngay, key=f"ws_mini_{ma}", cao=92)
    ll = tk.lai_lo
    with c[2], st.container(key="ws_tk_mini"):
        st.markdown(
            "<div class='kl-tk-mini'>" + "".join(
                f"<div><span>{a}</span><b class='kl-mono' style='color:{m}'>{b}</b></div>" for a, b, m in [
                    ("Tài sản ảo", tien(tk.tai_san), CHU),
                    ("Lãi/lỗ phiên" if san.get("dau") else "Lãi/lỗ", f"{tien(ll, dau=True)} ({'+' if tk.lai_lo_pct > 0 else ''}"
                     f"{pct(tk.lai_lo_pct)})", TANG if ll > 0 else GIAM if ll < 0 else TC),
                    ("Tiền mặt", tien(tk.tien), CHU), ("Sức mua", tien(tk.suc_mua), CHU),
                    ("Giá trị cổ phiếu", tien(tk.gt_cp), CHU),
                    ("Lệnh đặt · đang chờ", f"{len(lenh)} · {int(lenh['ts_ket_thuc_ms'].isna().sum()) if len(lenh) else 0}",
                     CHU)]) + "</div>", unsafe_allow_html=True)


def chon_goi_y(d: pd.DataFrame, n: int = 5) -> dict[str, list[str]]:
    """Mã để LUYỆN TẬP theo điều kiện sổ lệnh lúc này (không phải khuyến nghị mua bán):
    dễ khớp = giá trị khớp lớn nhất trong các mã chênh lệch mua–bán 1 bước giá; dao động mạnh = biên độ (cao − thấp)/TC
    lớn nhất trong nửa thanh khoản cao hơn của sàn."""
    if d is None or d.empty or "total_val" not in d:
        return {}
    so = lambda c: pd.to_numeric(d[c], errors="coerce") if c in d else pd.Series(float("nan"), index=d.index)  # noqa: E731
    # dữ liệu trực tiếp có ô trống -> cột kiểu object, nlargest báo TypeError: ép về số trước khi xếp hạng
    x = pd.DataFrame({"symbol": d["symbol"], "total_val": so("total_val"), "spread_tick": so("spread_tick"),
                      "bien": (so("high_price") - so("low_price")) / so("tc")})
    x = x[x["total_val"].fillna(0) > 0]
    if x.empty:
        return {}
    de = x[x["spread_tick"] <= 1] if x["spread_tick"].notna().any() else x
    manh = x[x["total_val"] >= x["total_val"].median()].dropna(subset=["bien"])
    return {"de_khop": list(de.nlargest(n, "total_val")["symbol"]),
            "dao_dong": list(manh[manh["bien"] > 0].nlargest(n, "bien")["symbol"])}


def _bang(d_all: pd.DataFrame, san: dict, nguon) -> None:
    """Bảng giá đầy đủ (3 bước giá hai bên) theo giờ sàn ảo. Bấm vào mã: chọn mã để đặt lệnh và mở hộp chi tiết."""
    g = chon_goi_y(d_all)
    with st.container(key="ws_cong_cu", horizontal=True, gap="small", vertical_alignment="center"):
        q = st.text_input("Tìm mã", key="ws_tim", placeholder="Tìm mã", label_visibility="collapsed",
                          icon=":material/search:", width=230)
        nhom = st.segmented_control("Nhóm", BG.NHOM, default="VN30", key="ws_nhom",
                                    label_visibility="collapsed") or "VN30"
        for k, ten_nhom, giai in (("de_khop", "Dễ khớp", "Giá trị khớp lớn, chênh lệch mua–bán 1 bước giá: tập chia lệnh, "
                                   "LO chờ"), ("dao_dong", "Dao động mạnh", "Biên độ trong ngày lớn: tập dừng lỗ, chốt lời")):
            if g.get(k):
                kk = f"ws{san['buoi']}_gy_{k}"
                st.session_state[kk] = san.get("chon") if san.get("chon") in g[k] else None   # chỉ sáng mã đang chọn
                st.markdown(f"<span class='kl-chu-y' title='{giai}. Gợi ý để luyện tập, không phải khuyến nghị mua bán.'>"
                            f"{ten_nhom}</span>", unsafe_allow_html=True)
                st.pills(ten_nhom, g[k], key=kk, label_visibility="collapsed",
                         on_change=lambda kk=kk: san.update(chon=st.session_state[kk] or san["chon"], _doi_ma=True))
    if d_all.empty:
        st.caption("Chưa có ảnh chụp tại giờ sàn ảo này.")
        return
    d = BG.loc_nhom(d_all, nguon, q, nhom)
    if q and len(d) and d.iloc[0]["symbol"].upper() == q.strip().upper():
        san["chon"] = d.iloc[0]["symbol"]
    moi = BG.bang_dien(d, nguon, f"ws{san['buoi']}_bang", san.get("chon"), cao=420,
                       rong=BG.RONG_VN30 if nhom == "VN30" else BG.RONG_GHIM,
                       khi_chon=lambda ma: san.update(chon=ma, _doi_ma=True))
    if moi:                 # một chạm: khung đặt lệnh đổi sang mã này (chi tiết mã mở bằng nút ⓘ cạnh tên mã)
        san["chon"] = moi


# Bấm đổi Mua/Bán: khóa ngay nút Đặt (ngay trên trình duyệt) tới khi máy chủ gửi nút mới của chiều vừa chọn. Máy chủ chậm
# thì nút cũ ("Đặt mua") còn hiện vài trăm ms sau khi đã chọn Bán; bấm vào đó là bấm nhầm chiều. Quá 4 giây thì mở lại.
CHAN_NUT_CU = """<span class="kl-an"></span><script>
if (!window.__klChieu) { window.__klChieu = true;
  document.addEventListener('click', (e) => {
    const r = e.target.closest('[class*="_chieu"] [role="radio"]');
    if (!r || r.getAttribute('aria-checked') === 'true') return;
    const khung = r.closest('.st-key-ws_khung_lenh, .st-key-ws_khung_dk, [class*="st-key-ws_tp_"], .st-key-ws_khung_so') || document;
    const ban = /Bán/.test(r.innerText);
    khung.querySelectorAll('.st-key-ws_dat_mua button, .st-key-ws_dat_ban button').forEach((b) => {
      b.disabled = true; b.style.opacity = '.55'; const p = b.querySelector('p'); if (p) p.textContent = ban ? 'Đặt bán' : 'Đặt mua';
      setTimeout(() => { if (b.isConnected) { b.disabled = false; b.style.opacity = ''; } }, 4000);
    });
  }, true);
}
</script>"""


def _form(san: dict, symbol: str, phien: str, anh, tk, nguon) -> H.YDinh:
    """Khung đặt lệnh gọn: Mua/Bán, mã + giá hiện tại, loại lệnh, giá, khối lượng, giá trị lệnh và sức mua."""
    k = f"ws{san['buoi']}"
    st.html(CHAN_NUT_CU, unsafe_allow_javascript=True)
    chieu = chon_mot("Chiều", ["MUA", "BAN"], "MUA", key=f"{k}_chieu", label_visibility="collapsed",
                     format_func=lambda x: "Mua" if x == "MUA" else "Bán", width="stretch")
    tt = nguon.thong_tin_ma(symbol)
    tc, tran, san_ = (tt.tham_chieu, tt.tran, tt.san) if tt else (None, None, None)
    last = anh.get("last_price") if anh is not None else None
    last = None if last is None or last != last else last
    m = mau_gia(last, tc, tran, san_)
    doi = f"{(last - tc) / tc * 100:+.2f}%" if last and tc else ""
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="ws_ma_dong"):
        ds = nguon.ds_ma()
        k_tim = f"{k}_tim_ma"
        # một ô duy nhất như VPBS: hiện mã đang đặt, bấm vào là gõ mã/tên để đổi
        st.session_state[k_tim] = symbol if symbol in ds else None

        def doi_ma():
            if st.session_state.get(k_tim):
                san["chon"] = st.session_state[k_tim]
        with st.container(key="ws_tim_ma"):
            st.selectbox("Mã", ds, key=k_tim, on_change=doi_ma, placeholder="Nhập mã", label_visibility="collapsed",
                         format_func=lambda x: f"{x} (HOSE) · {nguon.ten_ma(x)}")
        if san.get("chon") != symbol:          # vừa chọn mã khác trong ô tìm: vẽ lại cả trang theo mã mới
            st.rerun(scope="app")
        if st.button("", icon=":material/info:", key=f"{k}_chi_tiet", help="Xem chi tiết mã (giá, sổ lệnh, lịch sử)"):
            st.session_state[f"{k}_xem"] = symbol
            st.rerun(scope="app")
    st.markdown(
        f"<div class='kl-lenh-muc'><span><b class='kl-mono' style='color:{m};font-size:17px'>{gia_k(last) or '—'}</b> "
        f"<span class='kl-mono' style='color:{m};font-size:12px'>{doi}</span></span><span>Trần <b style='color:{TRAN}'>{gia_k(tran)}</b></span><span>TC <b style='color:{TC}'>"
        f"{gia_k(tc)}</b></span><span>Sàn <b style='color:{SAN}'>{gia_k(san_)}</b></span></div><div style='height:6px'></div>",
        unsafe_allow_html=True)
    hop_le = H.loai_lenh_hop_le(phien) or ["LO"]
    loai = chon_mot("Loại lệnh", hop_le, hop_le[0], key=f"{k}_loai_{'-'.join(hop_le)}", label_visibility="collapsed",
                    help="Chỉ hiện loại lệnh sàn nhận trong phiên hiện tại", width="stretch")
    if not H.loai_lenh_hop_le(phien):
        st.caption(f"Phiên {H.ten_phien(phien)}: sàn không nhận lệnh lúc này.")
    c_gia, c_kl = st.columns(2, gap="small")
    gia = None
    if loai == "LO":
        goi_y = None
        if anh is not None:
            goi_y = anh.get("ask_price1") if chieu == "MUA" else anh.get("bid_price1")
            if goi_y is None or goi_y != goi_y:
                goi_y = anh.get("last_price")
        k_gia = f"{k}_gia"
        if k_gia not in st.session_state or st.session_state.get(f"{k}_gia_ma") != symbol:
            st.session_state[k_gia] = int(goi_y) if goi_y and goi_y == goi_y else 10000
            st.session_state[f"{k}_gia_ma"] = symbol
        k_tu = f"{k}_gia_tu"
        if st.session_state.get(k_tu) and last:         # bật "Theo giá khớp": ô giá luôn bằng giá khớp gần nhất
            st.session_state[k_gia] = int(last)
        cu = int(st.session_state[k_gia])
        buoc = H.buoc_gia(cu)

        def chinh():
            """Nút +/− đi đúng 1 bước giá HOSE (kể cả chỗ đổi bước 10.000/50.000); gõ tay thì làm tròn về bước hợp lệ.
            Người dùng tự sửa giá thì tắt "Theo giá khớp"."""
            if st.session_state.get(k_tu):
                st.session_state[k_tu] = False
                san["_doi_tu"] = True
            v = int(st.session_state[k_gia] or 0)
            if abs(v - cu) == buoc:
                st.session_state[k_gia] = H.them_buoc(cu, 1 if v > cu else -1)
            elif v:
                b = H.buoc_gia(v)
                st.session_state[k_gia] = int(round(v / b) * b)

        gia = int(c_gia.number_input("Giá (đồng)", min_value=0, step=buoc, key=k_gia, on_change=chinh,
                                     help=f"+/− đổi 1 bước giá ({buoc} đồng ở mức giá này)"))
        c_gia.toggle("Theo giá khớp", key=k_tu, on_change=lambda: san.update(_doi_tu=True),
                     help="Bật: ô giá tự cập nhật theo giá khớp gần nhất của mã. Tự sửa giá thì nút này tự tắt.")
    else:
        c_gia.markdown(f"<div class='kl-chu-y' style='padding-top:30px'>Lệnh {loai}: khớp theo giá thị trường</div>",
                       unsafe_allow_html=True)
    k_kl = f"{k}_kl"
    if k_kl not in st.session_state:
        st.session_state[k_kl] = 1000

    def dat_kl(v):
        st.session_state[k_kl] = v

    kl = c_kl.number_input("Khối lượng", min_value=0, step=100, key=k_kl)
    with st.container(horizontal=True, gap="small", key="ws_kl_nhanh"):
        for v in KL_NHANH:
            st.button(so(v), key=f"{k}_kl_{v}", on_click=dat_kl, args=(v,), width="stretch")
    if san.pop("_doi_tu", False):     # khung đặt lệnh tự làm mới chỉ khi bật "Theo giá khớp": vẽ lại để đổi nhịp
        st.rerun(scope="app")
    gia_tri = (gia or last or 0) * (kl or 0)
    st.markdown(f"<div class='kl-lenh-muc' style='margin:2px 0 6px'><span>Giá trị lệnh <b>{so(gia_tri)} đ</b></span>"
                f"<span>Sức mua <b>{tien(tk.suc_mua)}</b></span></div>", unsafe_allow_html=True)
    return H.YDinh(symbol, chieu or "MUA", int(kl or 0), loai or "LO", gia)


def _bang_lenh(lenh: pd.DataFrame) -> None:
    if lenh.empty:
        st.caption("Chưa có lệnh nào trong phiên này.")
        return
    cho = int(lenh["ts_ket_thuc_ms"].isna().sum())
    st.caption(f"{len(lenh)} lệnh" + (f" · {cho} đang chờ" if cho else ""))
    hang = []
    for _, r in lenh.sort_values("ts_dat_ms", ascending=False).head(30).iterrows():
        mua = r["chieu"] == "MUA"
        cp = (f"<span style='color:{MAU['vang'] if r['tong_pct'] > 0.3 else CHU}'>{pct(r['tong_pct'])}</span>"
              if pd.notna(r.get("tong_pct")) else "—")
        hang.append(f"<tr><td>{gio(r['ts_dat_ms'])}<br><span style='color:#7a8496'>#{r['id']}</span></td>"
                    f"<td style='text-align:left'><span style='color:{TANG if mua else GIAM};font-weight:600'>"
                    f"{'Mua' if mua else 'Bán'}</span> <b>{r['symbol']}</b><br><span style='color:#7a8496'>{r['loai']} "
                    f"{gia_k(r['gia']) if r['loai'] == 'LO' else ''}</span></td>"
                    f"<td>{so(r['kl_khop_tt'])}/{so(r['kl'])}<br><span style='color:#7a8496'>({so(r['kl_khop_lq'])})</span></td>"
                    f"<td>{gia_k(r['gia_tb_tt']) if r['gia_tb_tt'] else '—'}</td>"
                    f"<td style='text-align:left'>{TRANG_THAI_VN.get(r['trang_thai'], r['trang_thai'])}</td><td>{cp}</td></tr>")
    st.markdown("<div class='kl-so-lenh'><table><tr><th>Giờ</th><th style='text-align:left'>Lệnh</th>"
                "<th title='Khớp (thận trọng) / đặt; trong ngoặc: cận trên lạc quan'>Khớp/Đặt</th><th>Giá TB</th>"
                "<th style='text-align:left'>Trạng thái</th>"
                "<th title='Chi phí thực hiện so với giá quyết định, tính khi lệnh kết thúc'>Chi phí</th></tr>"
                + "".join(hang) + "</table></div>", unsafe_allow_html=True)


def _huy_lenh(lenh: pd.DataFrame, nk, san: dict, nguon) -> None:
    if lenh.empty:
        return
    cho = lenh[lenh["ts_ket_thuc_ms"].isna()].sort_values("id", ascending=False)
    if len(cho):
        with st.container(horizontal=True, gap="small", vertical_alignment="center"):
            id_ = st.selectbox("Lệnh đang chờ", cho["id"].tolist(), key="ws_huy_chon", label_visibility="collapsed",
                               format_func=lambda i: (lambda r: f"#{i} · {'Mua' if r['chieu'] == 'MUA' else 'Bán'} {r['symbol']} "
                                                      f"{so(r['kl'])}")(cho.set_index('id').loc[i]), width=260)
            if st.button("Hủy lệnh", key="ws_huy", icon=":material/close:"):
                loi = LA.huy(nk, int(id_), bay_gio_san(san, nguon))
                st.toast(loi or f"Đã gửi yêu cầu hủy lệnh #{id_}: có hiệu lực ở ảnh chụp kế tiếp.")
    st.caption("KL khớp theo kịch bản thận trọng; trong ngoặc là cận trên (lạc quan). Chi phí so với giá quyết định.")


def _tai_san(tk: DM.TaiKhoan, san: dict, lenh: pd.DataFrame) -> None:
    dau = san.get("dau")
    ll = tk.lai_lo
    st.markdown("<div class='kl-luoi' style='grid-template-columns:repeat(auto-fit,minmax(150px,1fr))'>" + "".join(
        f"<div class='kl-the' style='padding:9px 12px'><span class='kl-the-ten'>{a}</span><b class='kl-mono' "
        f"style='font-size:16px;color:{m}'>{b}</b></div>" for a, b, m in [
            ("Tiền đầu phiên" if dau else "Vốn ảo", tien(san["von"]), CHU), ("Tổng tài sản", tien(tk.tai_san), CHU),
            ("Tiền mặt", tien(tk.tien), CHU), ("Sức mua", tien(tk.suc_mua), CHU),
            ("Tạm giữ cho lệnh chờ", tien(tk.tam_giu), CHU), ("Giá trị cổ phiếu", tien(tk.gt_cp), CHU),
            ("Lãi/lỗ phiên này" if dau else "Lãi/lỗ", f"{tien(ll, dau=True)} ({'+' if tk.lai_lo_pct > 0 else ''}"
             f"{pct(tk.lai_lo_pct)})", TANG if ll > 0 else GIAM if ll < 0 else TC),
            ("Phí · thuế đã trả", f"{tien(tk.phi)} · {tien(tk.thue)}", CHU)]) + "</div>", unsafe_allow_html=True)
    st.caption("Cổ phiếu mua trong phiên về tài khoản 13:00 phiên T+2: bấm \"Sang phiên kế tiếp\" để giữ vị thế qua các "
               "phiên và bán khi cổ phiếu đã về.")


def _danh_muc(tk: DM.TaiKhoan, san: dict) -> None:
    v = tk.bang_vi_tri()
    if v.empty:
        st.caption("Tài khoản ảo chưa có cổ phiếu.")
    else:
        st.dataframe(pd.DataFrame({
            "Mã": v["symbol"], "Có sẵn": v["co_san"].map(so), "Mang sang, chờ về": v["cho_ve"].map(so),
            "Mua trong phiên (chờ về T+2)": v["da_mua"].map(so),
            "Đã bán": v["da_ban"].map(so), "Đang nắm": v["tong"].map(so), "Bán được": v["ban_duoc"].map(so),
            "Giá vốn (gồm phí)": v["gia_von"].map(lambda x: gia_k(x) if x else "—"),
            "Giá hiện tại": v["gia_hien"].map(gia_k), "Giá trị": v["gia_tri"].map(so)}),
            hide_index=True, width="stretch")
    st.caption("Bán được = cổ phiếu đã về tài khoản (T+2). Giá vốn đã gồm phí.")
    _rui_ro(tk, san)


def _rui_ro(tk: DM.TaiKhoan, san: dict) -> None:
    r = RR.tu_tai_khoan(tk, str(san["ngay"]))
    if r is None:
        return
    cfg = CH.thong_so()["rui_ro"]
    tl = r["thanh_ly_max"]
    the = [("Tập trung (HHI)", f"{r['hhi']:.2f} · {r['muc']}"),
           ("Số mã hiệu dụng", f"{r['so_ma_hieu_dung']:.1f}"),
           (f"Mã lớn nhất ({r['ma_lon_nhat']})", pct(r["ty_trong_lon_nhat_pct"])),
           ("Tập trung ngành (HHI)", f"{r['hhi_nganh']:.2f} · {r['muc_nganh']}"),
           (f"Ngành lớn nhất ({r['nganh_lon_nhat']})", pct(r["ty_trong_nganh_lon_nhat_pct"])),
           ("Tỷ trọng tiền mặt", pct(r["ty_trong_tien_pct"])),
           (f"VaR {cfg['var_muc_pct']}% 1 ngày", "chưa đủ lịch sử" if r["var"] is None else
            f"{tien(r['var'])} ({pct(r['var_pct'])})"),
           ("ES (lỗ TB ngày tệ hơn VaR)", "—" if r["es"] is None else tien(r["es"])),
           ("Bán hết cần", "—" if tl is None else f"{tl:.1f} phiên ({r['ma_kho_ban']})")]
    st.markdown("<div class='kl-luoi' style='grid-template-columns:repeat(auto-fit,minmax(150px,1fr));margin-top:10px'>"
                + "".join(f"<div class='kl-the' style='padding:9px 12px'><span class='kl-the-ten'>{a}</span><b class='kl-mono' "
                          f"style='font-size:16px;color:{CHU}'>{b}</b></div>" for a, b in the) + "</div>",
                unsafe_allow_html=True)
    thieu = f" Không đủ lịch sử để tính VaR: {', '.join(r['thieu_lich_su'])}." if r["thieu_lich_su"] else ""
    st.caption(f"HHI = tổng bình phương tỷ trọng các mã (hoặc các ngành) trong phần cổ phiếu (dưới 0,15 phân tán, trên "
               f"0,25 tập trung). "
               f"VaR mô phỏng lịch sử trên {r['so_phien_var']} phiên trước ngày mô phỏng. Thời gian bán hết giả định bán "
               f"tối đa {cfg['ty_le_tham_gia_pct']}% khối lượng khớp trung bình {cfg['adv_so_phien']} phiên mỗi ngày."
               + thieu)


# ---------------------------------------------------------------- lệnh điều kiện
def _lenh_dk(san: dict, nk, tk, nguon, bay_gio: int, symbol: str, dk: pd.DataFrame, hep: bool = False,
             dat: bool = True) -> None:
    """`hep`: khung đặt lệnh điều kiện (thẻ Lệnh điều kiện). `dat=False`: sổ lệnh điều kiện (xem, sửa, hủy)."""
    if hep and dat:
        st.html(CHAN_NUT_CU, unsafe_allow_javascript=True)
        _dk_form(san, nk, tk, nguon, bay_gio, symbol, dk)
    else:
        _ds_dk(nk, dk, tk, bay_gio)


LOAI_DK = {"MUA": ["Lệnh chờ", "Lệnh GTC"], "BAN": ["Lệnh chờ", "Chốt lời / Cắt lỗ", "Lệnh xu hướng", "Lệnh GTC"]}
GIAI_DK = {"Lệnh chờ": "Khi giá khớp chạm điều kiện (≤ hoặc ≥ giá kích hoạt), hệ thống tự đặt lệnh ở giá đặt.",
           "Lệnh GTC": "Đặt LO ở giá đặt mỗi phiên trong khoảng hiệu lực cho tới khi khớp đủ.",
           "Chốt lời / Cắt lỗ": "OCO: giá xuống tới giá cắt lỗ thì bán MTL, lên tới giá chốt lời thì bán LO; một bên "
                                "chạy thì bên kia tự hủy.",
           "Lệnh xu hướng": "Trailing stop: mức dừng nằm dưới đỉnh giá một khoảng cố định và tự nâng khi giá lên."}


def _dk_form(san: dict, nk, tk, nguon, bay_gio: int, symbol: str, dk: pd.DataFrame) -> None:
    """Đặt lệnh điều kiện kiểu VPBS: Mua/Bán, loại lệnh, mã, thông tin tài khoản, giá kích hoạt (≤/≥), giá đặt, KL,
    hiệu lực từ ngày – đến ngày."""
    k = f"ws{san['buoi']}_dk"
    nam = [m for m, v in tk.vi_tri.items() if v.tong > 0]
    c = st.columns(2, gap="small")
    with c[0]:
        chieu = chon_mot("Chiều", ["MUA", "BAN"], "BAN" if symbol in nam else "MUA", key=f"{k}_chieu",
                         label_visibility="collapsed", format_func=lambda x: "Mua" if x == "MUA" else "Bán",
                         width="stretch")
    mua = chieu == "MUA"
    loai = c[1].selectbox("Loại lệnh", LOAI_DK[chieu], key=f"{k}_loai_{chieu}", label_visibility="collapsed")
    tt, a = nguon.thong_tin_ma(symbol), nguon.anh_cuoi(symbol, bay_gio)
    last = a.get("last_price") if a is not None else None
    last = None if last is None or last != last else int(last)
    m = mau_gia(last, tt.tham_chieu, tt.tran, tt.san) if tt else CHU
    st.markdown(f"<div class='kl-lenh-ma'><div><b>{symbol}</b><small>{nguon.ten_ma(symbol)[:40]}</small></div></div>"
                f"<div class='kl-lenh-muc'><span><b class='kl-mono' style='color:{m};font-size:16px'>{gia_k(last) or '—'}"
                f"</b></span>" + (f"<span>Trần <b style='color:{TRAN}'>{gia_k(tt.tran)}</b></span><span>TC <b style='"
                                 f"color:{TC}'>{gia_k(tt.tham_chieu)}</b></span><span>Sàn <b style='color:{SAN}'>"
                                 f"{gia_k(tt.san)}</b></span>" if tt else "") + "</div>", unsafe_allow_html=True)
    if not tt or last is None:
        st.caption(f"Chưa có giá khớp của {symbol} tại giờ sàn ảo.")
        return
    v = tk.vi_tri.get(symbol)
    if mua:
        o = [("Sức mua", tien(tk.suc_mua)), ("KL mua tối đa", so(int(tk.suc_mua / (last * 1.003)) // 100 * 100))]
    else:
        o = [("Giá vốn BQ", (gia_k(v.gia_von) if v and v.gia_von else "") or "—"), ("KL nắm giữ", so(v.tong) if v else "0"),
             ("KL bán được", so(v.ban_duoc) if v else "0")]
    st.markdown("<div class='kl-dk-tt'>" + "".join(f"<div><span>{x}</span><b class='kl-mono'>{y}</b></div>" for x, y in o)
                + "</div>", unsafe_allow_html=True)
    if not mua and symbol not in nam:
        st.caption(f"Bạn chưa nắm {symbol}." + (" Đang nắm: " + ", ".join(nam) + " (chọn mã ở thẻ Lệnh thường)."
                                                if nam else " Mua trước rồi đặt lệnh điều kiện bán."))
        return
    bien = lambda g: int(min(max(g, tt.san), tt.tran))  # noqa: E731
    tron = lambda g: bien(int(round(g / H.buoc_gia(g)) * H.buoc_gia(g)))  # noqa: E731  về bước giá hợp lệ

    def o_gia(nhan: str, mac_dinh: int, kk: str, **kw) -> int:
        return tron(int(st.number_input(nhan, min_value=int(tt.san), max_value=int(tt.tran), value=bien(mac_dinh),
                                        step=H.buoc_gia(mac_dinh), key=f"{k}_{kk}_{symbol}", **kw)))
    gm = float(v.gia_von or last) if v else float(last)
    atr = BC.atr_pct(symbol, san["ngay"])
    kich = gia = sl = tp = tr = None
    mtl = False
    if loai == "Lệnh chờ":
        dau = chon_mot("Điều kiện", ["<=", ">="], "<=", key=f"{k}_dau_{chieu}",
                       label_visibility="collapsed", format_func=lambda x: "≤" if x == "<=" else "≥")
        kich = o_gia("Giá kích hoạt", H.them_buoc(last, -2 if dau == "<=" else 2), f"kh_{chieu}_{dau}",
                     help="≤: kích hoạt khi giá khớp giảm tới mức này. ≥: khi giá khớp tăng tới mức này.")
        mtl = (mua or dau == "<=") and st.checkbox("Đặt MTL khi kích hoạt", key=f"{k}_mtl_{chieu}",
                                                   help="Khớp ngay theo giá thị trường thay vì LO ở giá đặt")
        if not mtl:
            gia = o_gia("Giá đặt", kich, f"gd_{chieu}_{dau}")
    elif loai == "Lệnh GTC":
        gia = o_gia("Giá đặt", last, f"gtc_{chieu}")
    elif loai == "Chốt lời / Cắt lỗ":
        cc = st.columns(2, gap="small")
        with cc[0]:
            sl = o_gia("Giá cắt lỗ (≤)", int(gm * (1 - min(max(1.5 * (atr or 3), 2), 10) / 100)), "sl")
        with cc[1]:
            tp = o_gia("Giá chốt lời (≥)", int(gm * 1.10), "tp")
    else:
        trp = st.number_input("Khoảng trailing (% dưới đỉnh giá)", 0.5, 30.0, 5.0, 0.5, key=f"{k}_trp")
        tr = gm * trp / 100
        st.caption(f"Mức dừng ban đầu {gia_k(LD.lam_tron(max(gm, last) - tr))}, tự nâng theo đỉnh.")
    toi_da = (int(tk.suc_mua / ((gia or tt.tran if mtl else gia or last) * 1.003)) // 100 * 100) if mua \
        else int(v.tong)
    kl = int(st.number_input("Khối lượng", min_value=0, max_value=max(toi_da, 0), step=100,
                             value=min(1000 if mua else int(v.tong) // 100 * 100, max(toi_da, 0)), key=f"{k}_kl_{chieu}"))
    cd = st.columns(2, gap="small")
    tu = cd[0].date_input("Từ ngày", value=san["ngay"], min_value=san["ngay"], key=f"{k}_tu", format="DD/MM/YYYY")
    den = cd[1].date_input("Đến ngày", value=san["ngay"] + timedelta(days=14), min_value=san["ngay"], key=f"{k}_den",
                           format="DD/MM/YYYY")
    st.caption(GIAI_DK[loai])
    gt = kl * (gia or kich or last)
    if loai == "Lệnh chờ" and ((dau == "<=" and last <= kich) or (dau == ">=" and last >= kich)):
        st.caption("Giá khớp hiện tại đã thỏa điều kiện: lệnh sẽ kích hoạt ngay ở ảnh chụp kế tiếp.")
    loi = ("Khối lượng phải lớn hơn 0." if kl <= 0 else "Ngày kết thúc phải sau ngày bắt đầu." if den < tu else
           "Giá cắt lỗ phải thấp hơn giá chốt lời." if sl and tp and sl >= tp else None)
    if loi:
        st.caption(loi)
    st.markdown(f"<div class='kl-lenh-muc' style='margin:2px 0 8px'><span>Giá trị lệnh <b>{so(gt)} đ</b></span></div>",
                unsafe_allow_html=True)
    if not st.button("Đặt mua" if mua else "Đặt bán", key="ws_dat_mua" if mua else "ws_dat_ban", width="stretch",
                     disabled=bool(loi), help="Lệnh điều kiện ảo: chỉ mô phỏng, không gửi đến sàn"):
        if len(dk):
            st.caption(f"Có {len(dk)} lệnh điều kiện: xem, sửa, hủy ở thẻ \"Sổ lệnh điều kiện\" bên dưới.")
        return
    chung = dict(chuoi_id=san["chuoi"], buoi_tao=san["buoi"], symbol=symbol, kl=kl, tao_ms=bay_gio, kiem_ms=bay_gio,
                 tu_ngay=tu.isoformat(), het_han=den.isoformat(), gia_mua=gm, dinh=max(gm, last), atr=atr)
    if loai == "Lệnh GTC":
        nk.tao_lenh_dk(loai="gtc_mua" if mua else "gtc_ban", sl_gh=gia, **chung)
    elif loai == "Lệnh chờ" and mua:
        nk.tao_lenh_dk(loai="mua_duoi" if dau == "<=" else "mua_tren", sl=kich, sl_gh=None if mtl else gia, **chung)
    elif loai == "Lệnh chờ":            # bán chờ: ≤ là dừng lỗ (stop / stop limit), ≥ là chốt lời ở giá đặt
        if dau == "<=":
            nk.tao_lenh_dk(loai="stop" if mtl else "stop_limit", sl=kich, sl_gh=None if mtl else gia, **chung)
        else:
            nk.tao_lenh_dk(loai="chot_loi", tp=kich, sl_gh=gia, **chung)
    elif loai == "Chốt lời / Cắt lỗ":
        nk.tao_lenh_dk(loai="oco", sl=sl, tp=tp, **chung)
    else:
        nk.tao_lenh_dk(loai="trailing_stop", trailing=tr, **chung)
    st.toast(f"Đã đặt {loai.lower()} {'mua' if mua else 'bán'} {so(kl)} {symbol}. Theo dõi ở Sổ lệnh điều kiện.")
    st.rerun(scope="app")


def _ds_dk(nk, dk: pd.DataFrame, tk, bay_gio: int) -> None:
    if not len(dk):
        st.caption("Chưa có lệnh điều kiện nào. Đặt ở khung bên phải, thẻ \"Lệnh điều kiện\".")
        return
    st.markdown("<div class='kl-nho-tieu' style='margin-top:10px'>Lệnh điều kiện của chuỗi phiên này</div>",
                unsafe_allow_html=True)
    for _, r in dk.sort_values("id", ascending=False).iterrows():
        con = r["trang_thai"] in LDK.CON_HIEU_LUC
        muc = LDK.muc_dung(r.to_dict())
        c = st.columns([0.5, 1.5, 1.1, 1.1, 1.6, 1.1, 0.8], vertical_alignment="center")
        c[0].write(f"#{int(r['id'])}")
        mua = r["loai"] in LDK.LOAI_MUA
        c[1].markdown(f"**{r['symbol']}** {so(r['kl'])} · {LDK.ten_loai(r['loai'])}")
        if r["loai"] in LDK.LOAI_GTC:
            c[2].markdown(f"LO <span class='kl-mono'>{gia_k(r['sl_gh'])}</span>", unsafe_allow_html=True)
            c[3].markdown(f"đến {pd.Timestamp(r['het_han']):%d/%m}" if r.get("het_han") else "", unsafe_allow_html=True)
        elif mua:
            c[2].markdown(f"Kích hoạt {'≤' if r['loai'] == 'mua_duoi' else '≥'} <span class='kl-mono'>{gia_k(r['sl'])}"
                          "</span>", unsafe_allow_html=True)
            c[3].markdown(f"Mua LO <span class='kl-mono' style='color:{TANG}'>{gia_k(r['sl_gh'])}</span>"
                          if pd.notna(r["sl_gh"]) else "Mua MTL", unsafe_allow_html=True)
        else:
            c[2].markdown(f"Dừng <span class='kl-mono' style='color:{GIAM}'>{gia_k(muc) if muc else '—'}</span>",
                          unsafe_allow_html=True)
            c[3].markdown(f"Chốt <span class='kl-mono' style='color:{TANG}'>{gia_k(r['tp']) if pd.notna(r['tp']) else '—'}"
                          "</span>", unsafe_allow_html=True)
        tt_ = LDK.TRANG_THAI.get(r["trang_thai"], r["trang_thai"])
        if mua:
            tt_ = {"kich_hoat": "Đã chạm, chờ giờ nhận lệnh", "da_dat": "Đã đặt lệnh mua"}.get(r["trang_thai"], tt_)
            tt_ += " (thiếu sức mua)" if r.get("ly_do") == "thieu_tien" else ""
        c[4].write(tt_
                   + (f" · lệnh #{int(r['lenh_id'])}" if pd.notna(r.get("lenh_id")) else "")
                   + (f" · sửa {len(r['sua'])} lần" if r["sua"] else ""))
        if con and r["trang_thai"] == "cho" and not mua and r["loai"] not in LDK.LOAI_GTC:
            with c[5].popover("Sửa"):
                _sua_dk(nk, r, tk, bay_gio)
        if con and c[6].button("Hủy", key=f"dk_huy_{int(r['id'])}"):
            nk.cap_nhat_lenh_dk(int(r["id"]), trang_thai="huy", kich_hoat_ms=bay_gio)
            st.rerun()


def _sua_dk(nk, r, tk, bay_gio: int) -> None:
    v = tk.vi_tri.get(r["symbol"])
    gia_ht = float(v.gia_hien or 0) if v else 0
    b = int(H.buoc_gia(gia_ht or 10000))
    moi_sl = moi_tp = None
    sl_cu = float(r["sl"]) if pd.notna(r["sl"]) else None
    if r["loai"] in ("oco", "stop", "stop_limit"):
        moi_sl = st.number_input("Dừng lỗ mới (đồng)", min_value=0, step=b, value=int(sl_cu or 0), key=f"dk_sl_{r['id']}")
    if r["loai"] in ("oco", "chot_loi"):
        moi_tp = st.number_input("Chốt lời mới (đồng)", min_value=0, step=b, value=int(r["tp"] or 0),
                                 key=f"dk_tp_{r['id']}")
    st.caption("Hạ dừng lỗ khi đang lỗ bị tính là gồng lỗ (tiêu chí D5).")
    if st.button("Lưu", key=f"dk_luu_{r['id']}", type="primary"):
        ghi = {"ts": DH.tu_ms(bay_gio).strftime("%Y-%m-%d %H:%M"), "sl_cu": sl_cu,
               "dang_lo": bool(gia_ht and r["gia_mua"] and gia_ht < float(r["gia_mua"]))}
        sua = {}
        if moi_sl and moi_sl != (sl_cu or 0):
            ghi["sl"] = sua["sl"] = float(moi_sl)
        if moi_tp and moi_tp != (r["tp"] or 0):
            ghi["tp"] = sua["tp"] = float(moi_tp)
        if sua:
            nk.cap_nhat_lenh_dk(int(r["id"]), **sua, sua=list(r["sua"]) + [ghi])
            st.rerun()
