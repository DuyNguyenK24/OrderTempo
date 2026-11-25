"""
GÓI DỮ LIỆU ĐÃ GHI đi kèm kho mã (thư mục du_lieu_goc/).

Bản chạy trên mạng (Streamlit Community Cloud) khởi động với ổ đĩa trống mỗi lần máy chủ thức dậy. Thay vì tải lại
một năm lịch sử từ SSI (khoảng 30 phút), ứng dụng mở gói này trong khoảng một phút rồi chỉ tải thêm các phiên mới hơn
gói. Gói còn mang các phiên sổ lệnh thật đã ghi bằng NEO API: máy chủ trên mạng không tự ghi được NEO vì IP chưa đăng
ký với VPBankS.

Gói chỉ gồm dữ liệu thị trường: file ngày (YYYY-MM-DD.sqlite), lịch sử SSI, tổng hợp phiên + kiểm chứng, mô hình.
KHÔNG gồm nhật ký luyện tập (data/nguoi_dung), .env, log. Mỗi tệp nén xz riêng, dưới giới hạn 100 MB/tệp của GitHub.

Tự lưu phiên mới (`len_github`): có GITHUB_TOKEN (Secrets của Streamlit hoặc .env) thì mỗi phiên bộ ghi ghi xong được
nén và đẩy thẳng vào du_lieu_goc/ trên GitHub, kèm cập nhật danh_muc.json; lần khởi động sau tự có phiên đó.
"""

import base64
import json
import lzma
import os
import shutil
import sqlite3
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

from src import cau_hinh as CH

GOI = CH.ROOT / "du_lieu_goc"
DANH_MUC = "danh_muc.json"
TOI_DA = 95 * 2 ** 20          # GitHub từ chối tệp trên 100 MB


def cac_tep(nguon: Path) -> list[Path]:
    """Các tệp dữ liệu thị trường sẽ đóng gói (không lấy nhật ký người dùng, log, bộ đệm phiên SSI)."""
    return sorted(nguon.glob("????-??-??.sqlite")) + [p for p in (nguon / "ssi_lich_su.sqlite",
                                                                   nguon / "tong_hop.sqlite") if p.exists()]


def _nen(viec: tuple[Path, Path]) -> dict:
    """Chép nhất quán (gồm cả phần còn trong -wal) bằng sqlite backup rồi nén xz."""
    src, dich = viec
    with tempfile.TemporaryDirectory() as td:
        tam = Path(td) / src.name
        a, b = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True), sqlite3.connect(tam)
        try:
            a.backup(b)
            b.execute("PRAGMA journal_mode=DELETE")      # tệp mở ra không cần -wal đi kèm
        finally:
            a.close()
            b.close()
        co = tam.stat().st_size
        ra = dich / f"{src.name}.xz"
        with open(tam, "rb") as f, lzma.open(ra, "wb", preset=6) as g:
            shutil.copyfileobj(f, g, 4 << 20)
    if ra.stat().st_size > TOI_DA:
        raise SystemExit(f"{ra.name} nén xong vẫn {ra.stat().st_size / 2 ** 20:.0f} MB > 95 MB (giới hạn GitHub)")
    return {"ten": src.name, "goi": ra.name, "co": co}


def dong_goi(nguon: Path, dich: Path = GOI, bao=print) -> dict:
    from multiprocessing import Pool
    dich.mkdir(parents=True, exist_ok=True)
    for p in dich.glob("*.xz"):
        p.unlink()
    tep = cac_tep(nguon)
    with Pool(max(1, min(len(tep), os.cpu_count() or 1))) as pool:
        ds = []
        for t in pool.imap(_nen, [(p, dich) for p in tep]):
            ds.append(t)
            bao(f"Đóng gói: {t['ten']} ({t['co'] / 2 ** 20:.0f} MB -> {(dich / t['goi']).stat().st_size / 2 ** 20:.1f} MB)")
    if (nguon / "mo_hinh").is_dir():
        with tarfile.open(dich / "mo_hinh.tar.xz", "w:xz") as tf:
            tf.add(nguon / "mo_hinh", arcname="mo_hinh")
        ds.append({"ten": "mo_hinh", "goi": "mo_hinh.tar.xz", "thu_muc": True})
    dm = {"tao_luc": datetime.now(CH.VN_TZ).isoformat(timespec="seconds"), "tep": ds}
    (dich / DANH_MUC).write_text(json.dumps(dm, ensure_ascii=False, indent=1), encoding="utf-8")
    return dm


def can_mo(goi: Path = GOI, dich: Path | None = None) -> list[dict]:
    """Các tệp trong gói mà thư mục dữ liệu còn thiếu (rỗng: không có gói, hoặc đã mở đủ)."""
    dich = dich or CH.data_dir()
    try:
        dm = json.loads((goi / DANH_MUC).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [t for t in dm.get("tep", []) if not (dich / t["ten"]).exists() and (goi / t["goi"]).exists()]


def mo_goi(goi: Path = GOI, dich: Path | None = None, bao=print) -> int:
    """Giải nén các tệp còn thiếu vào thư mục dữ liệu. Mỗi tệp giải nén ra tên tạm rồi mới đổi tên, nên dừng giữa
    chừng không để lại tệp dở (lần sau mở lại đúng tệp đó)."""
    dich = dich or CH.data_dir()
    dich.mkdir(parents=True, exist_ok=True)
    con = can_mo(goi, dich)
    for i, t in enumerate(con, 1):
        tam = dich / f".{t['ten']}.dang_mo"
        if t.get("thu_muc"):
            shutil.rmtree(tam, ignore_errors=True)
            with tarfile.open(goi / t["goi"], "r:xz") as tf:
                tf.extractall(tam, filter="data")
            (tam / t["ten"]).replace(dich / t["ten"])
            shutil.rmtree(tam, ignore_errors=True)
        else:
            with lzma.open(goi / t["goi"]) as f, open(tam, "wb") as g:
                shutil.copyfileobj(f, g, 4 << 20)
            tam.replace(dich / t["ten"])
        bao(f"Mở gói: {i}/{len(con)} tệp ({t['ten']})")
    return len(con)


KHO_GITHUB = os.getenv("GITHUB_REPO", "DuyNguyenK24/OrderTempo")


def _gh(phuong_thuc: str, duong: str, token: str, **kw):
    import requests
    return requests.request(phuong_thuc, f"https://api.github.com/repos/{KHO_GITHUB}/contents/{duong}",
                            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                            timeout=300, **kw)


def phien_chua_luu(dich: Path | None = None, goi: Path = GOI) -> list[Path]:
    """Phiên bộ ghi đã ghi xong (ngày đã qua, hoặc hôm nay sau 15:05 và bộ ghi đã dừng) mà gói chưa có."""
    from src.thu_thap import khoa as K
    dich = dich or CH.data_dir()
    try:
        co = {t["ten"] for t in json.loads((goi / DANH_MUC).read_text(encoding="utf-8")).get("tep", [])}
    except (OSError, ValueError):
        co = set()
    now = datetime.now(CH.VN_TZ)
    xong_hom_nay = now.strftime("%H:%M") >= "15:05" and not K.dang_chay(dich, "thu_thap")
    return [p for p in sorted(dich.glob("????-??-??.sqlite")) if p.name not in co
            and CH.la_ngay_giao_dich(datetime.fromisoformat(p.stem).date())
            and (p.stem < now.date().isoformat() or (p.stem == now.date().isoformat() and xong_hom_nay))]


def len_github(bao=print, dich: Path | None = None) -> list[str]:
    """Nén và đẩy các phiên chưa lưu lên du_lieu_goc/ của kho GitHub; trả tên các tệp đã đẩy. Không có GITHUB_TOKEN:
    không làm gì. Danh mục lấy từ GitHub (không phải bản trên máy) nên chạy lại nhiều lần không đẩy trùng."""
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not token:
        return []
    r = _gh("GET", f"du_lieu_goc/{DANH_MUC}", token)
    r.raise_for_status()
    j = r.json()
    dm, sha_dm = json.loads(base64.b64decode(j["content"])), j["sha"]
    tren_kho = {t["ten"] for t in dm["tep"]}
    da_day = []
    for p in phien_chua_luu(dich, goi=Path("/khong_co")):
        if p.name in tren_kho:
            continue
        with tempfile.TemporaryDirectory() as td:
            t = _nen((p, Path(td)))
            noi = base64.b64encode((Path(td) / t["goi"]).read_bytes()).decode()
        cu = _gh("GET", f"du_lieu_goc/{t['goi']}", token)          # tệp nén có sẵn (lần trước đẩy dở): cần sha để ghi đè
        r = _gh("PUT", f"du_lieu_goc/{t['goi']}", token,
                json={"message": f"Phiên {p.stem} do máy chủ tự ghi", "content": noi,
                      **({"sha": cu.json()["sha"]} if cu.status_code == 200 else {})})
        r.raise_for_status()
        dm["tep"] = sorted([x for x in dm["tep"] if x["ten"] != t["ten"]] + [t],
                           key=lambda x: (not x["ten"][:4].isdigit(), x["ten"]))
        da_day.append(t["ten"])
        bao(f"Đã lưu lên GitHub: {t['goi']} ({len(noi) * 3 // 4 / 2 ** 20:.1f} MB)")
    if da_day:
        r = _gh("PUT", f"du_lieu_goc/{DANH_MUC}", token,
                json={"message": f"Danh mục gói: thêm {', '.join(x[:10] for x in da_day)}", "sha": sha_dm,
                      "content": base64.b64encode(json.dumps(dm, ensure_ascii=False, indent=1).encode()).decode()})
        r.raise_for_status()
    return da_day
