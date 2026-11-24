"""
Radar dùng chung (phiếu kiểm tra, thói quen, hồ sơ hành vi đặt lệnh).

Rê chuột lên BẤT KỲ chỗ nào dọc một trục (không chỉ đỉnh) sẽ hiện: điểm của trục, mức hiện tại và ý nghĩa,
mô tả cách tính, và ý nghĩa của tất cả các mức. Có các điểm ẩn đặt dọc mỗi trục để bắt sự kiện rê chuột.
"""

import textwrap

import plotly.graph_objects as go
import streamlit as st

from src.giao_dien.thanh_phan.chung import ve_bieu_do, CHU, CHU_PHU, VIEN2

NAC_PHIEU = [(0, 50, "Thuận lợi", "Điều kiện tốt hơn hoặc bằng mức thường gặp."),
             (50, 75, "Bình thường", "Trong khoảng thường gặp của chính mã ở khung giờ này."),
             (75, 90, "Cần chú ý", "Bất lợi hơn 3/4 số lần trước: cân nhắc chờ hoặc đổi cách đặt."),
             (90, 101, "Bất lợi", "Thuộc nhóm 10% bất lợi nhất: nên dừng lại hoặc chia nhỏ lệnh.")]


def nac_phieu(vang: float = 75, do: float = 90) -> list:
    return [(0, 50, NAC_PHIEU[0][2], NAC_PHIEU[0][3]), (50, vang, NAC_PHIEU[1][2], NAC_PHIEU[1][3]),
            (vang, do, NAC_PHIEU[2][2], NAC_PHIEU[2][3]), (do, 101, NAC_PHIEU[3][2], NAC_PHIEU[3][3])]


def _nac(d, nac):
    if d is None:
        return "Chưa đủ dữ liệu", "Chưa tính được điểm cho trục này."
    for tu, den, n, y in nac:
        if tu <= d < den:
            return n, y
    return nac[-1][2], nac[-1][3]


def _gay(s: str, rong: int = 46) -> str:
    """Ngắt dòng chú thích khi rê chuột: khung hover của Plotly không tự xuống dòng nên câu dài bị cắt ở mép biểu đồ."""
    return "<br>".join(textwrap.wrap(str(s), rong)) if s else ""


def _xuong_dong(s: str, toi_da: int = 13) -> str:
    """Nhãn trục dài thì xuống dòng ở khoảng trắng gần giữa (để không bị cắt ở cột hẹp)."""
    if len(s) <= toi_da or " " not in s:
        return s
    giua = len(s) // 2
    cach = min((i for i, c in enumerate(s) if c == " "), key=lambda i: abs(i - giua))
    return s[:cach] + "<br>" + s[cach + 1:]


def ve(truc: list[dict], nac: list, key: str, so_sanh: list | None = None, nhan_chinh: str = "Hiện tại",
       nhan_so_sanh: str = "Lúc đầu", cao: int = 360, mau_diem=None, chu_thich: bool = True) -> None:
    """truc: [{ten, diem (0–100 hoặc None), mota}]. nac: [(từ, đến, nhãn, ý nghĩa)]."""
    if not truc:
        return
    # Nhãn trục kèm điểm: đọc được ngay mà không cần rê chuột; trục chưa tính được ghi rõ thay vì vẽ như điểm 0
    ten = [f"{_xuong_dong(t['ten'])}<br>" + (f"<b>{t['diem']:.0f}</b>" if t.get("diem") is not None
                                             else "<span style='color:#7a8496'>chưa đủ dữ liệu</span>") for t in truc]
    theta = ten + [ten[0]]
    tat_ca_muc = "<br>".join(_gay(f"• {tu:.0f}–{min(den, 100):.0f} {n}: {y}") for tu, den, n, y in nac)
    goi = []
    for i, t in enumerate(truc):
        d = t.get("diem")
        n, y = _nac(d, nac)
        ss = ""
        if so_sanh is not None and i < len(so_sanh) and so_sanh[i] is not None:
            ss = f"<br>{nhan_so_sanh}: {so_sanh[i]:.0f}"
        goi.append(f"<b>{t['ten']}</b><br>Điểm: <b>{'—' if d is None else f'{d:.0f}'}</b> · {n}<br>{_gay(y)}{ss}"
                   f"<br><br><i>{_gay(t.get('mota', ''))}</i><br><br>Các mức:<br>{tat_ca_muc}")
    fig = go.Figure()
    # vòng mốc
    for muc, mau in ((50, "#3a4458"),):
        fig.add_scatterpolar(r=[muc] * len(theta), theta=theta, mode="lines", hoverinfo="skip", showlegend=False,
                             line=dict(color=mau, dash="dot", width=1))
    if so_sanh is not None:
        r0 = [0 if v is None else v for v in so_sanh]
        fig.add_scatterpolar(r=r0 + [r0[0]], theta=theta, name=nhan_so_sanh, mode="lines", hoverinfo="skip",
                             line=dict(color="#9aa3b4", dash="dash", width=1.5), fill="toself",
                             fillcolor="rgba(154,163,180,0.13)")
    r = [0 if t.get("diem") is None else t["diem"] for t in truc]
    fig.add_scatterpolar(r=r + [r[0]], theta=theta, name=nhan_chinh, mode="lines", hoverinfo="skip",
                         line=dict(color="#7aa7ff", width=2.2), fill="toself", fillcolor="rgba(76,127,224,0.22)")
    mau = [(mau_diem(t.get("diem")) if mau_diem else "#a9c6ff") if t.get("diem") is not None else "#566074"
           for t in truc]
    fig.add_scatterpolar(r=r, theta=ten, mode="markers", showlegend=False, customdata=goi,
                         hovertemplate="%{customdata}<extra></extra>",
                         marker=dict(size=11, color=mau, line=dict(color="#0a0d13", width=1.5)))
    # điểm ẩn dọc từng trục để rê chuột ở đâu trên trục cũng hiện giải thích
    an_r, an_t, an_c = [], [], []
    for t, g in zip(ten, goi):
        for rr in range(4, 101, 6):
            an_r.append(rr)
            an_t.append(t)
            an_c.append(g)
    fig.add_scatterpolar(r=an_r, theta=an_t, mode="markers", showlegend=False, customdata=an_c,
                         hovertemplate="%{customdata}<extra></extra>",
                         marker=dict(size=16, color="rgba(0,0,0,0)"))
    fig.update_layout(
        # lề rộng + khóa xoay: nhãn 3 dòng ở đỉnh/đáy không bị cắt, kéo chuột không xoay radar làm nhãn ra ngoài khung
        height=cao + 40, margin=dict(l=110, r=110, t=62, b=56 if not chu_thich else 104), dragmode=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color=CHU, size=12),
        polar=dict(bgcolor="rgba(0,0,0,0)",
                   radialaxis=dict(range=[0, 100], tickvals=[25, 50, 75, 100], gridcolor=VIEN2, linecolor=VIEN2,
                                   tickfont=dict(size=9, color="#687286"), angle=90, tickangle=90),
                   angularaxis=dict(gridcolor=VIEN2, linecolor=VIEN2, tickfont=dict(size=12, color="#c9cfdb"),
                                    rotation=90, direction="clockwise")),
        showlegend=chu_thich and so_sanh is not None,
        # chú thích nằm hẳn dưới nhãn trục đáy (nhãn có thể 3 dòng), không đè lên chữ
        legend=dict(orientation="h", yanchor="top", y=-0.16, x=0.5, xanchor="center", font=dict(color=CHU_PHU)),
        hoverlabel=dict(bgcolor="#171c26", bordercolor="#2a4070", font=dict(color=CHU, size=12), align="left"),
        hovermode="closest")
    ve_bieu_do(fig, key)


def cach_tinh(truc: list[tuple[str, str]], can_cu: dict | None, key: str,
              tieu_de: str = "Cách tính từng trục (đếm trên lệnh của bạn)") -> None:
    """Bảng "cách tính từng trục" dưới radar: mỗi trục một dòng, đếm trên bao nhiêu lệnh, vì sao trống, khi nào tăng."""
    if not can_cu:
        return
    with st.expander(tieu_de, expanded=False):
        st.markdown("".join(f"<div class='kl-nx'><i style='background:#4f8cff'></i><span><b>{ten}</b> · "
                            f"{can_cu.get(ma, '')}</span></div>" for ma, ten in truc), unsafe_allow_html=True)
