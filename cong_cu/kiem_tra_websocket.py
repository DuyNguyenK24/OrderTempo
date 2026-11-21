"""
CHẨN ĐOÁN WEBSOCKET dữ liệu thị trường (stock-stream) của NEO API.

Cách dùng (tại thư mục dự án, cần file .env có tài khoản và máy dùng IP đã đăng ký):
    py cong_cu/kiem_tra_websocket.py                 thử 3 cách, mỗi cách 20 giây
    py cong_cu/kiem_tra_websocket.py --giay 40       chờ lâu hơn (nên chạy trong giờ giao dịch)
    py cong_cu/kiem_tra_websocket.py --ma VCB FPT    chọn mã đăng ký

Ba cách được thử:
  1. Đồng bộ lược đồ Avro, KHÔNG gửi tin auth  (giao thức của thư viện chính thức NeoInvestSDK)
  2. Gửi tin auth rồi đồng bộ lược đồ Avro
  3. Chỉ gửi tin auth theo tài liệu mục 6.1   (cách cũ của dự án, máy chủ im lặng)

Chỉ ĐỌC dữ liệu thị trường. Không in token/mật khẩu ra màn hình hay báo cáo.
Kết quả ghi vào ket_qua_kiem_thu/websocket_<thời gian>.md
"""

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))  # chạy được bằng: py cong_cu/<tên>.py

import argparse
import asyncio
import base64
import hashlib
import json
import sys
import time
import zlib
from datetime import datetime
from pathlib import Path

import httpx
from websockets.asyncio.client import connect

from src.ket_noi.neo.auth import TokenManager
from src.ket_noi.neo.config import AUTH_URL, ROOT, VN_TZ, WS_MARKET_URL, load_settings
from src.ket_noi.neo.stream import SCHEMA_CHANNEL, SCHEMA_ID_SYNC, AvroDecoder


def _xem(raw) -> str:
    if isinstance(raw, bytes):
        return f"nhị phân {len(raw)} byte, byte đầu={raw[0] if raw else '-'}, đầu khung={raw[:12].hex()}"
    return f"chữ: {raw[:200]}"


async def thu(cach: int, token_fn, ma: list[str], giay: float) -> dict:
    kq = {"cach": cach, "bat_tay": None, "khung_chu": 0, "khung_nhi_phan": 0, "luoc_do": [], "mau": [],
          "kenh": {}, "loi": None, "tin_dau": [], "mau_kenh": {}, "truong": {}}
    try:
        ws = await connect(WS_MARKET_URL, open_timeout=10, max_size=None, ping_interval=20)
    except Exception as e:  # noqa: BLE001
        kq["loi"] = f"không kết nối được: {type(e).__name__}: {e}"
        return kq
    kq["bat_tay"] = ws.response.status_code if ws.response is not None else None
    dec = AvroDecoder()
    payload = None
    try:
        if cach in (2, 3):
            await ws.send(json.dumps({"action": "auth", "data": await token_fn()}))
        if cach in (1, 2):
            await ws.send(json.dumps({"type": "sync", "data": ""}))
        da_dang_ky = False
        het = time.monotonic() + giay
        while time.monotonic() < het:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=max(0.1, het - time.monotonic()))
            except asyncio.TimeoutError:
                break
            if len(kq["tin_dau"]) < 4:
                kq["tin_dau"].append(_xem(raw))
            if isinstance(raw, str):
                kq["khung_chu"] += 1
                try:
                    m = json.loads(raw)
                except ValueError:
                    continue
                if cach == 3 and isinstance(m, dict) and m.get("type") == "auth" and m.get("status") == "success" \
                        and not da_dang_ky:
                    for kenh, ids in (("stockInfo", ma), ("marketInfo", ["VNINDEX", "VN30"])):
                        await ws.send(json.dumps({"type": "sub", "channel": kenh, "listId": ids}))
                    da_dang_ky = True
                continue
            kq["khung_nhi_phan"] += 1
            if raw and raw[0] == SCHEMA_ID_SYNC:
                body = raw[1:]
                if body != b"\x00":
                    payload = body
                    dec.load(body)
                    kq["luoc_do"] = sorted(dec.schemas)
                    for sid_, ten_ in SCHEMA_CHANNEL.items():
                        sch = dec.schemas.get(sid_)
                        if isinstance(sch, dict) and sch.get("fields"):
                            kq["truong"][ten_] = [f["name"] for f in sch["fields"]]
                    await ws.send(json.dumps({"type": "sync", "data": hashlib.sha1(body).hexdigest()}))
                if dec.schemas and not da_dang_ky:
                    for kenh, ids in (("stockInfo", ma), ("marketInfo", ["VNINDEX", "VN30"]),
                                      ("marketSession", ["HOSE"])):
                        await ws.send(json.dumps({"type": "sub", "channel": kenh, "listId": ids}))
                    da_dang_ky = True
                continue
            try:
                sid, rec = dec.decode(raw)
            except Exception as e:  # noqa: BLE001
                kq["loi"] = f"giải mã Avro lỗi: {e}"
                continue
            kenh = SCHEMA_CHANNEL.get(sid, f"lược đồ {sid}")
            kq["kenh"][kenh] = kq["kenh"].get(kenh, 0) + 1
            if rec and kenh not in kq["mau_kenh"]:          # mỗi kênh giữ một bản ghi mẫu đầy đủ
                kq["mau_kenh"][kenh] = {k: v for k, v in rec.items() if v is not None}
    except Exception as e:  # noqa: BLE001
        kq["loi"] = f"{type(e).__name__}: {e}"
    finally:
        await ws.close()
    kq["co_luoc_do"] = payload is not None or bool(dec.schemas)
    return kq


async def main_async(giay: float, ma: list[str]) -> list[dict]:
    s = load_settings()
    async with httpx.AsyncClient(timeout=15) as http:
        tm = TokenManager(s.username, s.password, http, AUTH_URL)
        await tm.get_token()
        out = []
        for cach in (1, 2, 3):
            print(f"Đang thử cách {cach} trong {giay:.0f} giây...", flush=True)
            out.append(await thu(cach, tm.get_token, ma, giay))
        return out


TEN = {1: "Đồng bộ lược đồ Avro, không gửi auth (như thư viện NeoInvestSDK)",
       2: "Gửi auth rồi đồng bộ lược đồ Avro",
       3: "Chỉ gửi auth theo tài liệu mục 6.1"}


def main() -> None:
    p = argparse.ArgumentParser(description="Chẩn đoán WebSocket stock-stream của NEO API (chỉ đọc)")
    p.add_argument("--giay", type=float, default=20, help="Số giây chờ mỗi cách (mặc định 20)")
    p.add_argument("--ma", nargs="+", default=["VCB", "FPT", "HPG"], help="Mã đăng ký stockInfo")
    a = p.parse_args()
    ds = asyncio.run(main_async(a.giay, a.ma))
    now = datetime.now(VN_TZ)
    dong = [f"# Chẩn đoán WebSocket stock-stream · {now:%d/%m/%Y %H:%M:%S}", "",
            f"Địa chỉ: `{WS_MARKET_URL}` · mã đăng ký: {', '.join(a.ma)} · chờ {a.giay:.0f} giây mỗi cách", ""]
    for k in ds:
        ok = bool(k["kenh"]) or k["co_luoc_do"]
        dong.append(f"## Cách {k['cach']}: {TEN[k['cach']]} → {'CÓ PHẢN HỒI' if ok else 'KHÔNG'}")
        dong.append(f"- Bắt tay HTTP: {k['bat_tay']} · khung chữ: {k['khung_chu']} · khung nhị phân: {k['khung_nhi_phan']}")
        if k["luoc_do"]:
            dong.append(f"- Nhận lược đồ Avro: id {k['luoc_do']}")
        if k["kenh"]:
            dong.append(f"- Dữ liệu theo kênh: {k['kenh']}")
        for kenh, m in k["mau_kenh"].items():
            dong.append(f"- Mẫu {kenh}: `{json.dumps(m, ensure_ascii=False, default=str)[:900]}`")
        if k["cach"] == 1:
            for kenh, ds in k["truong"].items():
                dong.append(f"- Trường của lược đồ {kenh}: {', '.join(ds)}")
        for t in k["tin_dau"]:
            dong.append(f"- Tin đầu: `{t}`")
        if k["loi"]:
            dong.append(f"- Lỗi: {k['loi']}")
        dong.append("")
    dong.append("Ghi chú: ngoài giờ giao dịch máy chủ có thể không đẩy dữ liệu; nhận được lược đồ Avro đã chứng tỏ "
                "giao thức đúng. Chạy lại trong giờ giao dịch để thấy dữ liệu.")
    thu_muc = ROOT / "ket_qua_kiem_thu"
    thu_muc.mkdir(exist_ok=True)
    f = thu_muc / f"websocket_{now:%Y%m%d_%H%M}.md"
    f.write_text("\n".join(dong), encoding="utf-8")
    print("\n".join(dong))
    print(f"\nĐã ghi: {f}")


if __name__ == "__main__":
    sys.exit(main())
