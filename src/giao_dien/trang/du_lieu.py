"""Trang DỮ LIỆU & KIỂM CHỨNG: thông tin nền của sản phẩm — dữ liệu lấy từ đâu, mỗi con số tính thế nào, máy khớp lệnh
ảo chạy theo quy tắc nào, đã kiểm chứng ra sao, mô hình dự báo nào đang dùng và hạn chế còn lại (đặc tả 18.6)."""

import json
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import cau_hinh as CH
from src.phan_tich.thi_truong import tong_hop as T

from src.giao_dien.thanh_phan import khung as KG
from src.giao_dien.thanh_phan.chung import ve_bieu_do, conn_th, pct, so, the_tu_dia_chi

# Người dùng cuối không cần biết tên nhà cung cấp dữ liệu; bật True để hiện tên thật ở trang này.
HIEN_TEN_NGUON = False
TEN_TT, TEN_LS = ("NEO API (VPBankS)", "SSI FastConnect Data") if HIEN_TEN_NGUON else \
    ("Luồng thời gian thực", "Kho dữ liệu lịch sử")

XANH, DO, VANG, XAM, NHAN = "#45d483", "#ff5c5c", "#f2c94c", "#5d6677", "#4f8cff"

CSS = """
<style>
.dl-dau{margin:6px 0 18px;max-width:880px}
.dl-dau h1{font-size:27px;margin:0 0 6px;letter-spacing:-.2px}
.dl-dau p{font-size:14.5px !important;color:#9aa3b4;line-height:1.65;margin:0}
.dl-tk{border:1px solid #222938;border-radius:10px;background:#0b0e14;padding:12px 16px;margin:4px 0 14px;font-size:15px;}
.dl-tk span{display:block;font-size:13px;color:#9aa3b4;margin-top:4px;line-height:1.5;}
.dl-so{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid #222938;border-radius:10px;background:#0b0e14;
  margin:0 0 18px}
.dl-so>div{padding:14px 18px;border-left:1px solid #222938}
.dl-so>div:first-child{border-left:0}
.dl-so b{display:block;font-size:22px;font-weight:700;color:#e9ecf2;font-variant-numeric:tabular-nums;line-height:1.25}
.dl-so span{display:block;font-size:12.5px;color:#8a93a5;margin-top:3px;line-height:1.45}
@media (max-width:900px){.dl-so{grid-template-columns:repeat(2,1fr)}.dl-so>div:nth-child(3){border-left:0}
  .dl-so>div:nth-child(n+3){border-top:1px solid #222938}}
.dl-h{font-size:19px;font-weight:700;color:#e9ecf2;margin:4px 0 6px}
.dl-h2{font-size:15px;font-weight:700;color:#e9ecf2;margin:22px 0 6px}
.dl-p{font-size:14px !important;color:#c9cfdb;line-height:1.7;margin:0 0 10px;max-width:80ch}
.dl-p.phu{color:#8a93a5;font-size:13px !important}
.dl-bang{width:100%;border-collapse:collapse;font-size:13.5px !important;margin:6px 0 14px}
.dl-bang th{text-align:left;font-weight:500;color:#8a93a5;font-size:12.5px;padding:7px 12px 7px 0;
  border-bottom:1px solid #2a3140}
.dl-bang td{padding:9px 12px 9px 0;border-bottom:1px solid #1a1f29;color:#c9cfdb;vertical-align:top;line-height:1.55}
.dl-bang td:first-child{color:#e9ecf2;font-weight:600;white-space:nowrap}
.dl-bang td.so{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.dl-bang th.so{text-align:right}
.dl-bang tr:last-child td{border-bottom:0}
.dl-bang.kv td:first-child{width:190px}
.dl-bang th,.dl-bang td{border-left:0 !important;border-right:0 !important;border-top:0 !important;background:none}
.dl-ct{background:#0d1118;border-left:2px solid #4f8cff;border-radius:0 8px 8px 0;padding:11px 16px;margin:8px 0 12px;
  font-size:14.5px;color:#e9ecf2;line-height:1.8;max-width:80ch}
.dl-ct small{display:block;color:#8a93a5;font-size:12.5px;line-height:1.6;margin-top:4px}
.dl-cham{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:7px;vertical-align:1px}
.dl-ray{display:grid;grid-template-columns:repeat(6,1fr);gap:0;margin:6px 0 22px;position:relative}
.dl-ray>div{padding:30px 14px 0 0;position:relative}
.dl-ray>div:before{content:"";position:absolute;top:10px;left:0;right:0;height:2px;background:#222938}
.dl-ray>div:first-child:before{left:6px}
.dl-ray>div:last-child:before{right:auto;width:8px}
.dl-ray>div:after{content:attr(data-n);position:absolute;top:0;left:0;width:22px;height:22px;border-radius:50%;
  background:#0b0e14;border:2px solid #4f8cff;color:#a9c6ff;font-size:11.5px;font-weight:700;display:flex;
  align-items:center;justify-content:center}
.dl-ray b{display:block;font-size:14.5px;color:#e9ecf2;margin-bottom:4px}
.dl-ray span{display:block;font-size:12.8px;color:#8a93a5;line-height:1.6}
@media (max-width:1000px){.dl-ray{grid-template-columns:repeat(2,1fr);row-gap:18px}}
.dl-hai{display:grid;grid-template-columns:1fr 1fr;gap:28px;margin:4px 0 8px}
@media (max-width:900px){.dl-hai{grid-template-columns:1fr}}
.dl-hai ul{margin:4px 0 0 18px;padding:0}
.dl-hai li{font-size:14px !important;color:#c9cfdb;line-height:1.7;margin:2px 0}
/* mục lục bên trái kiểu trang tài liệu: mục đánh số, mũi tên, mục đang mở đổi màu nhấn, mục con bung ngay dưới */
.st-key-dl_nav{position:sticky;top:76px;border-right:1px solid #222938;padding-right:12px;min-height:60vh}
div[data-testid="stColumn"]:has(> div .st-key-dl_nav){align-self:flex-start;position:sticky;top:76px}
.st-key-dl_nav,.st-key-dl_nav [data-testid="stVerticalBlock"]{gap:2px !important}
[class*="st-key-dl_nav_"],[class*="st-key-dl_con_"],[class*="st-key-dl_nav_"] .stButton,
[class*="st-key-dl_con_"] .stButton{width:100% !important}
[class*="st-key-dl_nav_"] button,[class*="st-key-dl_con_"] button{width:100%;display:flex;justify-content:space-between;
  align-items:center;border:0;background:none;border-radius:7px;min-height:0;box-shadow:none}
[class*="st-key-dl_nav_"] button{padding:10px 10px}
[class*="st-key-dl_con_"] button{padding:6px 10px 6px 24px;border-left:2px solid #222938;border-radius:0 7px 7px 0;
  margin-left:12px;width:calc(100% - 12px)}
[class*="st-key-dl_nav_"] button:hover,[class*="st-key-dl_con_"] button:hover{background:#0f141d}
[class*="st-key-dl_nav_"] button [data-testid="stMarkdownContainer"],
[class*="st-key-dl_con_"] button [data-testid="stMarkdownContainer"],
[class*="st-key-dl_nav_"] button>div,[class*="st-key-dl_con_"] button>div{text-align:left;flex:1;
  justify-content:flex-start;width:100%}
[class*="st-key-dl_nav_"] button p,[class*="st-key-dl_con_"] button p{text-align:left;width:100%}
[class*="st-key-dl_nav_"] button p{font-size:14.5px !important;font-weight:700;color:#e9ecf2}
[class*="st-key-dl_nav_"] button::after{content:"›";font-size:19px;line-height:1;color:#5d6677;margin-left:8px;
  transition:transform .15s ease}
[class*="st-key-dl_nav_"][class*="_mo"] button::after{transform:rotate(90deg)}
[class*="st-key-dl_nav_"][class*="_on"] button p,[class*="st-key-dl_nav_"][class*="_mo"] button p{color:#4f8cff}
[class*="st-key-dl_con_"] button p{font-size:13.8px !important;font-weight:500;color:#9aa3b4}
[class*="st-key-dl_con_"][class*="_on"] button{border-left-color:#4f8cff;background:#0f141d}
[class*="st-key-dl_con_"][class*="_on"] button p{color:#e9ecf2;font-weight:600}
@media (prefers-reduced-motion:reduce){[class*="st-key-dl_nav_"] button::after{transition:none}}
</style>
"""


# ---------------------------------------------------------------- mảnh dựng HTML
def _md(html: str) -> None:
    st.markdown(html, unsafe_allow_html=True)


def _bang(cot: list[str] | None, hang: list[list], so_cot: tuple = ()) -> str:
    """Bảng đọc gọn: cột đầu đậm (tên mục), cột trong `so_cot` canh phải, `cot=None` thì không có dòng tiêu đề.
    Ô là HTML đã chuẩn bị sẵn."""
    th = "".join(f"<th class='{'so' if i in so_cot else ''}'>{c}</th>" for i, c in enumerate(cot or []))
    tr = "".join("<tr>" + "".join(f"<td class='{'so' if i in so_cot else ''}'>{'' if v is None else v}</td>"
                                  for i, v in enumerate(h)) + "</tr>" for h in hang)
    return f"<table class='dl-bang{'' if cot else ' kv'}'>{f'<thead><tr>{th}</tr></thead>' if cot else ''}" \
        f"<tbody>{tr}</tbody></table>"


def _cham(mau: str, chu: str) -> str:
    return f"<span style='white-space:nowrap'><span class='dl-cham' style='background:{mau}'></span>{chu}</span>"


def _an(s) -> str:
    """Tóm tắt kiểm chứng sinh từ mã nguồn có thể chứa tên nhà cung cấp: đổi sang tên vai trò khi đang ẩn."""
    s = escape(str(s or ""))
    return s if HIEN_TEN_NGUON else s.replace("NEO", TEN_TT.lower()).replace("SSI", TEN_LS.lower())


# ---------------------------------------------------------------- trang
def hien(ctx) -> None:
    _md(CSS)
    _md("<div class='dl-dau'><h1>Dữ liệu & kiểm chứng</h1><p>Thông tin nền của mọi con số trên OrderTempo: dữ liệu lấy "
        "từ đâu, chi phí và các trục đánh giá được tính thế nào, máy khớp lệnh ảo chạy theo quy tắc nào, và hệ thống "
        "đã được kiểm tra ra sao.</p></div>")
    th = conn_th()
    _so_lieu(ctx, th)
    trang = {"Tổng quan": lambda: _tong_quan(), "Sơ đồ hoạt động": _so_do, "Nguồn dữ liệu": lambda: _nguon(ctx),
             "Phiên dữ liệu": lambda: _phien(ctx, th), "Cách tính": lambda: MUC[st.session_state["dl_muc"]](),
             "Máy khớp lệnh": _may_khop, "Kiểm chứng": lambda: _kiem_chung(th), "Mô hình dự báo": lambda: _mo_hinh(th),
             "Hạn chế": _han_che}
    assert list(trang) == KG.CON["du_lieu"]          # mục lục chung dẫn tới từng phần theo đúng tên này
    if (t := the_tu_dia_chi(trang)):
        st.session_state["dl_trang"] = t
    st.session_state.setdefault("dl_trang", "Tổng quan")
    st.session_state.setdefault("dl_muc", next(iter(MUC)))
    trai, phai = st.columns([1, 3.7], gap="large")
    with trai, st.container(key="dl_nav"):
        _muc_luc(list(trang))
    with phai:
        trang[st.session_state["dl_trang"]]()
    st.caption(f"Mã cấu hình tham số: {CH.ma_bam_cau_hinh()} · Không phải khuyến nghị đầu tư.")


def _muc_luc(ds: list[str]) -> None:
    """Mục lục: mỗi mục một nút (khóa mang trạng thái để CSS tô mục đang mở); «Cách tính» bung mục con ngay dưới."""
    dang = st.session_state["dl_trang"]
    chon = lambda t, m=None: st.session_state.update(dl_trang=t, **({"dl_muc": m} if m else {}))  # noqa: E731
    for i, t in enumerate(ds, 1):
        co_con = t == "Cách tính"
        tt = ("mo" if co_con else "on") if t == dang else "off"
        st.button(f"{i}. {t}", key=f"dl_nav_{i}_{tt}", type="tertiary", on_click=chon, args=(t,), width="stretch")
        if co_con and t == dang:
            for j, m in enumerate(MUC, 1):
                st.button(m, key=f"dl_con_{j}_{'on' if m == st.session_state['dl_muc'] else 'off'}", type="tertiary",
                          on_click=chon, args=(t, m), width="stretch")


def _doc_kc(th) -> pd.DataFrame:
    if th is None:
        return pd.DataFrame(columns=["ma", "luc", "ket_qua", "tom_tat", "chi_tiet_json"])
    return pd.read_sql_query("SELECT * FROM kiem_chung k WHERE luc=(SELECT MAX(luc) FROM kiem_chung WHERE ma=k.ma) "
                             "ORDER BY rowid", th)


def _so_lieu(ctx, th) -> None:
    from src.du_lieu import lich_su as LS
    p = T.ds_phien(th) if th is not None else pd.DataFrame()
    dat = int((p["trang_thai"] == "DAT").sum()) if len(p) else 0
    dp = LS.do_phu() if LS.co_lich_su() else pd.DataFrame()
    np_ = dp[dp["bang"] == "nen_phut"] if len(dp) else dp
    tu = np_["tu_ngay"].min() if len(np_) else None
    den = np_["den_ngay"].max() if len(np_) else None
    kc = _doc_kc(th)
    co_kq = kc[kc["ket_qua"].isin(["DAT", "KHONG_DAT"])]
    m = pd.read_sql_query("SELECT ten, thang_moc FROM mo_hinh m WHERE id=(SELECT MAX(id) FROM mo_hinh WHERE ten=m.ten)",
                          th) if th is not None else pd.DataFrame()
    fd = lambda s: f"{s[8:10]}/{s[5:7]}/{s[:4]}"  # noqa: E731
    from src.giao_dien.thanh_phan.tu_dong import dang_phan_tich
    chay, n_min = dang_phan_tich(), CH.tham_so("du_bao", "toi_thieu_phien")
    if len(co_kq):
        kc_o = (f"{int((co_kq['ket_qua'] == 'DAT').sum())}/{len(co_kq)} đạt",
                "bài tự kiểm tra có ngưỡng, chạy một lần trên toàn bộ dữ liệu; các bài còn lại chỉ đo số liệu")
    else:
        kc_o = ("Đang chạy" if chay else "Chưa có kết quả",
                "13 bài tự kiểm tra hệ thống, chạy một lần trên toàn bộ dữ liệu đã ghi")
    if len(m):
        mh_o = (f"{int(m['thang_moc'].sum())}/3 đang dùng", "mô hình dự báo điều kiện thực hiện đã thắng cách tính "
                "đơn giản; chưa thắng thì dùng cách tính đơn giản")
    elif dat < n_min:
        mh_o = ("Chưa đủ phiên", f"mô hình dự báo cần ≥ {n_min} phiên đạt chuẩn để huấn luyện (đang có {dat}); "
                "trong lúc chờ dùng cách tính đơn giản")
    else:
        mh_o = ("Đang huấn luyện" if chay else "Chưa huấn luyện", f"mô hình dự báo, đủ {dat} phiên đạt chuẩn; huấn "
                "luyện một lần trên toàn bộ dữ liệu")
    o = [(f"{len(ctx.ds_ngay)}", f"phiên ghi từng giây · {dat} phiên đạt chuẩn chất lượng"),
         (f"{fd(tu)} – {fd(den)}" if tu and den else "Chưa tải", "khoảng lịch sử nến 1 phút đang có"), kc_o, mh_o]
    _md("<div class='dl-so'>" + "".join(f"<div><b>{a}</b><span>{b}</span></div>" for a, b in o) + "</div>")


# ---------------------------------------------------------------- tổng quan
def _tong_quan() -> None:
    _md("<div class='dl-h'>Hệ thống làm gì</div><p class='dl-p'>OrderTempo đánh giá chất lượng <b>thực hiện</b> một "
        "quyết định đặt lệnh: cùng một ý định mua hay bán, đặt lúc nào, loại lệnh gì, ở giá nào thì tốn thêm bao "
        "nhiêu. Hệ thống không chấm việc chọn mã, không dự báo giá và không đưa khuyến nghị mua bán.</p>")
    buoc = [("Thu dữ liệu", "Sổ lệnh 3 bước giá ghi từng giây trong phiên; nến, tổng hợp ngày, trần/sàn tải sau giờ "
                            "đóng cửa."),
            ("Mức bình thường", "Mỗi chỉ số được xếp hạng so với chính mã đó ở các phiên trước, các phút đã qua hôm "
                                "nay và các mã khác cùng lúc."),
            ("Phiếu kiểm tra", "Trước khi đặt, 6 trục cho biết lúc này đặt lệnh có tốn hơn bình thường không và vì "
                               "sao."),
            ("Máy khớp lệnh ảo", "Lệnh ảo được khớp trên sổ lệnh thật của thời điểm đó, theo đúng luật HOSE và hàng "
                                 "đợi giá."),
            ("Chi phí thực hiện", "Mỗi lệnh được tách thành chậm trễ, trượt giá khi khớp, phần lỡ không khớp, phí và "
                                  "thuế."),
            ("Huấn luyện", "Sau mỗi lần tập, các thói quen lặp lại được chỉ ra kèm đúng những lệnh làm căn cứ.")]
    _md("<div class='dl-ray'>" + "".join(f"<div data-n='{i}'><b>{a}</b><span>{b}</span></div>"
                                          for i, (a, b) in enumerate(buoc, 1)) + "</div>")
    _md("<div class='dl-hai'><div><div class='dl-h2' style='margin-top:0'>Được đánh giá</div><ul>"
        "<li>Chọn loại lệnh và giá đặt so với sổ lệnh lúc đó</li><li>Chọn thời điểm trong phiên (spread, độ sâu, biến "
        "động, sát giờ nghỉ)</li><li>Khối lượng so với độ sâu sổ lệnh</li><li>Cách thoát lệnh: dừng lỗ, chốt lời, có "
        "gồng lỗ hay chốt lời non không</li><li>Mức tập trung vốn và rủi ro danh mục ảo</li></ul></div>"
        "<div><div class='dl-h2' style='margin-top:0'>Không đánh giá</div><ul><li>Chọn mã đúng hay sai</li><li>Giá sẽ "
        "lên hay xuống</li><li>Lãi lỗ do thị trường đi (được tách riêng, hiển thị để tham khảo)</li><li>Tác động giá "
        "của chính lệnh lớn (máy chỉ gắn cờ cảnh báo)</li></ul></div></div>")
    _md("<p class='dl-p phu'>Nguyên tắc chung: chỉ dùng dữ liệu có trước thời điểm đang xét (không nhìn trước); mọi "
        "ngưỡng nằm trong tệp cấu hình có mã băm ở cuối trang; mọi mô hình phải thắng một cách tính đơn giản mới được "
        "dùng.</p>")


# ---------------------------------------------------------------- sơ đồ hoạt động
def _hop(x, y, w, h, tieu_de, dong, nhan=False) -> str:
    """Một hộp trong sơ đồ SVG: tiêu đề + các dòng mô tả (đã ngắt dòng sẵn)."""
    vien = NHAN if nhan else "#2a3140"
    t = [f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='9' fill='#0d1118' stroke='{vien}' stroke-width='1.2'/>",
         f"<text x='{x + 14}' y='{y + 24}' fill='#e9ecf2' font-size='13.5' font-weight='700'>{escape(tieu_de)}</text>"]
    t += [f"<text x='{x + 14}' y='{y + 44 + 17 * i}' fill='#8a93a5' font-size='11.8'>{escape(d)}</text>"
          for i, d in enumerate(dong)]
    return "".join(t)


def _mui(x1, y1, x2, y2, cong: str | None = None) -> str:
    d = cong or f"M{x1},{y1} L{x2},{y2}"
    return f"<path d='{d}' fill='none' stroke='#5d6677' stroke-width='1.6' marker-end='url(#dl-mui)'/>"


def _svg(w, h, than, ten) -> str:
    return (f"<div style='overflow-x:auto;margin:6px 0 18px'><svg viewBox='0 0 {w} {h}' role='img' aria-label='{ten}' "
            f"style='width:100%;min-width:860px;height:auto;font-family:inherit'><defs><marker id='dl-mui' "
            "viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' markerHeight='7' orient='auto-start-reverse'>"
            "<path d='M0,0 L10,5 L0,10 z' fill='#5d6677'/></marker></defs>" + than + "</svg></div>")


def _so_do() -> None:
    _md("<div class='dl-h'>Sơ đồ hoạt động</div><p class='dl-p'>Dữ liệu đi qua hệ thống theo bốn tầng, từ nguồn tới "
        "màn hình người dùng. Mọi bước thu thập và xử lý chạy tự động; người dùng chỉ cần mở ứng dụng.</p>")
    # vị trí hộp theo (cột, hàng): xếp để mọi mũi tên đi thẳng, không cắt qua hộp khác
    hop = {(0, 0): (TEN_TT, ["Sổ lệnh 3 bước giá, chỉ số,", "trạng thái phiên (trong giờ)"]),
           (0, 2): (TEN_LS, ["Nến 1 phút, tổng hợp ngày,", "trần/sàn, sự kiện quyền"]),
           (1, 0): ("Bộ ghi trong phiên", ["Ghi sổ lệnh từng giây vào", "một tệp cho mỗi phiên"]),
           (1, 1): ("Tổng hợp phiên", ["Chấm chất lượng, gom theo", "phút và khung 30 phút"]),
           (1, 2): ("Tải lịch sử, tự bù", ["Tải sau 15:05; mở máy muộn", "thì bù phần còn thiếu"]),
           (2, 0): ("Mức bình thường", ["Xếp hạng so với lịch sử của", "mã, hôm nay và mã khác"]),
           (2, 1): ("Mô hình dự báo", ["Khung giờ thanh khoản, xác", "suất khớp, chi phí 4 cách đặt"]),
           (2, 2): ("Kiểm chứng", ["13 bài tự kiểm tra luật, máy", "khớp, chi phí, hai nguồn"]),
           (3, 0): ("Trang chủ, Thị trường", ["Bảng giá, chỉ số, độ rộng,", "dòng tiền, hồ sơ mã"]),
           (3, 1): ("Sàn mô phỏng", ["Phiếu kiểm tra, máy khớp ảo,", "chi phí, lệnh điều kiện"]),
           (3, 2): ("Hồ sơ, trang Dữ liệu", ["Tiến triển, thói quen, kỷ luật;", "kết quả kiểm chứng"])}
    tang = ["Nguồn dữ liệu", "Thu thập và lưu trữ", "Phân tích", "Người dùng thấy"]
    w, gx, x0, y0, bh, gy = 220, 52, 10, 84, 80, 22
    X = lambda i: x0 + i * (w + gx)  # noqa: E731
    Y = lambda j: y0 + j * (bh + gy)  # noqa: E731
    than = [f"<text x='{X(i)}' y='22' fill='#4f8cff' font-size='12.5' font-weight='700'>{i + 1}. {t}</text>"
            for i, t in enumerate(tang)]
    than += [_hop(X(i), Y(j), w, bh, a_, b_, nhan=(i, j) == (3, 1)) for (i, j), (a_, b_) in hop.items()]
    ngang = [((0, 0), (1, 0)), ((0, 2), (1, 2)), ((1, 1), (2, 0)), ((1, 1), (2, 1)), ((1, 1), (2, 2)),
             ((2, 0), (3, 0)), ((2, 0), (3, 1)), ((2, 1), (3, 1)), ((2, 2), (3, 2))]
    than += [_mui(X(a_[0]) + w, Y(a_[1]) + bh / 2, X(b_[0]) - 4, Y(b_[1]) + bh / 2) for a_, b_ in ngang]
    than += [_mui(X(1) + w / 2, Y(0) + bh, X(1) + w / 2, Y(1) - 4), _mui(X(1) + w / 2, Y(2), X(1) + w / 2, Y(1) + bh + 4)]
    # bảng giá, sàn trực tiếp đọc thẳng tệp phiên đang ghi, không chờ tổng hợp
    than.append(_mui(0, 0, 0, 0, f"M{X(1) + w},{Y(0) + 18} C{X(2) - 20},{y0 - 46} {X(3) - 40},{y0 - 46} {X(3) - 4},"
                                 f"{Y(0) + 18}"))
    than.append(f"<text x='{X(2) + w / 2}' y='{y0 - 40}' fill='#8a93a5' font-size='11' text-anchor='middle'>dữ liệu "
                "trực tiếp, không chờ tổng hợp</text>")
    _md(_svg(X(3) + w + 10, Y(2) + bh + 8, "".join(than), "Sơ đồ bốn tầng của hệ thống"))

    _md("<div class='dl-h2'>Vòng đời một lệnh tập</div><p class='dl-p'>Mỗi lệnh ảo trên sàn mô phỏng đi qua các bước "
        "dưới đây; bước 1–4 diễn ra trong lúc tập, bước 5–6 khi lệnh kết thúc và sau mỗi lần tập.</p>")
    buoc = [("Ý định lệnh", ["Chọn mã, mua hay bán,", "khối lượng, loại lệnh"]),
            ("Phiếu kiểm tra", ["6 trục so với mức", "bình thường; đỏ/vàng", "là lúc tốn hơn thường"]),
            ("Vào sổ lệnh ảo", ["Hiệu lực từ ảnh chụp", "kế tiếp, xếp cuối", "hàng đợi ở giá đặt"]),
            ("Máy khớp", ["Khớp trên sổ lệnh thật", "của đúng thời điểm,", "chờ tới hết phiên"]),
            ("Chi phí thực hiện", ["Chậm trễ, trượt giá,", "phần lỡ, phí và thuế"]),
            ("Nhận xét", ["Thói quen lặp lại,", "kèm đúng các lệnh", "làm căn cứ"])]
    w2, g2, h2 = 162, 26, 98
    than = [_hop(10 + i * (w2 + g2), 14, w2, h2, f"{i + 1}. {a_}", b_, nhan=(i == 1)) for i, (a_, b_) in enumerate(buoc)]
    than += [_mui(10 + i * (w2 + g2) + w2, 14 + h2 / 2, 10 + (i + 1) * (w2 + g2) - 4, 14 + h2 / 2) for i in range(5)]
    xa, xb = 10 + 5 * (w2 + g2) + w2 / 2, 10 + w2 / 2
    than.append(_mui(0, 0, 0, 0, f"M{xa},{14 + h2} C{xa},{h2 + 54} {xb},{h2 + 54} {xb},{18 + h2}"))
    than.append(f"<text x='{(xa + xb) / 2}' y='{h2 + 66}' fill='#8a93a5' font-size='11.5' text-anchor='middle'>lần tập "
                "sau: sửa đúng thói quen vừa được chỉ ra</text>")
    _md(_svg(6 * w2 + 5 * g2 + 20, h2 + 76, "".join(than), "Vòng đời một lệnh tập"))

    _md("<div class='dl-h2'>Một ngày vận hành</div><p class='dl-p'>Việc gì tự chạy lúc nào, khi ứng dụng đang mở. Mở máy "
        "muộn hay tắt giữa phiên thì lần mở sau tự bù phần còn thiếu.</p>")
    _md(_bang(["Thời điểm", "Ứng dụng tự làm"], [
        ["08:55", "Khởi động bộ ghi sổ lệnh cho phiên trong ngày"],
        ["09:00–15:00", "Ghi sổ lệnh từng giây; tải nến 1 phút 5 phút một lần; bảng giá, chỉ số cập nhật trực tiếp"],
        ["Sau 15:00", "Tải số cuối ngày: khối ngoại, thỏa thuận, tổng hợp chỉ số; tổng hợp và chấm chất lượng phiên"],
        ["Một lần, trên toàn bộ dữ liệu", "Kiểm chứng K1–K12, P1 và huấn luyện mô hình: không chạy lại hằng ngày (tốn "
         "tài nguyên mà không đổi kết luận); chạy một lần ở thời điểm gần nhất có dữ liệu rồi đóng gói kèm ứng dụng"],
        ["Mở máy muộn", "Bù nến 1 phút và số cuối ngày của phiên bị lỡ; biểu đồ, bảng giá tự vẽ lại khi dữ liệu về"]]))


# ---------------------------------------------------------------- nguồn dữ liệu
def _nguon(ctx) -> None:
    from src.du_lieu import lich_su as LS
    _md("<div class='dl-h'>Hai nguồn, mỗi nguồn một vai trò</div><p class='dl-p'>Thứ gì lấy lại được bất kỳ lúc nào thì "
        "tải từ kho lịch sử sau giờ đóng cửa. Chỉ những thứ không nơi nào lưu lại (sổ lệnh 3 bước giá theo từng giây) "
        "mới phải tự ghi trong phiên. Hai nguồn độc lập nên được dùng để kiểm tra chéo nhau.</p>")
    _md(f"<div class='dl-hai'><div><div class='dl-h2' style='margin-top:4px'>{TEN_TT}</div><ul>"
        "<li>Sổ lệnh 3 bước giá rổ VN30, cập nhật theo luồng đẩy (dự phòng hỏi lại 2 giây/lần)</li>"
        "<li>Sổ lệnh toàn HOSE, 10 giây/lần</li><li>Chỉ số và trạng thái phiên trong ngày</li>"
        "<li>Tự ghi mỗi phiên, giới hạn 5 lần gọi/giây; chỉ đọc dữ liệu thị trường, không có đường đặt lệnh thật</li>"
        f"</ul></div><div><div class='dl-h2' style='margin-top:4px'>{TEN_LS}</div><ul>"
        "<li>Nến 1 phút (khoảng 1 năm) và nến ngày</li><li>Tổng hợp ngày từng mã: giá trị khớp thật, khối lượng đặt "
        "mua/bán, số lệnh, khối ngoại, thỏa thuận</li><li>Tổng hợp chỉ số: độ rộng, tự doanh, thỏa thuận</li>"
        "<li>Trần/sàn/tham chiếu các ngày cũ, sự kiện quyền, ngành, rổ VN30</li>"
        "<li>Tự tải sau 15:05; mở máy muộn thì tự bù phần còn thiếu</li></ul></div></div>")
    _md("<div class='dl-h2'>Khi bộ ghi không chạy đủ phiên</div><p class='dl-p'>Phần thiếu (bật máy muộn, tắt giữa phiên, "
        "mất kết nối) được lấp bằng nến 1 phút: giá và khối lượng là số thật; sổ lệnh 3 bước giá của khoảng đó được "
        "ước tính quanh giá khớp. Đợt ATO và ATC không có nến phút: chỉ số đứng ở tham chiếu tới 09:15, điểm 14:45 "
        "lấy giá đóng cửa chính thức, sau đó đi ngang tới 15:00. Ngày thiếu dữ liệu từng giây được đánh dấu * ở ô chọn "
        "ngày.</p>")
    _md("<div class='dl-h2'>Đối chiếu chéo</div><p class='dl-p'>Mỗi ngày, bản ghi cuối cùng của từng mã trong phiên "
        "được so với tổng hợp cuối ngày của kho lịch sử. Ví dụ ngày 05/11/2026: tổng khối lượng khớp trùng "
        "<b>358/358 mã</b>, giá cuối trùng 357/358 mã. Giá trị cột «value» của nến phút bằng khối lượng × giá đóng, "
        "không phải giá trị khớp thật, nên hệ thống không dùng cột này. Giá lịch sử đã điều chỉnh quyền; khi một mã "
        "qua ngày hưởng quyền, cả chuỗi giá của mã đó được tải lại để không tạo bước nhảy giả.</p>")
    _trang_thai_luc_nay()
    dp = LS.do_phu() if LS.co_lich_su() else pd.DataFrame()
    _md("<div class='dl-h2'>Dữ liệu đang có trên máy</div>")
    ten = {"nen_phut": "Nến 1 phút", "nen_ngay": "Nến ngày", "ngay_ma": "Tổng hợp ngày từng mã",
           "ngay_chi_so": "Tổng hợp chỉ số", "tran_san": "Trần/sàn/tham chiếu", "su_kien": "Sự kiện quyền",
           "dm_ma": "Danh mục mã, ngành"}
    fd = lambda s: f"{s[8:10]}/{s[5:7]}/{s[:4]}" if isinstance(s, str) and len(s) >= 10 else "–"  # noqa: E731
    hang = [["Sổ lệnh ghi từng giây", f"{len(ctx.ds_ngay)} phiên",
             fd(ctx.ds_ngay[0].isoformat()) if ctx.ds_ngay else "–", fd(ctx.ds_ngay[-1].isoformat()) if ctx.ds_ngay
             else "–", "–"]]
    hang += [[ten.get(r["bang"], r["bang"]), f"{int(r['so_khoa']):,} mã".replace(",", "."), fd(r["tu_ngay"]),
              fd(r["den_ngay"]), str(r["cap_nhat"] or "")[:16].replace("T", " ")] for _, r in dp.iterrows()]
    _md(_bang(["Loại dữ liệu", "Phủ", "Từ", "Đến", "Cập nhật lần cuối"], hang, (1,)))
    if LS.la_gia_lap():
        _md("<p class='dl-p phu'>Đang chạy trên dữ liệu giả lập (thư mục mẫu), số liệu chỉ để trình diễn.</p>")


_Y_NGHIA_TT = [("Trực tiếp", "Dữ liệu về đều trong giờ khớp lệnh (kể cả ATO/ATC).", "Không"),
               ("Đang chờ dữ liệu", "Đợt khớp lệnh vừa bắt đầu (09:00, 13:00), bộ ghi chạy, chưa có bản ghi đầu.",
                "Không, trừ khi kéo dài"),
               ("Dữ liệu trễ", "Bộ ghi vẫn chạy nhưng bản ghi mới nhất cũ hơn 30 giây trong giờ khớp liên tục.", "Có"),
               ("Bộ ghi chưa chạy", "Trong giờ khớp lệnh mà bộ ghi không còn nhịp tim (ghi lại mỗi 20 giây).",
                "Có, trang tự bật lại"),
               ("Giờ nghỉ trưa", "11:30–13:00, sàn không khớp: giá đứng ở lúc kết thúc phiên sáng.", "Không"),
               ("Chưa mở phiên / Đã đóng cửa / Ngày nghỉ", "Ngoài giờ khớp lệnh: hiện phiên gần nhất đã lưu.",
                "Không")]


def _trang_thai_luc_nay() -> None:
    """Chuỗi kiểm tra như trên thanh điều hướng, tách từng mắt xích: lịch sàn -> bộ ghi -> bản ghi mới nhất -> kết luận.
    "Bộ ghi đang chạy" một mình không chứng minh dữ liệu đang về; "đứng yên" lúc nghỉ trưa không phải là trễ."""
    import time as _t
    from src.du_lieu import reader as R
    from src.giao_dien.thanh_phan import khung as KG
    from src.luat import hose as H
    from src.phan_tich.mo_phong import dong_ho as DH
    from src.thu_thap import khoa as K
    now = DH.bay_gio_thuc()
    tt = KG.trang_thai_du_lieu()
    lich = (f"Ngày giao dịch · {H.ten_phien(H.phien_luc(now))}" if CH.la_ngay_giao_dich(now.date())
            else "Không giao dịch (cuối tuần / nghỉ lễ)")
    try:
        nhip = _t.time() - K.tep(CH.data_dir(), "thu_thap").stat().st_mtime
        bo_ghi = (f"Đang chạy · nhịp tim {int(nhip)} giây trước" if nhip < 120 else
                  f"Không chạy · nhịp tim cuối {int(nhip // 60)} phút trước")
    except OSError:
        bo_ghi = "Không chạy hôm nay"
    moi = None
    if now.date() in R.danh_sach_ngay():
        try:
            c = R.mo(now.date())
            moi = R.ts_moi_nhat(c)
            c.close()
        except Exception:  # noqa: BLE001
            pass
    ban_ghi = (f"{DH.tu_ms(moi):%H:%M:%S} · cách đây {max(0, int((DH.ms(now) - moi) / 1000))} giây" if moi
               else "Chưa có bản ghi nào hôm nay")
    _md("<div class='dl-h2'>Trạng thái dữ liệu lúc này</div><p class='dl-p'>Kết nối được không có nghĩa là dữ liệu "
        "đang về và đã được lưu. Trạng thái được suy ra từ ba mắt xích riêng, xét theo thứ tự; dữ liệu đứng yên khi "
        "sàn không khớp lệnh (nghỉ trưa, ngoài giờ, ngày nghỉ) là bình thường, không bị gọi là trễ.</p>")
    _md(_bang(None, [["1. Lịch sàn", lich], ["2. Bộ ghi dữ liệu", bo_ghi], ["3. Bản ghi mới nhất", ban_ghi],
                     ["Kết luận", f"{KG.chip_trang_thai(tt)} <span class='phu'>{escape(tt.giai_thich)}</span>"]]))
    _md(_bang(["Trạng thái", "Nghĩa là", "Có phải sự cố?"], [list(x) for x in _Y_NGHIA_TT]))


# ---------------------------------------------------------------- phiên dữ liệu
def _phien(ctx, th) -> None:
    from src.phan_tich.mo_phong import san_ao as SA
    dat_up, dat_loi = CH.tham_so("chat_luong", "dat_uptime_pct"), CH.tham_so("chat_luong", "dat_loi_pct")
    try:
        sim = SA.cac_phien()
    except Exception:  # noqa: BLE001  thiếu kho lịch sử: chỉ có phiên ghi từng giây
        sim = {}
    so_nen = sum(1 for v in sim.values() if v == "SSI")
    _md(f"<div class='dl-h'>Phiên dữ liệu</div><p class='dl-p'>Sàn mô phỏng mở được <b>{len(sim) or len(ctx.ds_ngay)} "
        f"phiên</b>: {len(sim) - so_nen if sim else len(ctx.ds_ngay)} phiên có sổ lệnh ghi từng giây và {so_nen} "
        "phiên dựng lại từ nến 1 phút. Mỗi phiên ghi từng giây được chấm chất lượng; chỉ phiên <b>đạt</b> mới dùng "
        "làm mức bình thường và để huấn luyện mô hình.</p>")
    _md(f"<div class='dl-ct'>Đạt khi: thời gian có dữ liệu ≥ {dat_up}% phiên khớp lệnh liên tục và tỷ lệ lỗi ≤ "
        f"{dat_loi}%<small>Thời gian có dữ liệu: tỷ lệ phút khớp lệnh liên tục (09:15–11:30, 13:00–14:30) có ảnh chụp "
        "của rổ VN30. Lỗi: ảnh chụp có sổ lệnh bắt chéo, giá ngoài biên độ, sai bước giá, sai thứ tự bước giá, lũy kế "
        "bị giảm, hoặc giá bình quân không khớp tổng giá trị/khối lượng. Phiên được tổng hợp tự động sau giờ đóng cửa."
        "</small></div>")
    p = T.ds_phien(th) if th is not None else pd.DataFrame()
    chua = len({d.isoformat() for d in ctx.ds_ngay} - set(p["ngay"] if len(p) else []))
    if chua:
        _md(f"<p class='dl-p phu'>{chua} phiên mới ghi đang chờ tổng hợp; ứng dụng tự tổng hợp ở chế độ nền ngoài giờ "
            "giao dịch (vài phút).</p>")
    if p.empty:
        _md("<p class='dl-p phu'>Chưa có phiên nào được tổng hợp.</p>")
    else:
        kl = {"DAT": _cham(XANH, "Đạt"), "CAN_XEM_LAI": _cham(VANG, "Cần xem lại")}
        # kết luận chấm đúng theo tiêu chí trên (tự động); ghi chú nội bộ (vd «ÉP: ...») không hiện cho người dùng
        hang = [[f"{r['ngay'][8:10]}/{r['ngay'][5:7]}/{r['ngay'][:4]}",
                 kl.get(r["trang_thai_tu_dong"], r["trang_thai_tu_dong"]), pct(r["uptime_pct"], 1),
                 pct(r["loi_pct"], 2), so(r["so_ma"]), so(r["so_anh"]),
                 " · ".join(x for x in ("" if not r["ghi_chu"] or str(r["ghi_chu"]).startswith("ÉP") else _an(r["ghi_chu"]),
                                        "giả lập" if r["gia_lap"] else "") if x)]
                for _, r in p.iloc[::-1].iterrows()]
        _md(_bang(["Ngày", "Kết luận", "Có dữ liệu", "Lỗi", "Số mã", "Số ảnh chụp", "Ghi chú"], hang, (2, 3, 4, 5)))


# ---------------------------------------------------------------- cách tính
def _ct_chi_phi() -> None:
    _md("<div class='dl-h'>Chi phí thực hiện</div><p class='dl-p'>Mọi con số «tốn thêm» trên OrderTempo là chi phí thực "
        "hiện (implementation shortfall, Perold 1988): khoảng cách giữa giá bạn có được ngay lúc chốt ý định đặt "
        "lệnh và kết quả thực tế, cộng phí và thuế. Chi phí dương là tốn, âm là được lợi.</p>")
    _md("<div class='dl-ct'>Chi phí = Chậm trễ + Khớp lệnh + Cơ hội + Phí, thuế<small>s = +1 với lệnh mua, −1 với lệnh "
        "bán · X: khối lượng đặt · qᵢ, pᵢ: khối lượng và giá từng lần khớp · P<sub>d</sub>: giá quyết định (giữa mua 1 "
        "và bán 1 lúc bạn chốt) · P<sub>a</sub>: giá giữa lúc lệnh vào sổ · P<sub>e</sub>: giá giữa cuối kỳ đánh giá"
        "</small></div>")
    _md(_bang(["Thành phần", "Công thức", "Ý nghĩa"], [
        ["Chậm trễ", "s · Σqᵢ · (P<sub>a</sub> − P<sub>d</sub>)", "Giá đã chạy trong lúc lệnh đang đến sổ (chỉ tính phần "
         "đã khớp)"],
        ["Khớp lệnh", "s · Σqᵢ · (pᵢ − P<sub>a</sub>)", "Trượt giá khi ăn các bước giá đối ứng, hoặc phần được lợi khi "
         "lệnh chờ khớp ở giá tốt"],
        ["Cơ hội", "s · (X − Σqᵢ) · (P<sub>e</sub> − P<sub>d</sub>)", "Phần không khớp mà giá chạy mất"],
        ["Phí, thuế", "Phí 0,15% giá trị khớp mỗi chiều · thuế bán 0,1%", "Phí chỉnh được khi mở sàn"]]))
    _md("<div class='dl-h2'>Số đối chiếu đi kèm</div>")
    _md(_bang(["Chỉ số", "Cách tính"], [
        ["VWAP khoảng", "Giá bình quân theo khối lượng của cả sàn trong lúc lệnh còn hiệu lực, tính chính xác từ lũy kế "
         "khớp (Berkowitz, Logue & Noser 1988)"],
        ["Phần do VN30", "β · ΔVN30; β của từng mã từ lợi suất ngày 60 phiên trước, điều chỉnh Blume (1971): "
         "0,67·β + 0,33, chặn trong [0,2; 2,5]; thiếu lịch sử thì β = 1"],
        ["Trọn vòng mua–bán", "Ghép lệnh mua và bán theo thứ tự trước–sau (FIFO); phần lãi lỗ do chọn mã và thời điểm "
         "được tách riêng và không chấm"]]))


def _ct_muc_binh_thuong() -> None:
    _md("<div class='dl-h'>Mức bình thường</div><p class='dl-p'>Spread, độ sâu, biến động… không có ngưỡng chung cho mọi "
        "mã. Mỗi chỉ số vì vậy được xếp hạng phân vị 0–100 so với ba mốc, xoay chiều để số cao luôn là bất lợi.</p>")
    _md(_bang(["Mốc", "So với"], [
        ["M1 · Lịch sử của mã", "Chính mã đó, cùng khung 30 phút, 10 phiên đạt chuẩn gần nhất trước ngày đang xét"],
        ["M2 · Hôm nay", "Các phút đã qua của phiên hiện tại"],
        ["M3 · Các mã khác", "Mọi mã khác ở cùng thời điểm"]]))
    _md("<div class='dl-ct'>" + _cham(XANH, "dưới 75: bình thường") + " &nbsp;&nbsp; " + _cham(VANG, "75–90: cao hơn "
        "thường lệ") + " &nbsp;&nbsp; " + _cham(DO, "từ 90: bất lợi rõ") + "<small>Spread so trong cùng mã theo số bước "
        "giá; spread 1 bước (nhỏ nhất có thể) luôn xanh.</small></div>")


def _ct_phieu() -> None:
    _md("<div class='dl-h'>Phiếu kiểm tra 6 trục</div><p class='dl-p'>Hiện ra trước khi bạn bấm đặt lệnh. Mỗi trục độc "
        "lập, cùng thang 0–100 và cùng ngưỡng màu 75/90; không cộng thành điểm tổng.</p>")
    _md(_bang(["Trục", "Đo gì", "Cách chấm"], [
        ["R1 Chi phí chênh lệch", "Khoảng cách giá mua 1 – bán 1", "Phân vị so với mức bình thường"],
        ["R2 Độ mỏng sổ lệnh", "Độ sâu 3 bước giá phía đối ứng, kèm khối lượng lệnh / độ sâu",
         "Phân vị so với mức bình thường"],
        ["R3 Độ mạnh tay", "Số bước giá lệnh phải ăn để khớp", "Theo bậc cố định (bảng dưới)"],
        ["R4 Biến động", "Biên độ giá 5 phút gần nhất", "Phân vị so với mức bình thường"],
        ["R5 Sát trần/sàn", "Khoảng cách còn lại tới trần (mua) hoặc sàn (bán)", "Công thức dưới"],
        ["R6 Thời điểm", "Phiên không hủy được, đầu phiên, sát giờ nghỉ, khung giờ thanh khoản kém",
         "Lấy điểm cao nhất của các điều kiện đang đúng"]]))
    _md("<div class='dl-h2'>R3 · Độ mạnh tay</div>")
    _md(_bang(["Điểm", "Tình huống"], [["0", "LO xếp hàng chờ, chưa chạm giá phía đối ứng"],
                                       ["25", "LO đặt trong khoảng chênh lệch mua–bán"],
                                       ["50", "Khớp ngay ở bước giá đối ứng tốt nhất; hoặc lệnh ATO/ATC"],
                                       ["75", "Ăn sang 2–3 bước giá đối ứng"],
                                       ["100", "MTL cần ăn quá 3 bước giá đang hiển thị"]]))
    _md("<div class='dl-h2'>R5 · Sát trần/sàn</div><div class='dl-ct'>k = 100 · n · b(g) / g &nbsp;&nbsp;→&nbsp;&nbsp; "
        "R5 = max(0; 100 · (1 − k / (B/2)))<small>n: số bước giá còn lại tới trần/sàn · g: giá khớp gần nhất · b(g): "
        "bước giá · B: biên độ của mã (HOSE ±7%). Còn ≤ 3 bước thì tối thiểu 90; phía đối ứng đã trắng (đứng trần/sàn) "
        "thì 100.</small></div>")
    _md("<div class='dl-h2'>R6 · Thời điểm</div>")
    _md(_bang(["Điểm", "Điều kiện"], [["75", "Lệnh trong đợt ATO/ATC (không hủy được)"],
                                      ["50", "09:15–09:30, 15 phút đầu phiên liên tục"],
                                      ["75", "LO chờ khi còn ≤ 5 phút là hết phiên sáng/chiều"],
                                      ["0–90", "Khung 30 phút hiện tại theo dự báo thanh khoản: kém nhất 90, tốt nhất 0"]]))
    _md("<p class='dl-p phu'>Ngưỡng 75/90 và các bậc trên là tham số thiết kế, được kiểm lại bằng dữ liệu ở bài kiểm "
        "chứng P1: chi phí phải tăng dần theo dải điểm.</p>")


def _ct_thoi_quen() -> None:
    from src.phan_tich.huan_luyen import tien_trien as TT
    pct5 = CH.tham_so("huan_luyen", "duoi_gia_pct_5p")
    _md("<div class='dl-h'>Thói quen đặt lệnh</div><p class='dl-p'>Sáu thói quen có bằng chứng làm tăng chi phí của nhà "
        "đầu tư cá nhân (Barber & Odean 2000, 2008; Harris 2003). Điểm 0–100, <b>càng cao càng xấu</b>. Cần ít nhất 10 "
        "lệnh mới nhận xét; mỗi nhận xét chỉ ra đúng các lệnh làm căn cứ.</p>")
    _md(_bang(["Thói quen", "Đo thế nào"], [
        ["Đuổi giá", f"Tỷ lệ lệnh đặt ngay sau khi giá vừa chạy cùng chiều ≥ {pct5:g}% trong 5 phút".replace(".", ",") + ", hoặc khi giá sát "
         "trần/sàn"],
        ["Bỏ qua cảnh báo", "Tỷ lệ lệnh vẫn đặt khi phiếu kiểm tra có trục đỏ"],
        ["Khớp ngay khi không cần", "Trong các lúc spread rộng hơn bình thường, tỷ lệ lần bạn vẫn dùng lệnh khớp ngay"],
        ["Chi phí khớp", "Hạng chi phí của cách bạn đặt so với 4 cách đặt khác cùng thời điểm (0 = rẻ nhất)"],
        ["Lỡ cơ hội", "Phần chi phí cơ hội (không khớp rồi giá chạy mất) trên tổng chi phí"],
        ["Chọn giờ kém", "Tỷ lệ giá trị lệnh đặt trong 2 khung giờ thanh khoản kém nhất của mã"]]))
    _md("<div class='dl-ct'>" + " &nbsp;&nbsp; ".join(_cham(m, f"{a}–{min(b, 100)}: {t}") for (a, b, t, _), m in
                                                        zip(TT.NAC_HL, (XANH, XAM, VANG, DO))) + "</div>")
    _md("<div class='dl-h2'>Khẩu vị rủi ro</div><p class='dl-p'>Mô tả cách bạn chấp nhận rủi ro khi thực hiện lệnh; "
        "không có mức đúng hay sai tuyệt đối.</p>")
    _md(_bang(["Trục", "Đo thế nào"], [[t, escape(m)] for _, t, m in TT.TRUC_KV]))


def _ct_thoat_lenh() -> None:
    _md("<div class='dl-h'>Lệnh điều kiện và kỷ luật thoát lệnh</div><p class='dl-p'>Lỗi phổ biến của nhà đầu tư cá nhân "
        "là gồng lỗ và chốt lời non (hiệu ứng phân bổ, Shefrin & Statman 1985; Odean 1998). Sàn mô phỏng có dừng lỗ, "
        "dừng lỗ giới hạn, chốt lời, OCO, trailing stop, mua khi giá về/vượt mức, và lệnh GTC nhiều ngày. Lệnh sinh ra "
        "khi chạm điều kiện đi qua đúng máy khớp, phí, thuế như lệnh tay.</p>")
    _md(_bang(["Tiêu chí", "Nội dung", "Căn cứ"], [
        ["D1", "Có dừng lỗ ngay từ đầu", "Quản trị rủi ro cơ bản"],
        ["D2", "Rủi ro mỗi lệnh ≤ 2% vốn: KL × (giá mua − dừng lỗ)", "Quy tắc 1–2% vốn (Elder 1993; Tharp 2007)"],
        ["D3", "Khoảng dừng lỗ từ 0,5 đến 3 lần ATR", "Dừng lỗ theo biến động (Wilder 1978)"],
        ["D4", "Tỷ lệ lời/lỗ kỳ vọng ≥ 1,5 khi có chốt lời", "Kỳ vọng dương cần lời/lỗ đủ lớn"],
        ["D5", "Không hạ dừng lỗ khi đang lỗ", "Gồng lỗ"],
        ["D6", "Không bán tay khi lãi < 1R trong khi kế hoạch có mục tiêu xa hơn", "Chốt lời non"]]))
    _md("<p class='dl-p phu'>Điểm kỷ luật = tỷ lệ tiêu chí đạt trong các tiêu chí áp dụng được. Một ảnh chụp chạm cả "
        "dừng lỗ và chốt lời thì tính dừng lỗ trước (bi quan). Chạm khi cổ phiếu chưa về (T+2) thì chờ, bán ngay khi "
        "về.</p>")


def _ct_rui_ro() -> None:
    _md("<div class='dl-h'>Rủi ro danh mục ảo</div><p class='dl-p'>Hiển thị ở thẻ Danh mục của sàn mô phỏng. Chỉ dùng "
        "lịch sử các phiên trước ngày đang mô phỏng.</p>")
    _md(_bang(["Chỉ số", "Cách tính", "Đọc"], [
        ["Mức tập trung (HHI)", "Σ wᵢ², wᵢ = tỷ trọng giá trị mã i; số mã hiệu dụng = 1/HHI",
         "< 0,15 phân tán · 0,15–0,25 vừa · > 0,25 tập trung"],
        ["Tập trung theo ngành", "Như trên với tỷ trọng từng ngành", "Kèm ngành lớn nhất"],
        ["VaR 95% 1 ngày", "Mô phỏng lịch sử trên 250 phiên gần nhất (tối thiểu 60); − phân vị 5% lãi/lỗ",
         "Lỗ 1 ngày chỉ bị vượt khoảng 1 trong 20 ngày nếu tương lai giống quá khứ (Jorion 2007)"],
        ["ES 95%", "Lỗ trung bình của các ngày tệ hơn VaR", "Đuôi rủi ro VaR bỏ qua (Artzner và cộng sự 1999)"],
        ["Thời gian bán hết", "KL đang nắm / (20% × KL khớp trung bình 20 phiên)",
         "Bán vượt 10–25% thanh khoản ngày thường làm giá xấu đi rõ (Almgren & Chriss 2000)"],
        ["Dồn vốn một lần", "Lệnh mua ≥ 50% tổng tài sản ảo", "Cảnh báo, không chặn; nên chia 3–5 phần"]]))


def _ct_boi_canh() -> None:
    _md("<div class='dl-h'>Bối cảnh lịch sử của mã</div><p class='dl-p'>So mã với chính nó ở các phiên trước, để biết "
        "lúc này có gì khác thường. Không dự báo giá.</p>")
    _md(_bang(["Chỉ số", "Cách tính"], [
        ["Khối lượng tương đối", "KL lũy kế đến giờ này ÷ trung bình KL lũy kế đến cùng giờ của 20 phiên trước; ≥ 1,8 "
         "là cao bất thường, ≤ 0,5 là thấp bất thường"],
        ["Biên độ tương đối", "(cao − thấp)/giá của 30 phút gần nhất ÷ trung bình cùng khung giờ 20 phiên trước"],
        ["Khả năng giá chạm mức LO", "Trong 120 phiên trước, quanh giờ hiện tại ±30 phút: tỷ lệ lần giá đi xa ít nhất "
         "bằng khoảng cách tới giá đặt trong 15, 30, 60 phút kế tiếp. Chạm giá là điều kiện cần, chưa đủ để khớp"],
        ["Lịch thanh khoản", "Tỷ trọng KL từng khung 15 phút, trung bình 20 phiên"],
        ["ATR 14 phiên", "Biên độ thực trung bình (Wilder 1978), theo % giá"],
        ["Mất cân bằng sổ lệnh", "(Σwᵢ·KL muaᵢ − Σwᵢ·KL bánᵢ) / tổng, trọng số 1 / 0,5 / 0,25 cho bước 1–3 (Cont, "
         "Kukanov & Stoikov 2014)"],
        ["Thanh khoản Amihud", "ILLIQ 20 phiên (Amihud 2002), đổi thành «khoảng X tỷ đồng giao dịch thì giá đi 1%»"]]))


def _ct_thi_truong() -> None:
    _md("<div class='dl-h'>Nhận định thị trường và chân dung mã</div><p class='dl-p'>Mô tả trạng thái bằng quy tắc cố "
        "định, không dự báo. Mỗi khía cạnh +1 / 0 / −1; tổng ≥ 2 là Tích cực, ≤ −2 là Thận trọng, còn lại Trung tính "
        "(Murphy 1999).</p>")
    _md(_bang(["Khía cạnh", "+1", "−1"], [
        ["Xu hướng VN-Index", "Giá > MA20 > MA50", "Giá < MA20 < MA50"],
        ["Độ rộng", "≥ 60% cổ phiếu HOSE trên MA20 của chính nó", "≤ 40%"],
        ["Thanh khoản", "GT khớp TB5 ≥ 1,15 × TB20 và chỉ số tăng 5 phiên", "Như trên nhưng chỉ số giảm"],
        ["Khối ngoại", "Ròng 5 và 20 phiên cùng dương", "Cùng âm"],
        ["Biến động", "Biến động 20 phiên ≤ 0,8 × 120 phiên", "≥ 1,3 ×"]]))
    _md("<p class='dl-p'><b>Chân dung mã</b>: hạng phân vị 0–100 so với mọi cổ phiếu HOSE có ≥ 20 phiên, trên thanh "
        "khoản, biến động, động lượng 20 phiên, xu hướng 60 phiên, khối ngoại và áp lực đặt mua. Lợi suất tính theo giá "
        "tham chiếu của sàn để ngày hưởng quyền không thành phiên giảm giả.</p>")


MUC = {"Chi phí thực hiện": _ct_chi_phi, "Mức bình thường": _ct_muc_binh_thuong, "Phiếu kiểm tra": _ct_phieu,
       "Thói quen đặt lệnh": _ct_thoi_quen, "Thoát lệnh và kỷ luật": _ct_thoat_lenh, "Rủi ro danh mục": _ct_rui_ro,
       "Bối cảnh lịch sử": _ct_boi_canh, "Nhận định thị trường": _ct_thi_truong}


# ---------------------------------------------------------------- máy khớp lệnh
def _may_khop() -> None:
    _md("<div class='dl-h'>Máy khớp lệnh ảo</div><p class='dl-p'>Lệnh ảo được khớp trên sổ lệnh thật của đúng thời điểm "
        "đó. Không gọi bất kỳ API đặt lệnh thật nào. Mỗi lệnh có hai kịch bản: <b>thận trọng</b> (số chính) không coi "
        "lệnh phía trước bị hủy là mình được tiến lên trong hàng đợi; <b>lạc quan</b> (cận trên) có coi.</p>")
    _md(_bang(["Hạng mục", "Quy tắc"], [
        ["Kiểm tra trước khi nhận", "Bước giá HOSE 10 đ (< 10.000), 50 đ (< 50.000), 100 đ (từ 50.000); lô 100; tối "
         "đa 500.000 cp/lệnh; trong biên độ ±7%; loại lệnh đúng phiên; đủ sức mua; đủ cổ phiếu đã về để bán"],
        ["Độ trễ", "Lệnh và lệnh hủy có hiệu lực từ ảnh chụp kế tiếp"],
        ["Khớp ngay", "Ăn lần lượt 3 bước giá đối ứng, mỗi bước tối đa khối lượng đang hiển thị"],
        ["Lệnh chờ", "Đứng cuối hàng ở giá của mình; hàng đợi giảm theo khối lượng chủ động đánh vào đúng giá đó; khớp "
         "hết khi có giao dịch xuyên giá"],
        ["MTL", "Ăn tới trần (mua) hoặc sàn (bán); phần còn lại thành LO ở giá khớp cuối ±1 bước"],
        ["ATO / ATC", "Khớp tại giá mở/đóng cửa chính thức; LO đặt đúng giá đó: thận trọng không khớp, lạc quan khớp"],
        ["Chiều chủ động", "Dùng nhãn mua/bán của luồng khớp lệnh khi phủ đủ phút đó, không thì suy theo Lee & Ready "
         "(1991)"],
        ["Hết phiên", "Lệnh còn chờ vẫn nằm trên sổ tới hết phiên như sàn thật, kể cả khi bạn kết thúc hay chuyển "
         "phiên sớm; phần chưa khớp hết hiệu lực sau ATC"],
        ["Dữ liệu đứt quãng", "Hai ảnh cách nhau > 60 giây: hàng đợi không tiến, lệnh gắn cờ"],
        ["Lệnh lớn", "KL > 20% bước giá đối ứng tốt nhất: gắn cờ, vì máy không mô phỏng tác động giá của chính lệnh"],
        ["T+2", "Cổ phiếu mua về tài khoản 13:00 phiên T+2; trước đó không bán được"]]))
    _md("<div class='dl-h2'>Phiên dựng lại từ nến 1 phút</div><p class='dl-p'>Với ngày không có sổ lệnh ghi từng giây, "
        "mỗi nến được đổi thành 4 ảnh chụp theo thứ tự mở → thấp → cao → đóng (nến tăng) hoặc mở → cao → thấp → đóng "
        "(nến giảm), chia đều khối lượng của phút. Sổ lệnh được ước tính:</p>")
    _md("<div class='dl-ct'>spread = clip(round((cao − thấp) / bước giá − 1); 1; 4) bước giá<small>Hiệu chỉnh trên sổ "
        "lệnh thật ngày 05/11/2026: sai số tuyệt đối trung bình 0,27 bước (cố định 1 bước: 0,33; Corwin–Schultz 2012: "
        "0,31). Mỗi bước giá khoảng 30% khối lượng phút, phía cùng chiều nến dày hơn; độ dày từng bước khác nhau và cố "
        "định theo phút.</small></div>")
    _md("<p class='dl-p phu'>Giá và khối lượng là thật nên lệnh điều kiện (kích hoạt theo đường giá) đáng tin; chi phí "
        "khớp trên các phiên này chỉ mang tính tham khảo, và các trục chấm dựa trên sổ lệnh bỏ qua lệnh đặt ở đây.</p>")


# ---------------------------------------------------------------- kiểm chứng
KIEM = [("K1", "Luật giao dịch HOSE", "Bước giá, lô, biên độ, loại lệnh theo phiên đúng quy định; mọi giá trong dữ "
         "liệu đúng bước giá"),
        ("K2", "Máy khớp lệnh", "Kịch bản dựng tay cho kết quả đúng; các bất biến (không khớp quá khối lượng, không "
         "khớp ngoài giá) đúng trên lệnh ngẫu nhiên"),
        ("K3", "Chi phí cộng đúng", "Bốn thành phần chi phí cộng bằng tổng ở mọi lệnh; ví dụ tính tay khớp"),
        ("K4", "Giá bình quân VWAP", "VWAP tính từ lũy kế khớp trùng giá bình quân của sàn (lệch ≤ 1 bước giá)"),
        ("K5", "Chất lượng phiên", "Số phiên đạt chuẩn đủ để làm mức bình thường"),
        ("K6", "Chiều giao dịch", "Chiều chủ động theo phút ổn định khi lấy dữ liệu thưa hơn"),
        ("K7", "Độ nhạy", "Kết luận không đổi chiều khi thay đổi tham số trong khoảng hợp lý"),
        ("K8", "Tái lập", "Chạy lại hai lần ra kết quả giống hệt"),
        ("K9", "Không nhìn trước", "Phiếu kiểm tra giống hệt khi cắt bỏ mọi dữ liệu sau thời điểm đặt"),
        ("K10", "Không lệnh thật, không lộ thông tin", "Mọi đường đặt lệnh thật đều bị chặn; mã nguồn, tài liệu, báo "
         "cáo không chứa mật khẩu, khóa, token, địa chỉ IP (log trên máy được tự che)"),
        ("K11", "Đối chiếu hai nguồn", "Khối lượng khớp cả ngày lệch ≤ 0,5% và mở/cao/thấp trùng ở ≥ 95% mã-ngày, "
         "trên các phiên ghi tới hết phiên"),
        ("K12", "Chiều chủ động hai nguồn", "Tỷ lệ trùng giữa chiều suy từ sổ lệnh và nhãn của luồng khớp lệnh"),
        ("P1", "Phiếu báo trước chi phí", "Lệnh đặt khi trục đỏ tốn hơn lệnh đặt khi không đỏ (Mann–Whitney một "
         "phía, ngoài mẫu)")]
KQ = {"DAT": (XANH, "Đạt"), "KHONG_DAT": (DO, "Không đạt"), "BAO_CAO": (NHAN, "Báo cáo số liệu"),
      "CHUA_DU": (XAM, "Chưa đủ dữ liệu"), "LOI": (VANG, "Lỗi khi chạy")}


def _tong_ket_kc(k: pd.DataFrame, th) -> str:
    """Một dòng kết luận: chạy một lần trên bao nhiêu phiên, lúc nào, bao nhiêu bài có ngưỡng đạt."""
    luc = str(k["luc"].max())
    ph = pd.read_sql_query("SELECT ngay FROM phien WHERE ngay <= ? ORDER BY ngay", th, params=(luc[:10],))["ngay"]
    co_nguong = k[k["ket_qua"].isin(["DAT", "KHONG_DAT", "LOI", "CHUA_DU"])]
    dat = int((co_nguong["ket_qua"] == "DAT").sum())
    fd = lambda x: f"{x[8:10]}/{x[5:7]}/{x[:4]}"  # noqa: E731
    pham_vi = f"{len(ph)} phiên đã ghi ({fd(ph.iloc[0])} – {fd(ph.iloc[-1])})" if len(ph) else "dữ liệu đã ghi"
    mau = XANH if dat == len(co_nguong) else VANG
    return (f"<div class='dl-tk'><b style='color:{mau}'>{dat}/{len(co_nguong)} bài có ngưỡng đạt</b> · "
            f"{len(k) - len(co_nguong)} bài báo cáo số liệu<span>Chạy một lần trên toàn bộ {pham_vi}, lúc "
            f"{luc[11:16]} ngày {fd(luc)}. Không chạy lại mỗi ngày: các bài kiểm tra luật, công thức, máy khớp và đối "
            "chiếu nguồn không đổi kết luận khi thêm một phiên.</span></div>")


def _kiem_chung(th) -> None:
    _md("<div class='dl-h'>Kiểm chứng</div><p class='dl-p'>Các bài kiểm tra chạy trên chính dữ liệu đã ghi để xác nhận "
        "luật, máy khớp, công thức chi phí và các nguồn dữ liệu làm việc đúng. «Báo cáo số liệu» là bài chỉ đo, không "
        "có ngưỡng đạt/không đạt.</p>")
    from src.giao_dien.thanh_phan.tu_dong import dang_phan_tich
    k = _doc_kc(th).set_index("ma") if th is not None else pd.DataFrame()
    chay = dang_phan_tich()
    hang = []
    for ma, ten, muc in KIEM:
        if ma in k.index:
            r = k.loc[ma]
            mau, nhan = KQ.get(r["ket_qua"], (XAM, r["ket_qua"]))
            hang.append([f"{ma} · {ten}", escape(muc), _cham(mau, nhan), _an(r["tom_tat"])])
        else:
            hang.append([f"{ma} · {ten}", escape(muc), _cham(NHAN, "Đang chạy") if chay else _cham(XAM, "Chưa có"), ""])
    if chay:
        _md("<p class='dl-p phu'>Đang chạy các bài kiểm tra ở chế độ nền (vài phút); kết quả hiện ở đây khi xong.</p>")

        @st.fragment(run_every=20)
        def cho():
            if not dang_phan_tich():        # chạy xong: vẽ lại trang để hiện kết quả
                st.rerun(scope="app")
        cho()
    elif not len(k):
        _md("<p class='dl-p phu'>Chưa có kết quả. Các bài kiểm tra chạy một lần trên toàn bộ dữ liệu đã ghi bằng lệnh "
            "<code>py cong_cu/phan_tich.py --kiem-chung</code> (vài chục phút) rồi đóng gói kèm ứng dụng.</p>")
    else:
        _md(_tong_ket_kc(k, th))
    _md(_bang(["Bài kiểm tra", "Kiểm tra điều gì", "Kết quả", "Số liệu"], hang))
    if "K10" in k.index:
        ph = json.loads(k.loc["K10"]["chi_tiet_json"] or "{}").get("phat_hien") or []
        if ph:
            with st.expander(f"K10 · {len(ph)} tệp cần xem lại"):
                _md("<p class='dl-p phu'>Các tệp dưới đây (trong thư mục ứng dụng trên máy này) có chuỗi giống thông tin "
                    "nhạy cảm; chỉ ghi tên tệp và loại, không chép giá trị. Mở tệp, xóa hoặc thay chuỗi đó rồi lần kiểm "
                    "chứng sau sẽ tự cập nhật.</p>" + _bang(["Tệp", "Loại"], [
                        [escape(x.rsplit(" (", 1)[0]), escape(x.rsplit(" (", 1)[-1].rstrip(")"))] for x in ph]))
    if "P1" in k.index:
        ct = json.loads(k.loc["P1"]["chi_tiet_json"] or "{}")
        with st.expander("Chi tiết P1 · phiếu kiểm tra có báo trước được chi phí không"):
            if ct.get("theo_truc"):
                _md("<div class='dl-h2' style='margin-top:4px'>Theo từng trục: lệnh đặt khi trục đỏ so với khi không "
                    "đỏ</div>")
                _md(_bang(["Trục", "Số lệnh đỏ", "Số lệnh khác", "Trung vị chi phí khi đỏ", "Trung vị khi khác", "p",
                           "Rank-biserial"],
                          [[m, v["n_a"], v["n_b"], pct(v["tv_a"], 3), pct(v["tv_b"], 3), so(v["p"], 4),
                            so(v["rank_biserial"], 2)] for m, v in ct["theo_truc"].items() if v], (1, 2, 3, 4, 5, 6)))
            hc = {m: v for m, v in (ct.get("hieu_chinh") or {}).items() if v}
            if hc:
                _md("<div class='dl-h2'>Kiểm ngưỡng 75/90: chi phí trung vị theo dải điểm</div><p class='dl-p phu'>"
                    "Ngưỡng hợp lý khi chi phí tăng dần theo dải và hệ số Spearman dương. Chưa đủ mẫu thì ô để trống."
                    "</p>")
                dai = [x["dai"] for x in next(iter(hc.values()))["theo_dai"]]
                _md(_bang(["Trục", "n", "Spearman", "p"] + dai + ["Từ 75 tốn hơn"],
                          [[m, v["n"], so(v["spearman"], 2), so(v["p"], 4)]
                           + [None if x["trung_vi_pct"] is None else pct(x["trung_vi_pct"], 3) for x in v["theo_dai"]]
                           + [None if v["chenh_tu_75_pct"] is None else pct(v["chenh_tu_75_pct"], 3)]
                           for m, v in hc.items()], tuple(range(1, 5 + len(dai)))))


# ---------------------------------------------------------------- mô hình
MO_HINH = [("B2", "Khung giờ thanh khoản", "Dự báo giá trị khớp từng khung 30 phút còn lại trong ngày, để chọn giờ đặt "
            "lệnh.", "Hồ sơ trung vị theo khung của mã × hệ số hôm nay có co về 1",
            "Sai số tương đối so với «cùng khung phiên trước» và «trung bình cả ngày»"),
           ("C1", "Xác suất khớp lệnh chờ", "Khả năng một LO chờ (cách giá 0–3 bước) được khớp trong 5, 15 hoặc 30 "
            "phút tới.",
            "Hồi quy logistic có phạt L2; nhãn lấy từ máy khớp kịch bản thận trọng",
            "Điểm Brier so với tỷ lệ khớp trung bình; độ hiệu chuẩn"),
           ("C2", "Chi phí 4 cách đặt", "So chi phí của 4 cách: MTL ngay, LO ở giá đối ứng tốt nhất, LO chờ ở giá tốt "
            "nhất cùng phía (hết 15 phút thì MTL), chia nhỏ thành 4 lệnh MTL cách nhau 5 phút.", "Mô phỏng tại các thời điểm quá khứ tương tự", "Độ phủ của khoảng 10–90 (đạt khi 70–90%)")]


def _mo_hinh(th) -> None:
    n_min = CH.tham_so("du_bao", "toi_thieu_phien")
    _md(f"<div class='dl-h'>Mô hình dự báo điều kiện thực hiện</div><p class='dl-p'>Dự báo điều kiện đặt lệnh (thanh "
        "khoản, khả năng khớp, chi phí), không dự báo giá. Chia theo thời gian: 70% phiên đầu để huấn luyện, 30% phiên "
        f"cuối để kiểm tra ngoài mẫu; cần ≥ {n_min} phiên đạt chuẩn. Mô hình chỉ được dùng khi thắng cách tính đơn giản "
        "(mốc ngây thơ); nếu không, giao diện dùng chính mốc đó. Huấn luyện một lần trên toàn bộ dữ liệu đã ghi "
        "(<code>py cong_cu/phan_tich.py --huan-luyen</code>), không chạy lại hằng ngày.</p>")
    m = pd.read_sql_query("SELECT * FROM mo_hinh ORDER BY id DESC", th) if th is not None else pd.DataFrame()
    for ma, ten, muc_dich, cach, kiem in MO_HINH:
        d = m[m["ten"] == ma] if len(m) else m
        r = d.iloc[0] if len(d) else None
        tt = _cham(XAM, "Chưa huấn luyện") if r is None else (_cham(XANH, "Đang dùng: thắng mốc so sánh")
                                                             if r["thang_moc"] else _cham(VANG, "Chưa thắng mốc, đang "
                                                                                          "dùng cách tính đơn giản"))
        with st.container(border=True):
            _md(f"<div class='dl-h2' style='margin:0 0 4px'>{ma} · {ten}</div><p class='dl-p' style='margin-bottom:6px'>"
                f"{muc_dich}</p>" + _bang(None, [["Phương pháp", cach], ["Kiểm tra ngoài mẫu", kiem],
                                                ["Trạng thái", tt]]))
            if r is not None:
                _chi_so_mo_hinh(ma, r)


def _chi_so_mo_hinh(ma: str, r) -> None:
    cs = json.loads(r["chi_so_json"])
    st.caption(f"Huấn luyện lúc {str(r['luc'])[:16]} · phiên huấn luyện: {r['phien_huan_luyen']} · phiên kiểm tra: "
               f"{r['phien_kiem_tra']}")
    if ma == "B2":
        o = cs["ngoai_mau"]
        _md(_bang(["Ngoài mẫu", "Mô hình", "Cùng khung phiên trước", "Trung bình cả ngày"],
                  [["Sai số trung vị", pct(o["sai_so_mh"] * 100, 1), pct(o["sai_so_moc_a"] * 100, 1),
                    pct(o["sai_so_moc_b"] * 100, 1)]], (1, 2, 3)))
        st.caption(f"Spearman trung vị {so(o['spearman_tv'], 2)} · khung tốt nhất nằm trong 3 khung dự báo tốt nhất: "
                   f"{pct((o['ty_le_top3'] or 0) * 100, 0)}")
    elif ma == "C1":
        _md(_bang(["Thời hạn", "Brier mô hình", "Brier mốc", "AUC", "Tỷ lệ khớp thực"],
                  [[f"{h} phút", so(v["ngoai_mau"]["brier"], 4), so(v["moc_ngoai_mau"]["brier"], 4),
                    so(v["ngoai_mau"]["auc"], 3) if v["ngoai_mau"]["auc"] else "–", pct(v["ty_le_khop"] * 100, 0)]
                   for h, v in cs.items()], (1, 2, 3, 4)))
        h = max(cs, key=lambda x: int(x))
        hc = cs[h]["hieu_chuan"]
        fig = go.Figure()
        fig.add_scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(dash="dot", color="#5d6677"), name="Hoàn hảo")
        fig.add_scatter(x=[x[0] for x in hc], y=[x[1] for x in hc], mode="lines+markers", name=f"Mô hình ({h} phút)",
                        line=dict(color=NHAN))
        fig.update_layout(height=240, margin=dict(l=10, r=10, t=10, b=10), xaxis_title="Xác suất dự báo",
                          yaxis_title="Tần suất thực tế")
        ve_bieu_do(fig)
    else:
        st.caption(f"Độ phủ ngoài mẫu của khoảng 10–90: {pct(cs['do_phu_10_90'] * 100, 0)} trên {cs['so_mau']} lần mô "
                   "phỏng.")


# ---------------------------------------------------------------- hạn chế
def _han_che() -> None:
    _md("<div class='dl-h'>Hạn chế</div><p class='dl-p'>Những điều hệ thống chưa làm được hoặc chỉ ước tính, để đọc kết "
        "quả đúng mức.</p>")
    _md(_bang(["Hạn chế", "Ảnh hưởng"], [
        ["Chỉ có 3 bước giá", "Lệnh lớn ăn sâu hơn 3 bước không thấy được phần sổ lệnh phía sau (trên HOSE mọi nguồn "
         "công khai đều chỉ có 3 bước)"],
        ["Ảnh chụp, không phải từng lệnh", "Thứ tự sự kiện giữa hai ảnh chụp được suy ra; hàng đợi là ước lượng"],
        ["Không mô phỏng tác động của lệnh lớn", "Lệnh ảo không làm giá thay đổi; lệnh lớn được gắn cờ cảnh báo"],
        ["Phiên dựng lại từ nến", "Sổ lệnh ước tính và thứ tự giá trong phút theo quy ước; chi phí khớp chỉ tham khảo"],
        ["Danh sách khớp lệnh khoảng không ghi", "Được chia đều từ khối lượng phút, không phải từng lệnh thật"],
        ["Phí và giờ cổ phiếu về T+2", "Là tham số, chưa xác minh với từng công ty chứng khoán"],
        ["Lệnh ảo", "Kết quả trên lệnh ảo không chứng minh hiệu quả trên lệnh thật"]]))
    _md("<p class='dl-p phu'>OrderTempo là công cụ huấn luyện, không đặt lệnh thật và không dùng tiền thật. Không phải "
        "khuyến nghị đầu tư.</p>")
