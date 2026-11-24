"""
Nhật ký huấn luyện trên sàn mô phỏng:

  tong_ket_buoi   tổng kết MỘT lần mô phỏng: số liệu, radar thói quen, nhận xét có bằng chứng, kết luận
  tong_hop        số liệu cộng dồn mọi lần mô phỏng (thẻ tổng quan + thông tin tài chính)
  tien_trien      người dùng đã thay đổi thế nào qua các ngày tập. CHỈ kết luận khi đủ số lần tập,
                  trải đủ dài và có trục đổi đủ lớn (thong_so.json > tien_trien); chưa đủ thì chỉ nhận xét
  khau_vi         khẩu vị rủi ro trong CÁCH đặt lệnh (không đánh giá việc chọn mã, không phải tư vấn đầu tư)
  de_xuat         gợi ý cho các lần tập tới, suy ra từ trục radar cao

Đều là luật có thể kiểm tra lại (mỗi nhận xét chỉ ra được các lệnh làm căn cứ), không phải mô hình học máy.
"""

import json
import math
from datetime import date, datetime

import numpy as np
import pandas as pd

from src import cau_hinh as CH
from src.luat import hose as H
from src.phan_tich.mo_phong import danh_muc as DM
from src.phan_tich.huan_luyen import nhan_xet as HL

# ---------------------------------------------------------------- mô tả trục (hiện khi rê chuột lên radar)
MO_TA_HL = {
    "H1": "Tỷ lệ lệnh đặt ngay sau khi giá vừa chạy mạnh cùng chiều, hoặc khi giá sát trần/sàn.",
    "H2": "Tỷ lệ lệnh vẫn đặt khi phiếu kiểm tra có trục đỏ.",
    "H3": "Trong các lúc spread rộng, tỷ lệ bạn vẫn dùng lệnh khớp ngay.",
    "H4": "Cách bạn đặt so với 4 cách đặt khác cùng lúc (0 = rẻ nhất). Cần bật so sánh C2.",
    "H5": "Phần chi phí đến từ phần lệnh không khớp rồi giá chạy mất.",
    "H6": "Tỷ lệ giá trị lệnh đặt trong 2 khung giờ thanh khoản kém nhất của mã.",
}
TEN_HL = dict(HL.TRUC_HL)
NAC_HL = [(0, 25, "Tốt", "Thói quen này gần như không làm bạn tốn thêm."),
          (25, 50, "Bình thường", "Thỉnh thoảng xảy ra; chưa đáng lo."),
          (50, 75, "Cần chú ý", "Lặp lại khá thường xuyên và bắt đầu làm tăng chi phí."),
          (75, 101, "Đáng lo", "Thói quen tốn kém rõ ràng; nên ưu tiên sửa.")]

TRUC_KV = [("K1", "Trả giá để khớp nhanh", "Tỷ lệ lệnh chủ động (MTL, hoặc LO chạm giá đối ứng) trên tổng số lệnh. Đo hành vi lấy "
                                     "thanh khoản, không phải chi phí spread chính xác của từng lệnh."),
           ("K2", "Chấp nhận sổ mỏng", "Tỷ lệ lệnh đặt khi trục Độ mỏng sổ lệnh từ mức vàng trở lên."),
           ("K3", "Theo giá biến động", "Tỷ lệ lệnh đặt khi trục Biến động hiện tại từ mức vàng trở lên."),
           ("K4", "Quy mô lệnh", "Giá trị lệnh so với độ sâu 3 bước giá phía đối ứng (trung vị, 100 = bằng độ sâu)."),
           ("K5", "Hủy lệnh chờ", "Tỷ lệ lệnh LO chờ bị bạn tự hủy trước khi khớp đủ. Hủy có thể hợp lý (giá, thông tin "
                                     "đổi); nên đọc cùng trục Trả giá để khớp nhanh, không tự suy ra động cơ."),
           ("K6", "Tần suất giao dịch", "Số lệnh mỗi giờ sàn ảo (10 lệnh/giờ = 100). Mô tả nhịp giao dịch; "
                                     "10 lệnh/giờ là mốc quy ước, không tự kết luận giao dịch quá mức."),
           ("K7", "Dồn vốn một lần", "Lệnh mua lớn nhất so với tổng tài sản ảo, trung bình các lần tập (50% tài sản trong "
                                     "một lệnh = 100). Đo mức tập trung vốn trong một quyết định, không phải mức lỗ tối đa (xem D2).")]
NAC_KV = [(0, 30, "Thấp", "Rất thận trọng ở khía cạnh này."),
          (30, 50, "Trung bình", "Cân bằng giữa chi phí và tốc độ."),
          (50, 70, "Khá cao", "Chấp nhận rủi ro thực hiện đáng kể."),
          (70, 101, "Cao", "Rủi ro thực hiện cao, dễ tốn chi phí.")]

DE_XUAT_CHIA = ("Tránh dồn vốn (all-in): chia lệnh mua thành 3–5 phần (phần đầu 20–35%), giải ngân dần khi điều kiện "
                "thuận lợi; khi bán cũng chia nhiều lần thay vì bán hết ở một mức giá.")
DE_XUAT = {
    "H1": "Khi giá vừa chạy mạnh cùng chiều lệnh của bạn, chờ 1–2 phút (hoặc đến khi trục Biến động hết vàng) rồi mới đặt.",
    "H2": "Coi trục đỏ là tín hiệu dừng: chờ điều kiện tốt hơn, hoặc đổi sang LO chờ ở giá tốt nhất cùng phía.",
    "H3": "Khi spread rộng hơn 1 bước giá, đặt LO ở giá mua 1 / bán 1 thay vì MTL.",
    "H4": "Trước lệnh lớn, mở 'Xem chi tiết phiếu kiểm tra' → 'Ước tính chi phí các cách đặt khác' để chọn cách rẻ nhất.",
    "H5": "Lệnh chờ quá lâu đang làm bạn lỡ giá: đặt sát giá tốt nhất hơn, hoặc đặt mốc thời gian chờ tối đa.",
    "H6": "Tránh đặt lệnh lớn ở khung giờ thanh khoản kém (thường gần nghỉ trưa); tập riêng một buổi ở khung 11:00–11:30.",
}


def nac_cua(diem: float | None, nac=NAC_HL) -> tuple[str, str] | None:
    if diem is None or (isinstance(diem, float) and math.isnan(diem)):
        return None
    for tu, den, nhan, y in nac:
        if tu <= diem < den:
            return nhan, y
    return nac[-1][2], nac[-1][3]


def _f(x):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else float(x)


def _vn(x: float, le: int = 0) -> str:
    return f"{x:,.{le}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _p(x: float) -> str:
    return _vn(x, 2) + "%"


def _gio_thuc(ms_dau: int | None, ms_cuoi: int | None) -> float:
    """Số giờ sàn ảo đã mở (bỏ nghỉ trưa 11:30–13:00)."""
    if not ms_dau or not ms_cuoi or ms_cuoi <= ms_dau:
        return 0.0
    from src.phan_tich.mo_phong.dong_ho import tu_ms
    a, b = tu_ms(int(ms_dau)), tu_ms(int(ms_cuoi))
    phut = (b - a).total_seconds() / 60
    trua_a = a.replace(hour=11, minute=30, second=0, microsecond=0)
    trua_b = a.replace(hour=13, minute=0, second=0, microsecond=0)
    chong = max(0.0, (min(b, trua_b) - max(a, trua_a)).total_seconds() / 60)
    return max(0.0, (phut - chong) / 60)


def _phieu(js) -> dict:
    try:
        return json.loads(js) if isinstance(js, str) and js else {}
    except ValueError:
        return {}


def _diem_truc(p: dict, ma: str) -> float | None:
    for t in p.get("truc") or []:
        if t.get("ma") == ma:
            return _f(t.get("diem"))
    return None


def _chu_dong(row, p: dict) -> bool:
    return row["loai"] == "MTL" or bool((p.get("uoc_tinh") or {}).get("chu_dong"))


def _co_do(p: dict) -> bool:
    return any(t.get("mau") == "do" for t in p.get("truc") or [])


# ---------------------------------------------------------------- chia mua / chia bán
def phan_bo(l: pd.DataFrame, co_so: float, co_cp_san: int = 0) -> dict:
    """Cách phân bổ vốn của một lần mô phỏng: có dồn hết vào một lệnh (all-in) hay chia mua, chia bán.

    co_so: tổng tài sản ảo lúc mở sàn (vốn + giá trị cổ phiếu có sẵn). Tính trên ý định đặt (KL × giá đặt),
    vì kỷ luật nằm ở quyết định chia lệnh, không phụ thuộc lệnh có khớp hay không.
    """
    pb = CH.thong_so().get("phan_bo", {})
    out = {"all_in": [], "lenh_lon": [], "chia_mua": [], "mua_mot_lan": [], "ban_het": [], "chia_ban": [],
           "max_pct": None}
    if l is None or l.empty or not co_so:
        return out
    d = l.copy()
    d["gt_dat"] = d["kl"] * d["gia"].where(d["gia"].notna() & (d["loai"] == "LO"), d["p_d"]).fillna(0)
    d["pct"] = 100 * d["gt_dat"] / co_so
    mua = d[d["chieu"] == H.MUA].sort_values("ts_dat_ms")
    if len(mua):
        out["max_pct"] = float(mua["pct"].max())
    for _, r in mua.iterrows():
        if r["pct"] >= pb.get("canh_bao_mua_pct_tai_san", 50):
            out["all_in"].append({"id": int(r["id"]), "symbol": r["symbol"], "pct": float(r["pct"])})
        elif r["pct"] >= pb.get("lenh_lon_pct_tai_san", 30):
            out["lenh_lon"].append({"id": int(r["id"]), "symbol": r["symbol"], "pct": float(r["pct"])})
    for sym, g in mua.groupby("symbol"):
        tong = g["gt_dat"].sum()
        if tong <= 0:
            continue
        lon = 100 * g["gt_dat"].max() / tong
        if len(g) >= 2 and lon <= pb.get("chia_tot_lan_lon_nhat_pct", 60):
            khop = g[g["kl_khop_tt"] > 0]
            so_sanh = None
            if len(khop) >= 2:
                dau = float(khop.iloc[0]["gia_tb_tt"])
                tb = float((khop["kl_khop_tt"] * khop["gia_tb_tt"]).sum() / khop["kl_khop_tt"].sum())
                so_sanh = 100 * (tb - dau) / dau if dau else None
            out["chia_mua"].append({"symbol": sym, "so_lan": int(len(g)), "lon_nhat_pct": float(lon),
                                    "tong_pct": float(100 * tong / co_so), "gia_tb_vs_dau_pct": so_sanh})
        elif len(g) == 1 and 100 * tong / co_so >= pb.get("lenh_lon_pct_tai_san", 30):
            out["mua_mot_lan"].append({"symbol": sym, "id": int(g.iloc[0]["id"]), "pct": float(100 * tong / co_so)})
    ban = d[d["chieu"] == H.BAN].sort_values("ts_dat_ms")
    if len(ban) and co_cp_san:
        for sym, g in ban.groupby("symbol"):
            for _, r in g.iterrows():
                if 100 * r["kl"] / co_cp_san >= pb.get("ban_het_pct_co_phieu", 90) and \
                        r["pct"] >= pb.get("ban_het_toi_thieu_pct_tai_san", 15):
                    out["ban_het"].append({"id": int(r["id"]), "symbol": sym, "pct_cp": float(100 * r["kl"] / co_cp_san)})
            if len(g) >= 2:
                out["chia_ban"].append({"symbol": sym, "so_lan": int(len(g))})
    return out


def _nhan_xet_phan_bo(pbo: dict) -> list[dict]:
    so_lan = CH.thong_so().get("phan_bo", {}).get("so_lan_goi_y", "3–5")
    o = []
    if pbo["all_in"]:
        x = max(pbo["all_in"], key=lambda z: z["pct"])
        ids = [z["id"] for z in pbo["all_in"]]
        o.append({"loai": "vang", "lenh_ids": ids, "cau": (
            f"Lệnh #{x['id']} dồn {x['pct']:.0f}% tài sản ảo vào 1 lệnh mua {x['symbol']} (all-in)"
            + (f", cùng {len(ids) - 1} lệnh khác tương tự" if len(ids) > 1 else "") +
            f". Nên chia thành {so_lan} phần để giảm rủi ro thời điểm.")})
    for x in pbo["mua_mot_lan"]:
        if any(z["id"] == x["id"] for z in pbo["all_in"]):
            continue
        o.append({"loai": "xanh", "lenh_ids": [x["id"]], "cau": (
            f"Vị thế {x['symbol']} ({x['pct']:.0f}% tài sản ảo) được mua trong một lệnh duy nhất; nên chia 2–3 phần.")})
    for x in pbo["chia_mua"]:
        them = ""
        if x["gia_tb_vs_dau_pct"] is not None:
            v = x["gia_tb_vs_dau_pct"]
            them = (f"; giá vốn bình quân {'thấp hơn' if v < 0 else 'cao hơn'} lần mua đầu {abs(v):.2f}%".replace(".", ",")
                    if abs(v) >= 0.005 else "; giá vốn bình quân bằng lần mua đầu")
        o.append({"loai": "tot", "lenh_ids": [], "cau": (
            f"Bạn chia mua {x['symbol']} thành {x['so_lan']} lần, lần lớn nhất chiếm {x['lon_nhat_pct']:.0f}% giá trị mua"
            f"{them}. Đây là cách giải ngân của nhà đầu tư chuyên nghiệp.")})
    if pbo["ban_het"]:
        x = pbo["ban_het"][0]
        o.append({"loai": "vang", "lenh_ids": [z["id"] for z in pbo["ban_het"]], "cau": (
            f"Lệnh #{x['id']} bán {x['pct_cp']:.0f}% số cổ phiếu {x['symbol']} có sẵn trong MỘT lần; nên chia bán "
            f"{so_lan} lần để không bán hết ở một mức giá.")})
    for x in pbo["chia_ban"]:
        o.append({"loai": "tot", "lenh_ids": [], "cau": f"Bạn chia bán {x['symbol']} thành {x['so_lan']} lần."})
    return o


# ---------------------------------------------------------------- một lần mô phỏng
def ket_qua_ao(nk, buoi: dict, gia_cuoi=None) -> DM.TaiKhoan:
    """Tài khoản ảo lúc kết thúc lần mô phỏng. `gia_cuoi(symbol) -> giá` do giao diện cấp (có bộ nhớ đệm)."""
    l = nk.ds_lenh(buoi_tap_id=int(buoi["id"]))
    dau = buoi.get("dau")
    ma = sorted((set(l["symbol"]) if len(l) else set()) | {x["symbol"] for x in (dau or {}).get("vi_tri", [])})
    gia = {}
    if gia_cuoi is not None:
        for s in ma:
            try:
                gia[s] = gia_cuoi(s)
            except Exception:  # noqa: BLE001
                gia[s] = None
    for s in ma:   # thiếu giá cuối: dùng giá khớp/giá quyết định gần nhất của chính lệnh
        if not gia.get(s) and len(l) and (l["symbol"] == s).any():
            g = l[l["symbol"] == s]
            gia[s] = _f(g["p_e"].dropna().iloc[-1]) if g["p_e"].notna().any() else _f(g["p_d"].iloc[-1])
    return DM.tinh(l, buoi.get("von_ao") or CH.tham_so("mo_phong", "von_mac_dinh"), buoi.get("phi_pct") or 0.15,
                   int(buoi.get("co_cp_san") or 0), gia, gia, ma if not dau else [], dau=dau,
                   bay_gio_ms=buoi.get("ket_thuc_ms") or buoi.get("dong_ho_ms"))


def _nhan_xet_buoi(l: pd.DataFrame, d: pd.DataFrame, ph: pd.DataFrame, kho=None) -> list[dict]:
    out = []
    if len(d):
        pj = d["phieu_json"].apply(_phieu)
        do = pj.apply(_co_do)
        if do.any():
            vi, con = d[do], d[~do]
            a, b = vi["tong_pct"].median(), (con["tong_pct"].median() if len(con) else None)
            cau = f"{int(do.sum())}/{len(d)} lệnh đặt khi phiếu có trục đỏ; các lệnh này tốn trung vị {_p(a)}"
            cau += f", so với {_p(b)} ở các lệnh khác." if b is not None else "."
            # chỉ là cảnh báo khi nhóm trục đỏ thật sự tốn hơn; rẻ hơn hoặc bằng thì chỉ ghi nhận (không làm nhận xét chính)
            out.append({"loai": "vang" if b is None or a > b else "xanh", "cau": cau,
                        "lenh_ids": [int(x) for x in vi["id"]]})
        else:
            out.append({"loai": "tot", "cau": f"Cả {len(d)} lệnh đều đặt khi phiếu không có trục đỏ.",
                        "lenh_ids": []})
        cd = d.apply(lambda r: _chu_dong(r, _phieu(r["phieu_json"])), axis=1)
        if cd.any() and (~cd).any():
            a, b = d[cd]["tong_pct"].median(), d[~cd]["tong_pct"].median()
            if b < a:
                out.append({"loai": "tot" if (~cd).sum() >= cd.sum() else "xanh",
                            "cau": f"Lệnh LO chờ của bạn tốn trung vị {_p(b)}, rẻ hơn lệnh khớp ngay ({_p(a)}) "
                                   f"khoảng {_p(a - b)}.", "lenh_ids": [int(x) for x in d[~cd]["id"]]})
            else:
                out.append({"loai": "xanh", "cau": f"Lần này lệnh khớp ngay ({_p(a)}) không đắt hơn lệnh chờ "
                                                   f"({_p(b)}): lệnh chờ đã để lỡ giá.",
                            "lenh_ids": [int(x) for x in d[~cd]["id"]]})
        if len(d) >= 3:
            x = d.loc[d["tong_pct"].idxmax()]
            tv = d["tong_pct"].median()
            if x["tong_pct"] > max(2 * tv, tv + 0.1):
                p = _phieu(x["phieu_json"])
                do_x = [t["ten_hien_thi"].lower() for t in p.get("truc") or [] if t.get("mau") == "do"]
                ly_do = f" khi trục {', '.join(do_x)} đỏ" if do_x else ""
                out.append({"loai": "vang", "cau": (
                    f"Lệnh #{int(x['id'])} ({'mua' if x['chieu'] == H.MUA else 'bán'} {_vn(x['kl'])} {x['loai']}) "
                    f"đặt{ly_do}: tốn {_p(x['tong_pct'])}, so với trung vị {_p(tv)} của buổi."),
                    "lenh_ids": [int(x["id"])]})
        co_hoi = d["shortfall_json"].apply(lambda s: json.loads(s).get("co_hoi", 0) if s else 0)
        if (co_hoi > 0).any() and d["tong_dong"].clip(lower=0).sum() > 0:
            p = 100 * co_hoi.clip(lower=0).sum() / d["tong_dong"].clip(lower=0).sum()
            if p >= 30:
                out.append({"loai": "vang", "cau": f"{p:.0f}% chi phí buổi này đến từ phần lệnh không khớp "
                                                   "rồi giá chạy mất.", "lenh_ids": [int(x) for x in
                                                                                     d[co_hoi > 0]["id"]]})
    if len(ph):
        dung = ph[(ph["quyet_dinh"] == "KHONG_DAT") & ((ph["so_truc_do"] > 0) | (ph["so_truc_vang"] > 0))]
        if len(dung):
            gio = ", ".join(sorted({datetime.fromtimestamp(t / 1000, CH.VN_TZ).strftime("%H:%M")
                                    for t in dung["ts_du_lieu_ms"]})[:4])
            out.append({"loai": "tot", "cau": f"Bạn đã bấm Không đặt {len(dung)} lần khi phiếu báo vàng/đỏ "
                                              f"(lúc {gio}).", "lenh_ids": []})
    if len(d) >= CH.tham_so("huan_luyen", "toi_thieu_lenh"):
        for x in HL.nhan_xet(d, kho):
            if x["ma"] == "H2":      # đã có câu riêng về trục đỏ ở trên
                continue
            out.append({"loai": "vang", "cau": x["cau"], "lenh_ids": x["lenh_ids"]})
    if len(l) and not len(d):
        out.append({"loai": "xanh", "cau": "Các lệnh của lần này chưa kết thúc nên chưa chấm chi phí.",
                    "lenh_ids": []})
    return out


def tong_ket_buoi(nk, buoi_id: int, conn_th=None, gia_cuoi=None, truoc: pd.DataFrame | None = None) -> dict:
    """Tổng kết một lần mô phỏng. `truoc`: bảng tom_tat các lần trước (để so sánh); None = tự tính."""
    b = nk.buoi(buoi_id)
    if b is None:
        return {}
    l = nk.ds_lenh(buoi_tap_id=buoi_id)
    d = HL.chuan_bi(l) if len(l) else pd.DataFrame()
    ph = nk.ds_phieu()
    ph = ph[ph["buoi_tap_id"] == buoi_id] if len(ph) else ph
    kho = None
    if conn_th is not None:
        from src.phan_tich.thi_truong.moc import KhoMoc
        kho = KhoMoc(conn_th)
    tk = ket_qua_ao(nk, b, gia_cuoi)
    pbo = phan_bo(l, tk.von + tk.gt_co_san_dau, int(b.get("co_cp_san") or 0))
    kq = {"buoi": b, "so_lenh": len(l), "so_ket_thuc": len(d), "tai_khoan": tk,
          "khop_du": int((l["trang_thai"] == "KHOP_DU").sum()) if len(l) else 0,
          "mot_phan": int(((l["kl_khop_tt"] > 0) & (l["kl_khop_tt"] < l["kl"])).sum()) if len(l) else 0,
          "huy": int(l["trang_thai"].isin(["DA_HUY", "HUY_TU_DONG", "HET_HAN"]).sum()) if len(l) else 0,
          "dung_lai": int(((ph["quyet_dinh"] == "KHONG_DAT") & (ph["so_truc_do"] > 0)).sum()) if len(ph) else 0,
          "chi_phi_tv": _f(d["tong_pct"].median()) if len(d) else None,
          "chi_phi_dong": _f(d["tong_dong"].sum()) if len(d) else 0.0,
          "gio_san_ao": _gio_thuc(b.get("bat_dau_ms"), b.get("ket_thuc_ms") or b.get("dong_ho_ms")),
          "radar": HL.radar(d.sort_values("ts_dat_ms"), kho) if len(d) else None,
          "nhan_xet": _nhan_xet_phan_bo(pbo) + _nhan_xet_buoi(l, d, ph, kho), "lenh": l, "da": d,
          "can_cu": HL.can_cu(d, HL.radar(d.sort_values("ts_dat_ms"), kho)) if len(d) else {},
          "phan_bo": pbo}
    # so với các lần trước
    if truoc is None:
        ds = nk.ds_buoi_tap()
        truoc_cp = []
        for _, r in ds[ds["id"] < buoi_id].iterrows():
            dd = HL.chuan_bi(nk.ds_lenh(buoi_tap_id=int(r["id"])))
            if len(dd):
                truoc_cp.append(float(dd["tong_pct"].median()))
    else:
        truoc_cp = [x for x in truoc[truoc["id"] < buoi_id]["chi_phi_tv"].dropna()]
    kq["chi_phi_truoc_tb"] = float(np.mean(truoc_cp)) if truoc_cp else None
    kq["ket_luan"] = _ket_luan_buoi(kq, truoc_cp)
    return kq


def _ket_luan_buoi(kq: dict, truoc_cp: list) -> str:
    if not kq["so_lenh"]:
        return "Lần này bạn chưa đặt lệnh nào, nên chưa có gì để chấm."
    if kq["chi_phi_tv"] is None:
        return "Các lệnh chưa kết thúc nên chưa chấm được chi phí thực hiện."
    cp = kq["chi_phi_tv"]
    cau = []
    if truoc_cp:
        tb = float(np.mean(truoc_cp))
        if cp <= min(truoc_cp):
            cau.append(f"Lần tập tốt nhất đến nay về chi phí: {_p(cp)} mỗi lệnh (trung bình trước đó {_p(tb)}).")
        elif cp < tb:
            cau.append(f"Chi phí thực hiện trung vị {_p(cp)} mỗi lệnh, tốt hơn trung bình các lần trước ({_p(tb)}).")
        else:
            cau.append(f"Chi phí thực hiện trung vị {_p(cp)} mỗi lệnh, cao hơn trung bình các lần trước ({_p(tb)}).")
    else:
        cau.append(f"Lần tập đầu tiên: chi phí thực hiện trung vị {_p(cp)} mỗi lệnh. Các lần sau sẽ được so với mốc này.")
    tk = kq["tai_khoan"]
    thuc_hien = -kq["chi_phi_dong"]
    cau.append(f"Kết quả ảo {'+' if tk.lai_lo >= 0 else '−'}{_vn(abs(tk.lai_lo))} đ; trong đó phần do cách đặt lệnh "
               f"{'+' if thuc_hien >= 0 else '−'}{_vn(abs(thuc_hien))} đ (phần còn lại do chọn mã, chọn thời điểm, "
               "không được chấm).")
    r = kq.get("radar") or {}
    cao = sorted([(v, k) for k, v in r.items() if v is not None and v >= 50], reverse=True)
    if (kq.get("phan_bo") or {}).get("all_in"):
        cau.append("Việc cần sửa trước tiên: đừng all-in. " + DE_XUAT_CHIA)
    elif cao:
        cau.append(f"Việc cần sửa: {TEN_HL[cao[0][1]].lower()} ({cao[0][0]:.0f} điểm). " + DE_XUAT[cao[0][1]])
    return " ".join(cau)


# ---------------------------------------------------------------- tổng hợp mọi lần
def gan_nhat(bang: pd.DataFrame, n: int | None) -> pd.DataFrame:
    """`n` lần tập gần nhất (theo mã lần tăng dần); n rỗng/0 = tất cả."""
    return bang.sort_values("id").tail(int(n)) if n and len(bang) > n else bang


def lan_cua(nk) -> dict[int, int]:
    """buoi_tap_id -> mã LẦN TẬP (id phiên đầu của chuỗi). Một lần tập gồm mọi phiên nối nhau bằng "Sang phiên kế tiếp"."""
    ds = nk.ds_buoi_tap()
    if ds.empty:
        return {}
    return {int(i): int(c) for i, c in zip(ds["id"], ds["chuoi_id"].fillna(ds["id"]))}


def _theo_lan(nk, l: pd.DataFrame) -> pd.DataFrame:
    """Gán buoi_tap_id = mã lần tập để mọi thống kê gộp các phiên của cùng một lần tập."""
    if not len(l):
        return l
    m = lan_cua(nk)
    return l.assign(buoi_tap_id=l["buoi_tap_id"].map(lambda x: m.get(int(x), int(x)) if pd.notna(x) else x))


def bang_buoi(nk) -> pd.DataFrame:
    """Mỗi LẦN TẬP một dòng (gộp các phiên của chuỗi) cho danh sách 'Các lần mô phỏng' và tiến triển.
    ket_thuc_ms trống khi phiên cuối còn mở."""
    ds = nk.ds_buoi_tap()
    if ds.empty:
        return pd.DataFrame()
    ds = ds.assign(lan=ds["chuoi_id"].fillna(ds["id"]).astype(int)).sort_values("id")
    tat_ca = _theo_lan(nk, nk.ds_lenh())
    rows = []
    for lan, g in ds.groupby("lan", sort=True):
        b, cuoi = g.iloc[0], g.iloc[-1]
        l = tat_ca[tat_ca["buoi_tap_id"] == lan] if len(tat_ca) else tat_ca
        d = HL.chuan_bi(l) if len(l) else pd.DataFrame()
        r = HL.radar(d.sort_values("ts_dat_ms")) if len(d) else {}
        tao = str(b["tao_luc"] or "")[:10]
        gio_lan = float(sum(_gio_thuc(x["bat_dau_ms"], x["ket_thuc_ms"] if pd.notna(x["ket_thuc_ms"])
                                      else x.get("dong_ho_ms")) for _, x in g.iterrows()))
        von_lan = float(b.get("von_ao") or CH.tham_so("mo_phong", "von_mac_dinh"))
        kv = _khau_vi_cua(l, gio_lan, {int(lan): von_lan}) if len(l) else {k: None for k, _, _ in TRUC_KV}
        rows.append({"id": int(lan), "ngay_tap": tao, "ngay_du_lieu": b["ngay_du_lieu"],
                     "den_ngay": cuoi["ngay_du_lieu"], "so_phien": int(len(g)), "buoi_ids": [int(x) for x in g["id"]],
                     "kieu": b.get("kieu") or "QUA_KHU", "bat_dau_ms": b["bat_dau_ms"],
                     "ket_thuc_ms": cuoi["ket_thuc_ms"], "dong_ho_ms": cuoi.get("dong_ho_ms"),
                     "gio": float(sum(_gio_thuc(x["bat_dau_ms"], x["ket_thuc_ms"] if pd.notna(x["ket_thuc_ms"])
                                                else x.get("dong_ho_ms")) for _, x in g.iterrows())),
                     "von_ao": b.get("von_ao"),
                     "ma": ", ".join(sorted(set(l["symbol"])))[:40] if len(l) else (b["symbol"] or ""),
                     "so_lenh": len(l), "so_ket_thuc": len(d),
                     "chi_phi_tv": _f(d["tong_pct"].median()) if len(d) else None,
                     "chi_phi_dong": _f(d["tong_dong"].sum()) if len(d) else 0.0,
                     **{k: r.get(k) for k, _ in HL.TRUC_HL}, **kv})
    return pd.DataFrame(rows)


# Cách đặt lệnh của MỘT lần tập, bằng lời: (khóa, mô tả, đơn vị). K7 nhân 1/2 để ra % tài sản (50% tài sản = 100 điểm).
CACH_DAT = [("K1", "khớp ngay (MTL hoặc LO chạm giá đối ứng)", "% số lệnh"),
            ("K4", "lệnh trung vị so với độ sâu đối ứng", "%"),
            ("K5", "lệnh chờ tự hủy", "%"),
            ("K7", "lệnh mua lớn nhất", "% tài sản"),
            ("H2", "đặt khi phiếu có trục đỏ", "% số lệnh có phiếu")]


def _cach_dat(r) -> dict:
    return {k: (None if r.get(k) is None or pd.isna(r.get(k)) else float(r[k]) / (2 if k == "K7" else 1))
            for k, _, _ in CACH_DAT}


def tong_hop(nk, bang: pd.DataFrame | None = None) -> dict:
    bang = bang_buoi(nk) if bang is None else bang
    l = _theo_lan(nk, nk.ds_lenh())
    ph = nk.ds_phieu()
    l_sm = l[l["buoi_tap_id"].isin(bang["id"])] if len(l) and len(bang) else l.iloc[0:0]
    d = HL.chuan_bi(l_sm) if len(l_sm) else pd.DataFrame()
    out = {"so_buoi": int(len(bang)), "so_lenh": int(len(l_sm)),
           "gio_san_ao": float(bang["gio"].sum()) if len(bang) else 0.0,
           "khop_du": int((l_sm["trang_thai"] == "KHOP_DU").sum()) if len(l_sm) else 0,
           "mot_phan": int(((l_sm["kl_khop_tt"] > 0) & (l_sm["kl_khop_tt"] < l_sm["kl"])).sum()) if len(l_sm) else 0,
           "huy": int(l_sm["trang_thai"].isin(["DA_HUY", "HUY_TU_DONG", "HET_HAN"]).sum()) if len(l_sm) else 0,
           "chi_phi_tv": _f(d["tong_pct"].median()) if len(d) else None,
           "chi_phi_dong": _f(d["tong_dong"].sum()) if len(d) else 0.0,
           "dung_lai": int(((ph["quyet_dinh"] == "KHONG_DAT") & (ph["so_truc_do"] > 0) &
                            ph["buoi_tap_id"].notna()).sum()) if len(ph) else 0,
           "tu": bang["ngay_tap"].min() if len(bang) else None, "den": bang["ngay_tap"].max() if len(bang) else None}
    if len(d):
        sf = d["shortfall_json"].apply(json.loads)
        out["thanh_phan"] = {k: float(sf.apply(lambda x: x.get(k, 0) or 0).sum())
                             for k in ("cham_tre", "khop_lenh", "co_hoi", "phi", "thue")}
        out["gt_giao_dich"] = float((d["kl_khop_tt"] * d["gia_tb_tt"]).sum())
        out["ty_le_khop"] = float(d["kl_khop_tt"].sum() / d["kl"].sum() * 100) if d["kl"].sum() else None
    out["it_du_lieu"] = out["so_buoi"] < 3      # dưới 3 lần tập: kết quả chỉ mang tính tham khảo
    if len(d):
        d = d.sort_values("ts_dat_ms")
        out["radar"] = HL.radar(d)
        ids = list(dict.fromkeys(d["buoi_tap_id"].astype(int)))
        out["radar_dau"] = HL.radar(d[d["buoi_tap_id"].isin(ids[: len(ids) // 2])]) if len(ids) >= 2 else None
        out["nhan_xet"] = HL.nhan_xet(d) if len(d) >= CH.tham_so("huan_luyen", "toi_thieu_lenh") else []
        out["can_cu"] = HL.can_cu(d, out["radar"])
        # (số lần mắc, trên bao nhiêu lệnh / lần có thể mắc) cho kết luận bằng lời
        out["dem_hl"] = {"H1": (int(d["h1"].sum()), len(d)),
                         "H2": (int(d.loc[d["co_phieu"], "h2"].sum()), int(d["co_phieu"].sum())),
                         "H3": (int(d["h3"].sum()), int(d["r1_cao"].sum())),
                         "H5": (int((d["co_hoi"] > 0).sum()), len(d))}
    else:
        out["radar"] = None
    return out


# ---------------------------------------------------------------- tiến triển qua các ngày
def tien_trien(bang: pd.DataFrame) -> dict:
    cfg = CH.thong_so()["tien_trien"]
    # Hiện MỌI lần tập có đặt lệnh (lần ít lệnh ghi chú "ít lệnh"); chỉ phần kết luận chung mới cần lần đủ lệnh.
    so_lenh = bang.get("so_lenh", bang.get("so_ket_thuc")) if len(bang) else None
    hien = bang[so_lenh.fillna(0) >= 1].sort_values("id").reset_index(drop=True) if len(bang) else bang
    b = hien[hien["so_ket_thuc"] >= cfg["toi_thieu_lenh_buoi"]].copy() if len(hien) else hien
    truc = [k for k, _ in HL.TRUC_HL if k != "H4"]
    out = {"du": False, "so_buoi_dung": int(len(b)), "chuoi": hien, "moc": [], "doi": [], "tom_tat": "", "ly_do": ""}
    if len(hien) == 0:
        out["ly_do"] = "Chưa có lần tập nào có đặt lệnh. Sau vài lần tập, phần này sẽ cho thấy bạn thay đổi thế nào."
        return out
    # Mốc theo TỪNG LẦN mở sàn ảo (không theo ngày lịch, không theo phiên dữ liệu):
    # "lần 1 bạn như thế này, lần 2 bạn đã đổi..." -- tập nhiều lần trong một ngày hay cùng một phiên vẫn so được.
    truoc = None
    for i, r in hien.iterrows():
        tb = {k: _f(r[k]) for k in truc + ["chi_phi_tv"]}
        cd_lan = _cach_dat(r)
        mo_ta = f"{int(r.get('so_lenh') or r.get('so_ket_thuc') or 0)} lệnh; " + "; ".join(
            f"{ten} {cd_lan[k]:.0f}{'' if dv.startswith('%') else ' '}{dv}" for k, ten, dv in CACH_DAT
            if cd_lan[k] is not None)
        doi = []
        if truoc is not None:
            for k, ten, dv in CACH_DAT:
                a, c = truoc["cach"].get(k), cd_lan[k]
                if a is not None and c is not None and abs(c - a) >= 10:
                    doi.append(f"{ten} {'giảm' if c < a else 'tăng'} {a:.0f}→{c:.0f}{dv.split(' ')[0]}")
            for k in ("H1", "H3", "H5"):
                if tb[k] is not None and truoc[k] is not None and abs(tb[k] - truoc[k]) >= 10:
                    doi.append(f"{TEN_HL[k].lower()} {'giảm' if tb[k] < truoc[k] else 'tăng'} "
                               f"{truoc[k]:.0f}→{tb[k]:.0f} điểm")
        cp = f"; chi phí trung vị {_p(tb['chi_phi_tv'])}" if tb["chi_phi_tv"] is not None else ""
        if truoc is not None and tb["chi_phi_tv"] is not None and truoc["chi_phi_tv"] is not None:
            cp += f" (lần trước {_p(truoc['chi_phi_tv'])})"
        cau = (f"{mo_ta}{cp}." if truoc is None else
               (f"Đổi so với lần trước: {', '.join(doi)}{cp}. Cách đặt: {mo_ta}." if doi
                else f"Cách đặt gần như giữ nguyên ({mo_ta}){cp}."))
        if (r.get("so_ket_thuc") or 0) < cfg["toi_thieu_lenh_buoi"]:
            cau += (f" Ít lệnh ({int(r.get('so_ket_thuc') or 0)} lệnh đã kết thúc), chỉ để tham khảo; không tính vào "
                    "kết luận chung.")
        out["moc"].append({"lan": i + 1, "ngay": r["ngay_tap"], "ngay_du_lieu": r.get("ngay_du_lieu"),
                           "ids": [int(r["id"])], "cau": cau, "tb": tb, "cach": cd_lan})
        truoc = {**tb, "cach": cd_lan}
    b = b.reset_index(drop=True)
    if len(b) == 0:
        out["ly_do"] = (f"Chưa có lần tập nào đủ {cfg['toi_thieu_lenh_buoi']} lệnh đã kết thúc để kết luận chung; "
                        "dưới đây là nhận xét từng lần.")
        return out
    phan = max(2, len(b) // 3)
    dau, cuoi = b.head(phan), b.tail(phan)
    for k in truc:
        a, c = _f(dau[k].mean()), _f(cuoi[k].mean())
        if a is not None and c is not None:
            out["doi"].append({"ma": k, "ten": TEN_HL[k], "dau": a, "cuoi": c, "doi": c - a})
    cp_a, cp_c = _f(dau["chi_phi_tv"].mean()), _f(cuoi["chi_phi_tv"].mean())
    lon = [x for x in out["doi"] if abs(x["doi"]) >= cfg["nguong_doi_diem"]]
    # Cách đặt lệnh (khớp ngay, quy mô, hủy, dồn vốn): nhóm lần đầu so với nhóm lần gần nhất
    out["doi_cach"] = []
    for k, ten, dv in CACH_DAT[:4]:
        if k in b:
            a, c = _f(dau[k].mean()), _f(cuoi[k].mean())
            if a is not None and c is not None:
                a, c = (a / 2, c / 2) if k == "K7" else (a, c)
                out["doi_cach"].append({"ma": k, "ten": ten, "dv": dv.split(" ")[0], "dau": a, "cuoi": c})
    lon_cach = [x for x in out["doi_cach"] if abs(x["cuoi"] - x["dau"]) >= cfg["nguong_doi_diem"]]
    if len(b) < cfg["toi_thieu_buoi"]:
        out["ly_do"] = (f"Chưa đủ để kết luận: cần ít nhất {cfg['toi_thieu_buoi']} lần mở sàn ảo (mỗi lần từ "
                        f"{cfg['toi_thieu_lenh_buoi']} lệnh đã kết thúc); hiện có {len(b)} lần đủ lệnh trên "
                        f"{len(hien)} lần có đặt lệnh. "
                        "Dưới đây chỉ là nhận xét theo từng lần.")
        return out
    if not lon and not lon_cach:
        out["ly_do"] = (f"Đủ dữ liệu ({len(b)} lần tập) nhưng chưa trục nào đổi từ "
                        f"{cfg['nguong_doi_diem']} điểm trở lên: thói quen của bạn khá ổn định.")
        return out
    out["du"] = True
    tot = [x for x in lon if x["doi"] < 0]
    xau = [x for x in lon if x["doi"] > 0]
    cau = []
    if lon_cach:
        cau.append("Cách đặt lệnh đã đổi: " + ", ".join(
            f"{x['ten']} {x['dau']:.0f}→{x['cuoi']:.0f}{x['dv']}" for x in lon_cach) + ".")
    if tot:
        cau.append("Bạn đã tiến bộ rõ ở " + ", ".join(
            f"{x['ten'].lower()} ({x['dau']:.0f}→{x['cuoi']:.0f})" for x in sorted(tot, key=lambda x: x["doi"])) + ".")
    if xau:
        cau.append("Cần để ý vì đang tăng: " + ", ".join(
            f"{x['ten'].lower()} ({x['dau']:.0f}→{x['cuoi']:.0f})" for x in xau) + ".")
    if cp_a is not None and cp_c is not None:
        cau.append(f"Chi phí thực hiện trung vị {_p(cp_a)} → {_p(cp_c)}.")
    if any(x["ma"] == "H1" for x in tot):
        cau.append("Tóm lại: từ phản ứng theo giá (vào lệnh ngay khi giá chạy), bạn đã chuyển sang chờ điều kiện "
                   "rồi mới đặt.")
    elif any(x["ma"] == "H2" for x in tot):
        cau.append("Tóm lại: bạn đã nghe phiếu kiểm tra nhiều hơn, ít đặt lệnh khi có cảnh báo đỏ.")
    giu = [x for x in out["doi"] if abs(x["doi"]) < cfg["nguong_doi_diem"] and x["cuoi"] >= 50]
    if giu:
        cau.append("Chưa đổi nhiều: " + ", ".join(x["ten"].lower() for x in giu) + ".")
    out["tom_tat"] = " ".join(cau)
    return out


# ---------------------------------------------------------------- khẩu vị rủi ro khi đặt lệnh
def _khau_vi_cua(l: pd.DataFrame, gio_san: float, von: dict | None = None) -> dict:
    if l.empty:
        return {k: None for k, _, _ in TRUC_KV}
    pj = l["phieu_json"].apply(_phieu)
    cd = pd.Series([_chu_dong(r, p) for (_, r), p in zip(l.iterrows(), pj)], index=l.index)
    out = {"K1": 100 * cd.mean()}
    from src.phan_tich.huan_luyen.nhan_xet import so_lenh_that
    that = so_lenh_that(l["ngay_du_lieu"])        # K2, K4 đo theo sổ lệnh: bỏ lệnh trên phiên sổ lệnh ước tính (SSI)
    r2 = pj[that].apply(lambda p: _diem_truc(p, "R2"))
    out["K2"] = 100 * (r2.dropna() >= 75).mean() if r2.notna().any() else None
    r4 = pj.apply(lambda p: _diem_truc(p, "R4"))
    out["K3"] = 100 * (r4.dropna() >= 75).mean() if r4.notna().any() else None
    ty = pj[that].apply(lambda p: next((t.get("ty_le_lenh") for t in p.get("truc") or [] if t.get("ma") == "R2"),
                                       None))
    ty = pd.to_numeric(ty, errors="coerce").dropna()
    out["K4"] = float(min(100, 100 * ty.median())) if len(ty) else None
    cho = l[(l["loai"] == "LO") & ~cd]
    if len(cho):
        tu_huy = cho["trang_thai_json"].apply(lambda s: bool(_phieu(s).get("huy_yeu_cau_ms")))
        out["K5"] = 100 * tu_huy.mean()
    else:
        out["K5"] = None
    out["K6"] = float(min(100, 10 * len(l) / gio_san)) if gio_san > 0.05 else None
    out["K7"] = None
    if von:
        diem = []
        for bid, g in l.groupby("buoi_tap_id"):
            v = von.get(int(bid))
            m = g[g["chieu"] == H.MUA]
            if v and len(m):
                gt = (m["kl"] * m["gia"].where(m["gia"].notna() & (m["loai"] == "LO"), m["p_d"]).fillna(0)).max()
                diem.append(min(100.0, 2 * 100 * gt / v))
        out["K7"] = float(np.mean(diem)) if diem else None
    return {k: (None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)) for k, v in out.items()}


def can_cu_kv(l: pd.DataFrame, pj: pd.Series, cd: pd.Series, gio: float, t: dict) -> dict[str, str]:
    """Căn cứ từng trục khẩu vị bằng lời: đếm trên bao nhiêu lệnh, trục trống vì sao, điểm tăng khi nào."""
    n = len(l)
    ok = lambda k: "" if t.get(k) is None else f" → {t[k]:.0f} điểm"  # noqa: E731
    from src.phan_tich.huan_luyen.nhan_xet import so_lenh_that
    bo = int((~so_lenh_that(l["ngay_du_lieu"])).sum()) if n else 0
    r2 = pj[so_lenh_that(l["ngay_du_lieu"])].apply(lambda p: _diem_truc(p, "R2")).dropna() if n else pj
    r4 = pj.apply(lambda p: _diem_truc(p, "R4")).dropna()
    ghi_bo = f" Không tính {bo} lệnh trên phiên sổ lệnh ước tính (SSI)." if bo else ""
    cho = l[(l["loai"] == "LO") & ~cd]
    huy = int(cho["trang_thai_json"].apply(lambda s: bool(_phieu(s).get("huy_yeu_cau_ms"))).sum()) if len(cho) else 0
    return {
        "K1": f"{int(cd.sum())}/{n} lệnh khớp ngay (MTL, hoặc LO ở giá đối ứng){ok('K1')}. Tăng khi bạn ít đặt LO chờ.",
        "K2": (f"{int((r2 >= 75).sum())}/{len(r2)} lệnh đặt khi trục Độ mỏng sổ lệnh từ vàng{ok('K2')}." if len(r2)
               else "Trống: các lệnh chưa có điểm Độ mỏng sổ lệnh.") + ghi_bo,
        "K3": (f"{int((r4 >= 75).sum())}/{len(r4)} lệnh đặt khi trục Biến động từ vàng{ok('K3')}. Tăng khi bạn vào lệnh "
               "lúc giá đang dao động mạnh." if len(r4) else "Trống: các lệnh chưa có điểm Biến động (cần ≥ 15 phút dữ liệu "
               "trong ngày của mã lúc đặt)."),
        "K4": f"Trung vị giá trị lệnh / độ sâu 3 bước giá phía đối ứng{ok('K4')} (100 = lệnh bằng toàn bộ độ sâu)."
              + ghi_bo,
        "K5": (f"{huy}/{len(cho)} lệnh LO chờ bị bạn tự hủy{ok('K5')}. Tăng khi bạn hủy lệnh chờ trước khi khớp."
               if len(cho) else "Trống: chưa có lệnh LO chờ nào."),
        "K6": f"{n} lệnh trong {gio:.1f} giờ sàn ảo{ok('K6')} (10 lệnh/giờ = 100).",
        "K7": f"Lệnh mua lớn nhất so với tài sản ảo, trung bình các lần tập{ok('K7')} (một lệnh bằng 50% tài sản = 100).",
    }


def khau_vi(nk, bang: pd.DataFrame | None = None) -> dict:
    bang = bang_buoi(nk) if bang is None else bang
    l = _theo_lan(nk, nk.ds_lenh())
    l = l[l["buoi_tap_id"].notna()].sort_values(["buoi_tap_id", "ts_dat_ms"]) if len(l) else l
    if len(l) and len(bang):
        l = l[l["buoi_tap_id"].isin(bang["id"])]          # chỉ các lần tập đang xét (10/20/50 lần gần nhất...)
    gio = {int(r["id"]): r["gio"] for _, r in bang.iterrows()} if len(bang) else {}
    out = {"so_lenh": int(len(l)), "so_buoi": 0, "it_du_lieu": True, "truc": None, "truc_dau": None, "muc": None,
           "nghieng": None, "ket_luan": "",
           "chi_so": {}}
    if len(l) == 0:
        out["ket_luan"] = "Chưa có lệnh ảo nào trên sàn mô phỏng. Sau lần tập đầu tiên, hồ sơ hành vi đặt lệnh sẽ hiện ở đây."
        return out
    ids = list(dict.fromkeys(l["buoi_tap_id"].astype(int)))
    out["so_buoi"] = len(ids)
    out["it_du_lieu"] = len(ids) < 3
    nua = max(1, len(ids) // 2) if len(ids) > 1 else None
    von = {int(r["id"]): float(r["von_ao"] or CH.tham_so("mo_phong", "von_mac_dinh")) for _, r in bang.iterrows()} \
        if len(bang) else {}
    out["truc"] = _khau_vi_cua(l, sum(gio.get(i, 0) for i in ids), von)
    if nua:
        dau_ids = ids[:nua]
        out["truc_dau"] = _khau_vi_cua(l[l["buoi_tap_id"].isin(dau_ids)], sum(gio.get(i, 0) for i in dau_ids), von)
    v = [x for x in out["truc"].values() if x is not None]
    tb = float(np.mean(v)) if v else 0.0
    m = CH.tham_so("tien_trien", "khau_vi_muc")
    out["muc"] = "Thấp" if tb < m[0] else "Trung bình" if tb < m[1] else "Khá cao" if tb < m[2] else "Cao"
    t = out["truc"]
    chu_dong = np.mean([x for x in (t["K1"], t["K5"], t["K6"], t.get("K7")) if x is not None] or [0])
    out["nghieng"] = "chủ động" if chu_dong >= 50 else "thận trọng"
    out["diem_tb"] = tb
    ten = {k: n for k, n, _ in TRUC_KV}
    cao = sorted([(x, k) for k, x in t.items() if x is not None and x >= 50], reverse=True)
    thap = [k for k, x in t.items() if x is not None and x < 30]
    cau = []
    if cao:
        cau.append("Điểm nổi bật: " + ", ".join(f"{ten[k].lower()} ({x:.0f})" for x, k in cao) + ".")
    if thap:
        cau.append("Bạn thận trọng ở: " + ", ".join(ten[k].lower() for k in thap) + ".")
    if out["truc_dau"]:
        d0 = out["truc_dau"]
        doi = [(t[k] - d0[k], k) for k in t if t[k] is not None and d0.get(k) is not None and abs(t[k] - d0[k]) >= 10]
        if doi:
            cau.append("So với lúc mới dùng: " + ", ".join(
                f"{ten[k].lower()} {'giảm' if x < 0 else 'tăng'} {abs(x):.0f} điểm" for x, k in sorted(doi)) + ".")
    if t.get("K7") is not None and t["K7"] >= 60:
        cau.append("Bạn hay dồn phần lớn vốn vào một lệnh: mức tập trung vốn trong một quyết định cao. Đây không phải "
                   "mức lỗ tối đa; rủi ro theo dừng lỗ xem ở tiêu chí D2.")
    if t.get("K2") is not None and t["K2"] >= 50:
        cau.append("Điểm cần chú ý là thanh khoản: bạn thường đặt lệnh khi sổ lệnh đang mỏng (từ mức vàng), lúc đó chi phí "
                   "khớp dễ cao hơn.")
    out["ket_luan"] = " ".join(cau) or "Hành vi cân bằng, chưa có khía cạnh nào nổi bật."
    # chỉ số kèm theo
    d = HL.chuan_bi(l)
    pj = l["phieu_json"].apply(_phieu)
    cd = pd.Series([_chu_dong(r, p) for (_, r), p in zip(l.iterrows(), pj)], index=l.index)
    if len(d):
        out["chi_so"]["chi_phi_tv"] = _f(d["tong_pct"].median())
        if nua:
            dd = d[d["buoi_tap_id"].isin(ids[:nua])]
            out["chi_so"]["chi_phi_tv_dau"] = _f(dd["tong_pct"].median()) if len(dd) else None
        lo = d[(d["loai"] == "LO") & (d["trang_thai"] == "KHOP_DU") & d["ts_hieu_luc_ms"].notna()]
        lo = lo[~lo["id"].isin(l[cd]["id"])]
        if len(lo):
            out["chi_so"]["thoi_gian_khop_lo_giay"] = _f((lo["ts_ket_thuc_ms"] - lo["ts_hieu_luc_ms"]).median() / 1000)
    out["chi_so"]["ty_le_chu_dong"] = float(100 * cd.mean())
    out["can_cu"] = can_cu_kv(l, pj, cd, sum(gio.get(i, 0) for i in ids), t)
    if nua:
        m0 = l["buoi_tap_id"].isin(ids[:nua])
        out["chi_so"]["ty_le_chu_dong_dau"] = float(100 * cd[m0].mean()) if m0.any() else None
    return out
