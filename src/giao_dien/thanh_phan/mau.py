"""
GIAO DIỆN SÁNG: đổi màu ngay ở chỗ HTML/CSS ra trình duyệt, không viết lại từng trang.

Giao diện thiết kế gốc là nền tối, màu viết thẳng trong CSS/HTML của từng thành phần. Khi người dùng chọn giao diện
sáng, mọi chuỗi đi qua st.markdown / st.html, CSS-HTML-JS của các thành phần (bảng điện, Xem nhanh, đồng hồ, biểu đồ)
và dữ liệu hình vẽ được đổi màu theo quy tắc:
  - màu giá (tăng, giảm, tham chiếu, trần, sàn) và màu nhấn: bảng cố định theo bảng giá VPBS nền trắng;
  - nền, viền, chữ xám (ít sắc độ): đảo độ sáng (nền đen -> trắng, chữ trắng -> đen), giữ sắc;
  - màu đậm sắc khác: hạ độ sáng để đọc rõ trên nền trắng.
Không dùng CSS filter: invert (chữ bị đậm, nhòe, vàng thành nâu đen).

  cai_dat()   gọi một lần đầu app: bọc st.markdown, st.html, st.components.v2.component
  sang()      đang ở giao diện sáng?
  doi(s)      đổi màu một chuỗi (dùng khi tự dựng HTML ngoài các đường trên)
"""

import colorsys
import json
import re

import streamlit as st

# màu tối -> màu sáng cố định (theo bảng giá VPBS / SSI nền trắng)
CO_DINH = {
    "45d483": "00a651", "ff5c5c": "ee3131", "f2c94c": "e09b00", "d77cff": "b23fd8", "4fc8e8": "0a9cc4",
    "1f9d5c": "0b8f4d", "d1373b": "d93636", "c98500": "b07400", "ffd526": "d99a00", "ff3d3d": "e53935",
    "e5383b": "e53935", "f15cff": "b23fd8", "8fd18a": "2e8b3e", "ff7a6b": "d84332", "ffc9c0": "b3452f",
    "7aa7ff": "1f5fd1", "4f8cff": "2a64d6", "2f6bea": "2a64d6", "3b78f0": "2a64d6", "5b8def": "2a64d6", "a9c6ff": "1f4fb0", "cfe0ff": "1d3f8a",
    "3987e5": "1f6fd1", "7fb4e8": "5b9bd8", "9085e9": "5b4fd0", "7ab8d9": "2f7fa8", "d95926": "c24a17",
    "d55181": "b8326a", "a23fd1": "8a2fb5",
    "d6dbe5": "98a0ab",
    "1c2029": "f3f4f6",           # nền cột khớp lệnh trên bảng điện: xám rất nhạt (đảo sáng thì quá đậm)
    "a3282b": "f08a87", "178a4a": "6cc992", "3c3f44": "d3d6db",   # thang màu bản đồ nhiệt: hai phía đều tươi
    "fffffe": "ffffff",           # chữ trắng trên nền màu (nút, ô nhiệt): giữ trắng, không đảo thành đen           # ô nhấp nháy khi giá đứng: xám vừa để chữ trắng vẫn đọc được
}
_RGB = {(0x45, 0xd4, 0x83): (0x00, 0xa6, 0x51), (0xff, 0x5c, 0x5c): (0xee, 0x31, 0x31),
        (127, 180, 232): (91, 155, 216), (255, 255, 255): (0, 0, 0), (0, 0, 0): (255, 255, 255)}


def sang() -> bool:
    try:
        return st.session_state.get("giao_dien") == "sang"
    except Exception:  # noqa: BLE001  ngoài phiên Streamlit
        return False


def _doi_rgb(r: int, g: int, b: int) -> tuple[int, int, int]:
    if (r, g, b) in _RGB:
        return _RGB[(r, g, b)]
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    if l < 0.36 or s < 0.28:          # nền, viền, chữ xám: đảo độ sáng
        l2 = 1 - l
        if l < 0.12:                  # nền gần đen -> trắng tinh / xám rất nhạt
            l2 = min(1.0, 0.94 + (l2 - 0.88))
        s2 = s * (0.55 if l < 0.36 else 1)
    else:                             # màu nhấn đậm sắc: tối lại cho nền trắng
        l2, s2 = min(l, 0.42), min(1.0, s * 1.05)
    rr, gg, bb = colorsys.hls_to_rgb(h, max(0.0, min(1.0, l2)), s2)
    return round(rr * 255), round(gg * 255), round(bb * 255)


def _hex(m: re.Match) -> str:
    x, a = m.group(1).lower(), m.group(2) or ""
    if len(x) == 3:
        x = "".join(c * 2 for c in x)
    if x in CO_DINH:
        return "#" + CO_DINH[x] + a
    r, g, b = _doi_rgb(int(x[0:2], 16), int(x[2:4], 16), int(x[4:6], 16))
    return f"#{r:02x}{g:02x}{b:02x}{a}"


def _rgba(m: re.Match) -> str:
    r, g, b = (int(float(v)) for v in (m.group(2), m.group(3), m.group(4)))
    a = m.group(5)
    if (r, g, b) == (255, 255, 255) and a is not None:      # lớp phủ trắng mờ trên nền tối -> phủ đen mờ
        return f"rgba(0,0,0,{a})"
    r2, g2, b2 = _doi_rgb(r, g, b)
    return f"rgba({r2},{g2},{b2},{a})" if a is not None else f"rgb({r2},{g2},{b2})"


_RE_HEX = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})([0-9a-fA-F]{2})?(?![0-9a-zA-Z_-])")
_RE_RGB = re.compile(r"(rgba?)\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*(?:,\s*([\d.]+)\s*)?\)")


def doi(s):
    """Đổi màu trong chuỗi (hex #abc/#aabbcc/#aabbccdd, rgb(), rgba()) sang bảng màu sáng."""
    if not isinstance(s, str) or ("#" not in s and "rgb" not in s):
        return s
    return _RE_RGB.sub(_rgba, _RE_HEX.sub(_hex, s))


def hinh(fig):
    """Biểu đồ plotly ở giao diện sáng: đổi màu cả hình (nền, lưới, chữ, màu nét)."""
    if not sang():
        return fig
    import plotly.io as pio
    f = pio.from_json(doi(fig.to_json()))
    # chữ trên trục, chú giải: Streamlit lấy mặc định từ theme tối (chữ nhạt) nên đặt màu tường minh cho nền sáng
    c = "#4b5160"
    f.update_xaxes(tickfont_color=c)
    f.update_yaxes(tickfont_color=c)
    f.update_polars(angularaxis_tickfont_color=c, radialaxis_tickfont_color=c)
    f.update_layout(legend_font_color=c)
    return f


def _doi_du_lieu(x):
    if isinstance(x, str):
        return doi(x)
    if isinstance(x, (dict, list)):
        try:
            return json.loads(doi(json.dumps(x, ensure_ascii=False)))
        except (TypeError, ValueError):
            return x
    return x


# Streamlit (ô nhập, nút, thẻ, hộp thoại...) lấy màu từ theme tối trong config.toml: phủ lại cho nền sáng
KHONG_DOI = "/*kl-mau-sang*/"      # chuỗi đã viết sẵn cho nền sáng: không đổi màu nữa
CSS_WIDGET = """<style>/*kl-mau-sang*/
html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"],
[data-testid="stBottomBlockContainer"]{background:#ffffff !important;color:#1e2329 !important;}
.stApp, .stApp p, .stApp label, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"] *, [data-testid="stCaptionContainer"]{color:#1e2329;}
[data-testid="stCaptionContainer"], .stApp small{color:#6b7280 !important;}
[data-baseweb="select"] > div, [data-baseweb="input"], [data-baseweb="base-input"], .stApp input, .stApp textarea,
[data-testid="stNumberInputContainer"]{background:#f4f5f7 !important;color:#1e2329 !important;border-color:#d6d9df !important;}
[data-testid="stTextInputRootElement"], [data-testid="stTextInputRootElement"] > div{background:#f4f5f7 !important;
  border-color:#d6d9df !important;}
.stApp input::placeholder{color:#8a8f98 !important;}
[data-testid="stTextInputRootElement"] [data-testid="stIconMaterial"]{color:#6b7280 !important;}
[data-baseweb="select"] > div > div:last-child, [data-baseweb="select"] svg{background:transparent !important;}
[data-testid="stSelectbox"] div, [data-testid="stMultiSelect"] div, [data-testid="stDateInput"] div,
[data-testid="stTimeInput"] div{background-color:#f4f5f7 !important;color:#1e2329;border-color:#d6d9df !important;}
[role="listbox"], [role="listbox"] li, [role="option"]{background-color:#ffffff !important;color:#1e2329 !important;}
[role="option"]:hover, [role="option"][aria-selected="true"]{background-color:#eef2fb !important;}
[data-baseweb="popover"] ul, [data-baseweb="popover"] [role="listbox"], [data-baseweb="menu"]{background:#ffffff !important;}
[data-baseweb="popover"] li{color:#1e2329 !important;} [data-baseweb="popover"] li:hover,
[data-baseweb="popover"] li[aria-selected="true"]{background:#eef2fb !important;}
[data-testid="stPopoverBody"], [role="dialog"], [data-testid="stExpander"] details, [data-testid="stTooltipContent"]{
  background:#ffffff !important;color:#1e2329 !important;border-color:#d6d9df !important;}
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"],
[data-testid="stPopoverButton"]{background:#ffffff !important;
  color:#1e2329 !important;border-color:#d0d4da !important;}
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"],
[data-testid="stBaseButton-primary"] *, [data-testid="stBaseButton-primaryFormSubmit"] *{color:#ffffff !important;}
[data-testid="stSliderThumbValue"], [data-testid="stSliderThumbValue"] *{color:#1f5fd1 !important;}
[data-testid="stButtonGroup"] button{background:#ffffff !important;color:#1e2329 !important;border-color:#d0d4da !important;}
[data-testid="stButtonGroup"] button[kind*="Active"], [data-testid="stButtonGroup"] button[aria-checked="true"]{
  background:#eaf0fc !important;color:#1f5fd1 !important;border-color:#2a64d6 !important;}
[data-baseweb="tab-list"] button{color:#4b5160 !important;} [data-baseweb="tab-list"] button[aria-selected="true"]{color:#1f5fd1 !important;}
[data-baseweb="tab-border"]{background:#e3e6eb !important;}
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stContainer"]{border-color:#e1e4e9 !important;}
.stSlider [data-baseweb="slider"] div[role="slider"]{background:#2a64d6 !important;}
[data-testid="stDataFrame"]{background:#ffffff;}
hr{border-color:#e1e4e9 !important;}
[data-testid="stToast"]{background:#ffffff !important;border:1px solid #d6d9df !important;
  box-shadow:0 6px 24px rgba(16,24,40,.14) !important;}
[data-testid="stToast"] *{color:#1e2329 !important;}
</style>"""

_DA_CAI = False

CSS_BANG = ("<style>/*kl-mau-sang*/.kl-bsang{overflow:auto;border:1px solid #e1e4e9;border-radius:8px;margin:2px 0 10px}"
            ".kl-bsang table{border-collapse:collapse;width:100%;font-size:13.5px;color:#1e2329;background:#ffffff}"
            ".kl-bsang th{position:sticky;top:0;background:#f4f5f7;color:#4b5160;font-weight:600;text-align:left;"
            "padding:7px 10px;border-bottom:1px solid #e1e4e9;white-space:nowrap}"
            ".kl-bsang td{padding:6px 10px;border-bottom:1px solid #eef0f3;white-space:nowrap}"
            ".kl-bsang tr:hover td{background:#f7f9fc}</style>")


def bang_html(data, column_config=None, hide_index=False, height=None) -> str:
    """Bảng HTML nền trắng thay cho st.dataframe ở giao diện sáng (giữ định dạng/màu của Styler, nhãn cột)."""
    import pandas as pd
    from pandas.io.formats.style import Styler
    sty = data if isinstance(data, Styler) else pd.DataFrame(data).style.format(
        precision=2, thousands=".", decimal=",", na_rep="")
    nhan = {}
    for c, v in (column_config or {}).items():
        lab = v.get("label") if isinstance(v, dict) else v if isinstance(v, str) else None
        if lab:
            nhan[c] = lab
    if nhan:
        sty = sty.format_index(lambda c: nhan.get(c, c), axis=1)
    if hide_index:
        sty = sty.hide(axis="index")
    so = sty.data.select_dtypes("number").columns
    sty = sty.set_properties(subset=list(so), **{"text-align": "right"}) if len(so) else sty
    cao = f"max-height:{int(height)}px;" if isinstance(height, (int, float)) else "max-height:520px;"
    # một dòng (markdown coi dòng thụt lề là khối mã); màu của Styler đổi sang bảng sáng ở đây, CSS_BANG có dấu
    # KHONG_DOI nên bộ bọc st.markdown không đổi lần nữa
    t = "".join(x.strip() for x in sty.to_html().splitlines())
    return CSS_BANG + f"<div class='kl-bsang' style='{cao}'>" + doi(t) + "</div>"


def cai_dat() -> None:
    """Bọc các đường ra HTML của Streamlit để đổi màu khi đang ở giao diện sáng. Gọi lại không sao."""
    global _DA_CAI
    from streamlit.delta_generator import DeltaGenerator
    # Dấu đặt trên chính hàm của Streamlit, không chỉ biến của module này: Streamlit nạp lại module khi file đổi
    # (giải nén bản mới lúc app đang chạy) -> _DA_CAI về False, bọc lần hai thì màu bị đổi hai lần = về lại màu tối.
    if _DA_CAI or getattr(DeltaGenerator.markdown, "_kl_mau", False):
        _DA_CAI = True
        return
    _DA_CAI = True

    def boc(goc):
        def f(self, body, *a, **k):
            doi_mau = sang() and not (isinstance(body, str) and KHONG_DOI in body)
            return goc(self, doi(body) if doi_mau else body, *a, **k)
        f.__wrapped__ = goc
        f._kl_mau = True
        return f
    DeltaGenerator.markdown = boc(DeltaGenerator.markdown)
    DeltaGenerator.html = boc(DeltaGenerator.html)
    st.markdown = lambda body, *a, **k: st._main.markdown(body, *a, **k)  # noqa: E731
    st.html = lambda body, *a, **k: st._main.html(body, *a, **k)  # noqa: E731

    # st.dataframe vẽ bằng canvas theo theme tối của config.toml, CSS không đổi được: ở giao diện sáng, bảng chỉ để
    # đọc (không chọn ô) được vẽ lại thành bảng HTML nền trắng. Bảng có chọn ô (on_select) giữ st.dataframe.
    goc_df = DeltaGenerator.dataframe

    def bang(self, data=None, *a, **k):
        if not sang() or data is None or k.get("on_select") not in (None, "ignore"):
            return goc_df(self, data, *a, **k)
        try:
            html = bang_html(data, k.get("column_config"), bool(k.get("hide_index")), k.get("height"))
        except Exception:  # noqa: BLE001  kiểu dữ liệu lạ: để Streamlit tự vẽ
            return goc_df(self, data, *a, **k)
        return self.markdown(html, unsafe_allow_html=True)
    bang.__wrapped__ = goc_df
    bang._kl_mau = True
    DeltaGenerator.dataframe = bang
    st.dataframe = lambda *a, **k: st._main.dataframe(*a, **k)  # noqa: E731

    goc_tp = st.components.v2.component

    def thanh_phan(name, *a, html=None, css=None, js=None, **k):
        """Đăng ký hai bản (tối, sáng) của thành phần; khi vẽ chọn bản theo giao diện, đổi màu cả dữ liệu."""
        toi = goc_tp(name, *a, html=html, css=css, js=js, **k)
        sa = goc_tp(name + "_sang", *a, html=doi(html), css=doi(css), js=doi(js), **k)

        def ve(*aa, data=None, **kk):
            if sang():
                return sa(*aa, data=_doi_du_lieu(data), **kk)
            return toi(*aa, data=data, **kk)
        return ve
    st.components.v2.component = thanh_phan
