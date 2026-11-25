"""
Đăng nhập NEO API từ giao diện.

  - Có file .env (NEO_USERNAME, NEO_PASSWORD): coi như đã đăng nhập; giao diện chỉ đọc TÊN hiển thị
    (NEO_TEN_HIEN_THI, tùy chọn) và số lưu ký đã che. Không đọc mật khẩu vào giao diện.
  - Không có .env: người dùng nhập tài khoản trên form. Mật khẩu chỉ dùng để
      (1) gọi máy chủ đăng nhập của VPBankS một lần để kiểm tra,
      (2) truyền cho tiến trình bộ thu thập qua biến môi trường của RIÊNG tiến trình con đó.
    Mật khẩu không được lưu vào session_state, file, nhật ký hay hiển thị lại trên màn hình.
    Mã truy cập NEO (JWT, hết hạn sau vài giờ) được giữ trong bộ nhớ phiên làm việc để trình duyệt của người dùng tự
    lấy bảng giá NEO từ IP của họ; đăng xuất là xóa (neo_trinh_duyet.py).

NEO API chỉ trả dữ liệu cho tài khoản được VPBankS cấp quyền và máy dùng IP đã đăng ký.
Bộ thu thập chỉ gọi GET (đường dẫn đặt lệnh bị chặn trong src/ket_noi/neo/rest.py).

Dữ liệu trực tiếp KHÔNG phụ thuộc đăng nhập (bộ thu thập tự chạy, không có NEO thì ghi từ SSI). Đăng nhập chỉ để có
chỗ lưu nhật ký luyện tập, hồ sơ hành vi, mã ghim. Ba cách:
  - Tài khoản VPBankS (form hoặc .env): lưu theo mã băm tài khoản, giữ lâu dài.
  - KHÁCH: không cần tài khoản. Mã khách ngẫu nhiên lưu trong cookie phiên của trình duyệt (không chứa gì về người
    dùng), nên bấm F5 vẫn giữ tiến trình; đăng xuất (hoặc đóng hẳn trình duyệt) là mất, dữ liệu khách bị xóa.
  - Chưa đăng nhập: chỉ xem được Trang chủ.
"""

import asyncio
import hashlib
import os
import re
import uuid
import subprocess
import sys
import time

import streamlit as st
from dotenv import dotenv_values

from src import cau_hinh as CH


def _env() -> dict:
    p = CH.ROOT / ".env"
    if not p.exists():
        return {}
    try:
        return dotenv_values(p, encoding="utf-8")
    except Exception:  # noqa: BLE001
        return {}


def che(tk: str | None) -> str:
    """Che số lưu ký / tên đăng nhập: 116C123499 -> 116C••••99."""
    tk = (tk or "").strip()
    if len(tk) <= 4:
        return "••••"
    return tk[:4] + "••••" + tk[-2:]


def co_env() -> bool:
    e = _env()
    return bool((e.get("NEO_USERNAME") or "").strip() and (e.get("NEO_PASSWORD") or ""))


def ma_tai_khoan(tk: str) -> str:
    """Mã ẩn danh của tài khoản (băm một chiều): tên thư mục nhật ký luyện tập riêng của từng người."""
    return hashlib.sha256(tk.strip().upper().encode()).hexdigest()[:16]


COOKIE_KHACH = "kll_khach"
_MA_KHACH = re.compile(r"[0-9a-f]{12}")


def khoi_phuc_khach() -> None:
    """Đầu mỗi lần chạy: phiên mới (vừa F5) mà trình duyệt còn cookie khách -> dùng lại đúng mã khách đó."""
    if "khach" in st.session_state or st.session_state.get("da_dang_xuat") or st.session_state.get("dang_nhap"):
        return
    try:
        ma = (st.context.cookies or {}).get(COOKIE_KHACH) or ""
    except Exception:  # noqa: BLE001  Streamlit cũ / chạy kiểm thử: không có cookie
        ma = ""
    if _MA_KHACH.fullmatch(ma):
        st.session_state["khach"] = ma


def vao_khach() -> None:
    st.session_state["khach"] = uuid.uuid4().hex[:12]
    st.session_state["_cookie"] = f"{COOKIE_KHACH}={st.session_state['khach']}"
    st.session_state.pop("da_dang_xuat", None)


def ghi_cookie() -> None:
    """Ghi/xóa cookie khách (một lần, ngay sau khi vào khách hoặc đăng xuất). Cookie phiên: hết khi đóng trình duyệt."""
    c = st.session_state.pop("_cookie", None)
    if c:
        try:
            st.html(f"<script>document.cookie='{c};path=/;SameSite=Strict';</script>", unsafe_allow_javascript=True)
        except TypeError:
            pass
    _doc_cookie_trinh_duyet()


# Streamlit Community Cloud không chuyển cookie của trình duyệt vào st.context.cookies (luôn rỗng), nên F5 trên bản chạy
# mạng làm khách mất phiên. Đọc thẳng cookie trong trình duyệt: có mã khách thì gửi về, lượt chạy lại dùng mã đó.
_JS_COOKIE = """
export default function(c) {
  const m = document.cookie.match(/(?:^|;\\s*)kll_khach=([0-9a-f]{12})(?:;|$)/);
  if (m) c.setTriggerValue('khach', m[1]);
}
"""


@st.cache_resource(show_spinner=False)
def _thanh_phan_cookie(js: str):    # JS là tham số: khóa đệm đổi khi mã JS đổi
    return st.components.v2.component("doc_cookie_kl", html="", js=js)


def _nhan_cookie() -> None:
    v = st.session_state.get("_ck_khach")
    ma = (v.get("khach") if hasattr(v, "get") else getattr(v, "khach", None)) if v is not None else None
    if isinstance(ma, str) and _MA_KHACH.fullmatch(ma) and not st.session_state.get("da_dang_xuat") \
            and not st.session_state.get("dang_nhap"):
        st.session_state["khach"] = ma


def _doc_cookie_trinh_duyet() -> None:
    if "khach" in st.session_state or st.session_state.get("da_dang_xuat") or st.session_state.get("dang_nhap"):
        return
    from src.giao_dien.thanh_phan import bang_dien
    if bang_dien.co_san():
        _thanh_phan_cookie(_JS_COOKIE)(key="_ck_khach", on_khach_change=_nhan_cookie)


def thong_tin() -> dict | None:
    """None nếu chưa đăng nhập. Không bao giờ chứa mật khẩu. Thứ tự: form > khách > .env."""
    if st.session_state.get("da_dang_xuat") and not st.session_state.get("dang_nhap") \
            and "khach" not in st.session_state:
        return None
    dn = st.session_state.get("dang_nhap")
    if dn:
        return {**dn, "nguon": "phien", "mo_ta": "đăng nhập trong ứng dụng (phiên này)"}
    if st.session_state.get("khach"):
        return {"nguon": "khach", "ten": "Khách", "an": "—", "ma": None, "khach": st.session_state["khach"],
                "mo_ta": "tài khoản khách (trên trình duyệt này, mất khi đăng xuất)"}
    e = _env()
    if co_env():
        tk = (e.get("NEO_USERNAME") or "").strip()
        return {"nguon": "env", "ten": (e.get("NEO_TEN_HIEN_THI") or "").strip() or che(tk), "an": che(tk),
                "ma": ma_tai_khoan(tk), "mo_ta": "file .env trên máy này"}
    return None


async def _kiem_tra(user: str, pw: str) -> tuple[bool, str, str | None, float]:
    """Trả (đúng/sai, thông báo, mã truy cập, số giây còn hạn). Mã truy cập (không phải mật khẩu) được giữ trong bộ nhớ
    phiên để trình duyệt của người dùng tự lấy dữ liệu NEO từ IP của họ (neo_trinh_duyet.py)."""
    import httpx

    from src.ket_noi.neo.auth import TokenManager
    from src.ket_noi.neo.errors import NeoAuthError
    async with httpx.AsyncClient(timeout=15) as http:
        tm = TokenManager(user, pw, http)
        try:
            token = await tm.get_token()
        except NeoAuthError as e:
            return False, str(e), None, 0.0
        except Exception as e:  # noqa: BLE001
            return False, f"Không kết nối được máy chủ đăng nhập ({type(e).__name__}).", None, 0.0
    return True, "ok", token, tm.last_expires_in or 0.0


@st.cache_resource(show_spinner=False)
def _tien_trinh() -> dict:
    return {}


def thu_thap_dang_chay() -> bool:
    """Tiến trình do trang đăng nhập bật, HOẶC bất kỳ bộ thu thập nào khác (lịch Windows, tự khởi động) còn nhịp tim."""
    from src.thu_thap import khoa as K
    p = _tien_trinh().get("p")
    return (p is not None and p.poll() is None) or K.dang_chay(CH.data_dir(), "thu_thap")


def dang_nhap(user: str, pw: str, ten: str = "") -> tuple[bool, str]:
    user = (user or "").strip()
    if not user or not pw:
        return False, "Nhập số lưu ký / tên đăng nhập và mật khẩu."
    ok, msg, token, giay = asyncio.run(_kiem_tra(user, pw))
    if not ok:
        return False, msg
    from src.giao_dien.thanh_phan import neo_trinh_duyet as NTD
    NTD.luu_token(token, giay)
    del token
    if not thu_thap_dang_chay():
        env = {**os.environ, "NEO_USERNAME": user, "NEO_PASSWORD": pw}
        log = CH.ROOT / "logs"
        log.mkdir(exist_ok=True)
        with open(log / "thu_thap_tu_giao_dien.log", "a", encoding="utf-8") as f:
            _tien_trinh()["p"] = subprocess.Popen([sys.executable, str(CH.ROOT / "thu_thap.py")], cwd=str(CH.ROOT),
                                                  env=env, stdout=f, stderr=subprocess.STDOUT)
        del env
    st.session_state["dang_nhap"] = {"ten": ten.strip() or che(user), "an": che(user), "ma": ma_tai_khoan(user),
                                     "luc": time.time()}
    st.session_state.pop("da_dang_xuat", None)
    return True, "Đăng nhập thành công."


def dang_xuat() -> None:
    """Chỉ xóa phiên đăng nhập trong ứng dụng; không sửa file .env, không dừng bộ thu thập đang ghi dữ liệu.
    Khách: xóa luôn toàn bộ dữ liệu của mã khách (nhật ký, mã ghim) và cookie."""
    st.session_state.pop("dang_nhap", None)
    from src.giao_dien.thanh_phan import neo_trinh_duyet as NTD
    NTD.xoa()                       # bỏ mã truy cập NEO khỏi bộ nhớ phiên
    ma = st.session_state.pop("khach", None)
    if ma and _MA_KHACH.fullmatch(ma):
        from src.giao_dien.thanh_phan.chung import xoa_khach
        xoa_khach(ma)
        st.session_state["_cookie"] = f"{COOKIE_KHACH}=;max-age=0"
    st.session_state["da_dang_xuat"] = True
