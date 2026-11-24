"""
Phần dùng chung của giao diện: ngữ cảnh (chế độ, ngày, kết nối), bộ nhớ đệm, định dạng số.

Giao diện KHÔNG gọi NEO API và KHÔNG chứa công thức tài chính; mọi tính toán nằm trong src/phan_tich.
"""

from contextlib import contextmanager
import math
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import streamlit as st

from src import cau_hinh as CH
from src.du_lieu import phien_ssi as PS
from src.du_lieu import reader as R
from src.nhat_ky.store import NhatKy
from src.phan_tich.mo_phong import dong_ho as DH
from src.phan_tich.thi_truong import tong_hop as T

# Bảng màu (bản thiết kế: nền đen, đen xám, nhấn xanh dương; màu bảng giá theo quy ước bảng điện tử Việt Nam)
NEN, KHUNG, KHUNG2, VIEN, VIEN2 = "#0a0d13", "#11151d", "#171c26", "#222938", "#2f384a"
REU, REU_DAM, REU_SANG, REU_NHAT = "#3b78f0", "#2f6bea", "#7aa7ff", "#cfe0ff"
CHU, CHU_PHU, CHU_MO = "#e9ecf2", "#9aa3b4", "#7a8496"
TRAN, SAN, TC, TANG, GIAM = "#d77cff", "#4fc8e8", "#f2c94c", "#45d483", "#ff5c5c"
MAU = {"xanh": "#8fd18a", "vang": "#f2c94c", "do": "#ff7a6b", "xam": "#7a8496"}
NHAN_MAU = {"xanh": "Bình thường", "vang": "Cần chú ý", "do": "Bất thường", "xam": "Chưa đủ dữ liệu"}
TEN_CHE_DO = {DH.TRUC_TIEP: "TRỰC TIẾP", DH.CUOI_NGAY: "CUỐI NGÀY", DH.PHAT_LAI: "PHÁT LẠI"}
MAU_CHE_DO = {DH.TRUC_TIEP: "#45d483", DH.CUOI_NGAY: "#9aa3b4", DH.PHAT_LAI: "#7aa7ff"}
TRANG_THAI_VN = {"CHO_HIEU_LUC": "Chờ hiệu lực", "DANG_CHO": "Đang chờ", "KHOP_MOT_PHAN": "Khớp một phần",
                 "KHOP_DU": "Khớp đủ", "DA_HUY": "Đã hủy", "HUY_TU_DONG": "Tự hủy", "HET_HAN": "Hết hạn"}
CANH_BAO = "Chỉ đánh giá cách đặt lệnh trên lệnh ảo. Không phải khuyến nghị đầu tư."
CHAN_TRANG = ("Công cụ phân tích học thuật, không phải khuyến nghị đầu tư. Mọi lệnh trong hệ thống là lệnh ảo, không "
              "gửi đến sàn, không dùng tiền thật.")


# ---------------------------------------------------------------- định dạng
def so(x, le: int = 0) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    s = f"{x:,.{le}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def pct(x, le: int = 2) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    if abs(x) < 0.5 * 10 ** -le:
        x = 0.0
    return f"{so(x, le)}%"


def gio(ts_ms: int | None, giay: bool = True) -> str:
    if ts_ms is None or (isinstance(ts_ms, float) and math.isnan(ts_ms)):
        return "—"
    return DH.tu_ms(int(ts_ms)).strftime("%H:%M:%S" if giay else "%H:%M")


def nhan(text: str, mau: str, nen: bool = True) -> str:
    c = MAU.get(mau, mau)
    if nen:
        return (f"<span style='background:{c}22;color:{c};border:1px solid {c}66;padding:2px 9px;border-radius:999px;"
                f"font-size:0.82em;font-weight:600;white-space:nowrap'>{text}</span>")
    return f"<span style='color:{c};font-weight:600'>{text}</span>"


def gia_k(x, le: int = 2) -> str:
    """Giá theo quy ước bảng điện: nghìn đồng, 2 chữ số thập phân (23650 -> 23.65)."""
    if x is None or (isinstance(x, float) and math.isnan(x)) or x == 0:
        return ""
    return f"{x / 1000:.{le}f}"


def mau_gia(p, tc=None, tran=None, san=None) -> str:
    if p is None or (isinstance(p, float) and math.isnan(p)) or not p:
        return CHU
    if tran and p >= tran:
        return TRAN
    if san and p <= san:
        return SAN
    if tc is None or abs(p - tc) < 1e-6:
        return TC
    return TANG if p > tc else GIAM


def tien(x, rut_gon: bool = True, dau: bool = False) -> str:
    """Số tiền: 1.840.000 -> '1,84 tr'; 2.500.000.000 -> '2,50 tỷ'."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    d = ("+" if x > 0 else "−" if x < 0 else "") if dau else ("−" if x < 0 else "")
    a = abs(x)
    if rut_gon and a >= 1e9:
        return f"{d}{so(a / 1e9, 2)} tỷ"
    if rut_gon and a >= 1e6:
        return f"{d}{so(a / 1e6, 2)} tr"
    return f"{d}{so(a)} đ"


def the(ten: str, gt: str, phu: str = "", mau: str = CHU, nho: bool = False) -> str:
    """Thẻ số liệu (HTML). Dùng trong st.markdown(..., unsafe_allow_html=True)."""
    return (f"<div class='kl-the'><span class='kl-the-ten'>{ten}</span>"
            f"<b class='kl-the-gt' style='color:{mau};{'font-size:18px' if nho else ''}'>{gt}</b>"
            + (f"<span class='kl-the-phu'>{phu}</span>" if phu else "") + "</div>")


def to_mau(df, ham_mau, dinh_dang: dict):
    """Bảng có màu (pandas Styler, cần jinja2 >= 3.1.5). Máy thiếu/cũ jinja2 thì vẫn hiện bảng, chỉ không có màu."""
    try:
        return df.style.apply(ham_mau, axis=1).format(dinh_dang)
    except (AttributeError, ImportError):
        import pandas as pd
        return pd.DataFrame({c: df[c].map(dinh_dang[c]) if c in dinh_dang else df[c] for c in df.columns},
                            index=df.index)


def luoi_the(ds: list[str], cot: int = 6, rong: int = 165) -> str:
    """Lưới thẻ tự xuống dòng; `rong` = bề rộng tối thiểu mỗi thẻ (px)."""
    return (f"<div class='kl-luoi' style='grid-template-columns:repeat(auto-fit,minmax({rong}px,1fr))'>"
            + "".join(ds) + "</div>")


# ---------------------------------------------------------------- tài nguyên dùng chung
_DANG_MO: dict = {}         # nguồn ngày đang giữ trong bộ nhớ đệm (để đóng được khi phải thay file)


@st.cache_resource(show_spinner=False)
def _nguon(thu_muc: str, ngay: date) -> DH.NguonNgay:
    n = DH.NguonNgay(ngay, Path(thu_muc))
    _DANG_MO[(thu_muc, ngay)] = n
    return n


def nguon_ngay(ngay: date) -> DH.NguonNgay:
    return _nguon(str(CH.data_dir()), ngay)


def _dong_nguon(ngay: date) -> None:
    """Trước khi dựng lại file phiên của `ngay`: đóng nguồn đang mở tới file đó rồi bỏ đệm, để Windows cho thay file."""
    for k in [k for k in _DANG_MO if k[1] == ngay]:
        try:
            _DANG_MO.pop(k).dong()
        except Exception:  # noqa: BLE001
            pass
        _nguon.clear(*k)            # chỉ bỏ đệm của đúng ngày này


PS.TRUOC_KHI_THAY.append(_dong_nguon)


@st.cache_resource(show_spinner=False)
def _conn_th(path: str):
    return T.mo_tong_hop(Path(path), chi_doc=True)


def conn_th():
    p = CH.tong_hop_path()
    if not p.exists():
        return None
    return _conn_th(str(p))


@st.cache_resource(show_spinner=False)
def _nhat_ky(path: str) -> NhatKy:
    return NhatKy(Path(path))


def duong_dan_nhat_ky() -> Path:
    """Nhật ký luyện tập GẮN VỚI TÀI KHOẢN: data/nguoi_dung/<mã băm tài khoản>/nhat_ky.sqlite.
    Khách: data/nguoi_dung/_khach/<mã khách>.sqlite (mã ngẫu nhiên giữ qua F5 bằng cookie; xóa khi đăng xuất).
    Chưa đăng nhập: nhật ký tạm riêng phiên này (các trang cần nhật ký đều yêu cầu đăng nhập trước)."""
    from src.giao_dien.thanh_phan import dang_nhap_neo as DN
    dn = DN.thong_tin()
    goc = CH.data_dir() / "nguoi_dung"
    if dn and dn.get("ma"):
        p = goc / dn["ma"] / "nhat_ky.sqlite"
        cu = CH.nhat_ky_path()
        if dn["nguon"] == "env" and cu.exists() and not p.exists():     # nhật ký chung bản cũ thuộc chủ máy (.env)
            p.parent.mkdir(parents=True, exist_ok=True)
            for duoi in ("", "-wal", "-shm"):
                if Path(str(cu) + duoi).exists():
                    Path(str(cu) + duoi).replace(Path(str(p) + duoi))
        return p
    import uuid
    _don_khach(str(goc / "_khach"))
    ma = (dn or {}).get("khach") or st.session_state.setdefault("_tam", uuid.uuid4().hex[:12])
    return goc / "_khach" / f"{ma}.sqlite"


def xoa_khach(ma: str) -> None:
    """Xóa mọi file của một mã khách (nhật ký + WAL/SHM + mã ghim)."""
    p = CH.data_dir() / "nguoi_dung" / "_khach" / f"{ma}.sqlite"
    if p.exists():
        _nhat_ky(str(p)).dong()                           # đóng kết nối đang mở (Windows không xóa được file đang mở)
    _nhat_ky.clear()
    for f in (CH.data_dir() / "nguoi_dung" / "_khach").glob(f"{ma}.*"):
        try:
            f.unlink()
        except OSError:
            pass


@st.cache_resource(show_spinner=False)
def _don_khach(thu_muc: str) -> None:
    """Xóa nhật ký khách cũ hơn 1 ngày (mỗi lần khởi động máy chủ giao diện)."""
    import time as _t
    for f in Path(thu_muc).glob("*.sqlite*"):
        try:
            if _t.time() - f.stat().st_mtime > 86400:
                f.unlink()
        except OSError:
            pass


def mo_ket() -> None:
    """Tài khoản NEO vừa đăng nhập (mỗi phiên trình duyệt một lần): két nhật ký (src/du_lieu/ket_nhat_ky.py) mới hơn
    bản trên máy thì tải về trước khi mở nhật ký; bản trên máy mới hơn thì đẩy lên két."""
    from src.du_lieu import ket_nhat_ky as KET
    from src.giao_dien.thanh_phan import dang_nhap_neo as DN
    dn = DN.thong_tin()
    if not KET.bat() or not dn or not dn.get("ma"):
        return
    p = duong_dan_nhat_ky()
    if st.session_state.get("_ket_mo") == str(p):
        return
    st.session_state["_ket_mo"] = str(p)

    def dong():                     # đóng kết nối tới nhật ký cũ trước khi thay tệp
        if p.exists():
            _nhat_ky(str(p)).dong()
        _nhat_ky.clear()
    try:
        with cho("Đang mở nhật ký của bạn"):
            KET.dong_bo(dn["ma"], p, truoc_khi_thay=dong)
    except Exception as e:  # noqa: BLE001
        print(f"[OrderTempo] két nhật ký: chưa mở được ({type(e).__name__})", file=sys.stderr, flush=True)
        st.toast("Chưa mở được két nhật ký, đang dùng nhật ký trên máy chủ này.", icon=":material/cloud_off:")


@st.cache_resource(show_spinner=False)
def bat_luong_ket() -> None:
    """Một luồng nền mỗi máy chủ: 90 giây một lần đẩy két của nhật ký vừa thay đổi (đóng tab ngay sau khi tập vẫn được
    lưu, không chờ lượt chạy trang nào)."""
    import threading
    import time as _t
    from src.du_lieu import ket_nhat_ky as KET

    def chay():
        while True:
            _t.sleep(90)
            try:
                KET.quet_va_day(bao=lambda m: print(f"[OrderTempo] {m}", file=sys.stderr, flush=True))
            except Exception:  # noqa: BLE001
                pass
    threading.Thread(target=chay, daemon=True, name="ket_nhat_ky").start()


def nhat_ky() -> NhatKy:
    p = duong_dan_nhat_ky()
    st.session_state["_nk_path"] = str(p)
    return _nhat_ky(str(p))


def la_khach() -> bool:
    return "_khach" in Path(st.session_state.get("_nk_path") or "_khach").parts


def _tep_ghim() -> Path:
    return duong_dan_nhat_ky().with_suffix(".ghim.json")      # cạnh nhật ký: theo tài khoản (khách: theo phiên)


def ghim_ds() -> list[str]:
    """Các mã người dùng đã ghim ("Danh mục của tôi")."""
    import json
    try:
        return [str(x) for x in json.loads(_tep_ghim().read_text(encoding="utf-8"))]
    except (OSError, ValueError):
        return []


def ghim_doi(symbol: str) -> bool:
    """Ghim / bỏ ghim một mã. Trả True nếu sau khi đổi mã đang được ghim."""
    import json
    ds = ghim_ds()
    co = symbol not in ds
    ds = ds + [symbol] if co else [x for x in ds if x != symbol]
    p = _tep_ghim()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(ds), encoding="utf-8")
    return co


def xoa_bo_nho_dem() -> None:
    st.cache_resource.clear()
    st.cache_data.clear()


@dataclass
class NguCanh:
    che_do: str
    ngay: date | None            # ngày dùng cho trang Đặt lệnh (hôm nay hoặc ngày mới nhất)
    ds_ngay: list
    gia_lap: bool
    ngay_ssi: date | None = None   # phiên mới nhất có trong lịch sử SSI (cuối ngày)

    @property
    def dung_ssi(self) -> bool:
        """Không xem trực tiếp và SSI có phiên mới hơn ngày NEO gần nhất -> trang chủ/thị trường dùng SSI."""
        return (self.che_do != DH.TRUC_TIEP and self.ngay_ssi is not None
                and (not self.ds_ngay or self.ngay_ssi > self.ds_ngay[-1]))


def ngu_canh() -> NguCanh:
    che_do, ngay = DH.nhan_biet_che_do()
    ds = R.danh_sach_ngay()
    if che_do == DH.PHAT_LAI and ngay:      # bỏ file hôm nay còn trống (xem nhan_biet_che_do)
        ds = [d for d in ds if d <= ngay]
    gia_lap = False
    if ngay:
        try:
            gia_lap = nguon_ngay(ngay).gia_lap
        except Exception:  # noqa: BLE001
            pass
    from src.du_lieu import lich_su as LS
    return NguCanh(che_do, ngay, ds, gia_lap, LS.ngay_moi_nhat())


def trang_thai_phien(conn, ngay: date | None) -> str | None:
    if conn is None or ngay is None:
        return None
    r = conn.execute("SELECT trang_thai FROM phien WHERE ngay=?", (ngay.isoformat(),)).fetchone()
    return r[0] if r else None


def gian() -> None:
    """Khoảng trống giãn hết chỗ trong hàng ngang (st.space chỉ có từ Streamlit 1.5x mới)."""
    if hasattr(st, "space"):
        st.space("stretch")
    else:
        st.container(width="stretch")


def chon_mot(label: str, options, default, **kw):
    """segmented_control luôn có một lựa chọn (tham số required chỉ có ở Streamlit mới)."""
    try:
        v = st.segmented_control(label, options, default=default, required=True, **kw)
    except TypeError:
        v = st.segmented_control(label, options, default=default, **kw)
    return default if v is None else v


def ve_bieu_do(fig, key: str | None = None) -> None:
    """st.plotly_chart giãn hết chiều ngang, chạy được cả Streamlit 1.50 (chưa có tham số width)."""
    import inspect
    from src.giao_dien.thanh_phan import bieu_do_song as BDS
    if key and BDS.dung_duoc():        # cập nhật tại chỗ, không gỡ ra vẽ lại mỗi lần làm mới
        BDS.ve(fig, key)
        return
    from src.giao_dien.thanh_phan import mau as MAU_GD
    cfg = {"displaylogo": False, "modeBarButtonsToRemove": [   # chỉ giữ +/− và nút về khung ban đầu
        "toImage", "zoom2d", "pan2d", "select2d", "lasso2d", "autoScale2d", "hoverClosestCartesian",
        "hoverCompareCartesian", "toggleSpikelines"]}
    kw = {}
    fig = MAU_GD.hinh(fig)
    if "width" in inspect.signature(st.plotly_chart).parameters:
        st.plotly_chart(fig, width="stretch", key=key, config=cfg, **kw)
    else:
        st.plotly_chart(fig, use_container_width=True, key=key, config=cfg, **kw)


@contextmanager
def cho(chu: str = "Đang tải"):
    """Màn chờ riêng của OrderTempo thay cho vòng xoay mặc định: năm cây nến nhịp lên xuống lần lượt."""
    o = st.empty()
    o.markdown(f"<div class='kl-cho' role='status' aria-live='polite'><div class='nen'>{'<i></i>' * 5}</div>"
               f"<span>{chu}<b>.</b><b>.</b><b>.</b></span></div>", unsafe_allow_html=True)
    try:
        yield
    finally:
        o.empty()


# Đổi thẻ có vẽ lại ở máy chủ (st.tabs on_change): trình duyệt hiện màn chờ NGAY lúc bấm (làm mờ nội dung cũ + nhãn
# "Đang tải"), tới khi máy chủ gửi xong nội dung thẻ mới. Cuối nội dung mỗi thẻ có mốc ẩn ghi tên thẻ (moc_the): màn chờ
# tắt khi mốc mang đúng tên thẻ vừa bấm. Thẻ nào không có mốc thì bỏ qua. Quá 20 giây thì tự tắt.
_JS_DOI_THE = """<script>
if (!window.__klDoiThe) { window.__klDoiThe = true;
  const bam = (e) => {      // pointerdown: react-aria đánh dấu thẻ được chọn ngay lúc nhấn, trước sự kiện click
    if (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ') return;
    const tab = e.target.closest('[data-testid="stTabs"] [role="tab"]');
    if (!tab || tab.getAttribute('aria-selected') === 'true') return;
    const tabs = tab.closest('[data-testid="stTabs"]');
    const k = [...tabs.classList].find((c) => c.startsWith('st-key-'));
    if (!k) return;
    const key = k.slice(7), ten = tab.innerText.trim();
    const moc = () => document.querySelector('.kl-the-mo[data-k="' + key + '"]');
    if (!moc()) return;
    window.__klCho = window.__klCho || {};
    clearInterval(window.__klCho[key]);
    const t0 = Date.now();
    const lap = () => {       // lặp lại: mỗi lượt máy chủ vẽ lại có thể xóa lớp vừa gắn
      const t = document.querySelector('.' + k), m = moc();
      const xong = (m && m.dataset.the === ten) || Date.now() - t0 > 20000;
      if (t) {
        t.classList.toggle('kl-doi', !xong);
        let o = t.querySelector(':scope > .kl-cho-the');       // nhãn chờ: năm cây nến nhịp lên xuống (như màn chờ trang)
        if (!xong && !o) {
          o = document.createElement('div'); o.className = 'kl-cho-the';
          // "#" thay cho "<": st.html lọc qua DOMPurify, script có chữ dạng thẻ HTML bị gỡ bỏ cả khối
          o.innerHTML = ("#div class='kl-cho'>#div class='nen'>#i>#/i>#i>#/i>#i>#/i>#i>#/i>#i>#/i>#/div>"
                      + "#span>Đang tải#b>.#/b>#b>.#/b>#b>.#/b>#/span>#/div>").replace(/#/g, '\x3c');
          t.appendChild(o);
        }
        if (xong && o) o.remove();
        let w = t;            // làm mờ các phần nằm sau thanh thẻ trong cùng khối
        while (w.parentElement && w.parentElement.dataset.testid !== 'stVerticalBlock') w = w.parentElement;
        for (let s = w.nextElementSibling; s; s = s.nextElementSibling) s.classList.toggle('kl-doi-nd', !xong);
      }
      if (xong) clearInterval(window.__klCho[key]);
    };
    lap(); window.__klCho[key] = setInterval(lap, 80);
  };
  document.addEventListener('pointerdown', bam, true);
  document.addEventListener('keydown', bam, true);
}
</script>"""


def moc_the(key: str, ten: str) -> None:
    """Gọi ở CUỐI nội dung của thẻ đang mở (st.tabs key=`key`): báo trình duyệt thẻ `ten` đã vẽ xong."""
    import html as _h
    st.html(f"<span class='kl-an kl-the-mo' data-k='{_h.escape(key)}' data-the='{_h.escape(ten)}'></span>{_JS_DOI_THE}",
            unsafe_allow_javascript=True)


def slug(t: str) -> str:
    """«Thanh khoản & vi cấu trúc» -> «thanh-khoan-vi-cau-truc»: tên mục con trên địa chỉ (?the=...) của mục lục."""
    import re
    import unicodedata
    t = unicodedata.normalize("NFD", t.replace("đ", "d").replace("Đ", "D"))
    return re.sub(r"[^a-z0-9]+", "-", "".join(c for c in t if not unicodedata.combining(c)).lower()).strip("-")


def the_tu_dia_chi(ds) -> str | None:
    """Mục con được chọn từ mục lục (?the=<slug>): trả tên trong `ds` và xóa tham số để lần chạy sau không ép lại."""
    s = st.query_params.get("the")
    if s is None:
        return None
    del st.query_params["the"]
    return next((t for t in ds if slug(t) == s), None)


def khoa_the(goc: str, doi: bool) -> str:
    """Khóa của st.tabs nhận mục từ mục lục: đổi khóa khi có mục mới, vì thẻ đang hiện (cùng khóa) giữ lựa chọn cũ dù
    `default` đã đổi."""
    n = st.session_state.get(f"_n_{goc}", 0) + bool(doi)
    st.session_state[f"_n_{goc}"] = n
    return f"{goc}_{n}" if n else goc

KHUYEN_CAO = "Trang phân tích, không phải khuyến nghị đầu tư."
