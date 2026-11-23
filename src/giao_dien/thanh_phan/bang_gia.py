"""
Bảng giá điện tử theo quy ước bảng điện Việt Nam + dải chỉ số + sổ lệnh.

  Màu giá: tím = trần, xanh lơ = sàn, vàng = tham chiếu, xanh lá = tăng, đỏ = giảm.
  Giá hiển thị theo nghìn đồng (2 chữ số thập phân), khối lượng theo cổ phiếu.
  Ô khớp lệnh nhấp nháy khi có giao dịch mới (so với lần vẽ trước, lưu trong session_state).
"""

import math

import numpy as np

import pandas as pd
import streamlit as st

from src.giao_dien.thanh_phan.chung import CHU, CHU_PHU, GIAM, SAN, TANG, TC, TRAN, gia_k, mau_gia, so, to_mau


def _v(r, c):
    x = r.get(c) if hasattr(r, "get") else None
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return x


def du_lieu_bang(nguon, bay_gio_ms: int, chi_vn30: bool = True) -> pd.DataFrame:
    cac = nguon.anh_cac_ma(bay_gio_ms)
    if cac is None or len(cac) == 0:
        return pd.DataFrame()
    d = cac.copy()
    ds = set(nguon.ds_ma())
    d = d[d["symbol"].isin(ds)]
    if chi_vn30 and nguon.vn30:
        d = d[d["symbol"].isin(nguon.vn30)]
    st_ = nguon.static
    for c_dich, c_nguon in (("tc", "ref_price"), ("tran", "ceiling_price"), ("san", "floor_price")):
        d[c_dich] = d["symbol"].map(st_[c_nguon]) if c_nguon in st_ else None
    _nn_cuoi_ngay(d, nguon.ngay, bay_gio_ms)
    return d.sort_values("symbol").reset_index(drop=True)


def _nn_cuoi_ngay(d: pd.DataFrame, ngay, bay_gio_ms: int) -> None:
    """Mã chưa có khối ngoại trong ngày (SSI gửi kênh room thưa hoặc không gửi): sau ATC (14:45) điền số khối ngoại
    cuối ngày của SSI cho TỪNG MÃ còn thiếu. Trước 14:45 để trống, vì dùng số cuối ngày lúc đó là nhìn trước."""
    from datetime import datetime, time
    from src.ket_noi.neo.config import VN_TZ
    if not len(d):
        return
    for c in ("f_buy_vol", "f_sell_vol", "f_buy_val", "f_sell_val", "f_net_val"):
        if c not in d:
            d[c] = np.nan
    thieu = d["f_buy_vol"].isna() & d["f_sell_vol"].isna()     # bù TỪNG MÃ thiếu, không bỏ cả bảng khi vài mã đã có
    if not thieu.any():
        return
    if bay_gio_ms < int(datetime.combine(ngay, time(14, 45), VN_TZ).timestamp() * 1000):
        return
    nn = _nn_ngay(ngay.isoformat())
    if nn is None or not len(nn):
        return
    nn = nn.set_index("symbol")
    for dich, ng in (("f_buy_vol", "nn_kl_mua"), ("f_sell_vol", "nn_kl_ban"), ("f_buy_val", "nn_gt_mua"),
                     ("f_sell_val", "nn_gt_ban")):
        d.loc[thieu, dich] = d.loc[thieu, "symbol"].map(nn[ng])
    d.loc[thieu, "f_net_val"] = d.loc[thieu, "f_buy_val"] - d.loc[thieu, "f_sell_val"]


def _nn_ngay(ngay: str) -> pd.DataFrame | None:
    from src.du_lieu import lich_su as LS
    return _nn_ngay_dem(ngay, LS.moc_doi())   # tải SSI xong (file đổi) là đọc lại


@st.cache_data(ttl=600, show_spinner=False)
def _nn_ngay_dem(ngay: str, mtime: float) -> pd.DataFrame | None:
    from src.du_lieu import lich_su as LS
    if not LS.co_lich_su():
        return None
    x = LS.ngay_ma(tu=ngay, den=ngay)
    if not len(x):
        return None
    x = x[["symbol", "nn_kl_mua", "nn_kl_ban", "nn_gt_mua", "nn_gt_ban"]]
    # ngày đã về đủ mã: SSI để trống khối ngoại ở mã nước ngoài không giao dịch -> 0, không phải "chưa có"
    return x.fillna(0) if LS.nn_du(ngay) else x


def _o(gia, kl, tc, tran, san, cls="") -> str:
    m = mau_gia(gia, tc, tran, san)
    return (f"<td class='{cls}' style='color:{m}'>{gia_k(gia)}</td>"
            f"<td class='{cls}' style='color:{m}'>{so(kl) if kl else ''}</td>")


def ve_bang(d: pd.DataFrame, key: str, chon: str | None = None, day_du: bool = True) -> None:
    """Vẽ bảng giá HTML. `key` để nhớ lần vẽ trước (nhấp nháy ô khớp khi có giao dịch mới)."""
    if d.empty:
        st.info("Chưa có ảnh chụp bảng giá tại thời điểm này.")
        return
    k = f"_bg_{key}"
    truoc = st.session_state.get(k, {})
    moi = {}
    rows = []
    for _, r in d.iterrows():
        s = r["symbol"]
        tc, tran, san = _v(r, "tc"), _v(r, "tran"), _v(r, "san")
        last, tv = _v(r, "last_price"), _v(r, "total_vol")
        moi[s] = (last, tv)
        fl = ""
        if s in truoc and tv is not None and truoc[s][1] is not None and tv > truoc[s][1]:
            p0 = truoc[s][0]
            fl = "f-tang" if (last or 0) > (p0 or 0) else "f-giam" if (last or 0) < (p0 or 0) else "f-deu"
        doi = (last - tc) if last and tc else None
        m = mau_gia(last, tc, tran, san)
        o = [f"<td class='ma' style='color:{m}'>{s}</td>",
             f"<td style='color:{TC}'>{gia_k(tc)}</td>", f"<td style='color:{TRAN}'>{gia_k(tran)}</td>",
             f"<td style='color:{SAN}'>{gia_k(san)}</td>"]
        mua = [(_v(r, f"bid_price{i}"), _v(r, f"bid_vol{i}")) for i in (3, 2, 1)]
        ban = [(_v(r, f"ask_price{i}"), _v(r, f"ask_vol{i}")) for i in (1, 2, 3)]
        if day_du:
            o += [_o(g, v, tc, tran, san, "nhom") for g, v in mua]
        else:
            o += [_o(*mua[-1], tc, tran, san, "nhom")]
        o += [f"<td class='khop {fl}' style='color:{m}'>{gia_k(last)}</td>",
              f"<td class='khop {fl}' style='color:{m}'>{so(_v(r, 'last_vol')) if _v(r, 'last_vol') else ''}</td>",
              f"<td class='khop' style='color:{m}'>{'' if doi is None else ('+' if doi > 0 else '') + f'{doi / 1000:.2f}'}"
              "</td>"]
        if day_du:
            o += [_o(g, v, tc, tran, san, "nhom") for g, v in ban]
        else:
            o += [_o(*ban[0], tc, tran, san, "nhom")]
        o.append(f"<td>{so(tv)}</td>")
        if day_du:
            hi, lo = _v(r, "high_price"), _v(r, "low_price")
            o += [f"<td style='color:{mau_gia(hi, tc, tran, san)}'>{gia_k(hi)}</td>",
                  f"<td style='color:{mau_gia(lo, tc, tran, san)}'>{gia_k(lo)}</td>",
                  f"<td>{so(_v(r, 'f_buy_vol'))}</td>", f"<td>{so(_v(r, 'f_sell_vol'))}</td>"]
        rows.append(f"<tr class='{'chon' if s == chon else ''}'>" + "".join(o) + "</tr>")
    st.session_state[k] = moi
    if day_du:
        dau = ("<tr><th rowspan=2>Mã</th><th rowspan=2>TC</th><th rowspan=2>Trần</th><th rowspan=2>Sàn</th>"
               "<th colspan=6>Bên mua</th><th colspan=3>Khớp lệnh</th><th colspan=6>Bên bán</th>"
               "<th rowspan=2>Tổng KL</th><th rowspan=2>Cao</th><th rowspan=2>Thấp</th><th rowspan=2>NN mua</th>"
               "<th rowspan=2>NN bán</th></tr><tr>" +
               "".join(f"<th>{a}</th>" for a in ["Giá 3", "KL 3", "Giá 2", "KL 2", "Giá 1", "KL 1", "Giá", "KL", "+/-",
                                                  "Giá 1", "KL 1", "Giá 2", "KL 2", "Giá 3", "KL 3"]) + "</tr>")
    else:
        dau = ("<tr><th>Mã</th><th>TC</th><th>Trần</th><th>Sàn</th><th>Mua 1</th><th>KL</th><th>Khớp</th>"
               "<th>KL</th><th>+/-</th><th>Bán 1</th><th>KL</th><th>Tổng KL</th></tr>")
    st.markdown(f"<div class='kl-bang-wrap'><table class='kl-bang'><thead>{dau}</thead><tbody>{''.join(rows)}"
                "</tbody></table></div>", unsafe_allow_html=True)


def chu_giai() -> None:
    st.markdown(f"<div class='kl-chu-giai'><span style='color:{TRAN}'>■ Trần</span><span style='color:{SAN}'>■ Sàn"
                f"</span><span style='color:{TC}'>■ Tham chiếu</span><span style='color:{TANG}'>■ Tăng</span>"
                f"<span style='color:{GIAM}'>■ Giảm</span></div>",
                unsafe_allow_html=True)


def dai_chi_so(nguon, bay_gio_ms: int) -> None:
    o = []
    for ma, ten in (("VNINDEX", "VN-Index"), ("VN30", "VN30")):
        d = nguon.chi_so_idx(ma, bay_gio_ms)
        if d.empty:
            continue
        r = d.iloc[-1]
        ch, pc = _v(r, "change"), _v(r, "pct_change")
        m = TANG if (ch or 0) > 0 else GIAM if (ch or 0) < 0 else TC
        gt = _v(r, "total_val")
        phu = []
        if gt:
            phu.append(f"GT {so(gt / 1e9, 0)} tỷ")
        if _v(r, "advances") is not None:
            phu.append(f"<span style='color:{TANG}'>▲{int(r['advances'])}</span> "
                       f"<span style='color:{TC}'>■{int(_v(r, 'no_change') or 0)}</span> "
                       f"<span style='color:{GIAM}'>▼{int(_v(r, 'declines') or 0)}</span>")
        o.append(f"<div class='kl-idx'><div class='t'>{ten}</div><div class='v' style='color:{m}'>{so(_v(r, 'value'), 2)}"
                 f"</div><div class='d' style='color:{m}'>{'+' if (ch or 0) > 0 else ''}{so(ch, 2)} "
                 f"({'+' if (pc or 0) > 0 else ''}{so(pc, 2)}%)</div><div class='p'>{' · '.join(phu)}</div></div>")
    if o:
        st.markdown(f"<div class='kl-luoi' style='grid-template-columns:repeat(auto-fit,minmax(220px,1fr))'>{''.join(o)}"
                    "</div>", unsafe_allow_html=True)


def so_lenh(anh, tt) -> None:
    """Sổ lệnh 3 bước giá (bán ở trên, mua ở dưới) với thanh khối lượng."""
    if anh is None:
        st.caption("Chưa có dữ liệu sổ lệnh tại thời điểm này.")
        return
    tc, tran, san = (tt.tham_chieu, tt.tran, tt.san) if tt else (None, None, None)
    vols = [(_v(anh, f"bid_vol{i}") or 0) for i in (1, 2, 3)] + [(_v(anh, f"ask_vol{i}") or 0) for i in (1, 2, 3)]
    vmax = max(vols) or 1
    rows = []
    for i in (3, 2, 1):
        p, v = _v(anh, f"ask_price{i}"), _v(anh, f"ask_vol{i}")
        txt = _v(anh, "ask_text1") if i == 1 and p is None else None
        w = int(100 * (v or 0) / vmax)
        rows.append(f"<tr><td style='color:#8a93a5;width:56px'>Bán {i}</td><td style='text-align:right;color:"
                    f"{mau_gia(p, tc, tran, san)};font-weight:600;width:70px'>{txt or gia_k(p)}</td><td>"
                    f"<div style='background:rgba(255,92,92,.18);width:{w}%;min-width:2px;padding:1px 4px;"
                    f"white-space:nowrap'>{so(v) if v else ''}</div></td></tr>")
    b1, a1 = _v(anh, "bid_price1"), _v(anh, "ask_price1")
    sp = f"spread {so(a1 - b1)} đ" if b1 and a1 else "spread —"
    rows.append(f"<tr><td colspan=3 style='text-align:center;color:{CHU_PHU};font-size:12px;border-top:1px solid "
                f"#283041;border-bottom:1px solid #283041'>khớp {gia_k(_v(anh, 'last_price'))} · {sp}</td></tr>")
    for i in (1, 2, 3):
        p, v = _v(anh, f"bid_price{i}"), _v(anh, f"bid_vol{i}")
        txt = _v(anh, "bid_text1") if i == 1 and p is None else None
        w = int(100 * (v or 0) / vmax)
        rows.append(f"<tr><td style='color:#8a93a5'>Mua {i}</td><td style='text-align:right;color:"
                    f"{mau_gia(p, tc, tran, san)};font-weight:600'>{txt or gia_k(p)}</td><td>"
                    f"<div style='background:rgba(69,212,131,.18);width:{w}%;min-width:2px;padding:1px 4px;"
                    f"white-space:nowrap'>{so(v) if v else ''}</div></td></tr>")
    st.markdown("<table class='kl-so'>" + "".join(rows) + "</table>", unsafe_allow_html=True)


def dau_ma(nguon, symbol: str, anh) -> None:
    """Tên mã + giá khớp lớn + TC/Trần/Sàn."""
    tt = nguon.thong_tin_ma(symbol)
    tc, tran, san = (tt.tham_chieu, tt.tran, tt.san) if tt else (None, None, None)
    last = _v(anh, "last_price") if anh is not None else None
    doi = (last - tc) if last and tc else None
    m = mau_gia(last, tc, tran, san)
    st.markdown(
        f"<div style='display:flex;align-items:baseline;gap:12px;flex-wrap:wrap'><b style='font-size:22px'>{symbol}</b>"
        f"<span style='font-size:12.5px;color:#8a93a5'>{nguon.ten_ma(symbol)[:36]}</span></div>"
        f"<div style='display:flex;align-items:baseline;gap:10px;flex-wrap:wrap'>"
        f"<span class='kl-mono' style='font-size:28px;font-weight:600;color:{m}'>{gia_k(last) or '—'}</span>"
        f"<span class='kl-mono' style='color:{m}'>{'' if doi is None else ('+' if doi > 0 else '') + f'{doi / 1000:.2f}'}"
        f"{'' if doi is None or not tc else f' ({doi / tc * 100:+.2f}%)'}</span></div>"
        f"<div class='kl-chu-y'>TC <span style='color:{TC}'>{gia_k(tc)}</span> · Trần <span style='color:{TRAN}'>"
        f"{gia_k(tran)}</span> · Sàn <span style='color:{SAN}'>{gia_k(san)}</span>"
        + (f" · Tổng KL {so(_v(anh, 'total_vol'))}" if anh is not None else "") + "</div>",
        unsafe_allow_html=True)


# ---------------------------------------------------------------- bảng giá tương tác (bấm vào ô để chọn mã)
COT_DAY_DU = [("ma", "Mã", 54), ("tc", "TC", 48), ("tran", "Trần", 48), ("san", "Sàn", 48),
              ("mg3", "G3", 48), ("mk3", "KL3", 60), ("mg2", "G2", 48), ("mk2", "KL2", 60), ("mg1", "G1", 48),
              ("mk1", "KL1", 60), ("gia", "Giá", 50), ("kl", "KL", 48), ("doi", "+/-", 50), ("pct", "%", 56),
              ("bg1", "G1", 48), ("bk1", "KL1", 60), ("bg2", "G2", 48), ("bk2", "KL2", 60), ("bg3", "G3", 48),
              ("bk3", "KL3", 60), ("tong", "Tổng KL", 88), ("cao", "Cao", 48), ("thap", "Thấp", 48),
              ("nnm", "NN mua", 76), ("nnb", "NN bán", 76)]
COT_GON = [("ma", "Mã", 52), ("tc", "TC", 52), ("mg1", "Mua 1", 56), ("gia", "Khớp", 56), ("doi", "+/-", 52),
           ("bg1", "Bán 1", 56), ("tong", "Tổng KL", 92)]
_GIA = {"tc", "tran", "san", "mg1", "mg2", "mg3", "gia", "bg1", "bg2", "bg3", "cao", "thap"}
_NHOM = [("", 201), ("BÊN MUA", 324), ("KHỚP LỆNH", 204), ("BÊN BÁN", 324), ("THỐNG KÊ PHIÊN", 336)]


def _bang_so(d: pd.DataFrame) -> pd.DataFrame:
    g = lambda c: pd.to_numeric(d[c], errors="coerce") if c in d else pd.Series(np.nan, index=d.index)  # noqa: E731
    out = pd.DataFrame({"ma": d["symbol"].values}, index=d.index)
    out["tc"], out["tran"], out["san"] = g("tc"), g("tran"), g("san")
    for i in (1, 2, 3):
        out[f"mg{i}"], out[f"mk{i}"] = g(f"bid_price{i}"), g(f"bid_vol{i}")
        out[f"bg{i}"], out[f"bk{i}"] = g(f"ask_price{i}"), g(f"ask_vol{i}")
    out["gia"], out["kl"] = g("last_price"), g("last_vol")
    out["doi"] = out["gia"] - out["tc"]
    out["pct"] = 100 * out["doi"] / out["tc"]
    out["tong"], out["cao"], out["thap"] = g("total_vol"), g("high_price"), g("low_price")
    out["nnm"], out["nnb"] = g("f_buy_vol"), g("f_sell_vol")
    return out


def bang_tuong_tac(d: pd.DataFrame, key: str, chon: str | None = None, day_du: bool = True,
                   cao: int = 520) -> str | None:
    """Bảng giá bấm được: bấm vào BẤT KỲ ô nào của một dòng để chọn mã đó (không có ô tick).

    Cuộn nằm trong bảng (chiều cao cố định). Ô khớp lệnh tô nền khi vừa có giao dịch mới. Trả mã vừa bấm, hoặc None.
    """
    if d.empty:
        st.caption("Không có mã nào khớp điều kiện.")
        return None
    import streamlit as _st
    b = _bang_so(d).reset_index(drop=True)
    cot = COT_DAY_DU if day_du else COT_GON
    k_truoc = f"_bgtt_{key}"
    truoc = _st.session_state.get(k_truoc, {})
    _st.session_state[k_truoc] = {m: (t, g) for m, t, g in zip(b["ma"], b["tong"], b["gia"])}

    def kieu(r_hien):
        r = b.loc[r_hien.name]                    # đủ cột (kể cả trần/sàn khi bảng gọn không hiện)
        tc, tran, san = r["tc"], r["tran"], r["san"]
        cu = truoc.get(r["ma"])
        cu = cu if isinstance(cu, tuple) else (cu, None)
        moi = cu[0] is not None and pd.notna(r["tong"]) and pd.notna(cu[0]) and r["tong"] > cu[0]
        # Ô vừa khớp: nền theo chiều giá (lên xanh, xuống đỏ; đứng giá thì theo màu so với tham chiếu)
        mau_moi = (TANG if pd.notna(cu[1]) and r["gia"] > cu[1] else GIAM if pd.notna(cu[1]) and r["gia"] < cu[1]
                   else mau_gia(r["gia"], tc, tran, san))
        nen = "background-color:#152038;" if r["ma"] == chon else ""
        out = []
        for c, _, _ in cot:
            s = nen
            if c in _GIA:
                s += f"color:{TC if c == 'tc' else TRAN if c == 'tran' else SAN if c == 'san' else mau_gia(r[c], tc, tran, san)};"
            elif c in ("mk1", "mk2", "mk3", "bk1", "bk2", "bk3"):
                gc = r["mg" + c[-1]] if c.startswith("m") else r["bg" + c[-1]]
                s += f"color:{mau_gia(gc, tc, tran, san)};"
            elif c in ("ma", "kl", "doi", "pct"):
                s += f"color:{mau_gia(r['gia'], tc, tran, san)};"
            if c == "ma":
                s += "font-weight:700;"
            if c in ("gia", "kl", "doi", "pct"):
                s += "font-weight:600;"
                if moi and not nen:
                    s += f"background-color:{mau_moi}40;"
            out.append(s)
        return out

    hien = b[[c for c, _, _ in cot]].copy()
    so_cot = [c for c, _, _ in cot if c not in ("ma", "doi", "pct")]
    hien[so_cot] = hien[so_cot].fillna(0)          # ô trống: st.dataframe hiện "None" nếu để NaN
    fm = {}
    for c, _, _ in cot:
        if c in _GIA:
            fm[c] = lambda x: "" if pd.isna(x) or not x else f"{x / 1000:.2f}"
        elif c == "doi":
            fm[c] = lambda x: "" if pd.isna(x) else f"{x / 1000:+.2f}"
        elif c == "pct":
            fm[c] = lambda x: "" if pd.isna(x) else f"{x:+.2f}%"
        elif c != "ma":
            fm[c] = lambda x: "" if pd.isna(x) or not x else so(x)
    sty = to_mau(hien, kieu, fm)
    if day_du:
        _st.markdown("<div class='kl-nhom-cot'>" + "".join(f"<span style='width:{w}px'>{t}</span>" for t, w in _NHOM)
                     + "</div>", unsafe_allow_html=True)
    # Bảng đầy đủ giữ đúng bề rộng cột (không giãn) để hàng tiêu đề nhóm BÊN MUA/KHỚP LỆNH/BÊN BÁN thẳng cột.
    sk = _st.dataframe(sty, hide_index=True, width=sum(w for *_, w in cot) + 2 if day_du else "stretch", height=cao,
                       on_select="rerun",
                       selection_mode="single-cell", key=f"bgtt_{key}",
                       column_config={c: _st.column_config.Column(nhan, width=w) for c, nhan, w in cot})
    o = list(sk.selection.cells) if sk is not None and hasattr(sk, "selection") and sk.selection else []
    k_sel = f"_bgtt_sel_{key}"
    if not o:
        _st.session_state.pop(k_sel, None)          # bỏ chọn rồi bấm lại cùng ô vẫn tính là một lần bấm mới
        return None
    hang = int(o[0][0]) if not isinstance(o[0], dict) else int(o[0].get("row", 0))
    if _st.session_state.get(k_sel) == (hang, len(hien)):
        return None                       # vẫn là ô đã xử lý ở lần chạy trước
    _st.session_state[k_sel] = (hang, len(hien))
    return str(hien.iloc[hang]["ma"]) if hang < len(hien) else None


@st.cache_data(show_spinner=False, ttl=900)
def su_kien_sap(ngay: str, m: float) -> dict:
    """Mã -> sự kiện quyền có ngày GDKHQ gần nhất từ `ngay` trở đi (lịch sử SSI). {} nếu chưa có lịch sử."""
    from src.du_lieu import lich_su as LS
    if not LS.co_lich_su():
        return {}
    sk = LS.su_kien(tu=ngay)
    sk = sk[sk["ngay_gdkhq"].notna()].sort_values("ngay_gdkhq") if len(sk) else sk
    return {r["symbol"]: r.to_dict() for _, r in sk.drop_duplicates("symbol").iterrows()} if len(sk) else {}


def chu_thich_ma(symbol: str, ten: str, ngay, sk: dict) -> tuple[str, bool]:
    """Chú thích khi rê chuột vào mã: "HOSE - tên công ty" + sự kiện quyền sắp tới. Trả (chữ, có chuông)."""
    import pandas as _pd
    dong = [f"HOSE - {ten}" if ten else "HOSE"]
    r = sk.get(symbol)
    chuong = False
    if r:
        f = lambda x: _pd.Timestamp(x).strftime("%d/%m/%Y") if x and str(x) not in ("None", "nan") else None  # noqa: E731
        con = (_pd.Timestamp(r["ngay_gdkhq"]).date() - ngay).days
        chuong = 0 <= con <= 30
        dong.append(f"{symbol} - {r['tieu_de']}" + (f" (tỷ lệ {r['ty_le']})" if r.get("ty_le") else "")
                    + (f" ({f(r['ngay_thuc_hien'])})" if f(r.get("ngay_thuc_hien")) else ""))
        dong.append(f"Ngày GD không hưởng quyền: {f(r['ngay_gdkhq'])}" + (f" (còn {con} ngày)" if con > 0 else
                                                                        " (hôm nay)" if con == 0 else ""))
        if f(r.get("ngay_chot")):
            dong.append(f"Ngày đăng ký cuối cùng: {f(r['ngay_chot'])}")
    return "\n".join(dong), chuong


NHOM_DIEN = [("", 5, ""), ("BÊN MUA", 6, "mua"), ("KHỚP LỆNH", 4, "khop"), ("BÊN BÁN", 6, "ban"), ("THỐNG KÊ PHIÊN", 5, "")]
G, V = 3.3, 4.7          # độ rộng tương đối: cột giá, cột khối lượng
COT_DIEN = [("", "", "sao", 1.5), ("Mã", "trai", "ma", 3.6), ("TC", "", "", G), ("Trần", "", "", G), ("Sàn", "", "", G),
            ("Giá 3", "", "", G), ("KL 3", "", "", V), ("Giá 2", "", "", G), ("KL 2", "", "", V), ("Giá 1", "", "", G),
            ("KL 1", "", "", V), ("Giá", "", "k", G + 0.2), ("KL", "", "k", 4.2), ("+/-", "", "k", 3.1), ("%", "", "k", 3.5),
            ("Giá 1", "", "", G), ("KL 1", "", "", V), ("Giá 2", "", "", G), ("KL 2", "", "", V), ("Giá 3", "", "", G),
            ("KL 3", "", "", V), ("Tổng KL", "", "", 5.4), ("Cao", "", "", G), ("Thấp", "", "", G), ("NN mua", "", "", V),
            ("NN bán", "", "", V)]


def bang_dien(d: pd.DataFrame, nguon, key: str, chon: str | None, cao: int = 560, rong: str = "Không có mã nào.",
              ngay_moc=None, duoi: int = 0, khi_chon=None) -> str | None:
    """Bảng giá đầy đủ (HTML). Trả mã vừa bấm; bấm ngôi sao thì ghim/bỏ ghim (không mở mã)."""
    from src.giao_dien.thanh_phan import bang_dien as BD_
    from src.giao_dien.thanh_phan.chung import ghim_doi, ghim_ds
    from src.du_lieu import lich_su as LS
    if not BD_.co_san():                      # Streamlit cũ: bảng st.dataframe như trước
        return bang_tuong_tac(d, key, chon, day_du=True, cao=cao or 560)
    ghim = set(ghim_ds())
    moc = ngay_moc or nguon.ngay        # mốc tính "còn N ngày": trang chủ dùng ngày thật, sàn ảo dùng ngày phiên tập
    sk = su_kien_sap(moc.isoformat(), LS.moc_doi())
    b = _bang_so(d).reset_index(drop=True) if len(d) else pd.DataFrame()
    hang = []
    for _, r in b.iterrows():
        tc, tran, san = r["tc"], r["tran"], r["san"]
        mg = lambda x: mau_gia(x, tc, tran, san)  # noqa: E731
        g = lambda x: gia_k(x) if pd.notna(x) else ""  # noqa: E731
        k = lambda x: so(x) if pd.notna(x) and x else ""  # noqa: E731
        tip, chuong = chu_thich_ma(r["ma"], nguon.ten_ma(r["ma"]), moc, sk)
        m = mg(r["gia"])
        o = [("★" if r["ma"] in ghim else "☆", None, "Bỏ ghim" if r["ma"] in ghim else "Ghim vào Danh mục của tôi"),
             (r["ma"] + (" 🔔" if chuong else ""), m, tip), (g(tc), TC, None), (g(tran), TRAN, None), (g(san), SAN, None)]
        for i in (3, 2, 1):
            o += [(g(r[f"mg{i}"]), mg(r[f"mg{i}"]), None), (k(r[f"mk{i}"]), mg(r[f"mg{i}"]), None)]
        o += [(g(r["gia"]), m, None), (k(r["kl"]), m, None),
              ("" if pd.isna(r["doi"]) else f"{r['doi'] / 1000:+.2f}", m, None),
              ("" if pd.isna(r["pct"]) else f"{r['pct']:+.2f}%", m, None)]
        for i in (1, 2, 3):
            o += [(g(r[f"bg{i}"]), mg(r[f"bg{i}"]), None), (k(r[f"bk{i}"]), mg(r[f"bg{i}"]), None)]
        o += [(k(r["tong"]), CHU, None), (g(r["cao"]), mg(r["cao"]), None), (g(r["thap"]), mg(r["thap"]), None),
              (k(r["nnm"]), CHU, None), (k(r["nnb"]), CHU, None)]
        hang.append({"ma": r["ma"], "chon": r["ma"] == chon, "tong": None if pd.isna(r["tong"]) else float(r["tong"]), "mau": m,
                     "gia": None if pd.isna(r["gia"]) else float(r["gia"]), "o": o})
    moi, ghim_moi = BD_.ve(NHOM_DIEN, COT_DIEN, hang, key, cao=cao, rong=rong, duoi=duoi, khi_chon=khi_chon)
    if ghim_moi:
        co = ghim_doi(ghim_moi)
        st.toast(f"Đã ghim {ghim_moi} vào Danh mục của tôi." if co else f"Đã bỏ ghim {ghim_moi}.")
        st.rerun(scope="fragment") if _trong_fragment() else st.rerun()
    return moi


def _trong_fragment() -> bool:
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        c = get_script_run_ctx()
        return bool(c and getattr(c, "current_fragment_id", None))
    except Exception:  # noqa: BLE001
        return False


NHOM = ["VN30", "Toàn HOSE", "Danh mục của tôi"]
RONG_VN30 = "Chưa có danh sách rổ VN30: ứng dụng đang tự lấy từ SSI, mở lại sau ít phút hoặc chọn Toàn HOSE."
RONG_GHIM = "Chưa ghim mã nào. Bấm ☆ ở đầu dòng một mã (nhóm VN30 hoặc Toàn HOSE) để đưa vào Danh mục của tôi."


def loc_nhom(d_all: pd.DataFrame, nguon, tu_khoa: str, nhom: str) -> pd.DataFrame:
    """Tìm kiếm luôn trên toàn HOSE; không tìm thì theo nhóm (VN30 / toàn HOSE / mã đã ghim)."""
    from src.giao_dien.thanh_phan.chung import ghim_ds
    if not len(d_all) or "symbol" not in d_all:   # bộ ghi vừa bật, chưa có khung giá nào (vd. reboot giờ nghỉ trưa)
        return d_all
    if tu_khoa:
        return loc(d_all, nguon, tu_khoa)
    if nhom == "Danh mục của tôi":
        g = ghim_ds()
        return d_all[d_all["symbol"].isin(g)].assign(_t=lambda x: x["symbol"].map(g.index)).sort_values("_t") \
            .drop(columns="_t") if len(d_all) else d_all
    if nhom != "VN30":
        return d_all
    from src.du_lieu import lich_su as LS
    vn = nguon.vn30 if LS.ro_hop_le(nguon.vn30) else LS.vn30()
    return d_all[d_all["symbol"].isin(vn)]


def loc(d: pd.DataFrame, nguon, tu_khoa: str) -> pd.DataFrame:
    """Lọc theo mã hoặc tên công ty (không phân biệt hoa thường)."""
    q = (tu_khoa or "").strip().upper()
    if not q or d.empty:
        return d
    ten = d["symbol"].map(lambda s: nguon.ten_ma(s).upper())
    m = d["symbol"].str.upper().str.contains(q, regex=False) | ten.str.contains(q, regex=False)
    bat_dau = d["symbol"].str.upper().str.startswith(q)
    return pd.concat([d[bat_dau], d[m & ~bat_dau]])
