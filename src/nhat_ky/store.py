"""
Nhật ký lệnh ảo: data/nhat_ky.sqlite (đặc tả mục 7.3). Chỉ giao diện ghi file này.

Đây là thói quen giao dịch của người dùng: lưu cục bộ, không gửi đi đâu.

Bảng:
  phieu     mỗi lần bấm Đặt / Không đặt (lưu nguyên phiếu kiểm tra)
  lenh      lệnh ảo + trạng thái máy khớp + chi phí khi kết thúc
  khop      từng lần khớp mô phỏng (TT và LQ)
  buoi_tap  các lần mô phỏng (phiên đã qua hoặc thời điểm hiện tại), vốn ảo, điều chỉnh, đồng hồ sàn ảo
  vong      trọn vòng mua–bán (tính lại khi có lệnh bán kết thúc)
  cai_dat   phí giao dịch của người dùng, lựa chọn hiển thị
  ke_hoach  bài tập của Phòng tập cắt lỗ cũ (đã gộp vào sàn; giữ bảng để đọc/xuất dữ liệu cũ)
  lenh_dk   lệnh điều kiện trên sàn mô phỏng (dừng lỗ, chốt lời, OCO, trailing), đi theo chuỗi phiên, kèm các lần sửa
"""

import csv
import json
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from src import cau_hinh as CH
from src.luat import hose as H
from src.phan_tich.lenh import chi_phi as CP
from src.phan_tich.lenh import khop as K

# Số kiểu numpy (giá đọc từ cột không có NULL là int64) phải ghi thành số, không phải BLOB 8 byte.
for _t in (np.int64, np.int32):
    sqlite3.register_adapter(_t, int)

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS phieu (id INTEGER PRIMARY KEY, tao_luc TEXT, che_do TEXT, ngay_du_lieu TEXT,
    ts_du_lieu_ms INTEGER, symbol TEXT, chieu TEXT, kl INTEGER, loai TEXT, gia REAL, gia_quyet_dinh REAL,
    hop_le INTEGER, so_truc_do INTEGER, so_truc_vang INTEGER, quyet_dinh TEXT, buoi_tap_id INTEGER,
    phieu_json TEXT);
CREATE TABLE IF NOT EXISTS lenh (id INTEGER PRIMARY KEY, phieu_id INTEGER, che_do TEXT, ngay_du_lieu TEXT,
    symbol TEXT, chieu TEXT, kl INTEGER, loai TEXT, gia REAL, ts_dat_ms INTEGER, ts_hieu_luc_ms INTEGER,
    trang_thai TEXT, kl_khop_tt INTEGER, kl_khop_lq INTEGER, gia_tb_tt REAL, gia_tb_lq REAL,
    ts_ket_thuc_ms INTEGER, ly_do_ket_thuc TEXT, p_d REAL, p_a REAL, p_e REAL, shortfall_json TEXT,
    shortfall_lq_json TEXT, tong_pct REAL, tong_dong REAL, vwap_khoang REAL, vwap_ngay REAL, lech_vwap_pct REAL,
    thi_truong_dong REAL, c2_json TEXT, co_canh_bao TEXT, phi_pct REAL, buoi_tap_id INTEGER, trang_thai_json TEXT,
    cap_nhat_luc TEXT);
CREATE INDEX IF NOT EXISTS ix_lenh ON lenh(che_do, ngay_du_lieu, symbol);
CREATE TABLE IF NOT EXISTS khop (id INTEGER PRIMARY KEY, lenh_id INTEGER, kich_ban TEXT, ts_ms INTEGER,
    kl INTEGER, gia REAL, cach TEXT);
CREATE TABLE IF NOT EXISTS buoi_tap (id INTEGER PRIMARY KEY, ngay_du_lieu TEXT, symbol TEXT, bat_dau_ms INTEGER,
    ket_thuc_ms INTEGER, toc_do_max REAL, tao_luc TEXT, ghi_chu TEXT);
CREATE TABLE IF NOT EXISTS vong (id INTEGER PRIMARY KEY, che_do TEXT, symbol TEXT, lenh_mua_id INTEGER,
    lenh_ban_id INTEGER, kl INTEGER, gia_mua REAL, gia_ban REAL, phan_quyet_dinh REAL, phan_thuc_hien REAL,
    phi_thue REAL, ket_qua REAL);
CREATE TABLE IF NOT EXISTS cai_dat (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS ke_hoach (id INTEGER PRIMARY KEY, tao_luc TEXT, symbol TEXT, ts_vao TEXT, loai TEXT,
    kl INTEGER, von REAL, gia_mua REAL, sl REAL, tp REAL, trailing REAL, ly_do TEXT, ts_ban TEXT, gia_ban REAL,
    lai_lo_pct REAL, r REAL, diem INTEGER, so_lan_sua INTEGER, ke_hoach_json TEXT, ket_qua_json TEXT,
    ky_luat_json TEXT, sua_json TEXT, gia_lap INTEGER);
CREATE TABLE IF NOT EXISTS lenh_dk (id INTEGER PRIMARY KEY, chuoi_id INTEGER, buoi_tao INTEGER, symbol TEXT,
    kl INTEGER, loai TEXT, sl REAL, sl_gh REAL, tp REAL, trailing REAL, dinh REAL, gia_mua REAL, trang_thai TEXT,
    tao_ms INTEGER, kiem_ms INTEGER, kich_hoat_ms INTEGER, ly_do TEXT, lenh_id INTEGER, gia_ban REAL, atr REAL,
    sua_json TEXT);
"""


def _bay_gio() -> str:
    return datetime.now(CH.VN_TZ).isoformat(timespec="seconds")


def _json(x) -> str:
    return json.dumps(x, ensure_ascii=False, default=lambda o: float(o) if hasattr(o, "__float__") else str(o))


# Cột thêm cho buoi_tap (sàn mô phỏng). Thêm bằng ALTER TABLE nên file nhật ký cũ vẫn mở được.
COT_BUOI = {"kieu": "TEXT", "che_do": "TEXT", "von_ao": "REAL", "phi_pct": "REAL", "co_cp_san": "INTEGER",
            "do_tre": "INTEGER", "kich_ban": "TEXT", "nguong_json": "TEXT", "dong_ho_ms": "INTEGER",
            "cap_nhat_thuc": "REAL", "ket_thuc_thuc": "TEXT", "ly_do_ket_thuc": "TEXT",
            "chuoi_id": "INTEGER", "dau_json": "TEXT"}     # chuỗi nhiều phiên: id lần đầu + tiền/cổ phiếu mang sang
COT_DK = ["chuoi_id", "buoi_tao", "symbol", "kl", "loai", "sl", "sl_gh", "tp", "trailing", "dinh", "gia_mua",
          "trang_thai", "tao_ms", "kiem_ms", "kich_hoat_ms", "ly_do", "lenh_id", "gia_ban", "atr", "sua_json",
          "tu_ngay", "het_han"]
COT_DK_THEM = {"tu_ngay": "TEXT", "het_han": "TEXT"}      # hiệu lực từ ngày – đến ngày (ISO), kiểu lệnh GTC của VPBS


class NhatKy:
    def __init__(self, path: Path | None = None):
        self.path = path or CH.nhat_ky_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False, timeout=10)
        self.conn.executescript(SCHEMA)
        co = {r[1] for r in self.conn.execute("PRAGMA table_info(buoi_tap)")}
        with self.conn:
            for cot, kieu in COT_BUOI.items():
                if cot not in co:
                    self.conn.execute(f"ALTER TABLE buoi_tap ADD COLUMN {cot} {kieu}")
            co = {r[1] for r in self.conn.execute("PRAGMA table_info(lenh_dk)")}
            for cot, kieu in COT_DK_THEM.items():
                if cot not in co:
                    self.conn.execute(f"ALTER TABLE lenh_dk ADD COLUMN {cot} {kieu}")

    def dong(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------ cài đặt
    def lay(self, key: str, mac_dinh=None):
        r = self.conn.execute("SELECT value FROM cai_dat WHERE key=?", (key,)).fetchone()
        return json.loads(r[0]) if r else mac_dinh

    def dat(self, key: str, value) -> None:
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO cai_dat VALUES (?,?)", (key, _json(value)))

    def phi_pct(self) -> float:
        return float(self.lay("phi_pct", CH.tham_so("chi_phi", "phi_mac_dinh_pct")))

    # ------------------------------------------------------------ phiếu
    def luu_phieu(self, phieu: dict, che_do: str, ngay_du_lieu: str, quyet_dinh: str,
                  buoi_tap_id: int | None = None) -> int:
        do = sum(1 for t in phieu.get("truc", []) if t.get("mau") == "do")
        vang = sum(1 for t in phieu.get("truc", []) if t.get("mau") == "vang")
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO phieu(tao_luc, che_do, ngay_du_lieu, ts_du_lieu_ms, symbol, chieu, kl, loai, gia, "
                "gia_quyet_dinh, hop_le, so_truc_do, so_truc_vang, quyet_dinh, buoi_tap_id, phieu_json) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (_bay_gio(), che_do, ngay_du_lieu, phieu["ts_du_lieu"], phieu["symbol"], phieu["chieu"],
                 phieu["kl"], phieu["loai"], phieu.get("gia"), phieu.get("gia_quyet_dinh"), int(phieu["hop_le"]),
                 do, vang, quyet_dinh, buoi_tap_id, _json(phieu)))
        return cur.lastrowid

    def phieu(self, phieu_id: int) -> dict | None:
        r = self.conn.execute("SELECT phieu_json FROM phieu WHERE id=?", (phieu_id,)).fetchone()
        return json.loads(r[0]) if r else None

    def ds_phieu(self, che_do: str | None = None) -> pd.DataFrame:
        sql = "SELECT id, tao_luc, che_do, ngay_du_lieu, ts_du_lieu_ms, symbol, chieu, kl, loai, gia, hop_le, " \
              "so_truc_do, so_truc_vang, quyet_dinh, buoi_tap_id FROM phieu"
        p = []
        if che_do:
            sql += " WHERE che_do=?"
            p.append(che_do)
        return pd.read_sql_query(sql + " ORDER BY id", self.conn, params=p)

    # ------------------------------------------------------------ lệnh
    def tao_lenh(self, lenh: K.LenhAo, phieu_id: int, che_do: str, ngay_du_lieu: str, p_d: float,
                 phi_pct: float, buoi_tap_id: int | None = None) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO lenh(phieu_id, che_do, ngay_du_lieu, symbol, chieu, kl, loai, gia, ts_dat_ms, "
                "trang_thai, p_d, phi_pct, buoi_tap_id, trang_thai_json, cap_nhat_luc) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (phieu_id, che_do, ngay_du_lieu, lenh.symbol, lenh.chieu, lenh.kl, lenh.loai, lenh.gia,
                 lenh.ts_dat_ms, lenh.trang_thai, p_d, phi_pct, buoi_tap_id, _json(lenh.to_dict()), _bay_gio()))
        lenh.id = cur.lastrowid
        self.cap_nhat_lenh(lenh)
        return lenh.id

    def cap_nhat_lenh(self, lenh: K.LenhAo, ket_qua: dict | None = None) -> None:
        tt, lq = lenh.tt, lenh.lq
        kq = ket_qua or {}
        with self.conn:
            self.conn.execute(
                "UPDATE lenh SET ts_hieu_luc_ms=?, trang_thai=?, kl_khop_tt=?, kl_khop_lq=?, gia_tb_tt=?, "
                "gia_tb_lq=?, ts_ket_thuc_ms=?, ly_do_ket_thuc=?, p_a=?, p_e=?, co_canh_bao=?, trang_thai_json=?, "
                "cap_nhat_luc=?, shortfall_json=COALESCE(?, shortfall_json), "
                "shortfall_lq_json=COALESCE(?, shortfall_lq_json), tong_pct=COALESCE(?, tong_pct), "
                "tong_dong=COALESCE(?, tong_dong), vwap_khoang=COALESCE(?, vwap_khoang), "
                "vwap_ngay=COALESCE(?, vwap_ngay), lech_vwap_pct=COALESCE(?, lech_vwap_pct), "
                "thi_truong_dong=COALESCE(?, thi_truong_dong) WHERE id=?",
                (lenh.ts_hieu_luc_ms, tt.trang_thai, tt.kl_khop, lq.kl_khop, tt.gia_tb, lq.gia_tb, tt.ts_ket_thuc,
                 tt.ly_do, lenh.p_a, tt.p_e, ",".join(sorted(set(lenh.co + tt.co + lq.co))) or None,
                 _json(lenh.to_dict()), _bay_gio(),
                 _json(kq["tt"]) if "tt" in kq else None, _json(kq["lq"]) if "lq" in kq else None,
                 kq.get("tt", {}).get("tong_pct"), kq.get("tt", {}).get("tong"), kq.get("vwap_khoang"),
                 kq.get("vwap_ngay"), kq.get("lech_vwap_pct"), kq.get("thi_truong"), lenh.id))
            self.conn.execute("DELETE FROM khop WHERE lenh_id=?", (lenh.id,))
            for kb in (tt, lq):
                self.conn.executemany("INSERT INTO khop(lenh_id, kich_ban, ts_ms, kl, gia, cach) VALUES (?,?,?,?,?,?)",
                                      [(lenh.id, kb.ten, k.ts_ms, k.kl, k.gia, k.cach) for k in kb.khop])

    def lenh_mo(self, che_do: str, ngay_du_lieu: str | None = None, buoi_tap_id: int | None = None) -> list[K.LenhAo]:
        sql = "SELECT trang_thai_json FROM lenh WHERE che_do=? AND ts_ket_thuc_ms IS NULL"
        p: list = [che_do]
        if ngay_du_lieu:
            sql += " AND ngay_du_lieu=?"
            p.append(ngay_du_lieu)
        if buoi_tap_id is not None:
            sql += " AND buoi_tap_id=?"
            p.append(buoi_tap_id)
        out = []
        for (js,) in self.conn.execute(sql + " ORDER BY id", p).fetchall():
            out.append(K.lenh_tu_dict(json.loads(js)))
        return out

    def ds_lenh(self, che_do: str | None = None, symbol: str | None = None, tu_ngay: str | None = None,
                den_ngay: str | None = None, buoi_tap_id: int | None = None) -> pd.DataFrame:
        cond, p = ["1=1"], []
        for cot, v in (("l.che_do", che_do), ("l.symbol", symbol), ("l.buoi_tap_id", buoi_tap_id)):
            if v is not None:
                cond.append(f"{cot}=?")
                p.append(v)
        if tu_ngay:
            cond.append("l.ngay_du_lieu>=?")
            p.append(tu_ngay)
        if den_ngay:
            cond.append("l.ngay_du_lieu<=?")
            p.append(den_ngay)
        return pd.read_sql_query(
            f"SELECT l.*, f.phieu_json FROM lenh l LEFT JOIN phieu f ON f.id=l.phieu_id WHERE {' AND '.join(cond)} "
            "ORDER BY l.ngay_du_lieu, l.ts_dat_ms", self.conn, params=p)

    def luu_c2(self, lenh_id: int, bang: list | None) -> None:
        with self.conn:
            self.conn.execute("UPDATE lenh SET c2_json=? WHERE id=?", (_json(bang if bang is not None else []), lenh_id))

    def khop_cua(self, lenh_id: int) -> pd.DataFrame:
        return pd.read_sql_query("SELECT * FROM khop WHERE lenh_id=? ORDER BY kich_ban, ts_ms", self.conn,
                                 params=[lenh_id])

    # ------------------------------------------------------------ buổi tập / lần mô phỏng
    def tao_buoi_tap(self, ngay_du_lieu: str, symbol: str | None, bat_dau_ms: int, kieu: str = "QUA_KHU",
                     che_do: str = "PHAT_LAI", von_ao: float | None = None, phi_pct: float | None = None,
                     co_cp_san: int = 0, do_tre: int | None = None, kich_ban: str = "TT",
                     nguong: tuple | None = None, chuoi_id: int | None = None, dau: dict | None = None) -> int:
        import time as _t
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO buoi_tap(ngay_du_lieu, symbol, bat_dau_ms, toc_do_max, tao_luc, kieu, che_do, von_ao, "
                "phi_pct, co_cp_san, do_tre, kich_ban, nguong_json, dong_ho_ms, cap_nhat_thuc) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ngay_du_lieu, symbol or "", bat_dau_ms, 1, _bay_gio(), kieu, che_do,
                 von_ao if von_ao is not None else CH.tham_so("mo_phong", "von_mac_dinh"),
                 self.phi_pct() if phi_pct is None else phi_pct, int(co_cp_san or 0),
                 CH.tham_so("khop", "do_tre_anh") if do_tre is None else int(do_tre), kich_ban,
                 _json(list(nguong) if nguong else None), bat_dau_ms, _t.time()))
            bid = cur.lastrowid
            self.conn.execute("UPDATE buoi_tap SET chuoi_id=?, dau_json=? WHERE id=?",
                              (chuoi_id or bid, _json(dau) if dau else None, bid))
        return bid

    def cap_nhat_dong_ho(self, buoi_id: int, dong_ho_ms: int, toc_do: float | None = None) -> None:
        """Lưu giờ sàn ảo mới nhất: nếu trang bị đóng, lần mô phỏng kết thúc đúng tại giờ này."""
        import time as _t
        with self.conn:
            self.conn.execute("UPDATE buoi_tap SET dong_ho_ms=MAX(COALESCE(dong_ho_ms,0),?), cap_nhat_thuc=?, "
                              "toc_do_max=MAX(COALESCE(toc_do_max,1),?) WHERE id=?",
                              (int(dong_ho_ms), _t.time(), float(toc_do or 1), buoi_id))

    def ket_thuc_buoi_tap(self, buoi_id: int, ket_thuc_ms: int, toc_do_max: float | None = None,
                          ly_do: str = "người dùng kết thúc") -> None:
        with self.conn:
            self.conn.execute("UPDATE buoi_tap SET ket_thuc_ms=?, dong_ho_ms=?, ket_thuc_thuc=?, ly_do_ket_thuc=?, "
                              "toc_do_max=MAX(COALESCE(toc_do_max,1),?) WHERE id=?",
                              (ket_thuc_ms, ket_thuc_ms, _bay_gio(), ly_do, float(toc_do_max or 1), buoi_id))

    def buoi(self, buoi_id: int) -> dict | None:
        r = pd.read_sql_query("SELECT * FROM buoi_tap WHERE id=?", self.conn, params=[buoi_id])
        if r.empty:
            return None
        d = r.iloc[0].to_dict()
        d["nguong"] = json.loads(d["nguong_json"]) if d.get("nguong_json") else None
        d["kieu"] = d.get("kieu") or "QUA_KHU"
        d["che_do"] = d.get("che_do") or "PHAT_LAI"
        d["chuoi_id"] = int(d.get("chuoi_id") or d["id"])
        d["dau"] = json.loads(d["dau_json"]) if d.get("dau_json") else None
        return d

    def chuoi(self, chuoi_id: int) -> pd.DataFrame:
        """Các phiên nối tiếp của một chuỗi (lần đầu có chuoi_id = id của chính nó; dữ liệu cũ chưa có cột: NULL)."""
        return pd.read_sql_query("SELECT * FROM buoi_tap WHERE COALESCE(chuoi_id, id)=? ORDER BY id", self.conn,
                                 params=[chuoi_id])

    # ---------- lệnh điều kiện trên sàn mô phỏng ----------
    def tao_lenh_dk(self, **kw) -> int:
        kw.setdefault("trang_thai", "cho")
        kw["sua_json"] = _json(kw.pop("sua", []))
        cot = [c for c in COT_DK if c in kw]
        with self.conn:
            cur = self.conn.execute(f"INSERT INTO lenh_dk({','.join(cot)}) VALUES ({','.join('?' * len(cot))})",
                                    [kw[c] for c in cot])
        return int(cur.lastrowid)

    def cap_nhat_lenh_dk(self, dk_id: int, **kw) -> None:
        if "sua" in kw:
            kw["sua_json"] = _json(kw.pop("sua"))
        if kw:
            with self.conn:
                self.conn.execute(f"UPDATE lenh_dk SET {', '.join(c + '=?' for c in kw)} WHERE id=?",
                                  [*kw.values(), dk_id])

    def ds_lenh_dk(self, chuoi_id: int | None = None) -> pd.DataFrame:
        q, p = "SELECT * FROM lenh_dk", []
        if chuoi_id is not None:
            q, p = q + " WHERE chuoi_id=?", [chuoi_id]
        d = pd.read_sql_query(q + " ORDER BY id", self.conn, params=p)
        d["sua"] = [json.loads(x) if x else [] for x in d["sua_json"]] if len(d) else []
        return d

    def buoi_dang_mo(self) -> pd.DataFrame:
        return pd.read_sql_query("SELECT * FROM buoi_tap WHERE ket_thuc_ms IS NULL ORDER BY id", self.conn)

    def ds_buoi_tap(self) -> pd.DataFrame:
        return pd.read_sql_query("SELECT * FROM buoi_tap ORDER BY id DESC", self.conn)

    def xoa_tat_ca(self) -> None:
        """Xóa toàn bộ nhật ký lệnh ảo (người dùng tự yêu cầu ở trang Hồ sơ). Giữ cài đặt."""
        with self.conn:
            for bang in ("phieu", "lenh", "khop", "buoi_tap", "vong", "ke_hoach", "lenh_dk"):
                self.conn.execute(f"DELETE FROM {bang}")

    # ------------------------------------------------------------ trọn vòng
    def tinh_lai_vong(self) -> pd.DataFrame:
        """Ghép FIFO các lệnh đã kết thúc theo (chế độ, mã). Lệnh trên sàn mô phỏng chỉ ghép trong cùng lần mô phỏng."""
        l = pd.read_sql_query("SELECT * FROM lenh WHERE ts_ket_thuc_ms IS NOT NULL AND kl_khop_tt>0", self.conn)
        rows = []
        if len(l):
            l["nhom"] = l.apply(lambda r: (r["che_do"], r["symbol"],
                                           r["buoi_tap_id"] if pd.notna(r["buoi_tap_id"]) else None), axis=1)
            for (che_do, sym, _b), g in l.groupby("nhom"):
                mua, ban = [], []
                for _, r in g.iterrows():
                    gia = r["gia_tb_tt"]
                    phi_cp = gia * (r["phi_pct"] or 0) / 100 + (gia * CH.luat()["thue_ban_pct"] / 100
                                                                if r["chieu"] == H.BAN else 0)
                    ngay = r["ngay_du_lieu"]
                    lo = CP.PhanLo(int(r["id"]), ngay, int(r["ts_dat_ms"]), int(r["kl_khop_tt"]), float(gia),
                                   float(r["p_d"] or gia), float(phi_cp))
                    if r["chieu"] == H.MUA:
                        from datetime import date
                        lo.ts_ban_duoc_ms = int(H.thoi_diem_ban_duoc(date.fromisoformat(ngay)).timestamp() * 1000) \
                            if che_do != "PHAT_LAI" and _b is None else None
                        mua.append(lo)
                    else:
                        ban.append(lo)
                for v in CP.ghep_vong(mua, ban):
                    rows.append({"che_do": che_do, "symbol": sym, **{k: v[k] for k in (
                        "lenh_mua_id", "lenh_ban_id", "kl", "gia_mua", "gia_ban", "phan_quyet_dinh",
                        "phan_thuc_hien", "phi_thue", "ket_qua")}})
        df = pd.DataFrame(rows)
        with self.conn:
            self.conn.execute("DELETE FROM vong")
            if len(df):
                df.to_sql("vong", self.conn, if_exists="append", index=False)
        return df

    def ds_vong(self, che_do: str | None = None) -> pd.DataFrame:
        sql, p = "SELECT * FROM vong", []
        if che_do:
            sql += " WHERE che_do=?"
            p.append(che_do)
        return pd.read_sql_query(sql + " ORDER BY id", self.conn, params=p)

    # ------------------------------------------------------------ xuất
    def xuat_csv(self, thu_muc: Path) -> list[Path]:
        thu_muc.mkdir(parents=True, exist_ok=True)
        out = []
        canh_bao = ["# San pham hoc tap. Chi danh gia cach dat lenh tren lenh ao. Khong phai khuyen nghi dau tu."]
        for bang in ("lenh", "khop", "vong", "phieu", "ke_hoach", "lenh_dk"):
            df = pd.read_sql_query(f"SELECT * FROM {bang}", self.conn)
            df = df.drop(columns=[c for c in ("trang_thai_json", "phieu_json", "ket_qua_json") if c in df])
            p = thu_muc / f"nhat_ky_{bang}.csv"
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                f.write(canh_bao[0] + "\n")
                df.to_csv(f, index=False)
            out.append(p)
        return out
