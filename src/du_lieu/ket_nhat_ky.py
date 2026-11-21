"""
KÉT NHẬT KÝ: lưu nhật ký luyện tập của từng tài khoản NEO lên GitHub, MÃ HÓA, để không mất khi máy chủ khởi động lại
và dùng chung giữa máy cá nhân và bản chạy trên mạng.

- Chỉ bật khi có cả NHAT_KY_KHOA (chìa bí mật ngẫu nhiên) và GITHUB_TOKEN, trong Secrets của Streamlit hoặc .env.
- Mỗi tài khoản một két: tên tệp và khóa mã hóa đều suy ra từ chìa bí mật + mã băm tài khoản (HMAC-SHA256), nên nhìn
  tên tệp không đoán ra tài khoản, và không có chìa thì không đọc được nội dung (Fernet: AES-128-CBC + HMAC).
- Ứng dụng chỉ mở két của tài khoản vừa đăng nhập thành công: tài khoản A không mở được két của B.
- Không lưu tên đăng nhập, mật khẩu. Tài khoản khách không có két.
- Két nằm ở nhánh riêng (NHANH) của kho: không lẫn vào mã nguồn, không làm ứng dụng trên mạng tự cập nhật lại.
- Hai nơi cùng sửa: bản mới hơn thắng (so giờ mã hóa của két với giờ sửa nhật ký trên máy).
"""

import base64
import hashlib
import hmac
import json
import lzma
import os
import sqlite3
import tempfile
import threading
from pathlib import Path

from src import cau_hinh as CH

NHANH = "ket-nhat-ky"
_KHOA_TEP: dict[str, threading.Lock] = {}


def bat() -> bool:
    return bool(os.getenv("NHAT_KY_KHOA", "").strip() and os.getenv("GITHUB_TOKEN", "").strip())


def _hm(nhan: str, ma: str) -> bytes:
    return hmac.new(os.environ["NHAT_KY_KHOA"].strip().encode(), f"{nhan}|{ma}".encode(), hashlib.sha256).digest()


def ten_ket(ma: str) -> str:
    return f"ket/{_hm('ten', ma).hex()[:32]}.bin"


def _fernet(ma: str):
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(_hm("khoa", ma)))


def _gh(phuong_thuc: str, duong: str, tho: bool = False, **kw):
    import requests
    from src.du_lieu.goi_du_lieu import KHO_GITHUB
    h = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN'].strip()}",
         "Accept": "application/vnd.github.raw" if tho else "application/vnd.github+json"}
    return requests.request(phuong_thuc, f"https://api.github.com/repos/{KHO_GITHUB}/{duong}", headers=h, timeout=120,
                            **kw)


def _dam_bao_nhanh() -> None:
    if _gh("GET", f"git/ref/heads/{NHANH}").status_code == 200:
        return
    r = _gh("GET", "git/ref/heads/main")
    r.raise_for_status()
    _gh("POST", "git/refs", json={"ref": f"refs/heads/{NHANH}", "sha": r.json()["object"]["sha"]}).raise_for_status()


def _dau(p: Path) -> Path:
    return p.with_name(p.name + ".ket.json")


def _doc_dau(p: Path) -> dict:
    try:
        return json.loads(_dau(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _luc(p: Path) -> float:
    """Lần sửa cuối của nhật ký (chế độ WAL: thay đổi nằm ở tệp -wal tới khi gộp vào tệp chính)."""
    return max((q.stat().st_mtime for q in (p, Path(str(p) + "-wal")) if q.exists()), default=0.0)


def _ghi_dau(p: Path, sha: str) -> None:
    _dau(p).write_text(json.dumps({"sha": sha, "mtime": _luc(p)}), encoding="utf-8")


def _day_len(ma: str, p: Path, sha_cu: str | None) -> None:
    with tempfile.TemporaryDirectory() as td:
        tam = Path(td) / "nk.sqlite"
        a, b = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True), sqlite3.connect(tam)
        try:
            a.backup(b)
        finally:
            a.close()
            b.close()
        ket = _fernet(ma).encrypt(lzma.compress(tam.read_bytes()))
    _dam_bao_nhanh()
    r = _gh("PUT", f"contents/{ten_ket(ma)}",
            json={"message": "Cập nhật két nhật ký", "branch": NHANH, "content": base64.b64encode(ket).decode(),
                  **({"sha": sha_cu} if sha_cu else {})})
    r.raise_for_status()
    _ghi_dau(p, r.json()["content"]["sha"])


def _tai_ve(ma: str, p: Path, ket: bytes, sha: str) -> None:
    du_lieu = lzma.decompress(_fernet(ma).decrypt(ket))
    p.parent.mkdir(parents=True, exist_ok=True)
    tam = p.with_name(p.name + ".dang_tai")
    tam.write_bytes(du_lieu)
    for duoi in ("-wal", "-shm"):
        Path(str(p) + duoi).unlink(missing_ok=True)
    tam.replace(p)
    _ghi_dau(p, sha)


def dong_bo(ma: str, p: Path, truoc_khi_thay=None, chi_day: bool = False) -> str:
    """Đồng bộ nhật ký `p` của tài khoản `ma` với két. Trả 'tai_ve' | 'day_len' | 'giu' | 'tat'.
    `truoc_khi_thay()`: gọi trước khi ghi đè `p` (đóng kết nối đang mở tới nhật ký). `chi_day`: không bao giờ ghi đè
    `p` (việc nền khi nhật ký có thể đang mở; két mới hơn thì để lần đăng nhập sau tải về)."""
    if not bat():
        return "tat"
    with _KHOA_TEP.setdefault(str(p), threading.Lock()):
        dau = _doc_dau(p)
        co = p.exists()
        r = _gh("GET", f"contents/{ten_ket(ma)}", params={"ref": NHANH})
        if r.status_code == 404:
            if not co:
                return "giu"
            _day_len(ma, p, None)
            return "day_len"
        r.raise_for_status()
        sha = r.json()["sha"]
        if dau.get("sha") == sha:              # két không đổi từ lần đồng bộ trước: chỉ đẩy nếu máy này có sửa
            if co and _luc(p) > dau.get("mtime", 0) + 1:
                _day_len(ma, p, sha)
                return "day_len"
            return "giu"
        t = _gh("GET", f"contents/{ten_ket(ma)}", tho=True, params={"ref": NHANH})
        t.raise_for_status()
        ket = t.content
        if co and _luc(p) > _fernet(ma).extract_timestamp(ket) and _luc(p) > dau.get("mtime", 0) + 1:
            _day_len(ma, p, sha)              # máy này sửa sau két: bản trên máy mới hơn
            return "day_len"
        if chi_day:
            return "giu"
        if truoc_khi_thay:
            truoc_khi_thay()
        _tai_ve(ma, p, ket, sha)
        return "tai_ve"


def quet_va_day(goc: Path | None = None, bao=print) -> None:
    """Đẩy két của mọi nhật ký tài khoản (không phải khách) vừa có thay đổi trên máy này."""
    if not bat():
        return
    goc = goc or CH.data_dir() / "nguoi_dung"
    for p in goc.glob("*/nhat_ky.sqlite"):
        if p.parent.name == "_khach":
            continue
        dau = _doc_dau(p)
        if dau and _luc(p) <= dau.get("mtime", 0) + 1:
            continue
        try:
            dong_bo(p.parent.name, p, chi_day=True)
        except Exception as e:  # noqa: BLE001
            bao(f"Két nhật ký: chưa lưu được ({type(e).__name__}), sẽ thử lại")
