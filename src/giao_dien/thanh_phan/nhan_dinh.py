"""Hiển thị nhận định: khung đánh giá thị trường và chân dung một mã (radar so với toàn HOSE)."""

import html

import pandas as pd
import streamlit as st

from src.du_lieu import lich_su as LS
from src.phan_tich.thi_truong import nhan_dinh as ND
from src.giao_dien.thanh_phan import radar as RD
from src.giao_dien.thanh_phan.chung import CHU_PHU, GIAM, KHUYEN_CAO, TANG, TC

MAU_MUC = {"Thuận lợi": TANG, "Trung tính": TC, "Thận trọng": GIAM}
DAU = {1: ("▲", TANG), 0: ("●", TC), -1: ("▼", GIAM)}


def _moc() -> float:
    return LS.moc_doi()


@st.cache_data(show_spinner=False, ttl=900)
def _du_lieu(den: str, m: float) -> dict:
    tu_cs = (pd.Timestamp(den) - pd.Timedelta(days=220)).date().isoformat()     # ~150 phiên cho biến động 120 phiên
    tu_ma = (pd.Timestamp(den) - pd.Timedelta(days=125)).date().isoformat()     # ~80 phiên cho xu hướng 60 phiên
    ma = LS.ngay_ma(tu=tu_ma, den=den)
    return {"cs": LS.ngay_chi_so("VNINDEX", tu_cs, den), "ma": ma, "dm": LS.dm_ma(),
            "bang": ND.chi_so_cac_ma(ma)}


def danh_gia_thi_truong(den: str) -> None:
    d = _du_lieu(den, _moc())
    nd = ND.nhan_dinh_thi_truong(d["cs"], d["ma"], d["dm"])
    if not nd["muc"]:
        st.caption("Cần ít nhất 20 phiên lịch sử VN-Index để nhận định.")
        return
    mau = MAU_MUC[nd["muc"]]
    dong = "".join(
        f"<div style='display:flex;gap:10px;padding:7px 0;border-top:1px solid #222938'>"
        f"<b style='color:{DAU[x['diem']][1]};width:16px'>{DAU[x['diem']][0]}</b>"
        f"<div><b>{html.escape(x['chu_de'])}</b> · <span style='color:#c9cfdb'>{html.escape(x['cau'])}</span></div></div>"
        for x in nd["y"])
    nganh = ""
    if nd["nganh_manh"]:
        f = lambda ds: ", ".join(f"{html.escape(n)} ({p:+.1f}%)" for n, p in ds)  # noqa: E731
        nganh = (f"<div style='padding-top:8px;border-top:1px solid #222938;color:#c9cfdb'><b>Ngành 20 phiên</b> · "
                 f"mạnh nhất: <span style='color:{TANG}'>{f(nd['nganh_manh'])}</span> · yếu nhất: "
                 f"<span style='color:{GIAM}'>{f(nd['nganh_yeu'])}</span></div>")
    st.markdown(
        f"<div class='kl-the' style='gap:4px'>"
        f"<div style='display:flex;align-items:baseline;gap:12px;flex-wrap:wrap'>"
        f"<span class='kl-the-ten'>NHẬN ĐỊNH THỊ TRƯỜNG · phiên {pd.Timestamp(nd['ngay']):%d/%m/%Y}</span>"
        f"<b style='font-size:22px;color:{mau}'>{nd['muc']}</b>"
        f"<span style='color:{CHU_PHU};font-size:12.5px'>tổng điểm {nd['diem']:+d} trên {len(nd['y'])} khía cạnh "
        f"(▲ +1 · ● 0 · ▼ −1)</span></div>{dong}{nganh}"
        f"<div class='kl-the-phu' style='padding-top:6px'>Mô tả trạng thái theo quy tắc cố định (đường trung bình, độ "
        f"rộng, thanh khoản, dòng tiền, biến động), không phải dự báo. {KHUYEN_CAO}</div></div>", unsafe_allow_html=True)


def chan_dung(symbol: str, den: str, key: str) -> bool:
    """Radar 6 trục + câu nhận định. Trả False nếu thiếu lịch sử."""
    d = _du_lieu(den, _moc()) if LS.co_lich_su() else None
    cd = ND.chan_dung_ma(symbol, d["bang"]) if d else None
    if not cd:
        st.caption("Chưa đủ 20 phiên lịch sử của mã này để vẽ chân dung.")
        return False
    truc = [{"ten": x["ten"], "diem": x["diem"], "mota": x["mota"]} for x in cd["truc"]]
    c1, c2 = st.columns([1.1, 1], gap="medium")
    with c1:
        # trục là hạng phân vị trong toàn HOSE nên mã "điển hình" của sàn nằm đúng 50 ở mọi trục: vẽ làm nền để so
        RD.ve(truc, ND.NAC_MA, key=key, cao=330, nhan_chinh=symbol, so_sanh=[50] * len(truc),
              nhan_so_sanh="Trung vị toàn HOSE")
        st.caption("Hạng phân vị so với toàn bộ cổ phiếu sàn HOSE (0 là thấp nhất, 100 là cao nhất). Dữ liệu được lấy từ "
                   "20 đến 60 phiên gần nhất có dữ liệu.")
    with c2:
        st.markdown("<div class='kl-h3'>Điểm nổi bật so với toàn HOSE</div>" + "".join(
            f"<p style='margin:6px 0;color:#c9cfdb'>• {html.escape(c)}</p>" for c in cd["cau"])
            + "<div class='kl-o-luoi ba'>" + "".join(
                f"<div class='kl-o'><span>{html.escape(x['ten'])}</span><b>{x['gia_tri'] or '–'}</b>"
                f"<small>hạng {x['diem']:.0f}/100</small></div>" if x["diem"] is not None else ""
                for x in cd["truc"]) + f"</div><p class='kl-h2-phu'>{KHUYEN_CAO}</p>",
            unsafe_allow_html=True)
    return True


def so_lieu_ma(symbol: str, den: str) -> dict:
    """Giá trị thô 6 trục của mã (thanh_khoan = GT TB20, dong_luong %…) để làm thẻ nổi bật; {} nếu thiếu lịch sử."""
    if not LS.co_lich_su():
        return {}
    b = _du_lieu(den, _moc())["bang"]
    return b.loc[symbol].to_dict() if len(b) and symbol in b.index else {}


def nganh(symbol: str, den: str) -> str | None:
    """Ngành của mã theo danh mục SSI; None nếu chưa có lịch sử."""
    if not LS.co_lich_su():
        return None
    dm = _du_lieu(den, _moc())["dm"]
    r = dm.loc[dm["symbol"] == symbol, "nganh"] if len(dm) else []
    return str(r.iloc[0]) if len(r) and pd.notna(r.iloc[0]) and str(r.iloc[0]).strip() else None
