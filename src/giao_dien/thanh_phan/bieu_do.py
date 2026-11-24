"""
Biểu đồ dùng chung (Plotly), một phong cách cho cả ứng dụng.

Quy tắc trực quan hóa:
  - Không dùng hai trục y chồng nhau: giá/chỉ số và khối lượng là HAI ô biểu đồ chung trục thời gian.
  - Màu tăng/giảm theo quy ước bảng điện Việt Nam (xanh lá / đỏ / vàng tham chiếu), luôn kèm số và dấu +/−.
  - Nhiều chuỗi (đường so sánh): bảng màu phân loại cố định theo thứ tự, đã kiểm tra phân biệt được
    với người mù màu trên nền tối (#11151d).
  - Trục, lưới mờ; nhãn trực tiếp chọn lọc; luôn có tooltip khi rê chuột.
"""

import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.giao_dien.thanh_phan import bieu_do_song as BDS

from src import cau_hinh as CH

from src.giao_dien.thanh_phan.chung import CHU, CHU_PHU, GIAM, TANG, TC, ve_bieu_do

# Bảng màu phân loại (thứ tự cố định, không xoay vòng). Đã kiểm tra: dải sáng, độ bão hòa, tách màu CVD >= 8.
CHUOI = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#9085e9"]
LUOI, TRUC = "#222938", "#2f384a"
TRUNG_TINH = "#566074"        # điểm giữa của thang phân kỳ (0%)
NGHI_TRUA = [dict(bounds=[11.55, 13], pattern="hour")]


def bo_cuc(fig: go.Figure, cao: int, chu_thich: bool = False, le: dict | None = None) -> go.Figure:
    fig.update_layout(
        height=cao, margin=le or dict(l=8, r=8, t=8, b=8), paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Inter, system-ui, sans-serif", color=CHU_PHU, size=11.5), showlegend=chu_thich,
        legend=dict(orientation="h", y=1.08, x=0, font=dict(color=CHU_PHU)), hovermode="x unified",
        hoverlabel=dict(bgcolor="#171c26", bordercolor="#2a4070", font=dict(color=CHU, size=12)), bargap=0.15)
    fig.update_xaxes(gridcolor=LUOI, linecolor=TRUC, zeroline=False, showspikes=True, spikecolor="#566074",
                     spikethickness=1, spikedash="dot", spikemode="across")
    fig.update_yaxes(gridcolor=LUOI, linecolor=TRUC, zeroline=False)
    return fig


def _t(ts_ms: pd.Series) -> pd.Series:
    return pd.to_datetime(ts_ms, unit="ms", utc=True).dt.tz_convert(CH.VN_TZ).dt.tz_localize(None)


def _kl_phut(t: pd.Series, luy_ke: pd.Series) -> pd.Series:
    kl = pd.to_numeric(luy_ke, errors="coerce").diff().clip(lower=0)
    s = pd.Series(kl.values, index=t.values).resample("1min").sum()
    return s[s > 0]


# ---------------------------------------------------------------- chỉ số thị trường
def thong_ke_chi_so(d: pd.DataFrame) -> dict | None:
    """Số liệu thẻ chỉ số. Bảng idx trộn nhiều nguồn (WebSocket marketInfo, marketVolume, REST): tin marketVolume không có
    thay đổi/độ rộng, nên mỗi số lấy giá trị KHÁC RỖNG gần nhất, thay đổi tính lại từ giá trị mới nhất."""
    if d.empty:
        return None
    gt = pd.to_numeric(d["value"], errors="coerce")
    v = float(gt.dropna().iloc[-1])

    def f(c):
        if c not in d:
            return None
        x = pd.to_numeric(d[c], errors="coerce").dropna()
        return float(x.iloc[-1]) if len(x) else None

    co = d[pd.to_numeric(d.get("change"), errors="coerce").notna()] if "change" in d else d.iloc[0:0]
    ref = float(co["value"].iloc[-1]) - float(co["change"].iloc[-1]) if len(co) else float(gt.dropna().iloc[0])
    ch = v - ref
    return {"gia_tri": v, "thay_doi": ch, "pct": 100 * ch / ref if ref else 0.0, "tham_chieu": ref,
            "mo": float(gt.dropna().iloc[0]), "cao": float(gt.max()), "thap": float(gt.min()), "kl": f("total_vol"),
            "gt": f("total_val"), "tang": f("advances"), "giam": f("declines"), "dung": f("no_change"),
            "tran": f("ceiling_count"), "san": f("floor_count")}


def chi_so(d: pd.DataFrame, key: str, cao: int = 300, khung: str = "1min", ky_thuat: bool = False) -> None:
    """Chỉ số trong ngày dạng NẾN (mặc định 1 phút; 3/5/15 phút tùy chọn), xanh tăng / đỏ giảm, đường tham chiếu;
    khối lượng mỗi nến ở ô dưới. `ky_thuat`: thêm MA20, MA50 (trung bình giá đóng 20/50 nến) và dải Bollinger
    (MA20 ± 2 độ lệch chuẩn), rê chuột có đường gióng dọc + ngang."""
    tk = thong_ke_chi_so(d)
    if tk is None:
        return
    t = _t(d["ts_ms"])
    v = pd.Series(pd.to_numeric(d["value"], errors="coerce").values, index=t.values).dropna()
    ref = tk["tham_chieu"]
    # nghỉ trưa (sau 11:30:00 tới trước 13:00) và sau ATC (14:46) chỉ số không khớp, máy chủ vẫn gửi lại cùng một giá:
    # nến phẳng ở đó bị ẩn trên trục nhưng vẫn lọt vào MA20 / độ lệch chuẩn -> dải Bollinger thắt lại sai lúc 13:00
    gio_ = v.index.hour * 60 + v.index.minute + v.index.second / 60
    v = v[~(((gio_ > 690) & (gio_ < 780)) | (gio_ > 886))]      # 14:45–14:46: kết quả ATC về muộn vài giây
    n = v.resample(khung).ohlc().dropna()
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.74, 0.26], vertical_spacing=0.04)
    if len(n):
        fig.add_scatter(x=[n.index[0], n.index[-1]], y=[ref, ref], mode="lines", name="Tham chiếu",
                        line=dict(color=TC, width=1, dash="dot"), hovertemplate="Tham chiếu %{y:,.2f}<extra></extra>",
                        row=1, col=1)
        if ky_thuat and len(n) >= 20:
            c = n["close"]
            ma20, sd = c.rolling(20).mean(), c.rolling(20).std()
            # vẽ dải riêng cho phiên sáng và phiên chiều: plotly tô "tonexty" qua khoảng nghỉ trưa bị ẩn (rangebreaks)
            # thành một hình tam giác méo; tách hai đoạn thì vùng tô bám đúng hai đường dải
            sang = n.index.time < pd.Timestamp("11:31").time()
            da_chu_giai = False
            for m in (sang, ~sang):
                if not (ma20[m].notna()).any():
                    continue
                fig.add_scatter(x=n.index[m], y=(ma20 + 2 * sd)[m], mode="lines", legendgroup="bb", showlegend=False,
                                line=dict(width=0.6, color="rgba(122,167,255,0.55)"), name="Dải trên",
                                hovertemplate="Dải trên %{y:,.2f}<extra></extra>", row=1, col=1)
                fig.add_scatter(x=n.index[m], y=(ma20 - 2 * sd)[m], mode="lines", legendgroup="bb", showlegend=not da_chu_giai,
                                line=dict(width=0.6, color="rgba(122,167,255,0.55)"), fill="tonexty",
                                fillcolor="rgba(122,167,255,0.08)", name="Dải Bollinger",
                                hovertemplate="Dải dưới %{y:,.2f}<extra></extra>", row=1, col=1)
                da_chu_giai = True
        fig.add_candlestick(x=n.index, open=n["open"], high=n["high"], low=n["low"], close=n["close"], name="Chỉ số",
                            increasing=dict(line=dict(color=TANG, width=1), fillcolor=TANG),
                            decreasing=dict(line=dict(color=GIAM, width=1), fillcolor=GIAM), row=1, col=1)
        if ky_thuat:
            for so_nen, mau_ma in ((20, "#f2c94c"), (50, "#d77cff")):
                if len(n) >= so_nen:
                    fig.add_scatter(x=n.index, y=n["close"].rolling(so_nen).mean(), mode="lines",
                                    line=dict(width=1.3, color=mau_ma), name=f"MA{so_nen}",
                                    hovertemplate=f"MA{so_nen} " + "%{y:,.2f}<extra></extra>", row=1, col=1)
        # Đường giá hiện tại nằm ngang (xanh: trên tham chiếu, đỏ: dưới) + nhãn giá ở trục phải
        hien = tk["gia_tri"]
        mau = TANG if hien > ref else GIAM if hien < ref else TC
        fig.add_hline(y=hien, line=dict(color=mau, width=1, dash="dash"), row=1, col=1)
        fig.add_annotation(x=1, xref="paper", y=hien, yref="y", text=f"<b>{hien:,.2f}</b>", showarrow=False,
                           xanchor="left", font=dict(color="#0a0d13", size=11), bgcolor=mau, borderpad=2)
    if "total_vol" in d:
        kl = pd.Series(pd.to_numeric(d["total_vol"], errors="coerce").diff().clip(lower=0).values,
                       index=t.values).resample(khung).sum()
        kl = kl[kl > 0]
        if len(kl):
            mau = [TANG if c >= o else GIAM for o, c in zip(n["open"].reindex(kl.index).fillna(0),
                                                            n["close"].reindex(kl.index).fillna(0))]
            fig.add_bar(x=kl.index, y=kl.values / 1e6, marker_color=mau, opacity=0.55, marker_line_width=0,
                        name="KL", hovertemplate="KL %{y:,.2f} triệu cp<extra></extra>", row=2, col=1)
    bo_cuc(fig, cao)
    fig.update_layout(xaxis_rangeslider_visible=False)
    fig.update_yaxes(title_text=None, tickformat=",.0f", row=1, col=1, side="right")
    fig.update_yaxes(title_text=None, tickformat=",.1f", ticksuffix="tr", row=2, col=1, side="right", nticks=3)
    fig.update_xaxes(rangebreaks=NGHI_TRUA, tickformat="%H:%M")
    if ky_thuat:            # đường gióng dọc + ngang theo chuột: đọc được giờ và mức điểm đang trỏ
        fig.update_layout(hovermode="x unified", showlegend=True,
                          legend=dict(orientation="h", y=1.06, x=0, font=dict(size=11)))
        fig.update_xaxes(showspikes=True, spikemode="across", spikesnap="cursor", spikethickness=1, spikedash="dot",
                         spikecolor="#8a93a5", hoverformat="%H:%M")
        for tr in fig.data:
            if tr.name in ("KL", "Tham chiếu"):
                tr.showlegend = False
        fig.update_yaxes(showspikes=True, spikemode="across", spikesnap="cursor", spikethickness=1, spikedash="dot",
                         spikecolor="#8a93a5", row=1, col=1)
    ve_bieu_do(fig, key)


def _tach_tham_chieu(v: pd.Series, ref: float) -> tuple[pd.Series, pd.Series]:
    """Tách đường chỉ số thành phần TRÊN và DƯỚI tham chiếu, chèn điểm cắt đúng ở tham chiếu để hai màu nối liền."""
    t, y = list(v.index), list(map(float, v.values))
    tt, yy = [t[0]], [y[0]]
    for i in range(1, len(y)):
        a, b = y[i - 1] - ref, y[i] - ref
        if a * b < 0:                                      # cắt qua tham chiếu giữa hai phút
            k = a / (a - b)
            tt.append(t[i - 1] + (t[i] - t[i - 1]) * k)
            yy.append(ref)
        tt.append(t[i])
        yy.append(y[i])
    x = pd.Series(yy, index=pd.DatetimeIndex(tt))
    return x.where(x >= ref), x.where(x <= ref)


_HINH_GON: dict = {}        # key -> (dấu dữ liệu, hình): dữ liệu chỉ số không đổi thì khỏi dựng lại hình (đổi mã nhanh)


def chi_so_gon(d: pd.DataFrame | None, ref: float, ngay, key: str, cao: int = 130) -> None:
    dau = (ref, str(ngay), cao, 0 if d is None else len(d),
           None if d is None or not len(d) else (int(d["ts_ms"].iloc[-1]), float(d["value"].iloc[-1])))
    x = _HINH_GON.get(key)
    if x is None or x[0] != dau:
        x = _HINH_GON[key] = (dau, _hinh_chi_so_gon(d, ref, ngay, cao))
    ve_bieu_do(x[1], key)


def _hinh_chi_so_gon(d: pd.DataFrame | None, ref: float, ngay, cao: int = 130) -> go.Figure:
    """Thẻ chỉ số gọn kiểu bảng giá SSI/VPBS: trục thời gian CỐ ĐỊNH 09h–15h (kể cả nghỉ trưa, đường đi ngang), đường
    1 phút xanh khi trên tham chiếu / đỏ khi dưới, tô nhạt giữa đường và tham chiếu (VPBS), đường tham chiếu chấm có
    ghi điểm, cột khối lượng khớp từng phút ở đáy (VPBS/SSI). Rê chuột: cột dọc chỉ phút đang xem + đường gióng ngang ghi mức điểm. Chưa có dữ liệu (trước
    phiên): chỉ đường tham chiếu."""
    from datetime import datetime, time
    x0, x1 = datetime.combine(ngay, time(9)), datetime.combine(ngay, time(15))
    fig = go.Figure()
    fig.add_scatter(x=[x0, x1], y=[ref, ref], mode="lines", line=dict(color="#c9cfdb", width=1, dash="dot"),
                    hoverinfo="skip")
    lo, hi = ref * 0.995, ref * 1.005
    kl = pd.Series(dtype=float)
    if d is not None and len(d):
        t = _t(d["ts_ms"])
        v = pd.Series(pd.to_numeric(d["value"], errors="coerce").values, index=t.values).dropna()
        v = v.resample("1min").last().dropna()
        if len(v) > 1:      # nghỉ trưa (khoảng trống dài): đi ngang ở giá chốt phiên sáng, như bảng giá SSI/VPBS
            hong = v.index.to_series().diff() > pd.Timedelta(minutes=5)
            them = pd.Series(v.shift(1)[hong].values, index=v.index[hong] - pd.Timedelta(minutes=1))
            v = pd.concat([v, them]).sort_index()
        if len(v):
            tren, duoi = _tach_tham_chieu(v, ref)
            # vùng tô kiểu VPBS: xanh nhạt giữa đường và tham chiếu khi trên, đỏ nhạt khi dưới
            du = tren.combine_first(duoi).dropna()
            for y, mau in ((du.clip(lower=ref), "rgba(69,212,131,0.16)"), (du.clip(upper=ref), "rgba(255,92,92,0.16)")):
                fig.add_scatter(x=du.index, y=[ref] * len(du), mode="lines", line=dict(width=0), hoverinfo="skip")
                fig.add_scatter(x=du.index, y=y.values, mode="lines", line=dict(width=0), fill="tonexty",
                                fillcolor=mau, hoverinfo="skip")
            fig.add_scatter(x=tren.index, y=tren.values, mode="lines", line=dict(color=TANG, width=1.4),
                            connectgaps=False, hoverinfo="skip")
            fig.add_scatter(x=duoi.index, y=duoi.values, mode="lines", line=dict(color=GIAM, width=1.4),
                            connectgaps=False, hoverinfo="skip")
            if len(v) == 1:     # phút đầu phiên (mới có điểm ATO): một điểm thì đường không vẽ được, chấm một nốt
                fig.add_scatter(x=v.index, y=v.values, mode="markers", hoverinfo="skip",
                                marker=dict(size=6, color=TANG if v.iloc[0] >= ref else GIAM))
            # một vệt trong suốt mang nhãn rê chuột (để hai nửa xanh/đỏ không hiện hai nhãn)
            # hộp nổi của plotly che nhãn trên trục; với bộ vẽ chính (bieu_do_song) thông tin rê chuột hiện thành một
            # dòng cố định ở góc trên trái (meta.o_goc), bộ vẽ dự phòng vẫn dùng hộp nổi
            fig.add_scatter(x=v.index, y=v.values, mode="lines", line=dict(width=0), opacity=0, showlegend=False,
                            customdata=[f"{x - ref:+,.2f} ({100 * (x / ref - 1):+.2f}%)" for x in v.values],
                            hoverinfo="none" if BDS.dung_duoc() else None,
                            hovertemplate=None if BDS.dung_duoc() else
                            "<b>%{x|%H:%M}</b> · %{y:,.2f}<br>%{customdata}<extra></extra>")
            lo, hi = min(lo, float(v.min())), max(hi, float(v.max()))
        if "total_vol" in d:      # cột khối lượng từng phút ở đáy khung (như VPBS/SSI)
            lk = pd.Series(pd.to_numeric(d["total_vol"], errors="coerce").values, index=t.values).dropna()
            lk = lk[lk > 0].resample("1min").last().ffill().cummax()      # phút không khớp: KL 0
            kl = lk.diff().fillna(lk)        # KL khớp TRONG từng phút (như VPBS/SSI), phút đầu gồm cả ATO
    pad = (hi - lo) * 0.10
    if len(kl):           # vùng khối lượng chiếm 1/4 dưới của khung, cùng trục thời gian
        fig.add_bar(x=kl.index, y=kl.values / 1e6, yaxis="y2", marker=dict(color="rgba(127,180,232,0.55)", line_width=0),
                    hoverinfo="skip")
    bo_cuc(fig, cao, le=dict(l=4, r=58, t=4, b=4))   # lề phải: số trục + nhãn gióng ngang dạng 1,703.01
    fig.add_annotation(x=0.5, xref="paper", y=ref, text=f"{ref:,.2f}", showarrow=False, yshift=7,
                       font=dict(size=10, color="#c9cfdb"))
    # rê chuột: cột sáng nhạt + đường gióng ngang (vẽ bằng JS của bieu_do_song, meta); quay về st.plotly_chart thì
    # dùng đường dóng của plotly
    fig.update_layout(hovermode="x", hoverdistance=-1, spikedistance=-1, meta={"cot_hover": True, "ngang": True, "o_goc": True},
                      showlegend=False)
    fig.update_xaxes(range=[x0, x1], tickformat="%Hh", dtick=3_600_000, showgrid=False,
                     showspikes=not BDS.dung_duoc(), spikemode="across", spikethickness=1, spikedash="solid",
                     spikecolor="#687286", tickfont=dict(size=10))
    fig.update_yaxes(range=[lo - pad - (hi - lo + 2 * pad) * 0.25, hi + pad], side="right", tickformat=",.0f", nticks=3,
                     tickfont=dict(size=10), showspikes=not BDS.dung_duoc(), spikemode="across", spikethickness=1)
    # trục khối lượng đặt SAU update_yaxes (lệnh đó áp cho mọi trục y, trước đây ghi đè mất thang khối lượng)
    fig.update_layout(yaxis2=dict(overlaying="y", visible=False, fixedrange=True, side="left",
                                  range=[0, max(float(kl.max()) / 1e6 * 4, 1e-6)] if len(kl) else [0, 1]))
    return fig


def mini_chi_so(d: pd.DataFrame, key: str, cao: int = 62) -> None:
    """Đường chỉ số trong ngày thu nhỏ (dải thị trường trên sàn mô phỏng): xanh nếu trên tham chiếu, đỏ nếu dưới."""
    tk = thong_ke_chi_so(d)
    if tk is None:
        return
    v = pd.Series(pd.to_numeric(d["value"], errors="coerce").values, index=_t(d["ts_ms"]).values).dropna()
    v = v.resample("1min").last().dropna()
    mau = TANG if tk["gia_tri"] > tk["tham_chieu"] else GIAM if tk["gia_tri"] < tk["tham_chieu"] else TC
    fig = go.Figure(go.Scatter(x=v.index, y=v.values, mode="lines", line=dict(color=mau, width=1.4),
                               hovertemplate="%{x|%H:%M} · %{y:,.2f}<extra></extra>"))
    fig.add_hline(y=tk["tham_chieu"], line=dict(color=TC, width=1, dash="dot"))
    bo_cuc(fig, cao, le=dict(l=0, r=0, t=2, b=0))
    fig.update_xaxes(visible=False, rangebreaks=NGHI_TRUA, showspikes=False)
    fig.update_yaxes(visible=False)
    ve_bieu_do(fig, key)


# ---------------------------------------------------------------- giá một mã
def gia_ma(nguon, symbol: str, den_ms: int, diem_dat: list | None = None, tu_ms: int | None = None,
           key: str = "gia", cao: int = 300, kieu: str = "nen") -> None:
    """Giá trong ngày theo PHÚT: nến 1 phút (kieu="nen") hoặc đường cong giá đóng mỗi phút (kieu="duong"), kèm MA20/MA50
    (trung bình 20/50 phút), đường giá hiện tại và KL mỗi phút. ▲ mua / ▼ bán tại giờ sàn ảo của từng lệnh.
    Phần đầu phiên trước khi bộ thu thập NEO chạy lấy từ nến 1 phút SSI."""
    df = nguon.anh(symbol, den_ms)
    if tu_ms is not None:
        df = df[df["ts_ms"] >= tu_ms - 15 * 60_000]
    if df.empty:
        from streamlit import caption
        caption("Chưa có dữ liệu giá.")
        return
    t = _t(df["ts_ms"])
    last = pd.Series(pd.to_numeric(df["last_price"], errors="coerce").values / 1000, index=t.values).dropna()
    n = last.resample("1min").ohlc().dropna()
    kl = _kl_phut(t, df["total_vol"])
    s = nguon.phut_ssi(symbol, den_ms)      # mọi phút bộ ghi không có (bật muộn, tắt giữa phiên): nến 1 phút SSI
    if tu_ms is not None and len(s):
        s = s[s["ts_ms"] >= tu_ms - 15 * 60_000]
    if len(s):
        ts = _t(s["ts_ms"])
        s, ts = s[~ts.isin(n.index).values], ts[~ts.isin(n.index)]
    if len(s):
        ts = ts.values
        n = pd.concat([pd.DataFrame({"open": s["o"].values / 1000, "high": s["h"].values / 1000,
                                     "low": s["l"].values / 1000, "close": s["c"].values / 1000}, index=ts), n])
        kl = pd.concat([pd.Series(s["v"].values, index=ts), kl])
        n = n.sort_index()
        kl = kl.groupby(level=0).sum()
    tt = nguon.thong_tin_ma(symbol)
    ref = tt.tham_chieu / 1000 if tt and tt.tham_chieu else None
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.74, 0.26], vertical_spacing=0.04)
    if ref and len(n):
        fig.add_scatter(x=[n.index[0], n.index[-1]], y=[ref] * 2, mode="lines", name="Tham chiếu",
                        line=dict(color=TC, width=1, dash="dot"), hoverinfo="skip", row=1, col=1)
    if len(n):
        if kieu == "nen":
            fig.add_candlestick(x=n.index, open=n["open"], high=n["high"], low=n["low"], close=n["close"], name="Giá",
                                increasing=dict(line=dict(color=TANG, width=1), fillcolor=TANG),
                                decreasing=dict(line=dict(color=GIAM, width=1), fillcolor=GIAM), row=1, col=1)
        else:
            fig.add_scatter(x=n.index, y=n["close"], mode="lines", name="Giá", line=dict(color="#7aa7ff", width=2,
                            shape="spline", smoothing=0.8), hovertemplate="%{y:.2f}<extra></extra>", row=1, col=1)
        for so_phut, mau in ((20, "rgba(242,201,76,.55)"), (50, "rgba(57,135,229,.55)")):
            ma = n["close"].rolling(so_phut).mean()
            if ma.notna().any():
                fig.add_scatter(x=n.index, y=ma, mode="lines", name=f"MA{so_phut}", line=dict(color=mau, width=1.2),
                                hovertemplate=f"MA{so_phut} %{{y:.2f}}<extra></extra>", row=1, col=1)
        hien = float(n["close"].iloc[-1])
        mau = TANG if ref and hien > ref else GIAM if ref and hien < ref else TC
        fig.add_hline(y=hien, line=dict(color=mau, width=1, dash="dash"), row=1, col=1)
        fig.add_annotation(x=1, xref="paper", y=hien, yref="y", text=f"<b>{hien:.2f}</b>", showarrow=False,
                           xanchor="left", font=dict(color="#0a0d13", size=11), bgcolor=mau, borderpad=2)
    for dd in diem_dat or []:
        fig.add_scatter(x=[dd["t"]], y=[dd["gia"] / 1000], mode="markers+text", text=[dd["nhan"]], showlegend=False,
                        textposition="bottom center" if dd["mua"] else "top center",
                        textfont=dict(color=TANG if dd["mua"] else GIAM, size=11),
                        marker=dict(size=13, symbol="triangle-up" if dd["mua"] else "triangle-down",
                                    color=TANG if dd["mua"] else GIAM, line=dict(color="#0a0d13", width=1.5)),
                        hovertemplate=f"{dd['nhan']} · %{{y:.2f}}<extra></extra>", row=1, col=1)
    if len(kl):
        mau_kl = [TANG if c >= o else GIAM for o, c in zip(n["open"].reindex(kl.index).fillna(0),
                                                           n["close"].reindex(kl.index).fillna(0))]
        fig.add_bar(x=kl.index, y=kl.values, marker_color=mau_kl, opacity=0.55, marker_line_width=0, name="KL/phút",
                    hovertemplate="KL %{y:,.0f} cp<extra></extra>", row=2, col=1)
    bo_cuc(fig, cao, chu_thich=True)
    fig.update_layout(xaxis_rangeslider_visible=False)
    fig.update_yaxes(tickformat=".2f", side="right", row=1, col=1)
    fig.update_yaxes(side="right", nticks=3, row=2, col=1)
    fig.update_xaxes(rangebreaks=NGHI_TRUA, tickformat="%H:%M")
    ve_bieu_do(fig, key)


# ---------------------------------------------------------------- thanh độ rộng (HTML)
def thanh_do_rong(tang, dung, giam, tran=None, san=None) -> str:
    """Thanh xếp chồng tăng / đứng / giảm, có số đếm ngay trên thanh (không chỉ dựa vào màu)."""
    a, b, c = (int(x or 0) for x in (tang, dung, giam))
    tong = a + b + c
    if not tong:
        return ""
    w = lambda x: max(0.0, 100 * x / tong)  # noqa: E731
    phu = []
    if tran:
        phu.append(f"<span style='color:#d77cff'>trần {int(tran)}</span>")
    if san:
        phu.append(f"<span style='color:#4fc8e8'>sàn {int(san)}</span>")
    return (f"<div class='kl-rong'><div class='thanh'><i style='width:{w(a)}%;background:{TANG}'></i>"
            f"<i style='width:{w(b)}%;background:{TC}'></i><i style='width:{w(c)}%;background:{GIAM}'></i></div>"
            f"<div class='so'><span style='color:{TANG}'>▲ {a} tăng</span><span style='color:{TC}'>■ {b} đứng</span>"
            f"<span style='color:{GIAM}'>▼ {c} giảm</span>{''.join(phu)}</div></div>")


def phan_ky(x) -> str:
    """Màu thang phân kỳ cho % thay đổi (đỏ ← xám → xanh), dùng cho nền ô."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "transparent"
    a = float(np.clip(abs(x) / 7.0, 0, 1))
    base = (69, 212, 131) if x > 0 else (255, 92, 92)
    return f"rgba({base[0]},{base[1]},{base[2]},{0.10 + 0.45 * a:.2f})" if abs(x) > 0.005 else "rgba(91,100,96,0.25)"


# ---------------------------------------------------------------- lịch sử SSI
def nen_ngay(d: pd.DataFrame, key: str, cao: int = 300, su_kien: pd.DataFrame | None = None,
             don_vi: float = 1000, ma: bool = False) -> None:
    """Nến ngày (xanh tăng / đỏ giảm theo quy ước bảng điện) + khối lượng ở ô dưới. Đánh dấu ngày GDKHQ.
    `ma=True`: thêm MA20/MA50 và đường giá hiện tại (giá đóng nến cuối) nằm ngang."""
    if d is None or not len(d):
        return
    t = pd.to_datetime(d["ngay"])
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.74, 0.26], vertical_spacing=0.04)
    fig.add_candlestick(x=t, open=d["o"] / don_vi, high=d["h"] / don_vi, low=d["l"] / don_vi, close=d["c"] / don_vi,
                        increasing=dict(line=dict(color=TANG, width=1), fillcolor=TANG),
                        decreasing=dict(line=dict(color=GIAM, width=1), fillcolor=GIAM), name="Giá", row=1, col=1)
    if ma:
        for n, m in ((20, "rgba(242,201,76,.75)"), (50, "rgba(57,135,229,.8)")):
            if len(d) > n:
                fig.add_scatter(x=t, y=d["c"].rolling(n).mean() / don_vi, mode="lines", name=f"MA{n}",
                                line=dict(color=m, width=1.2), hovertemplate=f"MA{n} %{{y:,.2f}}<extra></extra>", row=1, col=1)
        c, o = float(d["c"].iloc[-1]), float(d["c"].iloc[-2]) if len(d) > 1 else float(d["o"].iloc[-1])
        mau_ht = TANG if c > o else GIAM if c < o else TC
        fig.add_hline(y=c / don_vi, line=dict(color=mau_ht, width=1, dash="dash"), row=1, col=1)
        fig.add_annotation(x=1, xref="paper", y=c / don_vi, yref="y", text=f"<b>{c / don_vi:,.2f}</b>", showarrow=False,
                           xanchor="left", font=dict(color="#0a0d13", size=11), bgcolor=mau_ht, borderpad=2)
    mau = [TANG if c >= o else GIAM for o, c in zip(d["o"], d["c"])]
    fig.add_bar(x=t, y=d["v"], marker_color=mau, marker_line_width=0, opacity=0.55, name="KL",
                hovertemplate="KL %{y:,.0f}<extra></extra>", row=2, col=1)
    if su_kien is not None and len(su_kien):
        for _, r in su_kien.iterrows():
            if r["ngay_gdkhq"] and str(r["ngay_gdkhq"]) >= str(d["ngay"].iloc[0]):
                fig.add_vline(x=pd.Timestamp(r["ngay_gdkhq"]), line=dict(color="#c98500", width=1, dash="dot"),
                              row=1, col=1)
    bo_cuc(fig, cao)
    fig.update_layout(xaxis_rangeslider_visible=False)
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    fig.update_yaxes(side="right", tickformat=".2f" if don_vi == 1000 else ",.0f", row=1, col=1)
    fig.update_yaxes(side="right", nticks=3, row=2, col=1)
    ve_bieu_do(fig, key)


def ho_so_gio(hs: pd.DataFrame, key: str, hien_tai: str | None = None, cao: int = 210) -> None:
    """Tỷ trọng khối lượng thường lệ của từng khung 15 phút (trung bình N phiên)."""
    if hs is None or not len(hs):
        return
    mau = ["#7aa7ff" if (hien_tai and k <= hien_tai < _sau(k)) else "#2a4070" for k in hs["khung"]]
    fig = go.Figure(go.Bar(x=hs["khung"], y=hs["ty_trong_kl"], marker_color=mau, marker_line_width=0,
                           customdata=hs["bien_dong_pct"].tolist(),
                           hovertemplate="%{x}: %{y:.1f}% KL ngày · biến động TB %{customdata:.2f}%/phút<extra></extra>"))
    bo_cuc(fig, cao)
    fig.update_yaxes(ticksuffix="%", side="right")
    fig.update_xaxes(type="category", tickangle=0, nticks=8)
    ve_bieu_do(fig, key)


def _sau(k: str, buoc: int = 15) -> str:
    p = int(k[:2]) * 60 + int(k[3:]) + buoc
    return f"{p // 60:02d}:{p % 60:02d}"


def ke_hoach(nen: pd.DataFrame, key: str, gia_mua: float | None = None, ts_mua: str | None = None,
             duong_sl: list | None = None, tp: float | None = None, ts_ban: str | None = None,
             gia_ban: float | None = None, mo_khoa: str | None = None, cao: int = 380, khung: str = "15min") -> None:
    """Nến (gộp 5/15 phút) cho phòng tập lệnh điều kiện: điểm mua ▲, điểm bán ▼, đường dừng lỗ (bậc thang),
    mức chốt lời, và vạch thời điểm cổ phiếu về tài khoản (được bán)."""
    if nen is None or not len(nen):
        return
    x = nen.assign(t=pd.to_datetime(nen["ts"])).set_index("t")
    g = x.resample(khung).agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"), v=("v", "sum")).dropna()
    g["nhan"] = g.index.strftime("%d/%m %H:%M")
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.8, 0.2], vertical_spacing=0.03)
    fig.add_candlestick(x=g["nhan"], open=g["o"] / 1000, high=g["h"] / 1000, low=g["l"] / 1000, close=g["c"] / 1000,
                        increasing=dict(line=dict(color=TANG, width=1), fillcolor=TANG),
                        decreasing=dict(line=dict(color=GIAM, width=1), fillcolor=GIAM), name="Giá", row=1, col=1)
    fig.add_bar(x=g["nhan"], y=g["v"], marker_color="#2a4070", marker_line_width=0, name="KL",
                hovertemplate="KL %{y:,.0f}<extra></extra>", row=2, col=1)

    def nhan_cua(ts: str) -> str | None:
        if not ts:
            return None
        t = pd.Timestamp(ts).floor(khung)
        return t.strftime("%d/%m %H:%M") if t.strftime("%d/%m %H:%M") in set(g["nhan"]) else None

    if duong_sl:
        xs, ys = [], []
        for i, (ts, muc) in enumerate(duong_sl):
            n = nhan_cua(ts)
            if n is None:
                continue
            xs.append(n)
            ys.append(muc / 1000)
        if xs:
            xs.append(g["nhan"].iloc[-1])
            ys.append(ys[-1])
            fig.add_scatter(x=xs, y=ys, mode="lines", line=dict(color=GIAM, width=1.6, dash="dash", shape="hv"),
                            name="Dừng lỗ", hovertemplate="Dừng lỗ %{y:.2f}<extra></extra>", row=1, col=1)
    if tp:
        fig.add_scatter(x=[g["nhan"].iloc[0], g["nhan"].iloc[-1]], y=[tp / 1000] * 2, mode="lines",
                        line=dict(color=TANG, width=1.4, dash="dash"), name="Chốt lời",
                        hovertemplate="Chốt lời %{y:.2f}<extra></extra>", row=1, col=1)
    for ts, gia, mua in ((ts_mua, gia_mua, True), (ts_ban, gia_ban, False)):
        n = nhan_cua(ts) if ts else None
        if n and gia:
            fig.add_scatter(x=[n], y=[gia / 1000], mode="markers", showlegend=False,
                            marker=dict(size=14, symbol="triangle-up" if mua else "triangle-down",
                                        color=TANG if mua else "#f2c94c", line=dict(color="#0a0d13", width=1.5)),
                            hovertemplate=("Mua" if mua else "Bán") + " %{y:.2f}<extra></extra>", row=1, col=1)
    n = nhan_cua(mo_khoa) if mo_khoa else None
    if n:
        fig.add_vline(x=n, line=dict(color="#9085e9", width=1, dash="dot"), row=1, col=1)
        fig.add_annotation(x=n, y=1, yref="y domain", text="CP về TK (T+2)", showarrow=False, xanchor="left",
                           font=dict(color="#9085e9", size=11), row=1, col=1)
    bo_cuc(fig, cao, chu_thich=True)
    fig.update_layout(xaxis_rangeslider_visible=False)
    fig.update_xaxes(type="category", nticks=8, tickangle=0)
    fig.update_yaxes(side="right", tickformat=".2f", row=1, col=1)
    fig.update_yaxes(side="right", nticks=3, row=2, col=1)
    ve_bieu_do(fig, key)


def phan_bo_kiem_dinh(kd: pd.DataFrame, key: str, cao: int = 340) -> None:
    """Phân bố lãi/lỗ (%) của từng quy tắc thoát lệnh trên cùng các điểm vào ngẫu nhiên."""
    if kd is None or not len(kd):
        return
    fig = go.Figure()
    for i, (ten, g) in enumerate(kd.groupby("phuong_an", sort=False)):
        fig.add_box(y=g["lai_lo_pct"], name=ten, marker_color=CHUOI[i % len(CHUOI)], boxpoints="all", jitter=0.4,
                    pointpos=0, marker=dict(size=4, opacity=0.55), line=dict(width=1.4),
                    hovertemplate=f"{ten}<br>%{{y:.2f}}%<extra></extra>")
    fig.add_hline(y=0, line=dict(color=TRUNG_TINH, width=1))
    bo_cuc(fig, cao)
    fig.update_layout(hovermode="closest")
    fig.update_yaxes(ticksuffix="%", side="right")
    ve_bieu_do(fig, key)


def duong_lich_su(d: pd.DataFrame, cot: str, key: str, ten: str, cao: int = 240, phan_tram: bool = False) -> None:
    """Đường một chuỗi theo ngày (chỉ số, % thay đổi lũy kế...)."""
    if d is None or not len(d):
        return
    fig = go.Figure(go.Scatter(x=pd.to_datetime(d["ngay"]), y=d[cot], mode="lines", line=dict(color=CHUOI[0], width=2),
                               name=ten, hovertemplate=f"{ten} %{{y:,.2f}}{'%' if phan_tram else ''}<extra></extra>"))
    bo_cuc(fig, cao)
    fig.update_yaxes(side="right", ticksuffix="%" if phan_tram else "")
    ve_bieu_do(fig, key)


def cot_rong(d: pd.DataFrame, cot: list[tuple[str, str]], key: str, cao: int = 260, don_vi: float = 1e9) -> None:
    """Cột giá trị ròng theo ngày (xanh dương / đỏ âm) cho nhiều nhóm (khối ngoại, tự doanh) — mỗi nhóm một ô."""
    if d is None or not len(d):
        return
    fig = make_subplots(rows=len(cot), cols=1, shared_xaxes=True, vertical_spacing=0.08,
                        subplot_titles=[t for _, t in cot])
    t = pd.to_datetime(d["ngay"])
    for i, (c, ten) in enumerate(cot, 1):
        y = d[c] / don_vi
        fig.add_bar(x=t, y=y, marker_color=[TANG if v >= 0 else GIAM for v in y.fillna(0)], marker_line_width=0,
                    name=ten, hovertemplate=f"{ten} %{{y:+,.1f}} tỷ<extra></extra>", row=i, col=1)
    bo_cuc(fig, cao, le=dict(l=8, r=8, t=26, b=8))
    fig.update_annotations(font=dict(size=12, color=CHU_PHU), x=0, xanchor="left")
    fig.update_yaxes(side="right", ticksuffix=" tỷ")
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    ve_bieu_do(fig, key)


THANG_NHIET = [[0, "#e5383b"], [0.25, "#a3282b"], [0.5, "#3c3f44"], [0.75, "#178a4a"], [1, "#22c55e"]]


def _sang() -> bool:
    from src.giao_dien.thanh_phan import mau as MAU
    return MAU.sang()


def ban_do_nhiet(labels, parents, values, pct, key: str, cao: int = 520, nhan_dv: str = "%",
                 thang: float | None = None, ghi_chu: list | None = None) -> None:
    """Bản đồ nhiệt (treemap): diện tích = giá trị, màu = % thay đổi. Thang màu tự co theo dữ liệu (95% giá trị nằm
    trong thang) để chênh lệch nhỏ vẫn nhìn rõ; chữ to, màu đậm."""
    pct = np.asarray(pct, dtype=float)
    gh = thang or (float(max(1.0, np.nanpercentile(np.abs(pct), 95))) if len(pct) else 7.0)
    ids = [f"{p}/{l}" if p else l for l, p in zip(labels, parents)]
    # gốc tường minh: không có thì plotly tô gốc ẩn màu cố định #444 (khung xám đậm, lệch ở giao diện sáng)
    nhieu_tang = any(parents)
    goc = [v for v, p in zip(values, parents) if not p]
    ids, labels = ["__goc"] + ids, [""] + list(labels)
    parents = [""] + ["__goc" if not p else p for p in parents]
    values = [float(np.nansum(goc)) if nhieu_tang else 0.0] + list(values)
    pct = np.concatenate([[0.0], pct])
    ghi_chu = [""] + list(ghi_chu) if ghi_chu else None
    fig = go.Figure(go.Treemap(
        ids=ids, labels=labels, parents=parents, values=values, branchvalues="total" if nhieu_tang else "remainder",
        customdata=ghi_chu or labels,
        # chữ % định dạng sẵn ở Python (định dạng số của texttemplate treemap không áp dụng cho customdata kiểu mảng nhị
        # phân của plotly 6: hiện nguyên số dài 2.9126213592233301%)
        text=[("" if i == "__goc" else f"{x:+.2f}{nhan_dv}" if x == x else "–") for i, x in zip(ids, pct)], texttemplate="<b>%{label}</b><br>%{text}",
        hovertemplate="<b>%{customdata}</b><br>%{text}<extra></extra>",
        # nền tối: chữ trắng như cũ; nền sáng: để plotly tự chọn chữ đen/trắng theo độ sáng từng ô
        textfont=dict(size=15) if _sang() else dict(color="#ffffff", size=15), insidetextfont=dict(size=15),
        marker=dict(colors=np.clip(pct, -gh, gh), cmin=-gh, cmax=gh, cmid=0, colorscale=THANG_NHIET,
                    line=dict(color="#0a0d13", width=2),
                    colorbar=dict(thickness=10, len=0.8, ticksuffix=nhan_dv, tickfont=dict(color=CHU_PHU))),
        tiling=dict(pad=2), pathbar=dict(visible=False)))
    bo_cuc(fig, cao)
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0))
    ve_bieu_do(fig, key)
