"""
BẢNG GIÁ NEO API LẤY TỪ TRÌNH DUYỆT CỦA NGƯỜI DÙNG.

NEO API chỉ trả dữ liệu cho địa chỉ IP đã đăng ký với VPBankS. Bản chạy trên mạng gọi từ máy chủ Streamlit (IP không
đăng ký) nên bị từ chối. Cách xử lý: khi người dùng đăng nhập bằng tài khoản VPBankS trên form, máy chủ lấy mã truy cập
(máy chủ đăng nhập của VPBankS không khóa IP) và chỉ giữ mã đó trong bộ nhớ phiên làm việc; trình duyệt của người dùng
dùng mã này gọi API dữ liệu thị trường của NEO từ chính IP của họ (API dữ liệu cho phép gọi từ trang web khác, đã thử
ngày 25/11/2026).
  - NEO trả dữ liệu  -> bảng giá trang chủ dùng NEO API.
  - NEO trả 401/403  -> IP chưa đăng ký: dừng gọi, bảng giá giữ FastConnect API và ghi rõ lý do.
  - Khách, đăng nhập bằng .env (máy đó tự ghi bằng NEO), hoặc mã đã hết hạn -> không làm gì.
Chỉ gọi hai API đọc dữ liệu thị trường (sổ lệnh VN30 / toàn HOSE). Dữ liệu chỉ hiện cho chính người đó: không ghi vào
kho dữ liệu, không chia sẻ cho người dùng khác. Mật khẩu không bao giờ tới trình duyệt.
"""

import os
import time

import pandas as pd
import streamlit as st

from src.du_lieu import normalize as N
from src.ket_noi.neo.config import API_BASE_URL

KHOA_TT = "neo_tt"            # {"token", "het"}: chỉ trong bộ nhớ phiên, mất khi đăng xuất / đóng phiên
KHOA_KQ = "neo_kq_trang_thai"   # "ok" | "tu_choi" | "loi" | None
CHU_KY_MS = {"vn30": 3000, "hose": 6000}   # cả hai chu kỳ đều dưới 1 yêu cầu/giây, xa giới hạn 5 yêu cầu/giây

# chỉ những trường bảng giá cần (giảm dữ liệu gửi về máy chủ)
TRUONG = sorted({"symbol", "bidPrice1", "askPrice1", "averagePrice", "tradingSession", *N.STATIC_FIELDS.values(),
                 *N.STATIC_INT_FIELDS.values(), *N.DYNAMIC_INT_FIELDS.values()})

JS = r"""
export default function(c) {
  const { data, parentElement, setStateValue } = c;
  const g = parentElement;
  if (!data || !data.token) return;
  const khoa = data.token.slice(-16) + '|' + data.pham_vi;
  if (g.__khoa === khoa) return;                       // đang gọi đúng phạm vi này rồi
  if (g.__hen) clearTimeout(g.__hen);
  g.__khoa = khoa;
  const H = {Authorization: 'Bearer ' + data.token, 'x-device': data.device, 'x-devicetype': data.device_type};
  const duong = data.pham_vi === 'hose' ? '/stock/stockDetail?marketCode=HOSE&stockType=ST'
                                       : '/stock/stockDetailByIndex?indexCode=VN30';
  const chay = async () => {
    if (g.__khoa !== khoa || !g.isConnected) return;   // đã đổi phạm vi hoặc rời trang: dừng
    let kq;
    try {
      const r = await fetch(data.goc + duong + '&pageNo=1&pageSize=1000', {headers: H, cache: 'no-store'});
      if (r.status === 401 || r.status === 403) kq = {trang_thai: 'tu_choi', http: r.status};
      else if (!r.ok) kq = {trang_thai: 'loi', http: r.status};
      else {
        const b = await r.json();
        const d = b && b.data;
        const ds = Array.isArray(d) ? d : ((d && d.content) || []);
        kq = {trang_thai: 'ok', luc: Date.now(), pham_vi: data.pham_vi,
              ds: ds.map(x => Object.fromEntries(data.truong.filter(k => k in x).map(k => [k, x[k]])))};
      }
    } catch (e) { kq = {trang_thai: 'loi', http: 0}; }
    if (g.__khoa !== khoa || !g.isConnected) return;
    setStateValue('kq', kq);
    if (kq.trang_thai !== 'tu_choi') g.__hen = setTimeout(chay, data.chu_ky_ms);
  };
  chay();
}
"""


@st.cache_resource(show_spinner=False)
def _thanh_phan():
    return st.components.v2.component("neo_trinh_duyet_kl", html="", js=JS)


def luu_token(token: str, giay: float) -> None:
    st.session_state[KHOA_TT] = {"token": token, "het": time.time() + float(giay)}
    st.session_state.pop(KHOA_KQ, None)


def xoa() -> None:
    for k in (KHOA_TT, KHOA_KQ, "_neo_td"):
        st.session_state.pop(k, None)


def _token() -> str | None:
    tt = st.session_state.get(KHOA_TT)
    if not tt or tt.get("het", 0) < time.time() + 60:      # còn dưới 1 phút: coi như hết hạn
        return None
    return tt.get("token")


def dang_dung() -> bool:
    """Bảng giá đang lấy từ NEO API qua trình duyệt (để ghi đúng nguồn trên các trang khác)."""
    return _token() is not None and st.session_state.get(KHOA_KQ) == "ok"


def bi_tu_choi() -> bool:
    return st.session_state.get(KHOA_KQ) == "tu_choi"


def bang_tu_neo(ds: list[dict]) -> pd.DataFrame:
    """Bản ghi REST của NEO -> khung cùng cột với bảng giá đọc từ file ngày (symbol, cột động, tc/tran/san, tên)."""
    hang = []
    for m in ds or []:
        sym = str(m.get("symbol") or "").strip().upper()
        if not sym:
            continue
        sta, dyn = N.normalize_stock(m)
        hang.append({"symbol": sym, **dyn, "tc": sta.get("ref_price"), "tran": sta.get("ceiling_price"),
                     "san": sta.get("floor_price"), "ten": sta.get("stock_name") or ""})
    if not hang:
        return pd.DataFrame()
    return pd.DataFrame(hang).sort_values("symbol").reset_index(drop=True)


def lay(pham_vi: str) -> pd.DataFrame | None:
    """Vẽ thành phần gọi NEO (vô hình) và trả bảng NEO mới nhất đúng phạm vi; None nếu chưa có / không dùng được.
    Gọi trong phần tự làm mới của bảng giá: mỗi lần trình duyệt nhận dữ liệu mới, chỉ phần đó chạy lại."""
    tk = _token()
    if tk is None or bi_tu_choi():
        return None
    _thanh_phan()(data={"token": tk, "pham_vi": pham_vi, "goc": API_BASE_URL, "truong": TRUONG,
                        "chu_ky_ms": CHU_KY_MS[pham_vi], "device": os.getenv("NEO_DEVICE_ID", "neo-du-an"),
                        "device_type": os.getenv("NEO_DEVICE_TYPE", "chrome")},
                  key="_neo_td", on_kq_change=lambda: None)
    v = st.session_state.get("_neo_td")
    kq = (v.get("kq") if hasattr(v, "get") else getattr(v, "kq", None)) if v is not None else None
    if not kq:
        return None
    tt = kq.get("trang_thai")
    truoc = st.session_state.get(KHOA_KQ)
    st.session_state[KHOA_KQ] = tt
    if tt == "ok" and truoc != "ok":
        st.rerun(scope="app")      # lần đầu có dữ liệu NEO: vẽ lại cả trang để các dòng báo nguồn khác đổi theo
    if tt != "ok" or kq.get("pham_vi") != pham_vi:
        return None
    d = bang_tu_neo(kq.get("ds") or [])
    return d if len(d) else None


class TenMa:
    """Thay cho `nguon` khi bảng giá lấy từ NEO: tên công ty theo NEO, rổ VN30 theo SSI, ngày = hôm nay."""

    def __init__(self, d: pd.DataFrame, ngay):
        self._ten = dict(zip(d["symbol"], d["ten"])) if len(d) else {}
        self.ngay = ngay
        from src.du_lieu import lich_su as LS
        self.vn30 = LS.vn30()

    def ten_ma(self, s: str) -> str:
        return self._ten.get(s, "")


GHI_CHU_OK = "Nguồn: NEO API, lấy trực tiếp từ trình duyệt của bạn bằng tài khoản VPBankS đang đăng nhập."
GHI_CHU_TU_CHOI = ("NEO API từ chối dữ liệu cho địa chỉ IP hiện tại của bạn (IP chưa đăng ký với VPBankS), nên bảng "
                   "giá dùng FastConnect API.")
