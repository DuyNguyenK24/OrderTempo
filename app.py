"""
GIAO DIỆN: OrderTempo — thấu hiểu nhịp điệu thực thi lệnh, trên dữ liệu NEO API (VPBankS) và SSI FastConnect.

Chạy:  windows/mo_giao_dien.bat   (hoặc: py -m streamlit run app.py)
Mở trình duyệt tại http://localhost:8501 (chỉ máy này truy cập được).

Giao diện chỉ ĐỌC file dữ liệu do bộ thu thập ghi và chỉ GHI nhật ký lệnh ẢO (data/nhat_ky.sqlite).
Không đặt lệnh thật, không dùng tiền thật. Mật khẩu không bao giờ hiển thị trên màn hình.

Bảng giá luôn trực tiếp (NEO nếu máy có tài khoản, không thì SSI), không cần đăng nhập. Chưa đăng nhập chỉ xem được
Trang chủ; các trang khác cần đăng nhập bằng tài khoản VPBankS (form / .env) hoặc tài khoản KHÁCH (giữ qua F5, mất khi
đăng xuất).

Trang: Trang chủ (bảng giá) · Sàn mô phỏng (giới thiệu, nhật ký, mở sàn, giao dịch ảo nhiều phiên, dừng lỗ/chốt lời) · Xem lại · Thị trường
chuyên sâu · Hồ sơ của tôi · Dữ liệu & kiểm chứng · Giới thiệu · Đăng nhập. Điều hướng bằng thanh trên cùng + nút menu 3 gạch.
"""

import sys

import streamlit as st

if sys.platform == "win32":
    # Windows (vòng lặp Proactor của asyncio): khi trình duyệt đóng tab / F5 / ngủ máy, kết nối bị trình duyệt cắt
    # ngang và asyncio in cả khối "ConnectionResetError [WinError 10054]" ra cửa sổ lệnh dù không có gì hỏng. Lỗi
    # đã biết của Python trên Windows (bpo-39010): bỏ qua đúng trường hợp này, các lỗi khác vẫn hiện như cũ.
    from asyncio import proactor_events as _pe

    _goc = _pe._ProactorBasePipeTransport._call_connection_lost
    if not getattr(_goc, "_kl_bo_qua", False):
        def _call_connection_lost(self, exc):
            try:
                _goc(self, exc)
            except ConnectionResetError:
                pass
        _call_connection_lost._kl_bo_qua = True
        _pe._ProactorBasePipeTransport._call_connection_lost = _call_connection_lost

st.set_page_config(page_title="OrderTempo · Thấu hiểu nhịp điệu thực thi lệnh", page_icon="🌿", layout="wide",
                   initial_sidebar_state="collapsed")

# Giao diện cần Streamlit >= 1.50 (thanh điều hướng ẩn, hàng ngang, hộp thoại...). Bản cũ: báo rõ cách cập nhật.
_ban = tuple(int(x) for x in st.__version__.split(".")[:2] if x.isdigit())
if _ban < (1, 50):
    st.error(f"Streamlit trên máy này là bản {st.__version__}, giao diện cần bản 1.50 trở lên.\n\n"
             "Cập nhật bằng lệnh (chạy trong thư mục dự án):\n\n"
             "`py -m pip install -U -r requirements.txt`\n\nrồi mở lại giao diện.")
    st.stop()

from src import cau_hinh as CH  # noqa: E402
from src.giao_dien.thanh_phan import chung as C  # noqa: E402
from src.giao_dien.thanh_phan import dang_nhap_neo as DN  # noqa: E402
from src.giao_dien.thanh_phan import khung as KG  # noqa: E402
from src.giao_dien.thanh_phan import tu_dong as TD  # noqa: E402
from src.giao_dien.trang import chu as trang_chu  # noqa: E402
from src.giao_dien.trang import dang_nhap as trang_dang_nhap  # noqa: E402
from src.giao_dien.trang import du_lieu as trang_du_lieu  # noqa: E402
from src.giao_dien.trang import gioi_thieu as trang_gioi_thieu  # noqa: E402
from src.giao_dien.trang import ho_so as trang_ho_so  # noqa: E402
from src.giao_dien.trang import san_mo_phong as trang_san_mo_phong  # noqa: E402
from src.giao_dien.trang import thi_truong as trang_thi_truong  # noqa: E402
from src.giao_dien.trang import xem_lai as trang_xem_lai  # noqa: E402
from src.phan_tich.mo_phong import san_ao as SA  # noqa: E402

KG.css()
DN.khoi_phuc_khach()   # F5: trình duyệt còn cookie khách -> dùng lại đúng mã khách (giữ tiến trình)
TD.khoi_dong()      # mở trang là tự lấy dữ liệu: cập nhật lịch sử SSI / bật bộ thu thập NEO trong giờ, nếu cần
C.bat_luong_ket()      # két nhật ký: luồng nền đẩy nhật ký vừa đổi lên GitHub (có NHAT_KY_KHOA + GITHUB_TOKEN)
C.mo_ket()             # đăng nhập tài khoản NEO: lấy nhật ký từ két nếu két mới hơn
nk = C.nhat_ky()       # nhật ký luyện tập của tài khoản đang đăng nhập (khách: theo mã khách của trình duyệt này)

# Đổi người dùng (đăng nhập / đăng xuất / tài khoản khác): bỏ sàn đang mở và mọi thứ đang xem của người trước.
if st.session_state.get("_nk_cu") != st.session_state["_nk_path"]:
    for k in [k for k in st.session_state if k in ("san", "mo_san", "xem_buoi", "_kq_buoi", "kh")
              or str(k).startswith(("ws", "dk", "ms_", "xl_", "nk_", "_bgtt"))]:
        st.session_state.pop(k, None)
    st.session_state["_nk_cu"] = st.session_state["_nk_path"]
    # Lần mô phỏng bị bỏ dở (đóng tab khi sàn đang mở): kết thúc tại giờ sàn ảo cuối cùng đã ghi.
    SA.don_bo_do(nk, CH.data_dir())

ctx = C.ngu_canh()
dn = DN.thong_tin()


def _bo(ham, mo: bool = False, can_tt: bool = False):
    """Trang chỉ mở khi đã đăng nhập (tài khoản hoặc khách); `mo` = ai cũng xem được. `can_tt`: trang cần dữ liệu thị
    trường, máy chưa có dữ liệu (vừa khởi động lại) thì hiện màn chờ tải thay cho trang dở dang."""
    def chay():
        if not (dn or mo):
            trang_dang_nhap.hien(ctx, None, can=True)
        elif can_tt and TD.lan_dau():
            TD.man_cho()
        else:
            ham(ctx, dn)
    return chay


KG.TRANG.update({
    "trang_chu": st.Page(_bo(trang_chu.hien, mo=True, can_tt=True), title="Trang chủ", url_path="trang-chu",
                         default=True),
    "san": st.Page(_bo(trang_san_mo_phong.hien, can_tt=True), title="Sàn mô phỏng", url_path="san-mo-phong"),
    "xem_lai": st.Page(_bo(trang_xem_lai.hien), title="Xem lại lần mô phỏng", url_path="xem-lai"),
    "thi_truong": st.Page(_bo(lambda c, _d: trang_thi_truong.hien(c), can_tt=True), title="Thị trường chuyên sâu",
                          url_path="thi-truong"),
    "ho_so": st.Page(_bo(trang_ho_so.hien), title="Hồ sơ của tôi", url_path="ho-so"),
    "du_lieu": st.Page(_bo(lambda c, _d: trang_du_lieu.hien(c)), title="Dữ liệu & kiểm chứng", url_path="du-lieu"),
    "gioi_thieu": st.Page(_bo(trang_gioi_thieu.hien, mo=True), title="Giới thiệu", url_path="gioi-thieu"),
    "dang_nhap": st.Page(_bo(trang_dang_nhap.hien, mo=True), title="Đăng nhập", url_path="dang-nhap"),
})
trang = st.navigation(list(KG.TRANG.values()), position="hidden")

KG.thanh_tren(ctx, dn, trang)
DN.ghi_cookie()
TD.bang_tin(ctx)

# Hỏi lại khi đóng tab/trình duyệt lúc sàn mô phỏng đang mở (trình duyệt hiện hộp thoại xác nhận của nó).
san = st.session_state.get("san")
if san and san.get("hoi_dong", True):
    _js = ("function(e){var m='Sàn mô phỏng sẽ kết thúc ngay thời điểm tắt, bạn có muốn tắt không';"
           "e.preventDefault();e.returnValue=m;return m;}")
else:
    _js = "null"
try:
    st.html(f"<script>window.onbeforeunload={_js};</script>", unsafe_allow_javascript=True)
except TypeError:   # Streamlit cũ: chạy script trong khung ẩn, gắn vào cửa sổ cha
    import streamlit.components.v1 as components
    components.html(f"<script>window.parent.onbeforeunload={_js};</script>", height=0)

trang.run()
KG.chan_trang()
