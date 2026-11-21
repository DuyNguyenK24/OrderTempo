"""XEM LẠI một lần mô phỏng: giờ sàn ảo mở/đóng, lệnh tại giờ sàn ảo tương ứng, radar, nhận xét, kết luận."""

import json
from datetime import date, datetime

import pandas as pd
import streamlit as st

from src import cau_hinh as CH
from src.phan_tich.mo_phong import dong_ho as DH
from src.phan_tich.huan_luyen import nhan_xet as HL
from src.phan_tich.mo_phong import lenh_dk as LDK
from src.phan_tich.mo_phong import san_ao as SA
from src.phan_tich.lenh import lenh_dieu_kien as LD
from src.phan_tich.huan_luyen import tien_trien as TT

from src.giao_dien.thanh_phan import khung as KG
from src.giao_dien.thanh_phan import radar as RD
from src.giao_dien.thanh_phan import phieu as TP
from src.giao_dien.thanh_phan.chung import cho, CHU, GIAM, MAU, TANG, gia_k, gio, luoi_the, nguon_ngay, nhat_ky, pct, so, the, tien
from src.giao_dien.trang.san_mo_phong import _gio_phut, _ngay, ket_qua_buoi, so_thu_tu

TEN_MAU = {"do": "Đỏ", "vang": "Vàng", "xanh": "Xanh", "xam": "—"}


def hien(ctx, dn) -> None:
    nk = nhat_ky()
    ds = nk.ds_buoi_tap()
    ds = ds[ds["ket_thuc_ms"].notna()] if len(ds) else ds
    if ds.empty:
        st.info("Chưa có lần mô phỏng nào đã kết thúc.")
        st.page_link(KG.TRANG["san"], label="Sang Sàn mô phỏng", icon=":material/arrow_forward:")
        return
    lan = TT.lan_cua(nk)
    stt = so_thu_tu(nk)
    ds_lan = sorted({lan[int(x)] for x in ds["id"]}, reverse=True)
    bid = st.session_state.get("xem_buoi")
    if bid not in lan or lan[bid] not in ds_lan:
        bid = int(ds["id"].max())
    c = st.columns([1.2, 1.2, 1.2, 1.1, 1, 1])
    c[0].page_link(KG.TRANG["san"], label="← Nhật ký huấn luyện")
    l_chon = c[1].selectbox("Lần tập", ds_lan, index=ds_lan.index(lan[bid]), key="xl_chon", label_visibility="collapsed",
                            format_func=lambda i: f"Lần tập #{stt.get(i, i)}")
    phien = [int(x) for x in nk.chuoi(l_chon)["id"] if int(x) in set(ds["id"].astype(int))]
    if bid not in phien:
        bid = phien[-1]
    bid = c[2].selectbox("Phiên", phien, index=phien.index(bid), key=f"xl_phien_{l_chon}", label_visibility="collapsed",
                         format_func=lambda i: f"Phiên {_ngay(nk.buoi(i)['ngay_du_lieu'])} ({phien.index(i) + 1}/{len(phien)})")
    st.session_state["xem_buoi"] = bid
    b = nk.buoi(bid)
    kq = ket_qua_buoi(nk, b)
    qua_khu = b["kieu"] == SA.QUA_KHU
    ngay = date.fromisoformat(b["ngay_du_lieu"])
    if c[3].button("Tập lại phiên này", width="stretch", disabled=not qua_khu, key="xl_lai"):
        st.session_state["mo_san"] = {"ngay": ngay, "gio": DH.tu_ms(int(b["bat_dau_ms"])).time().replace(second=0)}
        KG.di("san")
    ch = nk.chuoi(b["chuoi_id"])
    cuoi_chuoi = int(ch["id"].iloc[-1]) == bid and ch["ket_thuc_ms"].notna().all()
    ke = SA.phien_ke_tiep(ngay) if qua_khu and cuoi_chuoi else None
    if c[4].button("Sang phiên kế tiếp", width="stretch", disabled=ke is None, key="xl_ke",
                   help=(f"Mở phiên {ke:%d/%m/%Y}, giữ tiền mặt, cổ phiếu và lệnh điều kiện" if ke else
                         "Chỉ có ở phiên cuối của chuỗi khi còn phiên dữ liệu phía sau")):
        from src.giao_dien.trang import san_lam_viec as SL
        with cho("Đang chuẩn bị phiên kế tiếp"):
            SL.sang_phien_ke(nk, bid)
        KG.di("san")
    if c[5].button("Mở sàn mới", type="primary", width="stretch", key="xl_moi"):
        st.session_state["mo_san"] = {}
        KG.di("san")

    thuc = ""
    try:
        a = datetime.fromisoformat(b["tao_luc"])
        z = datetime.fromisoformat(b["ket_thuc_thuc"]) if b.get("ket_thuc_thuc") else None
        thuc = f" · thời gian thật {_gio_phut((z - a).total_seconds() / 3600)}" if z else ""
    except (TypeError, ValueError):
        pass
    tieu = (f"Phiên {ngay:%d/%m/%Y}" if qua_khu else f"Thời điểm hiện tại · {ngay:%d/%m/%Y}")
    st.markdown(f"<div style='margin:6px 0 10px'><div style='font-size:12.5px;color:#7aa7ff;font-weight:600;"
                f"letter-spacing:.06em'>LẦN TẬP #{stt.get(l_chon, l_chon)}"
                f"{f' · PHIÊN {phien.index(bid) + 1}/{len(phien)}' if len(phien) > 1 else ''}</div><h1 style='margin:2px 0;font-size:28px'>{tieu}"
                f"</h1><div class='kl-chu-y'>Tập ngày {_ngay(b['tao_luc'])}{thuc} · vốn ảo {tien(b.get('von_ao'))} · "
                f"phí {so(b.get('phi_pct') or 0, 3)}%/chiều · đóng sàn: {b.get('ly_do_ket_thuc') or '—'}</div></div>",
                unsafe_allow_html=True)
    tk = kq["tai_khoan"]
    cp_truoc = kq.get("chi_phi_truoc_tb")
    st.markdown(luoi_the([
        the("Sàn ảo mở", gio(b["bat_dau_ms"]), f"giờ của phiên {ngay:%d/%m}"),
        the("Sàn ảo đóng", gio(b["ket_thuc_ms"]), b.get("ly_do_ket_thuc") or ""),
        the("Lệnh / khớp đủ", f"{kq['so_lenh']} / {kq['khop_du']}", f"{kq['mot_phan']} khớp một phần · {kq['huy']} hủy"),
        the("Chi phí thực hiện TV", pct(kq["chi_phi_tv"]),
            f"trung bình trước đó {pct(cp_truoc)}" if cp_truoc is not None else "lần tập đầu tiên",
            MAU["xanh"] if (kq["chi_phi_tv"] is not None and cp_truoc is not None and kq["chi_phi_tv"] < cp_truoc)
            else CHU),
        the("Kết quả ảo", tien(tk.lai_lo, dau=True), f"vốn ảo {tien(b.get('von_ao'))}",
            TANG if tk.lai_lo > 0 else GIAM if tk.lai_lo < 0 else CHU)]), unsafe_allow_html=True)

    if len(phien) > 1:
        tong = sum(ket_qua_buoi(nk, nk.buoi(i))["tai_khoan"].lai_lo for i in phien)
        st.markdown(f"<div class='kl-goi-y'><span>Cả lần tập: {len(phien)} phiên, "
                    f"{_ngay(nk.buoi(phien[0])['ngay_du_lieu'])} → {_ngay(nk.buoi(phien[-1])['ngay_du_lieu'])} · kết quả ảo "
                    f"<b style='color:{TANG if tong > 0 else GIAM if tong < 0 else CHU}'>{tien(tong, dau=True)}</b>. "
                    "Các ô ở trên là của riêng phiên đang chọn (tài sản cuối phiên − đầu phiên).</span></div>",
                    unsafe_allow_html=True)
    _ky_luat(nk, b["chuoi_id"], bid)

    l = kq["lenh"]
    if l.empty:
        st.info("Lần này không có lệnh nào.")
        return
    ma = sorted(set(l["symbol"]))
    c = st.columns([3, 1])
    c[0].markdown(f"**Diễn biến trên sàn ảo** <span style='font-size:12.5px;color:#8a93a5'>· ▲ mua · ▼ bán · đặt tại "
                  "giờ sàn ảo tương ứng</span>", unsafe_allow_html=True)
    sym = c[1].selectbox("Mã", ma, key="xl_ma", label_visibility="collapsed") if len(ma) > 1 else ma[0]
    try:
        nguon = nguon_ngay(ngay)
        diem = [{"t": DH.tu_ms(int(r["ts_dat_ms"])).replace(tzinfo=None), "gia": r["gia_tb_tt"] or r["p_d"],
                 "mua": r["chieu"] == "MUA", "nhan": f"#{r['id']}"} for _, r in l.iterrows()
                if r["symbol"] == sym and (r["gia_tb_tt"] or r["p_d"])]
        TP.bieu_do_gia(nguon, sym, int(b["ket_thuc_ms"]), diem, tu_ms=int(b["bat_dau_ms"]), key=f"xl_gia_{bid}_{sym}",
                       cao=300)
    except FileNotFoundError:
        st.caption("Không còn file dữ liệu của ngày này để vẽ diễn biến.")

    st.markdown("**Các lệnh trong lần tập**")
    st.dataframe(_bang_lenh(l), hide_index=True, width="stretch",
                 column_config={"Nhận xét": st.column_config.TextColumn(width="large")})
    st.caption("Chi phí thực hiện so với giá quyết định (giá giữa lúc bạn chốt ý định lệnh), kịch bản khớp "
               + ("thận trọng" if (b.get("kich_ban") or "TT") == "TT" else "lạc quan (theo Điều chỉnh)")
               + ". Dương = tốn, âm = lợi.")

    c1, c2 = st.columns([1, 1.3], gap="large")
    with c1:
        st.markdown("**Radar lần này** <span style='font-size:12.5px;color:#8a93a5'>· nét đứt: tổng các lần trước</span>",
                    unsafe_allow_html=True)
        r = kq.get("radar")
        if r:
            truoc = _radar_truoc(nk, bid)
            RD.ve([{"ten": TT.TEN_HL[k], "diem": r.get(k), "mota": TT.MO_TA_HL[k]} for k, _ in HL.TRUC_HL], TT.NAC_HL,
                  key=f"xl_radar_{bid}", so_sanh=[truoc.get(k) for k, _ in HL.TRUC_HL] if truoc else None,
                  nhan_chinh="Lần này", nhan_so_sanh="Các lần trước")
            RD.cach_tinh(HL.TRUC_HL, kq.get("can_cu"), f"xl_{bid}")
            if kq["so_ket_thuc"] < CH.tham_so("huan_luyen", "toi_thieu_lenh"):
                st.caption(f"Chỉ có {kq['so_ket_thuc']} lệnh đã kết thúc: radar lần này mang tính tham khảo.")
        else:
            st.caption("Chưa có lệnh kết thúc để vẽ radar.")
    with c2:
        st.markdown("**Nhận xét**")
        if kq["nhan_xet"]:
            st.markdown("".join(f"<div class='kl-nx'><i style='background:"
                                f"{MAU['xanh'] if x['loai'] == 'tot' else '#7ab8d9' if x['loai'] == 'xanh' else MAU['vang']}"
                                f"'></i><span>{x['cau']}</span></div>" for x in kq["nhan_xet"]), unsafe_allow_html=True)
        st.markdown(f"<div class='kl-ket-luan' style='margin-top:12px'><div class='nhan'>KẾT LUẬN LẦN NÀY</div>"
                    f"<p>{kq['ket_luan']}</p></div>", unsafe_allow_html=True)

    with st.expander("Xem chi tiết (chuyên sâu)"):
        _chuyen_sau(nk, l, tk)


def _ky_luat(nk, chuoi_id: int, bid: int) -> None:
    """Điểm kỷ luật thoát lệnh (dừng lỗ – chốt lời) của mọi vị thế trong chuỗi phiên."""
    ds = LDK.cham_chuoi(nk, chuoi_id)
    if not ds:
        return
    diem = [x["cham"]["diem"] for x in ds if x["cham"]["diem"] is not None]
    tb = sum(diem) / len(diem) if diem else None
    KG.tieu_de("Kỷ luật thoát lệnh", f"{len(ds)} vị thế trong chuỗi phiên · điểm trung bình "
               f"{f'{tb:.0f}/100' if tb is not None else '—'} · 6 tiêu chí, chấm cách quản trị rủi ro chứ không chấm lãi lỗ")
    for x in ds:
        d, c = x["dk"], x["cham"]
        ten = LDK.LOAI.get(d["loai"], LD.LOAI.get(d["loai"], d["loai"]))
        ket = LDK.TRANG_THAI.get(d.get("trang_thai"), "Không đặt lệnh điều kiện")
        with st.expander(f"{d['symbol']} · {so(d['kl'])} cp · {ten} · {ket} · điểm "
                         f"{c['diem'] if c['diem'] is not None else '—'}/100", expanded=d["loai"] == "khong"):
            hang = []
            for t in c["tieu_chi"]:
                mau = "xam" if t["dat"] is None else ("xanh" if t["dat"] else "do")
                chu = "Không áp dụng" if t["dat"] is None else ("Đạt" if t["dat"] else "Chưa đạt")
                hang.append(f"<div class='kl-nx'><i style='background:{MAU[mau]}'></i><span><b>{t['ten']}</b> · {chu} · "
                            f"{t['giai_thich']}</span></div>")
            st.markdown("".join(hang), unsafe_allow_html=True)
            if x["gia_ban"] and d.get("gia_mua"):
                st.caption(f"Giá vốn {gia_k(d['gia_mua'])} → bán {gia_k(x['gia_ban'])} "
                           f"({pct(100 * (x['gia_ban'] / float(d['gia_mua']) - 1))}, chưa phí thuế)")
    st.caption("Căn cứ: giới hạn rủi ro mỗi lệnh theo % vốn (Elder 1993; Tharp 2007), dừng lỗ theo bội số ATR "
               "(Wilder 1978), hiệu ứng phân bổ — gồng lỗ, chốt lời non (Shefrin & Statman 1985; Odean 1998).")


def _radar_truoc(nk, bid: int) -> dict | None:
    l = nk.ds_lenh()
    l = l[l["buoi_tap_id"].notna() & (l["buoi_tap_id"] < bid)] if len(l) else l
    d = HL.chuan_bi(l) if len(l) else pd.DataFrame()
    return HL.radar(d) if len(d) >= 3 else None


def _nx_lenh(r, tv: float | None) -> str:
    p = json.loads(r["phieu_json"]) if r.get("phieu_json") else {}
    do = [t["ten_hien_thi"].lower() for t in p.get("truc") or [] if t.get("mau") == "do"]
    o = []
    if do:
        o.append(f"Đặt khi trục {', '.join(do)} đỏ.")
    if pd.notna(r.get("tong_pct")) and tv is not None and r["tong_pct"] > max(2 * tv, tv + 0.1):
        o.append("Tốn hơn nhiều so với các lệnh khác.")
    sf = json.loads(r["shortfall_json"]) if r.get("shortfall_json") else {}
    if (sf.get("co_hoi") or 0) > 0:
        o.append("Phần không khớp làm lỡ giá.")
    if r["loai"] == "LO" and r["trang_thai"] == "KHOP_DU" and pd.notna(r.get("ts_hieu_luc_ms")) and \
            pd.notna(r.get("ts_ket_thuc_ms")) and not (p.get("uoc_tinh") or {}).get("chu_dong"):
        ph = (r["ts_ket_thuc_ms"] - r["ts_hieu_luc_ms"]) / 60000
        o.append(f"LO chờ khớp đủ sau {ph:.0f} phút." if ph >= 1 else "LO chờ khớp đủ trong chưa đầy 1 phút.")
    if not o and pd.notna(r.get("tong_pct")) and tv is not None and r["tong_pct"] <= tv:
        o.append("Chi phí thấp hơn trung vị của buổi.")
    return " ".join(o)


def _bang_lenh(l: pd.DataFrame) -> pd.DataFrame:
    tv = float(l["tong_pct"].median()) if l["tong_pct"].notna().any() else None
    rows = []
    for _, r in l.sort_values("ts_dat_ms").iterrows():
        sf = json.loads(r["shortfall_json"]) if r["shortfall_json"] else {}
        mua = r["chieu"] == "MUA"
        trang = {"KHOP_DU": "Khớp đủ", "KHOP_MOT_PHAN": "Khớp một phần", "DA_HUY": "Đã hủy",
                 "HUY_TU_DONG": "Tự hủy", "HET_HAN": "Hết hạn"}.get(r["trang_thai"], r["trang_thai"])
        if r["kl_khop_tt"] and r["trang_thai"] != "KHOP_DU":
            trang += f" {so(r['kl_khop_tt'])}/{so(r['kl'])}"
        rows.append({"#": int(r["id"]), "Giờ sàn ảo": gio(r["ts_dat_ms"]),
                     "Lệnh": f"{'Mua' if mua else 'Bán'} {r['symbol']} {so(r['kl'])} {r['loai']}"
                             + (f" {gia_k(r['gia'])}" if r["loai"] == "LO" else ""),
                     "Phiếu lúc đặt": TEN_MAU[TP.mau_phieu(r["phieu_json"])],
                     "Kết quả khớp": f"{trang} {gio(r['ts_ket_thuc_ms'], False) if pd.notna(r['ts_ket_thuc_ms']) else ''}",
                     "Giá TB": gia_k(r["gia_tb_tt"]) or "—", "Chậm trễ": pct(sf.get("cham_tre_pct")),
                     "Khớp lệnh": pct(sf.get("khop_lenh_pct")), "Cơ hội": pct(sf.get("co_hoi_pct")),
                     "Phí thuế": pct(sf.get("phi_thue_pct")), "Tổng": pct(sf.get("tong_pct")),
                     "Nhận xét": _nx_lenh(r, tv)})
    return pd.DataFrame(rows)


def _chuyen_sau(nk, l: pd.DataFrame, tk) -> None:
    rows = []
    for _, r in l.iterrows():
        lq = json.loads(r["shortfall_lq_json"]) if r["shortfall_lq_json"] else {}
        rows.append({"#": int(r["id"]), "Tổng TT (đồng)": so(r["tong_dong"]), "Tổng LQ %": pct(lq.get("tong_pct")),
                     "VWAP khoảng": gia_k(r["vwap_khoang"]), "Lệch VWAP khoảng": pct(r["lech_vwap_pct"]),
                     "VWAP ngày": gia_k(r["vwap_ngay"]), "Phần thị trường chung (đồng)": so(r["thi_truong_dong"]),
                     "Giá quyết định": gia_k(r["p_d"]), "Giá lúc hiệu lực": gia_k(r["p_a"])})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("TT = kịch bản khớp thận trọng, LQ = lạc quan (cận trên). VWAP khoảng = giá bình quân thị trường từ lúc "
               "lệnh có hiệu lực đến lúc kết thúc. Phần thị trường chung = β × biến động VN30 trong khoảng đó; β của từng mã ước từ "
               "lợi suất ngày 60 phiên trước so với VN30, điều chỉnh Blume (0,67·β + 0,33); thiếu lịch sử thì β = 1.")
    v = nk.ds_vong()
    v = v[v["lenh_mua_id"].isin(l["id"]) | v["lenh_ban_id"].isin(l["id"])] if len(v) else v
    if len(v):
        st.markdown("**Trọn vòng mua–bán**")
        st.dataframe(pd.DataFrame({"Mã": v["symbol"], "KL": v["kl"].map(so),
                                   "Mua → Bán": [f"{gia_k(a)} → {gia_k(b)}" for a, b in zip(v["gia_mua"], v["gia_ban"])],
                                   "Phần quyết định": v["phan_quyet_dinh"].map(so),
                                   "Phần thực hiện": v["phan_thuc_hien"].map(so), "Phí thuế": v["phi_thue"].map(so),
                                   "Kết quả": v["ket_qua"].map(so)}), hide_index=True, width="stretch")
    vt = tk.bang_vi_tri()
    st.markdown(f"**Tài khoản ảo lúc đóng sàn** · tiền mặt {so(tk.tien)} đ · giá trị cổ phiếu {so(tk.gt_cp)} đ · "
                f"phí {so(tk.phi)} đ · thuế {so(tk.thue)} đ")
    if len(vt):
        st.dataframe(vt.rename(columns={"symbol": "Mã", "co_san": "Có sẵn", "da_mua": "Mua", "da_ban": "Bán",
                                        "tong": "Nắm giữ", "ban_duoc": "Bán được", "gia_von": "Giá vốn",
                                        "gia_hien": "Giá cuối", "gia_tri": "Giá trị"}), hide_index=True, width="stretch")
