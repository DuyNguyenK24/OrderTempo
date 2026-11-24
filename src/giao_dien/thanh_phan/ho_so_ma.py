"""
HỘP CHI TIẾT MỘT MÃ (bật lên khi bấm vào mã trên bảng giá, ở Trang chủ, Sàn mô phỏng và Thị trường chuyên sâu).
Thẻ "Giao dịch": biểu đồ nến/đường + MA, độ sâu thị trường, danh sách khớp lệnh. Các thẻ còn lại:

  - Thông tin cơ bản từ NEO API: tên, sàn, trạng thái, TC/trần/sàn, mở/cao/thấp, KL & GT khớp, giá bình quân,
    khối ngoại (mua/bán/ròng, room còn lại), KL niêm yết -> vốn hóa ước tính.
  - Diễn biến giá trong ngày + sổ lệnh 3 bước giá.
  - Radar "điều kiện đặt lệnh lúc này" (0 = thuận lợi, 100 = bất lợi) và phân tích sơ bộ bằng lời.
  - Bảng chỉ số vi cấu trúc cho người dùng chuyên sâu (bật "Xem chi tiết").
  - Bối cảnh lịch sử từ SSI (nếu đã tải): nến ngày 1 năm, khối lượng/biến động so với chính mã cùng giờ,
    lịch thanh khoản theo khung 15 phút, khối ngoại ròng và tỷ lệ đặt mua/bán 20 phiên, sự kiện quyền.

Chỉ mô tả trạng thái thị trường để người dùng đặt lệnh có kỷ luật hơn; KHÔNG phải khuyến nghị mua bán.
"""

import datetime as _dt
import math
import re

import pandas as pd
import streamlit as st

from src import cau_hinh as CH
from src.du_lieu import lich_su as LS
from src.phan_tich.thi_truong import boi_canh as BC
from src.phan_tich.thi_truong import so_ngang as TT
from src.phan_tich.thi_truong.moc import KhoMoc

from src.giao_dien.thanh_phan import bieu_do as BD
from src.giao_dien.thanh_phan import nhan_dinh as NDH
from src.giao_dien.thanh_phan import radar as RD
from src.giao_dien.thanh_phan import the_ma as TM
from src.giao_dien.thanh_phan.chung import (chon_mot, moc_the, CHU, CHU_PHU, GIAM, MAU, SAN, TANG, TC, TRAN, conn_th, gia_k, gio,
                                            luoi_the, mau_gia, nhan, pct, so, the, tien)

NAC_DK = [(0, 50, "Thuận lợi", "Tốt hơn hoặc bằng mức thường gặp của chính mã."),
          (50, 75, "Bình thường", "Trong khoảng thường gặp."),
          (75, 90, "Cần chú ý", "Bất lợi hơn 3/4 số lần so sánh: cân nhắc chờ hoặc chia nhỏ lệnh."),
          (90, 101, "Bất lợi", "Thuộc nhóm 10% bất lợi nhất.")]
TRUC_DK = [("Spread (bước giá)", "Chênh lệch mua–bán", "Spread hiện tại so với thường lệ: cao = mua bán ngay tốn hơn."),
           ("Độ sâu 3 bước bên bán (tr đ)", "Sổ mỏng (bên bán)",
            "Lượng chào bán ở 3 bước giá tốt nhất ít hơn thường lệ: lệnh mua lớn dễ đẩy giá."),
           ("Độ sâu 3 bước bên mua (tr đ)", "Sổ mỏng (bên mua)",
            "Lượng đặt mua ở 3 bước giá tốt nhất ít hơn thường lệ: lệnh bán lớn dễ đạp giá."),
           ("Biến động 5 phút (%)", "Biến động", "Dao động giá 5 phút qua so với thường lệ."),
           ("Giá trị khớp mỗi phút (tr đ)", "Thanh khoản thấp", "Giá trị khớp phút gần nhất thấp hơn thường lệ."),
           ("Tỷ lệ mua chủ động 5 phút (%)", "Lệch dòng lệnh",
            "Mức lệch giữa lệnh mua chủ động và bán chủ động 5 phút qua (0 = cân bằng).")]


def _v(r, c):
    if r is None:
        return None
    x = r.get(c)
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else x


def _o(ten: str, gt: str, mau: str = CHU, phu: str = "") -> str:
    return (f"<div class='kl-o'><span>{ten}</span><b style='color:{mau}'>{gt}</b>"
            + (f"<small>{phu}</small>" if phu else "") + "</div>")


def _nhom(ten: str, o: list[str]) -> str:
    return f"<div class='kl-nho-tieu' style='margin-top:6px'>{ten}</div><div class='kl-o-luoi'>{''.join(o)}</div>"


def _noi_bat(symbol: str, ngay: str, gia, tc, cao, thap, gt, nn, the4: str) -> None:
    """Hàng thẻ lớn: những con số quyết định cách đặt lệnh, so với chính mã và toàn HOSE."""
    sl = NDH.so_lieu_ma(symbol, ngay)
    gt20 = sl.get("thanh_khoan")
    bien = 100 * (cao - thap) / tc if cao and thap and tc else None
    bd = sl.get("bien_dong")
    dl = sl.get("dong_luong")
    o = [the("Giá trị khớp", tien(gt), f"{gt / gt20:.1f}× TB 20 phiên" if gt and gt20 else "chưa có TB 20 phiên",
             MAU["vang"] if gt and gt20 and not 0.6 <= gt / gt20 <= 1.6 else CHU),
         the("Biên độ trong ngày", pct(bien) if bien is not None else "—",
             f"thường lệ ±{so(bd, 2)}%/ngày" if bd is not None and not pd.isna(bd) else "(cao − thấp) / tham chiếu",
             MAU["vang"] if bien is not None and bd and bien > 2 * bd else CHU),
         the("Khối ngoại ròng", tien(nn, dau=True) if nn is not None else "—", "trong phiên",
             TANG if (nn or 0) > 0 else GIAM if (nn or 0) < 0 else CHU),
         the("Động lượng 20 phiên", pct(dl) if dl is not None and not pd.isna(dl) else "—", "thay đổi giá",
             TANG if (dl or 0) > 0 else GIAM if (dl or 0) < 0 else CHU),
         the4]
    st.markdown(luoi_the(o, rong=150), unsafe_allow_html=True)


def _diem_dk(dk: pd.DataFrame) -> list[dict]:
    r = dk.set_index("chi_so")
    out = []
    for ten, hien, mota in TRUC_DK:
        if ten not in r.index:
            continue
        x = r.loc[ten]
        d = x["diem"]
        if ten.startswith("Tỷ lệ mua chủ động"):
            d = None if pd.isna(x["hien_tai"]) else min(100.0, abs(float(x["hien_tai"]) - 50) * 2)
        moc = x.get("moc")
        ghi = {"M1": " So với 10 phiên trước, cùng khung giờ.", "M2": " So với các phút đã qua hôm nay (chưa đủ lịch "
               "sử nhiều phiên)."}.get(moc, "")
        le = int(x["le"]) if pd.notna(x.get("le")) else 0
        nay = None if pd.isna(x["hien_tai"]) else float(x["hien_tai"])
        thuong = x["tv_m1"] if moc == "M1" else x["hom_nay"]
        so_lieu = (f" Hiện tại: {so(nay, le)}" + (f"; thường: {so(thuong, le)}" if pd.notna(thuong) else "") + "."
                   if nay is not None else " Chưa có số liệu.")
        if ten.startswith("Tỷ lệ mua chủ động") and nay is not None and abs(nay - 50) >= 10:
            mua = nay > 50
            so_lieu += (f" Dòng lệnh đang nghiêng về {'MUA' if mua else 'BÁN'} chủ động: bất lợi cho người "
                        f"{'mua' if mua else 'bán'} (đuổi giá thì trả đắt, đặt chờ ở giá {'mua' if mua else 'bán'} 1 khó "
                        f"khớp); thuận lợi cho lệnh {'bán' if mua else 'mua'} chờ.")
        if ten.startswith("Spread (bước") and nay is not None and nay <= 1.0001:
            so_lieu += " Đang chênh 1 bước giá, nhỏ nhất có thể nên 0 điểm."
        elif d is None or pd.isna(d):
            so_lieu += " Chưa đủ dữ liệu để so (cần ≥ 10 phút trong ngày hoặc lịch sử nhiều phiên)."
        out.append({"ten": hien, "diem": None if d is None or pd.isna(d) else float(d), "mota": mota + ghi + so_lieu})
    return out


def _phan_tich(nguon, symbol: str, anh, dk: pd.DataFrame, radar: list[dict]) -> list[str]:
    tt = nguon.thong_tin_ma(symbol)
    o = []
    last, tc = _v(anh, "last_price"), (tt.tham_chieu if tt else None)
    hi, lo, avg = _v(anh, "high_price"), _v(anh, "low_price"), _v(anh, "avg_price")
    if last and tc:
        p = 100 * (last - tc) / tc
        cau = f"Giá {gia_k(last)} ({'+' if p > 0 else ''}{pct(p)} so với tham chiếu)"
        if hi and lo and hi > lo:
            vi_tri = 100 * (last - lo) / (hi - lo)
            cau += (f", đang ở {'gần đỉnh' if vi_tri >= 75 else 'gần đáy' if vi_tri <= 25 else 'giữa'} biên độ "
                    f"trong ngày ({gia_k(lo)}–{gia_k(hi)})")
        o.append(cau + ".")
    if last and avg:
        o.append(f"Giá khớp {'cao hơn' if last > avg else 'thấp hơn' if last < avg else 'bằng'} giá bình quân phiên "
                 f"({gia_k(avg)}): " + ("bên mua đang chấp nhận trả giá cao hơn mức trung bình của ngày."
                                        if last > avg else "bên bán đang chấp nhận giá thấp hơn mức trung bình của ngày."
                                        if last < avg else "giá đang cân bằng quanh mức trung bình."))
    gt = _v(anh, "total_val")
    th = conn_th()
    if gt and th is not None:
        tb = KhoMoc(th).gt_khop_ngay_tb(symbol, nguon.ngay)
        if tb:
            o.append(f"Thanh khoản đạt {tien(gt)} ({100 * gt / tb:.0f}% trung bình cả phiên của 10 phiên gần nhất).")
            # Phân tích khối lượng: biến động giá có được thanh khoản xác nhận không (so với mức thường lệ đến giờ này)
            ts = _v(anh, "ts_ms")
            phan = _phan_phien_da_qua(int(ts)) if ts else None
            # Mức thường lệ ĐẾN GIỜ NÀY: lấy từ nến 1 phút các phiên trước (khối lượng trong ngày dồn vào đầu và cuối
            # phiên, không rải đều theo thời gian); chưa có lịch sử phút thì mới ước theo phần thời gian đã qua.
            kl, ty = _v(anh, "total_vol"), None
            if kl and ts:
                ty = BC.bat_thuong(symbol, nguon.ngay.isoformat(), BC.hhmm_cua(int(ts)), kl).get("kl_tuong_doi")
            if ty is None and phan:
                ty = gt / (tb * phan)
            if last and tc and ty and abs(100 * (last - tc) / tc) >= 1:
                huong = "tăng" if last > tc else "giảm"
                if ty >= 1.2:
                    o.append(f"Giá {huong} kèm thanh khoản cao hơn thường lệ (khoảng {ty:.1f} lần mức thường thấy đến giờ này)"
                             f": theo nguyên lý phân tích khối lượng, biến động được khối lượng xác nhận.".replace(".", ",", 1))
                elif ty <= 0.8:
                    o.append(f"Giá {huong} nhưng thanh khoản thấp hơn thường lệ (khoảng {ty:.1f} lần): biến động chưa được "
                             "khối lượng xác nhận, giá dễ đảo chiều và sổ lệnh thường mỏng.".replace(".", ",", 1))
    nr = _v(anh, "f_net_val")
    if nr:
        o.append(f"Khối ngoại {'mua ròng' if nr > 0 else 'bán ròng'} {tien(abs(nr))}.")
    cao = sorted([t for t in radar if t["diem"] is not None and t["diem"] >= 75], key=lambda t: -t["diem"])
    if cao:
        ds = [f"{re.sub(r'\s*\((.*?)\)', r' \1', t['ten']).lower()} ({t['diem']:.0f} điểm)" for t in cao]
        o.append("Lưu ý thực thi: " + (", ".join(ds[:-1]) + " và " + ds[-1] if len(ds) > 1 else ds[0])
                 + " — nên chia nhỏ khối lượng hoặc ưu tiên lệnh LO chờ.")
    elif radar:
        o.append("Điều kiện đặt lệnh lúc này không có gì bất thường so với thường lệ của mã.")
    return o


def _anh_day_du(nguon, symbol: str, bay_gio: int):
    """Ảnh mới nhất của mã, bổ sung các cột khối ngoại/giá bình quân từ ảnh toàn thị trường nếu thiếu."""
    anh = nguon.anh_cuoi(symbol, bay_gio)
    try:
        cac = nguon.anh_cac_ma(bay_gio)
        r = cac[cac["symbol"] == symbol]
    except Exception:  # noqa: BLE001
        r = pd.DataFrame()
    if len(r):
        r = r.iloc[-1]
        if anh is None:
            return r
        anh = anh.copy()
        for c, v in r.items():
            if c not in anh.index or anh.get(c) is None or (isinstance(anh.get(c), float) and math.isnan(anh.get(c))):
                anh[c] = v
    if anh is not None:      # ghi bằng SSI: không có khối ngoại trong phiên -> sau 14:45 lấy tổng hợp ngày SSI (như bảng giá)
        from src.giao_dien.thanh_phan import bang_gia as BG
        d = pd.DataFrame([anh])
        BG._nn_cuoi_ngay(d, nguon.ngay, bay_gio)
        anh = d.iloc[0]
    return anh


def _ssi_quy_mo(symbol: str, ngay: str, bay_gio: int) -> tuple[float | None, float | None]:
    """(Room NN còn, KL niêm yết) từ SSI khi nguồn trong ngày không có (ghi bằng SSI). Room: ngày gần nhất SSI có số,
    chỉ lấy chính ngày đang xem sau 14:45 (trước đó là nhìn trước); KL niêm yết: danh mục mã SSI."""
    if not LS.co_lich_su():
        return None, None
    from datetime import datetime, time
    het = bay_gio >= int(datetime.combine(datetime.fromisoformat(ngay).date(), time(14, 45), CH.VN_TZ).timestamp() * 1000)
    x = LS.ngay_ma(symbol, den=ngay)
    x = x[x["room_con"].notna() & ((x["ngay"] < ngay) | het)]
    dm = LS.dm_ma()
    ny = dm.loc[dm["symbol"] == symbol, "kl_niem_yet"]
    f = lambda v: float(v) if v is not None and pd.notna(v) and v else None  # noqa: E731
    return (f(x.iloc[-1]["room_con"]) if len(x) else None), (f(ny.iloc[0]) if len(ny) else None)


def _phan_phien_da_qua(ts_ms: int) -> float | None:
    """Tỷ lệ thời gian khớp lệnh đã qua trong ngày (09:00–11:30, 13:00–14:45 = 255 phút)."""
    from src.phan_tich.mo_phong.dong_ho import tu_ms
    t = tu_ms(ts_ms)
    p = t.hour * 60 + t.minute
    da = max(0, min(p, 690) - 540) + max(0, min(p, 885) - 780)
    return da / 255 if da >= 15 else None


GD, DK, DT, LSU = "Giao dịch", "Điều kiện đặt lệnh", "Dòng tiền", "Lịch sử"
TAB = [GD, "Hồ sơ", "Cổ đông", LSU, "Thống kê", "Biến động", DT, DK, "Xếp hạng"]


THE_TM = ["Hồ sơ", "Cổ đông", "Thống kê", "Biến động", "Xếp hạng"]      # thẻ của the_ma (dữ liệu ngày SSI)


def the_tm(the: str, symbol: str, den: str, key: str, vn30=()) -> None:
    """Một thẻ thông tin mã của the_ma, số liệu tới hết ngày `den`."""
    {"Thống kê": lambda: TM.thong_ke(symbol, den, key), "Hồ sơ": lambda: TM.ho_so(symbol, den, vn30),
     "Cổ đông": lambda: TM.co_dong(symbol, den, key), "Biến động": lambda: TM.bien_dong(symbol, den, key),
     "Xếp hạng": lambda: TM.xep_hang(symbol, den, key)}[the]()


def hop(khoa: str, nguon, key: str, bay_gio_fn, lam_moi=None, dat=None, diem_fn=None, ssi_ngay: str | None = None) -> None:
    """HỘP CHI TIẾT MÃ (bấm vào mã trên bảng giá). Mở khi st.session_state[khoa] là một mã; đóng hộp thì xóa khóa.

    Gọi ở thân trang (ngoài fragment tự làm mới) để hộp không bị đóng khi bảng giá cập nhật; bên trong hộp có fragment
    riêng làm mới mỗi `lam_moi` giây. `dat(symbol)`: nút "Đặt lệnh" (sàn mô phỏng) chọn mã cho khung đặt lệnh.
    `ssi_ngay`: phiên chỉ có dữ liệu SSI (không có sổ lệnh NEO)."""
    symbol = st.session_state.get(khoa)
    if not symbol:
        return
    ten = (LS.bang_ngay(ssi_ngay).set_index("symbol")["ten"].get(symbol) if ssi_ngay else nguon.ten_ma(symbol)) or ""

    def dong():
        st.session_state.pop(khoa, None)

    @st.dialog(f"{symbol} · {ten}"[:90], width="large", on_dismiss=dong)
    def _hop():
        @st.fragment(run_every=lam_moi)
        def than():
            if ssi_ngay:
                ho_so_ssi(symbol, ssi_ngay, key)
                return
            bay_gio = bay_gio_fn()

            def nut_dat():
                if st.button("Đặt lệnh", type="primary", icon=":material/shopping_cart:", key=f"hop_dat_{key}",
                             width="stretch", help="Chọn mã này ở khung đặt lệnh của sàn mô phỏng"):
                    dat(symbol)
                    dong()
                    st.rerun()
            _chi_tiet(nguon, symbol, bay_gio, key, diem_fn(bay_gio) if diem_fn else None, nut_dat if dat else None)
        than()

    _hop()


def _dau_hop(nguon, symbol: str, anh, tt, s) -> None:
    """Đầu hộp: giá lớn + thay đổi, các mức giá trong phiên, khối lượng, khối ngoại (kiểu bảng điện công ty chứng khoán)."""
    tc, tran, san = (tt.tham_chieu, tt.tran, tt.san) if tt else (None, None, None)
    last = _v(anh, "last_price")
    m = mau_gia(last, tc, tran, san)
    doi = (last - tc) if last and tc else None
    nhan_ma = [nhan(str(s.get("exchange_code") or "HOSE"), "#4f8cff")]
    if symbol in nguon.vn30:
        nhan_ma.append(nhan("VN30", "#3987e5"))
    ng = NDH.nganh(symbol, nguon.ngay.isoformat())
    if ng:
        nhan_ma.append(nhan(ng, "#7a8496"))
    nr = _v(anh, "f_net_val")
    o = [("Sàn", gia_k(san), SAN), ("TC", gia_k(tc), TC), ("Trần", gia_k(tran), TRAN),
         ("TB", gia_k(_v(anh, "avg_price")), mau_gia(_v(anh, "avg_price"), tc, tran, san)),
         ("Mở", gia_k(_v(anh, "open_price")), mau_gia(_v(anh, "open_price"), tc, tran, san)),
         ("Cao", gia_k(_v(anh, "high_price")), mau_gia(_v(anh, "high_price"), tc, tran, san)),
         ("Thấp", gia_k(_v(anh, "low_price")), mau_gia(_v(anh, "low_price"), tc, tran, san)),
         ("Tổng KL", so(_v(anh, "total_vol")), CHU), ("GT khớp", tien(_v(anh, "total_val")), CHU),
         ("NN ròng", tien(nr, dau=True) if nr is not None else "—", TANG if (nr or 0) > 0 else GIAM if (nr or 0) < 0 else CHU)]
    st.markdown(
        f"<div class='kl-hop-dau'><div class='gia'><b class='kl-mono' style='color:{m}'>{gia_k(last) or '—'}</b>"
        f"<span class='kl-mono' style='color:{m}'>{'' if doi is None else f'{doi / 1000:+.2f} ({doi / tc * 100:+.2f}%)'}"
        f"</span></div>" + "".join(f"<div class='o'><span>{a}</span><b class='kl-mono' style='color:{c}'>{b or '—'}</b></div>"
                                   for a, b, c in o)
        + f"</div><div style='display:flex;gap:6px;flex-wrap:wrap;margin:2px 0 6px'>{''.join(nhan_ma)}</div>",
        unsafe_allow_html=True)


def do_sau(anh, tt) -> None:
    """Độ sâu thị trường 3 bước giá: dư mua / dư bán + bảng KL mua | giá mua | giá bán | KL bán."""
    if anh is None:
        st.caption("Chưa có sổ lệnh.")
        return
    tc, tran, san = (tt.tham_chieu, tt.tran, tt.san) if tt else (None, None, None)
    bv = [(_v(anh, f"bid_vol{i}") or 0) for i in (1, 2, 3)]
    av = [(_v(anh, f"ask_vol{i}") or 0) for i in (1, 2, 3)]
    du_m, du_b = sum(bv), sum(av)
    vmax = max(bv + av) or 1
    ty = 100 * du_m / (du_m + du_b) if du_m + du_b else 50
    hang = []
    for i in (1, 2, 3):
        pb, pa = _v(anh, f"bid_price{i}"), _v(anh, f"ask_price{i}")
        tb = (_v(anh, "bid_text1") if i == 1 and pb is None else None) or gia_k(pb)
        ta = (_v(anh, "ask_text1") if i == 1 and pa is None else None) or gia_k(pa)
        hang.append(
            f"<tr><td>{so(bv[i - 1]) if bv[i - 1] else ''}</td>"
            f"<td class='g' style='color:{mau_gia(pb, tc, tran, san)};background:linear-gradient(to left,"
            f"rgba(69,212,131,.22) {100 * bv[i - 1] / vmax:.0f}%,transparent 0)'>{tb}</td>"
            f"<td class='g' style='text-align:left;color:{mau_gia(pa, tc, tran, san)};background:linear-gradient(to right,"
            f"rgba(255,92,92,.22) {100 * av[i - 1] / vmax:.0f}%,transparent 0)'>{ta}</td>"
            f"<td>{so(av[i - 1]) if av[i - 1] else ''}</td></tr>")
    b1, a1 = _v(anh, "bid_price1"), _v(anh, "ask_price1")
    # Mất cân bằng sổ lệnh có trọng số (Cont, Kukanov & Stoikov 2014): bước giá xa hơn nặng ít hơn (1; 0,5; 0,25)
    w = (1.0, 0.5, 0.25)
    wb, wa = sum(x * v for x, v in zip(w, bv)), sum(x * v for x, v in zip(w, av))
    wobi = (wb - wa) / (wb + wa) if wb + wa else None
    wobi_txt = ("—" if wobi is None else f"<b style='color:{TANG if wobi > 0.2 else GIAM if wobi < -0.2 else CHU}'>"
                f"{wobi:+.2f}".replace(".", ",") + f"</b> ({'nghiêng mua' if wobi > 0.2 else 'nghiêng bán' if wobi < -0.2 else 'cân bằng'})")
    st.markdown(
        f"<div class='kl-do-sau'><div class='du'><span>Dư mua <b class='kl-mono'>{so(du_m)}</b></span>"
        f"<span>Dư bán <b class='kl-mono'>{so(du_b)}</b></span></div>"
        f"<div class='thanh'><i style='width:{ty:.0f}%;background:{TANG}'></i><i style='width:{100 - ty:.0f}%;"
        f"background:{GIAM}'></i></div><table><tr><th>KL</th><th>Giá mua</th><th style='text-align:left'>Giá bán</th>"
        f"<th>KL</th></tr>{''.join(hang)}</table><div class='phu'>Chênh lệch mua–bán: "
        f"{so(a1 - b1) + ' đ' if b1 and a1 else '—'}<br><span title='(Σ wₖ·KL mua − Σ wₖ·KL bán) / tổng, w = 1; 0,5; 0,25 "
        f"cho bước 1–3. +1: chỉ có bên mua, −1: chỉ có bên bán.'>Mất cân bằng sổ lệnh (WOBI): {wobi_txt}</span>"
        f"</div></div>", unsafe_allow_html=True)


def _khop_lenh(nguon, symbol: str, bay_gio: int, tt, n: int = 60) -> None:
    """Danh sách khớp lệnh dựng từ các ảnh chụp: mỗi lần tổng KL tăng là một lượt khớp; M/B = mua/bán chủ động
    (Lee & Ready trên dữ liệu gộp), '-' = khớp định kỳ ATO/ATC hoặc không xác định."""
    from src.phan_tich.thi_truong import chi_so as CS
    d = nguon.anh(symbol, bay_gio)
    if d.empty:
        st.caption("Chưa có giao dịch.")
        return
    a = CS.chieu_giao_dich(CS.chuan_hoa_anh(d.reset_index(drop=True)))
    a = a[a["dkl"] > 0]
    tc, tran, san = (tt.tham_chieu, tt.tran, tt.san) if tt else (None, None, None)
    tong_m, tong_b = a["kl_mua_cd"].sum(), a["kl_ban_cd"].sum()
    hang = []
    for r in a.tail(n).iloc[::-1].itertuples(index=False):
        g = r.last_price
        mb = "M" if r.kl_mua_cd > r.kl_ban_cd else "B" if r.kl_ban_cd > r.kl_mua_cd else "-"
        mm = TANG if mb == "M" else GIAM if mb == "B" else CHU_PHU
        doi = g - tc if g and tc else None
        hang.append(f"<tr><td>{gio(r.ts_ms)}</td><td style='color:{mau_gia(g, tc, tran, san)}'>{gia_k(g)}</td>"
                    f"<td style='color:{mau_gia(g, tc, tran, san)}'>{'' if doi is None else f'{doi / 1000:+.2f}'}</td>"
                    f"<td>{so(r.dkl)}</td><td style='color:{mm};text-align:center'>{mb}</td></tr>")
    st.markdown(
        f"<div class='kl-khop'><div class='tong'><span>KL {so(a['dkl'].sum())}</span><span style='color:{TANG}'>M {so(tong_m)}"
        f"</span><span style='color:{GIAM}'>B {so(tong_b)}</span></div><div class='cuon'><table><tr><th>Thời gian</th>"
        f"<th>Giá</th><th>+/-</th><th>KL</th><th>M/B</th></tr>{''.join(hang)}</table></div></div>",
        unsafe_allow_html=True)


def _amihud(symbol: str, den: str) -> str:
    v = NDH.so_lieu_ma(symbol, den).get("amihud")
    if v is None or pd.isna(v) or v <= 0:
        return "—"
    return f"≈ {so(1 / v, 1)} tỷ / 1%"


def nen_ls(symbol: str, ngay, anh=None) -> pd.DataFrame:
    """Nến ngày 1 năm TRƯỚC `ngay` (không nhìn trước dữ liệu trên sàn mô phỏng) + nến của chính ngày đó dựng từ ảnh
    chụp đến giờ đang xem. Trống nếu chưa có lịch sử của mã."""
    d = LS.nen_ngay(symbol, so_ngay=250, den=(ngay - _dt.timedelta(days=1)).isoformat()) if LS.co_lich_su() else pd.DataFrame()
    c = _v(anh, "last_price")
    if len(d) and c:
        o = _v(anh, "open_price") or c
        d = pd.concat([d, pd.DataFrame([{"ngay": ngay.isoformat(), "o": o, "h": _v(anh, "high_price") or max(o, c),
                                         "l": _v(anh, "low_price") or min(o, c), "c": c, "v": _v(anh, "total_vol") or 0}])],
                      ignore_index=True)
    return d


def cho_lich_su(symbol: str) -> None:
    """Mã chưa có nến ngày: tự tải riêng mã đó từ SSI ở chế độ nền và báo trạng thái (hộp tự làm mới khi xong)."""
    from src.giao_dien.thanh_phan import tu_dong as TD
    tt = TD.tai_ma(symbol)
    st.info({"dang_tai": f"Đang tự tải lịch sử 1 năm của {symbol} từ SSI (khoảng 5–15 giây). Biểu đồ ngày sẽ tự hiện khi xong.",
             "khong_khoa": "Chưa có khóa SSI trong .env (SSI_API_KEY, SSI_API_SECRET) nên chưa tải được lịch sử của mã này.",
             "gia_lap": "Dữ liệu giả lập không có lịch sử của mã này.",
             "that_bai": f"SSI không trả lịch sử cho {symbol} (xem logs/tu_dong_ssi_ma_{symbol}.log)."}[tt])
    if tt == "dang_tai":
        @st.fragment(run_every=3)
        def doi():
            if TD.tai_ma(symbol) != "dang_tai":
                st.cache_data.clear()
                st.rerun()
        doi()


def _chi_tiet(nguon, symbol: str, bay_gio: int, key: str, diem: list | None = None, nut=None) -> None:
    anh = _anh_day_du(nguon, symbol, bay_gio)
    tt = nguon.thong_tin_ma(symbol)
    try:
        s = nguon.static.loc[symbol]
    except KeyError:
        s = pd.Series(dtype=object)
    if nut:
        c1, c2 = st.columns([1, 0.13], vertical_alignment="center")
        with c1:
            _dau_hop(nguon, symbol, anh, tt, s)
        with c2:
            nut()
    else:
        _dau_hop(nguon, symbol, anh, tt, s)
    k_tab = f"hop_tab_{key}"
    st.tabs(TAB, key=k_tab, on_change="rerun")
    tab = st.session_state.get(k_tab) or TAB[0]      # chỉ tính thẻ đang mở (hộp tự làm mới)
    if tab in THE_TM:
        # sàn mô phỏng (có nút Đặt lệnh): số liệu ngày chỉ tới hết phiên trước ngày đang tập, không nhìn trước
        den = (nguon.ngay - _dt.timedelta(days=1)) if nut else nguon.ngay
        the_tm(tab, symbol, den.isoformat(), f"hsm_tm_{key}", nguon.vn30)
        moc_the(k_tab, tab)
        return
    if tab == GD:
        c1, c2, c3 = st.columns([1.75, 0.95, 1], gap="small")
        with c1:
            with st.container(horizontal=True, gap="small"):
                khung = chon_mot("Khung", ["Ngày", "Trong ngày"], "Ngày", key=f"hsm_khung_{key}",
                                 label_visibility="collapsed")
                kieu = chon_mot("Kiểu biểu đồ", ["Nến", "Đường"], "Nến", key=f"hsm_kieu_{key}",
                                label_visibility="collapsed") if khung == "Trong ngày" else "Nến"
            if khung == "Ngày":
                d = nen_ls(symbol, nguon.ngay, anh)
                if len(d) > 1:
                    BD.nen_ngay(d, key=f"hsm_ngay_{key}_{symbol}", cao=380, ma=True,
                                su_kien=LS.su_kien(symbol) if LS.co_lich_su() else None)
                    st.caption("Nến ngày 1 năm (SSI) kết hợp phiên hôm nay · MA20 (vàng), MA50 (xanh).")
                else:
                    cho_lich_su(symbol)
                    BD.gia_ma(nguon, symbol, bay_gio, diem, key=f"hsm_gia_{key}_{symbol}", cao=340)
            else:
                BD.gia_ma(nguon, symbol, bay_gio, diem, key=f"hsm_gia_{key}_{symbol}", cao=380,
                          kieu="nen" if kieu != "Đường" else "duong")
        with c2:
            st.markdown("<div class='kl-nho-tieu'>Độ sâu thị trường</div>", unsafe_allow_html=True)
            do_sau(anh, tt)
        with c3:
            st.markdown("<div class='kl-nho-tieu'>Khớp lệnh</div>", unsafe_allow_html=True)
            _khop_lenh(nguon, symbol, bay_gio, tt)
    elif tab == DK:
        tc = tt.tham_chieu if tt else None
        last = _v(anh, "last_price")
        dk = TT.dieu_kien_ma(nguon, symbol, bay_gio, conn_th())
        radar = _diem_dk(dk) if len(dk) else []
        _noi_bat(symbol, nguon.ngay.isoformat(), last, tc, _v(anh, "high_price"), _v(anh, "low_price"),
                 _v(anh, "total_val"), _v(anh, "f_net_val"),
                 the("Chênh lệch mua–bán", f"{so(dk.set_index('chi_so')['hien_tai'].get('Spread (bước giá)'), 1)} bước"
                     if len(dk) else "—", "trung vị 60 giây"))
        c1, c2 = st.columns([1, 1.1], gap="medium")
        with c1:
            if any(t["diem"] is not None for t in radar):
                RD.ve(radar, NAC_DK, key=f"hsm_radar_{key}_{symbol}", cao=320, chu_thich=False,
                      mau_diem=lambda d: MAU["xam"] if d is None else MAU["do"] if d >= 90 else MAU["vang"] if d >= 75
                      else MAU["xanh"])
                RD.cach_tinh([(str(i), t["ten"]) for i, t in enumerate(radar)],
                             {str(i): t["mota"] for i, t in enumerate(radar)}, f"dk_{key}",
                             tieu_de="Cách tính và mốc so sánh 6 trục vi cấu trúc")
            else:
                st.caption("Chưa đủ dữ liệu để chấm điều kiện đặt lệnh.")
        with c2:
            st.markdown("<div class='kl-nho-tieu'>Phân tích sơ bộ</div>", unsafe_allow_html=True)
            pt = _phan_tich(nguon, symbol, anh, dk, radar)
            st.markdown("".join(f"<div class='kl-nx'><i style='background:#4f8cff'></i><span>{x}</span></div>" for x in pt)
                        or "<span class='kl-chu-y'>Chưa có dữ liệu.</span>", unsafe_allow_html=True)
            st.markdown("<div class='kl-chu-y' style='margin-top:6px'>Điểm 0 = thuận lợi, 100 = bất lợi cho người đặt lệnh. "
                        "Mô tả trạng thái thị trường, không phải khuyến nghị mua bán.</div>", unsafe_allow_html=True)
        if len(dk) and st.toggle("Xem chi tiết chỉ số vi cấu trúc", key=f"hsm_ct_{key}"):
            st.dataframe(pd.DataFrame({
                "Chỉ số": dk["chi_so"],
                "Hiện tại (TV 60 giây)": [so(v, l) if pd.notna(v) else "—" for v, l in zip(dk["hien_tai"], dk["le"])],
                "Trung vị 10 phiên, cùng khung": [so(v, l) if pd.notna(v) else "—" for v, l in zip(dk["tv_m1"], dk["le"])],
                "Hôm nay đến giờ": [so(v, l) if pd.notna(v) else "—" for v, l in zip(dk["hom_nay"], dk["le"])],
                "Hạng phân vị": [f"{v:.0f}" if pd.notna(v) else "—" for v in dk["hang"]],
                "Mốc so sánh": dk["moc"].fillna("—"),
                "Điểm": [f"{v:.0f}" if pd.notna(v) else "—" for v in dk["diem"]]}), hide_index=True, width="stretch")
            st.caption("M1: chính mã, cùng khung 30 phút, 10 phiên đạt chất lượng trước đó; M2: các phút đã qua hôm nay. "
                       "Dòng chủ động theo Lee & Ready (1991) trên dữ liệu gộp.")
    elif tab == DT:
        last = _v(anh, "last_price")
        niem_yet = s.get("listed_share") if len(s) else None
        niem_yet = None if niem_yet is None or (isinstance(niem_yet, float) and math.isnan(niem_yet)) else float(niem_yet)
        room = _v(anh, "f_remain") or (s.get("foreign_room") if len(s) else None)
        if room is None or (isinstance(room, float) and math.isnan(room)) or not niem_yet:
            room_ssi, ny_ssi = _ssi_quy_mo(symbol, nguon.ngay.isoformat(), bay_gio)
            room = room if room is not None and not (isinstance(room, float) and math.isnan(room)) else room_ssi
            niem_yet = niem_yet or ny_ssi
        nr = _v(anh, "f_net_val")
        st.markdown(_nhom("Khối ngoại & quy mô", [
            _o("NN mua (cp)", so(_v(anh, "f_buy_vol"))), _o("NN bán (cp)", so(_v(anh, "f_sell_vol"))),
            _o("NN ròng", tien(nr, dau=True) if nr is not None else "—", TANG if (nr or 0) > 0 else GIAM if (nr or 0) < 0 else CHU),
            _o("Room NN còn", so(room)),
            _o("KL niêm yết", so(niem_yet)),
            _o("Vốn hóa ước tính", tien(niem_yet * last) if niem_yet and last else "—", phu="KL niêm yết × giá khớp"),
            _o("Kém thanh khoản Amihud", _amihud(symbol, nguon.ngay.isoformat()),
               phu="tỷ / 1% giá, 20 phiên")]),
            unsafe_allow_html=True)
        st.markdown("<div class='kl-nho-tieu' style='margin-top:12px'>Chân dung mã so với toàn HOSE</div>",
                    unsafe_allow_html=True)
        NDH.chan_dung(symbol, nguon.ngay.isoformat(), key=f"hsm_cd_{key}_{symbol}")
    else:
        lich_su(nguon, symbol, bay_gio, key, gon=True)
    moc_the(k_tab, tab)


# ---------------------------------------------------------------- bối cảnh lịch sử (SSI)
@st.cache_data(show_spinner=False, ttl=600)
def _ls_tinh(symbol: str, ngay: str, m: float) -> dict:
    hom_qua = (pd.Timestamp(ngay) - pd.Timedelta(days=1)).date().isoformat()      # không lộ giá đóng của phiên đang xem
    return {"nen": LS.nen_ngay(symbol, so_ngay=250, den=hom_qua), "su_kien": LS.su_kien(symbol),
            "atr": BC.atr_pct(symbol, ngay), "tom": BC.tom_tat_ngay(symbol, (pd.Timestamp(ngay) - pd.Timedelta(days=1)).date()),
            "hs": BC.ho_so_gio(symbol, ngay), "gia_lap": LS.la_gia_lap()}


def lich_su(nguon, symbol: str, bay_gio: int, key: str, gon: bool = False) -> None:
    """Khối 'Bối cảnh lịch sử (SSI)' của hồ sơ mã khi đang xem một ngày có dữ liệu NEO."""
    anh = _anh_day_du(nguon, symbol, bay_gio)
    _ve_lich_su(symbol, nguon.ngay.isoformat(), BC.hhmm_cua(bay_gio), _v(anh, "total_vol"),
                BC.bien_dong_30p(nguon.anh(symbol, bay_gio), bay_gio), key, gon)


def _ve_lich_su(symbol: str, ngay: str, hhmm: str, kl_luy_ke, bien_do, key: str, gon: bool = False) -> None:
    d = _ls_tinh(symbol, ngay, LS.moc_doi()) if LS.co_lich_su() else {"nen": []}
    if not len(d["nen"]):
        cho_lich_su(symbol)
        return
    if d["gia_lap"]:
        st.markdown(nhan("LỊCH SỬ GIẢ LẬP", "vang"), unsafe_allow_html=True)
    bt = BC.bat_thuong(symbol, ngay, hhmm, kl_luy_ke, bien_do)
    tom, atr = d["tom"], d["atr"]
    c1, c2 = st.columns([1.35, 1], gap="medium")
    with c1:
        st.markdown("<div class='kl-nho-tieu'>Giá 1 năm (nến ngày, SSI)</div>", unsafe_allow_html=True)
        BD.nen_ngay(d["nen"], key=f"hsm_ls_{key}_{symbol}", cao=250 if gon else 290, su_kien=d["su_kien"])
    with c2:
        o = [_o("ATR 14 phiên", pct(atr) if atr else "—", phu="biên độ thực TB/ngày"),
             _o("GT TB 20 phiên", tien(tom.get("gt_tb20"))),
             _o("NN ròng 20 phiên", tien(tom.get("nn_rong20"), dau=True) if tom else "—",
                TANG if (tom.get("nn_rong20") or 0) > 0 else GIAM if (tom.get("nn_rong20") or 0) < 0 else CHU),
             _o("Đặt mua/đặt bán", so(tom.get("ty_dat_mua_ban20"), 2) if tom.get("ty_dat_mua_ban20") else "—",
                phu="KL 20 phiên; >1: đặt mua nhiều hơn"),
             _o("KL mỗi lệnh mua", so(tom.get("kl_tb_moi_lenh_mua")), phu="TB 20 phiên"),
             _o("KL so cùng giờ", f"{so(bt['kl_tuong_doi'], 1)}×" if bt.get("kl_tuong_doi") else "—",
                MAU["vang"] if bt.get("nhan_kl") and bt["nhan_kl"] != "bình thường" else CHU, phu=f"cùng giờ {hhmm}")]
        st.markdown(f"<div class='kl-o-luoi ba'>{''.join(o)}</div>", unsafe_allow_html=True)
        if bt.get("cau"):
            st.markdown(f"<div class='kl-nx'><i style='background:#4f8cff'></i><span>{bt['cau']}</span></div>",
                        unsafe_allow_html=True)
    c1, c2 = st.columns([1.35, 1], gap="medium")
    with c1:
        st.markdown("<div class='kl-nho-tieu'>Lịch thanh khoản thường lệ (khung 15 phút, 20 phiên trước)</div>",
                    unsafe_allow_html=True)
        BD.ho_so_gio(d["hs"], key=f"hsm_hs_{key}_{symbol}", hien_tai=hhmm, cao=190 if gon else 210)
    with c2:
        lich = BC.lich_chia_lenh(symbol, ngay, hhmm)
        if lich:
            st.markdown("<div class='kl-nho-tieu'>Khung thanh khoản cao còn lại hôm nay</div>"
                        + "".join(f"<div class='kl-nx'><i style='background:#7aa7ff'></i><span>{x['khung']} · thường "
                                  f"chiếm {x['ty_trong_kl']:.1f}% khối lượng ngày</span></div>" for x in lich)
                        + "<div class='kl-chu-y'>Gợi ý thời điểm chia lệnh lớn để sổ lệnh dày hơn, không phải tín hiệu "
                          "mua bán.</div>", unsafe_allow_html=True)
        sk = d["su_kien"]
        if len(sk):
            st.markdown("<div class='kl-nho-tieu' style='margin-top:10px'>Sự kiện quyền</div>"
                        + "".join(f"<div class='kl-nx'><i style='background:#c98500'></i><span>"
                                  f"{TM._ngay(r['ngay_gdkhq']) if r['ngay_gdkhq'] else 'Chưa có ngày GDKHQ'} · "
                                  f"{r['tieu_de']}</span></div>" for _, r in sk.head(3).iterrows()), unsafe_allow_html=True)


def ho_so_ssi(symbol: str, ngay: str, key: str) -> None:
    """Hồ sơ mã cho một phiên CHỈ có dữ liệu SSI (không có sổ lệnh NEO): số liệu cuối ngày, giá trong ngày, bối cảnh."""
    b = LS.bang_ngay(ngay)
    r = b[b["symbol"] == symbol]
    if not len(r):
        st.caption("Không có dữ liệu của mã này trong phiên đã chọn.")
        return
    r = r.iloc[0]
    k_tab = f"hss_tab_{key}"
    st.tabs(["Tổng quan"] + THE_TM, key=k_tab, on_change="rerun")
    if st.session_state.get(k_tab) in THE_TM:
        the_tm(st.session_state[k_tab], symbol, ngay, f"hss_tm_{key}")
        moc_the(k_tab, st.session_state[k_tab])
        return
    v = lambda c: None if pd.isna(r.get(c)) else float(r[c])  # noqa: E731
    tc, tran, san, dong = v("tc"), v("tran"), v("san"), v("dong")
    m = mau_gia(dong, tc, tran, san)
    doi = dong - tc if dong and tc else None
    st.markdown(
        f"<div class='kl-ma-dau'><div><div style='display:flex;gap:10px;align-items:baseline;flex-wrap:wrap'>"
        f"<span class='kl-ma'>{symbol}</span><span class='kl-chu-y'>{r.get('ten') or ''}</span></div>"
        f"<div style='display:flex;gap:6px;margin-top:6px;flex-wrap:wrap'>{nhan('HOSE', '#4f8cff')}"
        f"{nhan(str(r['nganh']), '#7a8496') if r.get('nganh') else ''}{nhan('Cuối ngày · SSI', '#3987e5')}</div></div>"
        f"<div style='text-align:right'><div class='kl-mono' style='font-size:30px;font-weight:600;color:{m}'>"
        f"{gia_k(dong) or '—'}</div><div class='kl-mono' style='color:{m}'>"
        f"{'' if doi is None else f'{doi / 1000:+.2f}  ({doi / tc * 100:+.2f}%)'}</div></div></div>",
        unsafe_allow_html=True)
    nn = (v("nn_gt_mua") or 0) - (v("nn_gt_ban") or 0)
    dm, db = v("kl_dat_mua"), v("kl_dat_ban")
    ty = dm / db if dm and db else None
    _noi_bat(symbol, ngay, dong, tc, v("cao"), v("thap"), v("gt_khop"), nn,
             the("Đặt mua / đặt bán", f"{so(ty, 2)}×" if ty else "—", "KL đặt; >1: bên mua đặt nhiều hơn",
                 TANG if (ty or 1) > 1.1 else GIAM if (ty or 1) < 0.9 else CHU))
    gia = [_o("Tham chiếu", gia_k(tc), TC), _o("Trần", gia_k(tran), TRAN), _o("Sàn", gia_k(san), SAN),
           _o("Mở cửa", gia_k(v("mo")), mau_gia(v("mo"), tc, tran, san)),
           _o("Cao nhất", gia_k(v("cao")), mau_gia(v("cao"), tc, tran, san)),
           _o("Thấp nhất", gia_k(v("thap")), mau_gia(v("thap"), tc, tran, san)),
           _o("Giá bình quân", gia_k(v("tb")), mau_gia(v("tb"), tc, tran, san))]
    tien_ = [_o("Tổng KL khớp", so(v("kl_khop"))), _o("Tổng GT khớp", tien(v("gt_khop"))),
             _o("KL đặt mua / đặt bán", f"{so(dm)} / {so(db)}"), _o("Thỏa thuận", tien(v("gt_tt")))]
    so_huu = [_o("Room NN còn", so(v("room_con")))]
    c1, c2 = st.columns([1.35, 1], gap="medium")
    with c1:
        n = LS.nen_phut(symbol, ngay, ngay)
        if len(n):
            BD.ke_hoach(n, key=f"hss_gia_{key}_{symbol}", cao=300, khung="5min")
        else:
            st.caption("Diễn biến trong ngày theo phút chỉ tải cho rổ VN30.")
    with c2:
        st.markdown(_nhom("Giá trong phiên", gia) + _nhom("Thanh khoản & dòng tiền", tien_)
                    + _nhom("Sở hữu", so_huu), unsafe_allow_html=True)
    st.markdown("<div class='kl-h3' style='margin-top:10px'>Chân dung mã so với toàn HOSE</div>", unsafe_allow_html=True)
    NDH.chan_dung(symbol, ngay, key=f"hss_cd_{key}_{symbol}")
    with st.expander("Bối cảnh lịch sử 1 năm (SSI)", expanded=True):
        _ve_lich_su(symbol, ngay, "14:45", v("kl_khop"), None, f"ssi_{key}")
    moc_the(k_tab, "Tổng quan")
