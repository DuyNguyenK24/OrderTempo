"""Kiểm thử giao diện (Streamlit AppTest, không mở trình duyệt) trên dữ liệu giả lập nhỏ."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")
TRANG = ["", "san-mo-phong", "xem-lai", "thi-truong", "ho-so", "du-lieu", "dang-nhap"]


def _khong_loi(at, ten):
    assert not at.exception, f"{ten}: {[e.value for e in at.exception]}"


def _di(at, url):
    if hasattr(at, "_registered_pages"):
        at._page_hash = next(h for h, i in at._registered_pages.items() if i.get("url_pathname") == url)
    else:   # Streamlit cũ: mã trang = băm của url_path
        from streamlit import util
        bam = getattr(util, "calc_hash", None) or util.calc_md5
        at._page_hash = bam(url or "trang-chu")
    at.run()
    _khong_loi(at, url or "trang chủ")


def _bam(at, nhan):
    next(b for b in at.button if b.label == nhan).click().run()
    _khong_loi(at, nhan)


def test_moi_trang_va_mot_lan_mo_phong(du_lieu_nho, monkeypatch):
    from src.giao_dien.trang import chu
    monkeypatch.setattr(chu, "_truoc_phien", lambda: False)   # 08:00–09:00 trang chủ hiện bảng trống trước phiên
    at = AppTest.from_file(APP, default_timeout=240)
    at.run()
    _khong_loi(at, "mở")
    assert any("DỮ LIỆU GIẢ LẬP" in m.value for m in at.markdown)
    assert not any("ngày gần nhất" in m.value for m in at.markdown)  # không còn dòng thông báo ngày gần nhất
    assert any("kl-bang-cs" in m.value for m in at.markdown)          # bảng chỉ số kiểu bảng điện
    from src.du_lieu import reader as R
    from src.phan_tich.mo_phong import dong_ho as DH
    at.session_state["tc_xem"] = DH.NguonNgay(R.danh_sach_ngay()[-1]).vn30[0]
    at.run()
    _khong_loi(at, "hộp chi tiết mã trang chủ")
    assert any("Độ sâu thị trường" in m.value for m in at.markdown)
    del at.session_state["tc_xem"]
    # chưa đăng nhập: chỉ trang chủ; trang khác hỏi đăng nhập, vào bằng tư cách khách
    _di(at, "san-mo-phong")
    assert any("Cần đăng nhập" in m.value for m in at.markdown) and "san" not in at.session_state
    _bam(at, "Tiếp tục với tư cách khách")
    ma_khach = at.session_state["khach"]
    assert ma_khach in at.session_state["_nk_path"]
    for url in TRANG:
        _di(at, url)
        assert not any("Cần đăng nhập" in m.value for m in at.markdown), url
    # Sàn mô phỏng không tự chạy: phải bấm Mở sàn
    _di(at, "san-mo-phong")
    assert "san" not in at.session_state
    _bam(at, "Mở sàn mô phỏng")
    _bam(at, "Vào sàn mô phỏng")
    assert "san" in at.session_state
    _bam(at, "+5 phút")
    _bam(at, "Đặt mua")
    assert any("Đã đặt lệnh ảo" in t.value for t in at.toast)
    # bấm vào mã trên bảng giá: hộp chi tiết mã, nút "Đặt lệnh" chọn mã cho khung đặt lệnh rồi đóng hộp
    k = f"ws{at.session_state['san']['buoi']}_xem"
    ma = at.session_state["san"]["chon"]
    at.session_state[k] = ma
    at.run()
    _khong_loi(at, "hộp chi tiết mã trên sàn")
    assert any("Độ sâu thị trường" in m.value or "Khớp lệnh" in m.value for m in at.markdown)
    _bam(at, "Đặt lệnh")
    assert k not in at.session_state
    _bam(at, "+5 phút")
    _bam(at, "Kết thúc mô phỏng")
    _bam(at, "Kết thúc và xem kết quả")
    assert "san" not in at.session_state
    assert any("LẦN TẬP" in m.value for m in at.markdown)
    _di(at, "san-mo-phong")
    _di(at, "ho-so")
    # Không bao giờ có ô/nhãn hiển thị mật khẩu ngoài trang đăng nhập (ô nhập kiểu password)
    assert all("NEO_PASSWORD" not in m.value for m in at.markdown)



def test_san_nhieu_phien_tren_ssi_va_lenh_dieu_kien(du_lieu_nho, tmp_path, monkeypatch):
    """Chỉ có lịch sử SSI: mở sàn trên phiên dựng từ nến phút, mua, sang phiên kế tiếp giữ cổ phiếu, đặt dừng lỗ,
    xem lại có điểm kỷ luật thoát lệnh."""
    import shutil
    shutil.copy(du_lieu_nho / "ssi_lich_su.sqlite", tmp_path / "ssi_lich_su.sqlite")
    monkeypatch.setenv("NEO_DATA_DIR", str(tmp_path))
    from src.phan_tich.mo_phong import san_ao as SA
    ds = list(SA.cac_phien())
    assert ds and set(SA.cac_phien().values()) == {"SSI"}
    at = AppTest.from_file(APP, default_timeout=240)
    at.session_state["khach"] = "0123456789ab"
    at.run()
    _di(at, "san-mo-phong")
    assert not any("Phòng tập" in m.value for m in at.markdown)
    _bam(at, "Mở sàn mô phỏng")
    at.selectbox(key="ms_ngay").set_value(ds[-3]).run()
    _bam(at, "Vào sàn mô phỏng")
    assert (tmp_path / "ssi_phien" / f"{ds[-3].isoformat()}.sqlite").exists()
    assert not any("Sổ lệnh ước tính" in m.value for m in at.markdown)      # không hiện nhãn nguồn cho người dùng
    b1 = at.session_state["san"]["buoi"]
    at.session_state[f"ws{b1}_kl"] = 100
    _bam(at, "+5 phút")
    _bam(at, "Đặt mua")
    for _ in range(3):
        _bam(at, "+5 phút")
    _bam(at, "Sang phiên kế tiếp")
    san = at.session_state["san"]
    assert san["buoi"] != b1 and san["chuoi"] == b1 and san["ngay"] == ds[-2] and san["dau"] is not None
    from src.nhat_ky.store import NhatKy
    nk = NhatKy(Path(at.session_state["_nk_path"]))
    if san["dau"]["vi_tri"]:                       # lệnh mua đã khớp: cổ phiếu mang sang, đặt dừng lỗ được
        at.session_state[f"ws{san['buoi']}_loai_lenh"] = "Lệnh điều kiện"   # đặt ở khung đặt lệnh, như VPBS
        at.run()
        assert any(b.label == "Đặt bán" for b in at.button)          # mã đang nắm: mặc định Bán, Lệnh chờ
        _bam(at, "Đặt bán")
        assert len(nk.ds_lenh_dk(b1)) == 1
    _bam(at, "Kết thúc mô phỏng")
    _bam(at, "Kết thúc và xem kết quả")
    assert len(nk.chuoi(b1)) == 2
    if san["dau"]["vi_tri"]:
        assert any("Kỷ luật thoát lệnh" in m.value for m in at.markdown)


def test_chi_co_lich_su_ssi(du_lieu_nho, tmp_path, monkeypatch):
    """Chưa có phiên NEO nào, chỉ có lịch sử SSI: trang chủ, thị trường, sàn mô phỏng vẫn có dữ liệu."""
    import shutil
    shutil.copy(du_lieu_nho / "ssi_lich_su.sqlite", tmp_path / "ssi_lich_su.sqlite")
    monkeypatch.setenv("NEO_DATA_DIR", str(tmp_path))
    at = AppTest.from_file(APP, default_timeout=240)
    at.run()
    _khong_loi(at, "trang chủ SSI")
    assert any("kl-bang-cs" in m.value for m in at.markdown)          # bảng chỉ số từ tổng hợp ngày SSI
    from src.du_lieu import lich_su as LS
    # phiên chỉ có SSI: bảng giá đầy đủ như phiên đã ghi (dựng từ nến 1 phút, có bên mua/bên bán ước tính)
    assert (tmp_path / "ssi_phien").exists()
    at.session_state["tc_xem"] = LS.vn30()[0]           # bấm vào mã: hộp chi tiết
    at.session_state["hop_tab_tc"] = "Dòng tiền"
    at.run()
    _khong_loi(at, "hộp chi tiết mã SSI")
    assert any("Chân dung mã so với toàn HOSE" in m.value for m in at.markdown)
    at.session_state["khach"] = "0123456789ab"
    _di(at, "thi-truong")
    assert any("Khối ngoại ròng" in m.value for m in at.markdown)
    _di(at, "san-mo-phong")
    assert not any(b.label == "Mở sàn mô phỏng" and b.disabled for b in at.button)    # mở được trên phiên SSI


def test_nhat_ky_luyen_tap_gan_voi_tai_khoan(du_lieu_nho):
    """Mỗi tài khoản một nhật ký; đăng xuất / đổi tài khoản thì sàn đang mở và dữ liệu của người trước biến mất."""
    at = AppTest.from_file(APP, default_timeout=240)
    at.session_state["dang_nhap"] = {"ten": "A", "an": "11••1", "ma": "aaaa", "luc": 0}
    at.run()
    _di(at, "san-mo-phong")
    assert "aaaa" in at.session_state["_nk_path"]
    _bam(at, "Mở sàn mô phỏng")
    _bam(at, "Vào sàn mô phỏng")
    assert "san" in at.session_state
    at.session_state["dang_nhap"] = {"ten": "B", "an": "22••2", "ma": "bbbb", "luc": 0}
    at.run()
    assert "bbbb" in at.session_state["_nk_path"] and "san" not in at.session_state
    from src.nhat_ky.store import NhatKy
    assert len(NhatKy(Path(at.session_state["_nk_path"])).ds_buoi_tap()) == 0
    del at.session_state["dang_nhap"]
    at.session_state["da_dang_xuat"] = True
    at.run()
    assert "_khach" in at.session_state["_nk_path"]


def test_khach_dang_xuat_xoa_du_lieu(du_lieu_nho):
    """Khách: dùng đầy đủ (nhật ký riêng theo mã khách); đăng xuất thì xóa nhật ký khách và hỏi đăng nhập lại."""
    from src import cau_hinh as CH
    at = AppTest.from_file(APP, default_timeout=240)
    at.run()
    _di(at, "dang-nhap")
    _bam(at, "Tiếp tục với tư cách khách")
    ma = at.session_state["khach"]
    _di(at, "san-mo-phong")
    _bam(at, "Mở sàn mô phỏng")
    _bam(at, "Vào sàn mô phỏng")
    tep = CH.data_dir() / "nguoi_dung" / "_khach" / f"{ma}.sqlite"
    assert tep.exists()
    _bam(at, "Kết thúc mô phỏng")
    _bam(at, "Kết thúc và xem kết quả")
    _di(at, "dang-nhap")
    _bam(at, "Đăng xuất (xóa dữ liệu khách)")
    assert "khach" not in at.session_state and not tep.exists()
    _di(at, "ho-so")
    assert any("Cần đăng nhập" in m.value for m in at.markdown)


def test_khoi_phuc_khach_tu_cookie(monkeypatch):
    """F5: phiên mới đọc mã khách từ cookie; chỉ nhận đúng dạng 12 ký tự hex, không khôi phục sau khi đăng xuất."""
    import streamlit as st
    from src.giao_dien.thanh_phan import dang_nhap_neo as DN
    ss: dict = {}
    monkeypatch.setattr(st, "session_state", ss)
    for cookie, mong in (("0123456789ab", "0123456789ab"), ("../../etc", None), ("", None)):
        ss.clear()
        monkeypatch.setattr(st, "context", type("C", (), {"cookies": {DN.COOKIE_KHACH: cookie}})())
        DN.khoi_phuc_khach()
        assert ss.get("khach") == mong
    ss.clear()
    ss["da_dang_xuat"] = True
    monkeypatch.setattr(st, "context", type("C", (), {"cookies": {DN.COOKIE_KHACH: "0123456789ab"}})())
    DN.khoi_phuc_khach()
    assert "khach" not in ss


def test_bang_gia_sau_gio_dong_cua_du_ma(du_lieu_nho):
    """Sau 14:45 phần lớn mã không còn ảnh mới: bảng giá vẫn phải đủ mã (lấy ảnh cuối của từng mã)."""
    from datetime import time

    from src.du_lieu import reader as R
    from src.giao_dien.thanh_phan import bang_gia as BG
    from src.phan_tich.mo_phong import dong_ho as DH
    ngay = R.danh_sach_ngay()[-1]
    n = DH.NguonNgay(ngay)
    tre = DH.ms_luc(ngay, time(15, 30))
    assert len(BG.du_lieu_bang(n, tre, chi_vn30=False)) == len(n.ds_ma())
    assert len(BG.du_lieu_bang(n, tre)) == len(n.vn30)
    assert n.tv_gan_day(n.vn30[0], tre).get("spread_tick") is not None     # radar sổ lệnh không bị trống sau giờ đóng cửa


def test_bang_gia_truc_tiep_doc_tang_dan_giong_doc_day_du(du_lieu_nho):
    """Bảng giá ở thời điểm mới nhất đọc từ bộ nhớ tăng dần (rowid) phải ra đúng như truy vấn đầy đủ."""
    from src.du_lieu import reader as R
    from src.giao_dien.thanh_phan import bang_gia as BG
    from src.phan_tich.mo_phong import dong_ho as DH
    ngay = R.danh_sach_ngay()[-1]
    a, b = DH.NguonNgay(ngay), DH.NguonNgay(ngay)
    b._dong_bo_moi = lambda: 10 ** 15          # ép đi đường truy vấn đầy đủ
    _, moi = a.ts_dau_cuoi()
    c = ["symbol", "last_price", "total_vol", "bid_price1", "ask_price1", "spread_tick"]
    x = BG.du_lieu_bang(a, moi, chi_vn30=False)[c].sort_values("symbol").reset_index(drop=True)
    y = BG.du_lieu_bang(b, moi, chi_vn30=False)[c].sort_values("symbol").reset_index(drop=True)
    assert len(x) and x.equals(y)


def test_dat_lai_dung_lenh_vua_dat(du_lieu_nho):
    """Mua thêm đúng mã, giá, khối lượng vừa đặt: nút Đặt vẫn bấm được và tạo lệnh thứ hai."""
    at = AppTest.from_file(APP, default_timeout=240)
    at.session_state["khach"] = "0123456789ac"
    at.run()
    _di(at, "san-mo-phong")
    _bam(at, "Mở sàn mô phỏng")
    _bam(at, "Vào sàn mô phỏng")
    _bam(at, "+5 phút")
    at.session_state[f"ws{at.session_state['san']['buoi']}_kl"] = 100
    at.run()
    _bam(at, "Đặt mua")
    assert not next(b for b in at.button if b.label == "Đặt mua").disabled
    _bam(at, "Đặt mua")
    from src.nhat_ky.store import NhatKy
    assert len(NhatKy(Path(at.session_state["_nk_path"])).ds_lenh(buoi_tap_id=at.session_state["san"]["buoi"])) == 2


def test_xem_nhanh_trong_thi_truong(du_lieu_nho):
    """Khối Xem nhanh nằm trong Thị trường chuyên sâu, chỉ liệt kê phiên đã kết thúc; trang Toàn cảnh riêng đã bỏ."""
    at = AppTest.from_file(APP, default_timeout=240)
    at.session_state["khach"] = "0123456789ad"
    at.run()
    assert not any(i.get("url_pathname") == "toan-canh" for i in at._registered_pages.values())
    _di(at, "thi-truong")
    assert not at.exception
    assert at.selectbox(key="tt_xn_ngay").options


def test_hai_lan_tap_khong_dung_chung_tai_khoan(du_lieu_nho):
    """Lần tập mới (mở sàn lại từ đầu) không mang cổ phiếu/tiền của lần trước: chỉ "Sang phiên kế tiếp" mới nối."""
    at = AppTest.from_file(APP, default_timeout=240)
    at.session_state["khach"] = "0123456789ad"
    at.run()
    _di(at, "san-mo-phong")
    _bam(at, "Mở sàn mô phỏng")
    at.selectbox(key="ms_cp").set_value(0).run()
    _bam(at, "Vào sàn mô phỏng")
    b1 = at.session_state["san"]["buoi"]
    at.session_state[f"ws{b1}_kl"] = 100
    _bam(at, "+5 phút")
    _bam(at, "Đặt mua")
    for _ in range(3):
        _bam(at, "+5 phút")
    _bam(at, "Kết thúc mô phỏng")
    _bam(at, "Kết thúc và xem kết quả")
    _di(at, "san-mo-phong")
    _bam(at, "Mở sàn mô phỏng")
    at.selectbox(key="ms_cp").set_value(0).run()
    _bam(at, "Vào sàn mô phỏng")
    san = at.session_state["san"]
    assert san["buoi"] != b1 and san["chuoi"] == san["buoi"] and not san.get("dau")
    from src.giao_dien.trang import san_lam_viec as SL
    from src.giao_dien.thanh_phan.chung import nguon_ngay
    from src.nhat_ky.store import NhatKy
    nk = NhatKy(Path(at.session_state["_nk_path"]))
    assert len(nk.ds_lenh(buoi_tap_id=b1)) == 1 and nk.ds_lenh(buoi_tap_id=san["buoi"]).empty
    nguon = nguon_ngay(san["ngay"])
    tk = SL.tai_khoan(san, nguon, nk.ds_lenh(buoi_tap_id=san["buoi"]), san["bat_dau_ms"])
    assert tk.tien == san["von"] and not any(v.tong for v in tk.vi_tri.values())


def test_trang_du_lieu_kiem_chung_du_muc(du_lieu_nho):
    """Trang Dữ liệu & kiểm chứng: mục lục bên trái đủ 9 mục, bấm mục nào cũng dựng được (Cách tính bung 8 mục con),
    không lộ tên nhà cung cấp."""
    at = AppTest.from_file(APP, default_timeout=240)
    at.session_state["khach"] = "0123456789ab"
    at.run()
    _di(at, "du-lieu")
    nut = lambda tien_to: [b for b in at.button if b.key and b.key.startswith(tien_to)]  # noqa: E731
    assert [b.label for b in nut("dl_nav_")] == ["1. Tổng quan", "2. Sơ đồ hoạt động", "3. Nguồn dữ liệu",
                                                 "4. Phiên dữ liệu", "5. Cách tính", "6. Máy khớp lệnh", "7. Kiểm chứng",
                                                 "8. Mô hình dự báo", "9. Hạn chế"]
    assert not nut("dl_con_")                     # mục con chỉ hiện khi mở Cách tính
    for i in range(1, 10):
        next(b for b in nut("dl_nav_") if b.key.startswith(f"dl_nav_{i}_")).click().run()
        _khong_loi(at, f"mục {i}")
        assert any(b.key.startswith(f"dl_nav_{i}_") and not b.key.endswith("_off") for b in nut("dl_nav_"))
    next(b for b in nut("dl_nav_") if b.key.startswith("dl_nav_5_")).click().run()
    for j in range(1, 9):
        next(b for b in nut("dl_con_") if b.key.startswith(f"dl_con_{j}_")).click().run()
        _khong_loi(at, f"mục con {j}")
        assert next(b for b in nut("dl_con_") if b.key.startswith(f"dl_con_{j}_")).key.endswith("_on")
    html = " ".join(m.value for m in at.markdown)
    assert "NEO" not in html and "SSI" not in html and "dl-bang" in html


def test_muc_luc_dan_toi_muc_con():
    """Mục lục: mỗi mục con có địa chỉ ?the=<slug> riêng, và trang đích mở đúng mục đó."""
    from src.giao_dien.thanh_phan import khung as KG
    from src.giao_dien.thanh_phan.chung import slug
    assert slug("Thanh khoản & vi cấu trúc") == "thanh-khoan-vi-cau-truc" and slug("Đăng nhập") == "dang-nhap"
    for ds in KG.CON.values():
        assert len({slug(t) for t in ds}) == len(ds)
    at = AppTest.from_file(APP, default_timeout=240)
    at.session_state["khach"] = "0123456789ab"
    at.run()
    at.query_params["the"] = "kiem-chung"
    _di(at, "du-lieu")
    assert at.session_state["dl_trang"] == "Kiểm chứng" and "the" not in at.query_params


def test_bang_neo_tu_trinh_duyet_va_ma_truy_cap(monkeypatch):
    """Tài khoản VPBankS đăng nhập trên form: chỉ giữ MÃ TRUY CẬP trong phiên (không giữ mật khẩu), đăng xuất là xóa;
    bản ghi REST của NEO mà trình duyệt gửi về được dựng thành đúng các cột bảng giá; NEO từ chối IP thì thôi gọi."""
    import time

    import streamlit as st

    from src.giao_dien.thanh_phan import dang_nhap_neo as DN
    from src.giao_dien.thanh_phan import neo_trinh_duyet as NTD
    from tests.fake_neo import PASSWORD, USERNAME, stock

    ss: dict = {}
    monkeypatch.setattr(st, "session_state", ss)

    async def kiem_tra(u, p):
        return (u == USERNAME and p == PASSWORD), "ok", "aaa.bbb.ccc", 28_800.0
    monkeypatch.setattr(DN, "_kiem_tra", kiem_tra)
    monkeypatch.setattr(DN, "thu_thap_dang_chay", lambda: True)          # không bật bộ thu thập trong kiểm thử
    ok, _ = DN.dang_nhap(USERNAME, PASSWORD)
    assert ok and ss[NTD.KHOA_TT]["token"] == "aaa.bbb.ccc" and ss[NTD.KHOA_TT]["het"] > time.time() + 28_000
    assert PASSWORD not in repr(ss)                                        # mật khẩu không nằm trong phiên
    assert NTD._token() == "aaa.bbb.ccc"

    d = NTD.bang_tu_neo([stock("FPT", 3), stock("ACB", 3), {"closePrice": 1}])   # bản ghi thiếu mã bị bỏ
    assert list(d["symbol"]) == ["ACB", "FPT"]
    r = d.set_index("symbol").loc["FPT"]
    m = stock("FPT", 3)
    assert r["tc"] == m["refPrice"] and r["tran"] == m["ceilingPrice"] and r["san"] == m["floorPrice"]
    assert r["bid_price1"] == round(float(m["bidPrice1"])) and r["last_price"] == m["closePrice"]
    assert r["total_vol"] == m["totalTradingVolume"] and r["ten"] == m["stockName"]
    assert set(m) & set(NTD.TRUONG) >= {"symbol", "bidPrice1", "askPrice3", "refPrice", "totalTradingVolume"}

    ss[NTD.KHOA_KQ] = "tu_choi"                    # NEO trả 401/403 cho IP này: không vẽ, không gọi nữa
    assert NTD.lay("vn30") is None and not NTD.dang_dung()
    ss[NTD.KHOA_TT]["het"] = time.time() + 30      # sắp hết hạn: coi như không còn mã
    assert NTD._token() is None

    DN.dang_xuat()
    assert NTD.KHOA_TT not in ss and NTD.KHOA_KQ not in ss
