"""
TỰ LẤY DỮ LIỆU KHI MỞ GIAO DIỆN — không cần chạy tay trước.

Giao diện không tự gọi API (giữ nguyên kiến trúc: mỗi file dữ liệu chỉ một tiến trình ghi). Thay vào đó, khi mở trang nó
khởi động đúng tiến trình ghi dữ liệu ở chế độ nền, nếu cần và nếu chưa có tiến trình nào đang chạy:

  - Lịch sử SSI cũ hơn phiên giao dịch gần nhất đã kết thúc -> chạy cong_cu/tai_lich_su.py (nến phút HÔM NAY trước,
    rồi mới bù phần lịch sử còn thiếu).
  - Đang trong phiên (09:00–15:05) -> cứ 5 phút lấy lại nến 1 phút hôm nay từ SSI (tai_lich_su.py --hom-nay), nên mở
    giao diện lúc nào cũng thấy diễn biến từ 09:00, kể cả khi bộ thu thập NEO bật muộn.
  - Đang trong giờ thu thập (08:55–15:05 ngày giao dịch), bộ thu thập chưa chạy -> chạy thu_thap.py: có tài khoản NEO
    thì ghi từ NEO, không có (hoặc NEO từ chối) thì ghi trực tiếp từ SSI. Không cần ai đăng nhập: bảng giá luôn trực
    tiếp miễn là .env có khóa SSI hoặc tài khoản NEO. (Máy có lịch Windows 08:45 thì lịch vẫn là cách chính.)

Không bao giờ chạy với thư mục dữ liệu GIẢ LẬP. Nhật ký tiến trình nền: logs/tu_dong_*.log.
"""

import os
import shutil
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from datetime import time as gio

import streamlit as st

from src import cau_hinh as CH
from src.du_lieu import lich_su as LS
from src.ket_noi.ssi.config import load_ssi_settings
from src.thu_thap import khoa as K


def ngay_can_co(now: datetime) -> date:
    """Phiên gần nhất mà SSI đã có số liệu cuối ngày (sau 15:10 thì tính cả hôm nay)."""
    d = now.date() if now.time() >= gio(15, 10) else now.date() - timedelta(days=1)
    while not CH.la_ngay_giao_dich(d):
        d -= timedelta(days=1)
    return d


def _gia_lap() -> bool:
    return (CH.data_dir() / "DU_LIEU_GIA_LAP.txt").exists() or (LS.co_lich_su() and LS.la_gia_lap())


def _co_neo() -> bool:
    try:
        from dotenv import dotenv_values
        v = dotenv_values(CH.ROOT / ".env")
    except Exception:  # noqa: BLE001
        v = {}
    return bool((v.get("NEO_USERNAME") or os.getenv("NEO_USERNAME")) and (v.get("NEO_PASSWORD") or os.getenv("NEO_PASSWORD")))


@st.cache_resource(show_spinner=False)
def _lan_thu() -> dict:
    return {}


def _chay_nen(ten: str, lenh: list[str]) -> None:
    log = CH.ROOT / "logs"
    log.mkdir(exist_ok=True)
    with open(log / f"tu_dong_{ten}.log", "a", encoding="utf-8") as f:
        f.write(f"\n--- {datetime.now(CH.VN_TZ):%Y-%m-%d %H:%M:%S} giao diện khởi động {ten} ---\n")
        f.flush()
        # máy chủ trên mạng chỉ có ít CPU: việc nền nhường cho giao diện (lệnh nice; Windows không có, chạy như cũ)
        nice = ["nice", "-n", "10"] if shutil.which("nice") else []
        _lan_thu()[ten] = (time.time(), subprocess.Popen([*nice, sys.executable, *lenh], cwd=str(CH.ROOT), stdout=f,
                                                         stderr=subprocess.STDOUT))


_DA_BAO: set = set()


def _bao_viec_nen() -> None:
    """Việc nền vừa kết thúc: in mã thoát + cuối nhật ký ra log máy chủ (bản chạy trên mạng chỉ xem được log này,
    không mở được thư mục logs/). Nhật ký việc nền đã che thông tin nhạy cảm (K10)."""
    for ten, (_t, p) in list(_lan_thu().items()):
        rc = p.poll()
        if rc is None or id(p) in _DA_BAO:
            continue
        _DA_BAO.add(id(p))
        try:
            cuoi = (CH.ROOT / "logs" / f"tu_dong_{ten}.log").read_text(encoding="utf-8", errors="replace").splitlines()[-6:]
        except OSError:
            cuoi = []
        trong = shutil.disk_usage(CH.ROOT).free / 2 ** 30
        print(f"[OrderTempo] việc nền {ten} kết thúc, mã {rc}, ổ đĩa trống {trong:.1f} GB", *cuoi, sep="\n  ",
              file=sys.stderr, flush=True)


def _vua_thu(ten: str, phut: float = 10) -> bool:
    x = _lan_thu().get(ten)
    return bool(x) and (x[1].poll() is None or time.time() - x[0] < phut * 60)


def _can_cuoi_ngay(now: datetime) -> bool:
    """Còn phải hỏi SSI số cuối ngày hôm nay: chưa đủ tổng hợp từng mã hoặc chưa có tổng hợp chỉ số. Thôi sau 19:00
    (SSI có ngày công bố muộn hoặc không trả tự doanh; trang sẽ ghi "chưa có" thay vì hỏi mãi)."""
    ngay = now.date().isoformat()
    return now.time() < gio(19, 0) and not (LS.nn_du(ngay) and LS.co_chi_so_ngay(ngay, can_tu_doanh=True))


def khoi_dong() -> None:
    """Gọi mỗi lần chạy app.py; chỉ khởi động tiến trình khi thật sự cần (và không lặp lại trong 10 phút)."""
    if _gia_lap():
        return
    _bao_viec_nen()
    if cho_mo_goi():
        if not K.dang_chay(CH.data_dir(), "mo_goi", 120) and not _vua_thu("mo_goi", 5):
            _chay_nen("mo_goi", [str(CH.ROOT / "cong_cu" / "goi_du_lieu.py"), "--mo"])
        return          # mở xong gói dữ liệu đã ghi rồi mới tải phần SSI mới hơn gói
    now = datetime.now(CH.VN_TZ)
    thu = CH.data_dir()
    trong_gio = CH.la_ngay_giao_dich(now.date()) and gio(8, 55) <= now.time() < gio(15, 5)
    sau_phien = CH.la_ngay_giao_dich(now.date()) and now.time() >= gio(15, 0)
    from src.thu_thap.tai_lich_su import phien_da_xong
    ngx = phien_da_xong(now)        # phiên gần nhất đã kết thúc (mở máy ngoài giờ, cuối tuần: phiên vừa rồi)
    can_cn = _can_cuoi_ngay(now) if sau_phien else \
        not (LS.nn_du(ngx.isoformat()) and LS.co_chi_so_ngay(ngx.isoformat(), can_tu_doanh=True))
    if load_ssi_settings().co_khoa and LS.co_lich_su() and LS.ngay_moi_nhat() is not None and can_cn \
            and not K.dang_chay(thu, "ssi_cuoi_ngay", 120) and not _vua_thu("ssi_cuoi_ngay", 3 if sau_phien else 10):
        # hết phiên (hoặc mở máy sau đó): lấy ngay khối ngoại, tự doanh, thỏa thuận của phiên vừa xong
        _chay_nen("ssi_cuoi_ngay", [str(CH.ROOT / "cong_cu" / "tai_lich_su.py"), "--cuoi-ngay"])
    pc = LS.phut_cuoi("VNINDEX", ngx.isoformat()) if LS.co_lich_su() else None
    if load_ssi_settings().co_khoa and LS.co_lich_su() and not trong_gio and (pc is None or pc < "14:29") \
            and not K.dang_chay(thu, "ssi_hom_nay", 300) and not _vua_thu("ssi_hom_nay", 10):
        # bộ ghi tắt giữa phiên rồi mở lại ngoài giờ: bù nến 1 phút của phiên vừa rồi (biểu đồ, bảng giá)
        _chay_nen("ssi_hom_nay", [str(CH.ROOT / "cong_cu" / "tai_lich_su.py"), "--hom-nay"])
    if load_ssi_settings().co_khoa and LS.co_lich_su() and not LS.co_ro_vn30() and not _vua_thu("ssi_ro_vn30"):
        _chay_nen("ssi_ro_vn30", [str(CH.ROOT / "cong_cu" / "tai_lich_su.py"), "--ro-vn30"])
    if load_ssi_settings().co_khoa and not K.dang_chay(thu, "tai_lich_su", 300) and not _vua_thu("tai_lich_su"):
        moi = LS.ngay_moi_nhat()
        if moi is None or moi < ngay_can_co(now):
            _chay_nen("tai_lich_su", [str(CH.ROOT / "cong_cu" / "tai_lich_su.py")])
        elif trong_gio and now.time() >= gio(9, 0) and not K.dang_chay(thu, "ssi_hom_nay", 300) \
                and not _vua_thu("ssi_hom_nay", 5):
            _chay_nen("ssi_hom_nay", [str(CH.ROOT / "cong_cu" / "tai_lich_su.py"), "--hom-nay"])
    if trong_gio and (_co_neo() or load_ssi_settings().co_khoa) and not K.dang_chay(thu, "thu_thap") \
            and not _vua_thu("thu_thap"):
        _chay_nen("thu_thap", [str(CH.ROOT / "thu_thap.py")])
    if not trong_gio and not _vua_thu("phan_tich", 60):
        co = _can_phan_tich(str(thu))
        if _may_chu_mien_phi():
            # Streamlit Community Cloud: huấn luyện + kiểm chứng chiếm ~650 MB và hơn 10 phút CPU, chạy lại sau mỗi phiên
            # mới và mỗi lần cập nhật mã -> app vượt giới hạn bộ nhớ (24/11/2026) hoặc bị hạ CPU (23/11). Ở đây chỉ tổng
            # hợp phiên (trang cần để hiện phiên mới); mô hình và kết quả kiểm chứng lấy từ gói dữ liệu, chạy ở máy cá nhân.
            co = [c for c in co if c == "--cap-nhat"]
        if co:      # ngoài giờ: tổng hợp phiên còn thiếu, huấn luyện mô hình, chạy kiểm chứng (vài phút, chạy nền)
            _chay_nen("phan_tich", [str(CH.ROOT / "cong_cu" / "phan_tich.py"), *co])
    if not trong_gio and os.getenv("GITHUB_TOKEN") and not _vua_thu("len_github", 30) \
            and thu.resolve() == (CH.ROOT / "data").resolve():
        from src.du_lieu import goi_du_lieu as GD
        if GD.phien_chua_luu():     # phiên bộ ghi vừa ghi xong: lưu lên GitHub để máy chủ khởi động lại vẫn còn
            _chay_nen("len_github", [str(CH.ROOT / "cong_cu" / "goi_du_lieu.py"), "--len-github"])


def _may_chu_mien_phi() -> bool:
    """Đang chạy trên Streamlit Community Cloud (mã nguồn được sao vào /mount/src)."""
    return str(CH.ROOT).startswith("/mount/src")


@st.cache_data(ttl=600, show_spinner=False)
def _can_phan_tich(_thu: str) -> list[str]:
    """Cờ cho cong_cu/phan_tich.py: --cap-nhat (có ngày ghi chưa tổng hợp), --huan-luyen (đủ phiên đạt mà chưa có mô
    hình), --kiem-chung (chưa chạy lần nào, có phiên mới tổng hợp, hoặc vừa cài bản mã nguồn mới hơn lần chạy gần
    nhất — để kết quả kiểm chứng luôn ứng với đúng phiên bản đang chạy)."""
    import sqlite3
    from src.du_lieu import reader as R
    ngay = {d.isoformat() for d in R.danh_sach_ngay()}
    p = CH.tong_hop_path()
    if not ngay:
        return []
    if not p.exists():
        return ["--cap-nhat", "--kiem-chung"]
    try:
        c = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
        try:
            phien = {r[0]: r[1] for r in c.execute("SELECT ngay, trang_thai FROM phien")}
            moi = c.execute("SELECT MAX(cap_nhat_luc) FROM phien").fetchone()[0]
            kc = c.execute("SELECT MAX(luc) FROM kiem_chung").fetchone()[0]
            mh = c.execute("SELECT COUNT(*) FROM mo_hinh").fetchone()[0]
        finally:
            c.close()
    except sqlite3.Error:
        return ["--cap-nhat", "--kiem-chung"]
    co = []
    if ngay - set(phien):
        co.append("--cap-nhat")
    if not mh and sum(v == "DAT" for v in phien.values()) >= CH.tham_so("du_bao", "toi_thieu_phien"):
        co.append("--huan-luyen")
    if co or not kc or (moi and str(moi) > str(kc)) or _ma_moi_hon(kc):
        co.append("--kiem-chung")
    return co


def _ma_moi_hon(luc_iso: str) -> bool:
    """Có tệp .py nào trong src/ sửa sau thời điểm `luc_iso` (vd vừa giải nén bản cập nhật)."""
    try:
        moc = datetime.fromisoformat(str(luc_iso)).timestamp()
    except ValueError:
        return False
    return any(f.stat().st_mtime > moc for f in (CH.ROOT / "src").rglob("*.py"))


def dang_phan_tich() -> bool:
    """Tiến trình nền tổng hợp phiên / kiểm chứng (do trang này bật) còn đang chạy."""
    x = _lan_thu().get("phan_tich")
    return bool(x) and x[1].poll() is None


def tai_ma(symbol: str) -> str:
    """Mở một mã chưa có nến ngày trong lịch sử: tự tải riêng mã đó từ SSI ở chế độ nền.
    Trả 'dang_tai' (đang/vừa khởi động), 'khong_khoa' (chưa có khóa SSI), 'gia_lap' hoặc 'that_bai' (đã thử, vẫn trống)."""
    if _gia_lap():
        return "gia_lap"
    if not load_ssi_settings().co_khoa:
        return "khong_khoa"
    ten = f"ssi_ma_{symbol}"
    x = _lan_thu().get(ten)
    if x and x[1].poll() is None:
        return "dang_tai"
    if x:                                  # đã chạy xong lần trước mà vẫn chưa có dữ liệu
        return "that_bai" if time.time() - x[0] < 600 else _bat_tai(ten, symbol)
    return _bat_tai(ten, symbol)


def _bat_tai(ten: str, symbol: str) -> str:
    _chay_nen(ten, [str(CH.ROOT / "cong_cu" / "tai_lich_su.py"), "--ma", symbol])
    return "dang_tai"


def _esc(x: str) -> str:
    import html
    return html.escape(x, quote=False)


def dang_bu() -> bool:
    """Tiến trình nền bù nến 1 phút hoặc số cuối ngày (do trang này bật) còn đang chạy."""
    return any(x[1].poll() is None for t, x in _lan_thu().items() if t in ("ssi_hom_nay", "ssi_cuoi_ngay"))


def dang_tai_lich_su() -> bool:
    return K.dang_chay(CH.data_dir(), "tai_lich_su", 300)


def cho_mo_goi() -> bool:
    """Thư mục dữ liệu còn thiếu tệp có trong gói du_lieu_goc/ (máy chủ vừa khởi động lại), trừ khi lần mở gói trước
    đã hỏng (khi đó bỏ qua gói, tải từ SSI như thường)."""
    from src.du_lieu import goi_du_lieu as GD
    if CH.data_dir().resolve() != (CH.ROOT / "data").resolve():      # thư mục dữ liệu riêng (mẫu, kiểm thử): bỏ qua gói
        return False
    x = _lan_thu().get("mo_goi")
    return not (x and x[1].poll() not in (None, 0)) and bool(GD.can_mo())


def lan_dau() -> bool:
    """Máy chưa có dữ liệu nào (bản chạy trên mạng vừa khởi động lại với ổ đĩa trống, hoặc máy mới): chưa có phiên ghi,
    lượt tải lịch sử đầu tiên chưa có tổng hợp ngày, hoặc còn đang tải mà chưa tới bước trần/sàn. Lúc đó bảng giá dựng ra
    sẽ thiếu (vài mã, chưa có chỉ số), nên trang cần dữ liệu thị trường hiện màn chờ thay cho bảng dở dang."""
    from src.du_lieu import reader as R
    if _gia_lap():
        return False
    if cho_mo_goi():
        return True
    if R.danh_sach_ngay():
        return False
    moi = LS.ngay_moi_nhat()
    if moi is None:
        return True
    # trần/sàn tải theo cửa sổ 30 ngày từ cũ tới mới: chờ tới khi có cả ngày mới nhất
    return dang_tai_lich_su() and not len(LS.tran_san_ngay(moi.isoformat()))


# Bước của lượt tải lịch sử đầu tiên, nhận ra từ dòng tiến độ mới nhất trong nhật ký (src/thu_thap/tai_lich_su.py).
# Nến ngày (bước 4) không in tiến độ giữa chừng: trang giữ nhãn bước 3 tới khi bước 4 xong.
BUOC_TAI = ("Danh mục mã và phiên gần nhất", "Giá từng phút rổ VN30 và chỉ số, một năm",
            "Giá từng phút toàn sàn, các phiên gần đây", "Giá từng ngày", "Tổng hợp ngày từng mã",
            "Chỉ số, trần/sàn, sự kiện quyền")


def tien_do_tai(dong: list[str]) -> tuple[int, float, str, str | None]:
    """Từ các dòng nhật ký: (bước 1–6, phần đã xong của cả lượt 0–1, chi tiết 'i/n mã' hoặc '', giờ bắt đầu lượt)."""
    import re
    dau = [i for i, d in enumerate(dong) if d.startswith("--- ") and "tai_lich_su" in d]
    luot = dong[dau[-1]:] if dau else dong
    bat_dau = luot[0][4:23] if dau else None
    buoc, phan, chi_tiet = 1, 0.0, ""
    for d in reversed(luot):
        m = re.search(r"(\d+)/(\d+)", d)
        if any(k in d for k in ("Tổng hợp chỉ số", "Trần/sàn", "Sự kiện quyền")) or ("Tổng hợp ngày từng mã" in d and not m):
            buoc = 6
        elif "Tổng hợp ngày từng mã" in d:
            buoc = 5
        elif "Nến ngày:" in d:
            buoc = 5
        elif "toàn sàn" in d:
            buoc = 3
        elif "Nến 1 phút" in d and m and "hôm nay" not in d:
            buoc = 2
        else:
            continue
        if m and buoc in (2, 3, 5):
            i, n = int(m.group(1)), int(m.group(2))
            phan, chi_tiet = (i / n if n else 0.0), f"{i}/{n} mã"
        break
    return buoc, min(1.0, (buoc - 1 + phan) / len(BUOC_TAI)), chi_tiet, bat_dau


def man_cho() -> None:
    """Màn chờ của trang cần dữ liệu thị trường khi `lan_dau()`: tiến độ tải, tự mở trang khi đủ dữ liệu."""
    @st.fragment(run_every=10)
    def cho():
        if not lan_dau():
            st.cache_data.clear()
            st.cache_resource.clear()
            st.rerun(scope="app")
        if cho_mo_goi():
            st.markdown("<div class='kl-hero'><div class='tag'>Máy chủ vừa khởi động lại</div><h1>Đang chuẩn bị dữ liệu "
                        "thị trường</h1><p>Hệ thống đang mở dữ liệu đã ghi sẵn (sổ lệnh các phiên đã ghi và lịch sử một "
                        "năm), thường mất khoảng một phút. Trang tự mở khi xong, bạn không cần tải lại trang.</p></div>",
                        unsafe_allow_html=True)
            import re
            try:
                dong = (CH.ROOT / "logs" / "tu_dong_mo_goi.log").read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                dong = []
            m = next((re.search(r"(\d+)/(\d+) tệp", d) for d in reversed(dong) if d.startswith(("Mở gói", "---"))), None)
            i, n = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
            with st.container(key="kl_cho_tai"):
                st.progress(i / n if n else 0.0, text=f"Đã mở {i}/{n} tệp" if n else "Đang mở gói dữ liệu")
            return
        dang = dang_tai_lich_su()
        if not dang and not load_ssi_settings().co_khoa:
            st.markdown("<div class='kl-hero'><div class='tag'>Chưa có dữ liệu</div><h1>Bảng giá sẽ hiện ở đây</h1>"
                        "<p>Máy này chưa có nguồn dữ liệu thị trường. Cách bắt đầu: (1) điền khóa SSI FastConnect "
                        "(SSI_API_KEY, SSI_API_SECRET) vào .env: trang tự tải lịch sử và tự bật bảng giá trực tiếp trong "
                        "giờ giao dịch (có tài khoản NEO API thì dùng NEO); hoặc (2) thử ngay với dữ liệu giả lập: "
                        "<code>py cong_cu/phan_tich.py --tao-du-lieu-mau 10</code> rồi mở "
                        "<code>windows/mo_giao_dien_mau.bat</code>.</p></div>", unsafe_allow_html=True)
            return
        st.markdown("<div class='kl-hero'><div class='tag'>Lần đầu khởi động</div><h1>Đang chuẩn bị dữ liệu thị trường</h1>"
                    "<p>Hệ thống đang tải giá một năm gần nhất của sàn HOSE. Việc này chỉ diễn ra khi máy chủ vừa khởi "
                    "động lại và thường mất vài chục phút. Trang tự mở khi xong, bạn không cần tải lại trang.</p></div>",
                    unsafe_allow_html=True)
        if not dang:
            st.caption("Lượt tải vừa dừng giữa chừng. Hệ thống tự thử lại sau ít phút.")
            return
        try:
            dong = (CH.ROOT / "logs" / "tu_dong_tai_lich_su.log").read_text(encoding="utf-8", errors="replace") \
                .splitlines()[-400:]
        except OSError:
            dong = []
        buoc, phan, chi_tiet, bat_dau = tien_do_tai(dong)
        with st.container(key="kl_cho_tai"):
            st.progress(phan, text=f"Bước {buoc}/{len(BUOC_TAI)}: {BUOC_TAI[buoc - 1]}"
                                   + (f" ({chi_tiet})" if chi_tiet else ""))
            phut = None
            if bat_dau:
                try:
                    phut = int((datetime.now(CH.VN_TZ).replace(tzinfo=None)
                                - datetime.fromisoformat(bat_dau)).total_seconds() // 60)
                except ValueError:
                    pass
            if phut is not None:
                st.caption(f"Đã chạy {phut} phút.")
    cho()


def ly_do_chua_truc_tiep(now: datetime | None = None) -> str:
    """Một câu giải thích vì sao đang giờ khớp lệnh mà chưa có dữ liệu trực tiếp, đọc từ nhật ký bộ thu thập hôm nay.
    Chỉ lấy câu thông báo của chương trình (không in .env, không in mật khẩu/token: nhật ký không ghi những thứ đó)."""
    now = now or datetime.now(CH.VN_TZ)
    thu = CH.data_dir()
    if not (_co_neo() or load_ssi_settings().co_khoa):
        return "Máy chưa có tài khoản NEO hoặc khóa SSI trong .env nên không có nguồn dữ liệu trực tiếp."
    if K.dang_chay(thu, "thu_thap"):
        return ("Bộ thu thập đang chạy nhưng chưa ghi được dữ liệu hôm nay (đang đăng nhập hoặc chờ máy chủ trả lời). "
                "Trang tự chuyển sang trực tiếp khi có dữ liệu.")
    loi = None
    for f in (CH.ROOT / "logs" / "tu_dong_thu_thap.log", CH.ROOT / "logs" / f"thu_thap_{now:%Y-%m-%d}.log"):
        try:
            dong = f.read_text(encoding="utf-8", errors="replace").splitlines()[-300:]
        except OSError:
            continue
        dau = [i for i, d in enumerate(dong) if d.startswith(f"--- {now:%Y-%m-%d}")]
        if f.name == "tu_dong_thu_thap.log":         # tệp ghi nối nhiều ngày: chỉ xét lần chạy hôm nay
            dong = dong[dau[-1]:] if dau else []
        x = [d for d in dong if any(k in d for k in ("WARNING", "ERROR", "Error:", "Exception", "SystemExit"))]
        if x:
            loi = x[-1].split(" | ")[-1].strip()[:220]
            break
    if loi:
        return f"Bộ thu thập đã dừng. Lỗi gần nhất trong nhật ký: «{loi}». Trang sẽ thử chạy lại sau ít phút."
    return ("Bộ thu thập chưa chạy hôm nay (lịch Windows 08:45 không chạy hoặc máy vừa bật). "
            "Trang đang tự khởi động bộ thu thập.")


def bang_tin(ctx=None) -> None:
    """Đang tải lịch sử SSI thì lặng lẽ theo dõi, tải xong tự làm mới trang (không hiện thông báo); đang giờ khớp lệnh mà chưa có dữ liệu trực
    tiếp thì cứ 20 giây thử bật lại bộ thu thập, nói rõ lý do và tự chuyển sang trực tiếp khi có dữ liệu."""
    if ctx is not None and not st.session_state.get("san"):
        from src.giao_dien.thanh_phan.khung import tinh_trang_phien
        from src.phan_tich.mo_phong import dong_ho as DH
        if ctx.che_do != DH.TRUC_TIEP and tinh_trang_phien(DH.bay_gio_thuc())[1] and not _gia_lap():
            @st.fragment(run_every=20)
            def cho_truc_tiep():
                # trang mở từ trước khi có dữ liệu (hoặc bộ thu thập chết giữa phiên): không có lượt chạy lại nào
                # khác gọi khoi_dong() nên phải tự thử lại ở đây
                khoi_dong()
                if DH.nhan_biet_che_do()[0] == DH.TRUC_TIEP:
                    st.rerun(scope="app")
                st.markdown("<div class='kl-banner'><span class='kl-cham' style='background:#f2c94c'></span>"
                            f"<b>Chưa có dữ liệu trực tiếp.</b> {_esc(ly_do_chua_truc_tiep())} Trong lúc chờ, bảng "
                            "dưới đây là phiên gần nhất đã lưu.</div>", unsafe_allow_html=True)
            cho_truc_tiep()
    now = datetime.now(CH.VN_TZ)
    if ctx is not None and not _gia_lap() and load_ssi_settings().co_khoa and CH.la_ngay_giao_dich(now.date()) \
            and now.time() >= gio(15, 0) and _can_cuoi_ngay(now):
        @st.fragment(run_every=60)
        def cho_cuoi_ngay():
            # không hiện gì: thử lấy khối ngoại/tự doanh hôm nay, có rồi thì làm mới trang
            khoi_dong()
            if not _can_cuoi_ngay(datetime.now(CH.VN_TZ)):
                st.cache_data.clear()
                st.rerun(scope="app")
        cho_cuoi_ngay()
    if ctx is not None and dang_bu():
        m0 = LS.moc_doi()

        @st.fragment(run_every=15)
        def cho_bu():
            # bù nến phút / số cuối ngày đang chạy nền: có dữ liệu mới (hoặc chạy xong) thì vẽ lại cả trang
            if LS.moc_doi() != m0 or not dang_bu():
                st.cache_data.clear()
                st.rerun(scope="app")
        cho_bu()
    if not dang_tai_lich_su():
        return

    @st.fragment(run_every=15)
    def theo_doi():
        # tải lịch sử SSI chạy nền, không hiện thông báo; xong thì tự làm mới trang
        if not dang_tai_lich_su():
            st.cache_resource.clear()
            st.cache_data.clear()
            st.rerun(scope="app")

    theo_doi()


if __name__ == "__main__":     # tự kiểm
    t = datetime(2026, 11, 9, 10, 0, tzinfo=CH.VN_TZ)             # thứ Hai 10:00 -> phiên thứ Sáu 06/11
    assert ngay_can_co(t) == date(2026, 11, 6), ngay_can_co(t)
    assert ngay_can_co(t.replace(hour=15, minute=30)) == date(2026, 11, 9)
    print("ok")
