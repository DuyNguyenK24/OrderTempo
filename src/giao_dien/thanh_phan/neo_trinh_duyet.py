"""
BẢNG GIÁ NEO API LẤY TỪ TRÌNH DUYỆT CỦA NGƯỜI DÙNG.

NEO API chỉ trả dữ liệu cho địa chỉ IP đã đăng ký với VPBankS. Bản chạy trên mạng gọi từ máy chủ Streamlit (IP không
đăng ký) nên bị từ chối. Cách xử lý: khi người dùng đăng nhập bằng tài khoản VPBankS trên form, máy chủ lấy mã truy cập
(máy chủ đăng nhập của VPBankS không khóa IP) và chỉ giữ mã đó trong bộ nhớ phiên làm việc; trình duyệt của người dùng
dùng mã này lấy dữ liệu thị trường của NEO từ chính IP của họ (API dữ liệu cho phép gọi từ trang web khác, đã thử
ngày 25/11/2026):
  1. REST (sổ lệnh VN30 hoặc toàn HOSE): ảnh chụp đầy đủ, đồng thời kiểm tra IP;
  2. WebSocket stock-stream (luồng đẩy, giao thức đồng bộ lược đồ Avro như bộ thu thập): ghép từng thay đổi vào ảnh
     chụp, gửi bảng đã ghép lên giao diện mỗi 0,5 giây (nhanh như bảng SSI). Luồng đứt thì tự nối lại; trong lúc
     chưa có luồng, REST hỏi lại mỗi 1 giây (VN30) / 3 giây (toàn HOSE).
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
from src.ket_noi.neo.config import API_BASE_URL, WS_MARKET_URL

KHOA_TT = "neo_tt"            # {"token", "het"}: chỉ trong bộ nhớ phiên, mất khi đăng xuất / đóng phiên
KHOA_KQ = "neo_kq_trang_thai"   # "ok" | "tu_choi" | "loi" | None
NHIP_MS = {"vn30": 500, "hose": 1000}         # nhịp gửi bảng đã ghép lên giao diện (không phải nhịp gọi API)
HOI_LAI_MS = {"vn30": 1000, "hose": 3000}      # REST khi chưa có luồng đẩy: tối đa ~1 yêu cầu/giây, dưới giới hạn 5

# chỉ những trường bảng giá cần (giảm dữ liệu gửi về máy chủ)
TRUONG = sorted({"symbol", "bidPrice1", "askPrice1", "averagePrice", "tradingSession", *N.STATIC_FIELDS.values(),
                 *N.STATIC_INT_FIELDS.values(), *N.DYNAMIC_INT_FIELDS.values()})

JS = r"""
// ---- Giải mã Avro không kèm lược đồ (đủ các kiểu mà lược đồ stock-stream của NEO dùng; đã thử ngày 25/11/2026:
// record, union, null, boolean, int, long, float, double, string, bytes, array, map, enum, fixed).
const NGUYEN_THUY = new Set(['null', 'boolean', 'int', 'long', 'float', 'double', 'bytes', 'string']);
function giaiAvro(u, sch, ten) {
  let p = 0;
  const dv = new DataView(u.buffer, u.byteOffset, u.byteLength), td = new TextDecoder();
  const so = () => { let n = 0, nhan = 1, b; do { b = u[p++]; n += (b & 0x7f) * nhan; nhan *= 128; } while (b & 0x80);
                     return (n % 2) ? -(n + 1) / 2 : n / 2; };
  const doc = t => {
    if (typeof t === 'string' && !NGUYEN_THUY.has(t)) t = ten[t];
    if (Array.isArray(t)) return doc(t[so()]);
    const k = typeof t === 'string' ? t : t.type;
    switch (k) {
      case 'null': return null;
      case 'boolean': return u[p++] !== 0;
      case 'int': case 'long': return so();
      case 'float': { const v = dv.getFloat32(p, true); p += 4; return v; }
      case 'double': { const v = dv.getFloat64(p, true); p += 8; return v; }
      case 'bytes': case 'string': { const n = so(), x = u.subarray(p, p + n); p += n; return k === 'string' ? td.decode(x) : x; }
      case 'fixed': { const x = u.subarray(p, p + t.size); p += t.size; return x; }
      case 'enum': return t.symbols[so()];
      case 'record': { const o = {}; for (const f of t.fields) o[f.name] = doc(f.type); return o; }
      case 'array': case 'map': {
        const o = k === 'array' ? [] : {};
        for (let n = so(); n !== 0; n = so()) {
          if (n < 0) { n = -n; so(); }
          for (let i = 0; i < n; i++) { if (k === 'array') o.push(doc(t.items)); else { const kk = doc('string'); o[kk] = doc(t.values); } }
        }
        return o;
      }
      default: return doc(t.type);
    }
  };
  return doc(sch);
}
function dangKyTen(t, ten) {          // kiểu có tên (record/enum/fixed) dùng lại ở chỗ khác bằng tên
  if (Array.isArray(t)) { t.forEach(x => dangKyTen(x, ten)); return; }
  if (!t || typeof t !== 'object') return;
  if (t.name && ['record', 'enum', 'fixed'].includes(t.type)) ten[t.name] = t;
  (t.fields || []).forEach(f => dangKyTen(f.type, ten));
  if (t.items) dangKyTen(t.items, ten);
  if (t.values) dangKyTen(t.values, ten);
}

function dung(g) {
  const S = g.__S; if (!S) return;
  S.song = false; S.hen.forEach(clearTimeout); clearInterval(S.nhip);
  if (S.ws) { try { S.ws.close(); } catch (e) {} }
  g.__S = null;
}

export default function(c) {
  const { data, parentElement, setStateValue } = c;
  const g = parentElement;
  if (!data || !data.token) { dung(g); g.__khoa = null; return; }
  const khoa = data.token.slice(-16) + '|' + data.pham_vi;
  if (g.__khoa === khoa && g.__S) return;               // đang chạy đúng phạm vi này rồi
  dung(g);
  g.__khoa = khoa;
  const S = {song: true, bang: new Map(), doi: false, ws: null, ws_ok: false, hen: [], lui: 1000, dang_ky: false};
  g.__S = S;
  const H = {Authorization: 'Bearer ' + data.token, 'x-device': data.device, 'x-devicetype': data.device_type};
  const duong = data.pham_vi === 'hose' ? '/stock/stockDetail?marketCode=HOSE&stockType=ST'
                                       : '/stock/stockDetailByIndex?indexCode=VN30';
  const con = () => S.song && g.__S === S;
  const hen = (f, ms) => { S.hen.push(setTimeout(() => { if (con()) f(); }, ms)); };
  const gui = kq => { if (con()) setStateValue('kq', {...kq, pham_vi: data.pham_vi}); };

  // 1) REST: ảnh chụp đầy đủ + kiểm tra IP. Bị từ chối (401/403) thì dừng hẳn.
  const rest = async () => {
    let r;
    try { r = await fetch(data.goc + duong + '&pageNo=1&pageSize=1000', {headers: H, cache: 'no-store'}); }
    catch (e) { gui({trang_thai: 'loi', http: 0}); hen(rest, 3000); return; }
    if (!con()) return;
    if (r.status === 401 || r.status === 403) { gui({trang_thai: 'tu_choi', http: r.status}); dung(g); return; }
    if (!r.ok) { gui({trang_thai: 'loi', http: r.status}); hen(rest, 3000); return; }
    const b = await r.json(); const d = b && b.data;
    const ds = Array.isArray(d) ? d : ((d && d.content) || []);
    for (const x of ds) {
      if (!x || !x.symbol) continue;
      const cu = S.bang.get(x.symbol) || {};
      S.bang.set(x.symbol, {...cu, ...Object.fromEntries(Object.entries(x).filter(([, v]) => v !== null && v !== undefined))});
    }
    S.doi = true;
    if (!S.ws) moWs();
    hen(rest, S.ws_ok ? 30000 : data.hoi_lai_ms);         // có luồng đẩy: REST chỉ để làm tươi trường tĩnh
  };

  // 2) WebSocket stock-stream: đồng bộ lược đồ Avro, đăng ký stockInfo cho các mã trong bảng, ghép từng thay đổi.
  const moWs = () => {
    let w; try { w = new WebSocket(data.goc_ws); } catch (e) { return; }
    S.ws = w; w.binaryType = 'arraybuffer';
    let luoc = null, ten = {};
    const dangKy = () => {
      if (S.dang_ky || !S.bang.size) return;
      S.dang_ky = true;
      w.send(JSON.stringify({type: 'sub', channel: 'stockInfo', listId: [...S.bang.keys()]}));
    };
    w.onopen = () => {
      w.send(JSON.stringify({action: 'auth', data: data.token}));     // máy chủ bỏ qua nếu không cần
      w.send(JSON.stringify({type: 'sync', data: ''}));
    };
    w.onmessage = async ev => {
      if (!con() || typeof ev.data === 'string') return;
      const u = new Uint8Array(ev.data);
      if (!u.length) return;
      if (u[0] === 101) {
        if (u.length > 2 && !luoc) {
          const nen = Uint8Array.from(atob(new TextDecoder().decode(u.subarray(1))), ch => ch.charCodeAt(0));
          const chu = await new Response(new Blob([nen]).stream().pipeThrough(new DecompressionStream('deflate'))).text();
          luoc = JSON.parse(chu); Object.values(luoc).forEach(x => dangKyTen(x, ten));
          const h = await crypto.subtle.digest('SHA-1', u.slice(1));
          w.send(JSON.stringify({type: 'sync', data: Array.from(new Uint8Array(h)).map(x => x.toString(16).padStart(2, '0')).join('')}));
        } else if (luoc) dangKy();
        return;
      }
      if (u[0] !== 3 || !luoc || !luoc['3']) return;                // chỉ dùng stockInfo
      let m; try { m = giaiAvro(u.subarray(1), luoc['3'], ten); } catch (e) { return; }
      const cu = m && S.bang.get(m.symbol);
      if (!cu) return;
      for (const k in m) if (m[k] !== null && m[k] !== undefined) cu[k] = m[k];
      S.doi = true; S.ws_ok = true; S.lui = 1000;
    };
    w.onclose = () => {
      if (S.ws === w) { S.ws = null; S.dang_ky = false; S.ws_ok = false; }
      if (con()) { hen(moWs, S.lui); S.lui = Math.min(S.lui * 2, 30000); }
    };
  };

  // 3) Gửi bảng đã ghép lên giao diện theo nhịp vẽ bảng giá (dạng cột + hàng cho gọn).
  S.nhip = setInterval(() => {
    if (!g.isConnected) { dung(g); return; }
    if (!S.doi || !con()) return;
    S.doi = false;
    gui({trang_thai: 'ok', luc: Date.now(), ws: S.ws_ok, cot: data.truong,
         hang: [...S.bang.values()].map(x => data.truong.map(k => (k in x ? x[k] : null)))});
  }, data.nhip_ms);
  rest();
}
"""


@st.cache_resource(show_spinner=False)
def _thanh_phan(js: str):      # JS là tham số: khóa đệm đổi khi mã JS đổi (cập nhật mã không cần khởi động lại)
    return st.components.v2.component("neo_trinh_duyet_kl", html="", js=js)


def luu_token(token: str, giay: float) -> None:
    st.session_state[KHOA_TT] = {"token": token, "het": time.time() + float(giay)}
    st.session_state.pop(KHOA_KQ, None)


def xoa() -> None:
    for k in (KHOA_TT, KHOA_KQ, "_neo_td", "neo_luong"):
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
    _thanh_phan(JS)(data={"token": tk, "pham_vi": pham_vi, "goc": API_BASE_URL, "goc_ws": WS_MARKET_URL,
                        "truong": TRUONG, "nhip_ms": NHIP_MS[pham_vi], "hoi_lai_ms": HOI_LAI_MS[pham_vi],
                        "device": os.getenv("NEO_DEVICE_ID", "neo-du-an"),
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
    st.session_state["neo_luong"] = bool(kq.get("ws"))
    cot = kq.get("cot") or []
    d = bang_tu_neo([dict(zip(cot, h)) for h in kq.get("hang") or []])
    return d if len(d) else None


def nhan_nguon() -> str:
    """Chú thích cạnh tiêu đề bảng giá khi đang dùng NEO."""
    return "· Nguồn: NEO API" + (" (luồng trực tiếp)" if st.session_state.get("neo_luong") else "")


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
