"""
Huấn luyện viên: radar thói quen + nhận xét có bằng chứng (đặc tả mục 15).

Là bộ LUẬT, không phải mô hình học máy: mọi nhận xét chỉ ra được các lệnh làm căn cứ.
Cơ sở: Barber & Odean (2000, 2008) về giao dịch quá mức và mua theo sự chú ý; Harris (2003) về đánh đổi
giữa trả spread để khớp chắc và chờ để tiết kiệm.

Radar: 0 = tốt, 100 = xấu. Không có điểm tổng.
"""

import json
import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from src import cau_hinh as CH
from src.luat import hose as H
from src.phan_tich.thi_truong import chi_so as CS
from src.phan_tich.thi_truong import du_bao as DB
from src.phan_tich.thi_truong.moc import KhoMoc

TRUC_HL = [("H1", "Đuổi giá"), ("H2", "Bỏ qua cảnh báo"), ("H3", "Khớp ngay khi không cần"),
           ("H4", "Chi phí khớp"), ("H5", "Lỡ cơ hội"), ("H6", "Chọn giờ kém")]


def _vnp(x) -> str:
    """Phần trăm kiểu Việt Nam: 0.123 -> '0,12%'."""
    return f"{x:.2f}".replace(".", ",") + "%"


def _truc(phieu_json: str | None) -> dict:
    if not phieu_json:
        return {}
    p = json.loads(phieu_json)
    return {"diem": {t["ma"]: t.get("diem") for t in p.get("truc", [])},
            "mau": {t["ma"]: t.get("mau") for t in p.get("truc", [])},
            "thay_doi_5p": p.get("thay_doi_5p_pct"), "khung": p.get("khung"),
            "spread_pct": p.get("spread_pct")}


def _d(x, ma) -> float:
    v = (x.get("diem") or {}).get(ma)
    return -1.0 if v is None else float(v)


def so_lenh_that(ngay_du_lieu: pd.Series) -> pd.Series:
    """True nếu lệnh đặt trên phiên có sổ lệnh NEO thật; False nếu phiên dựng từ nến 1 phút SSI (sổ lệnh ước tính).
    Các trục đo theo sổ lệnh (spread, độ mỏng, quy mô so với độ sâu) chỉ tính trên lệnh có sổ thật."""
    from src.du_lieu import reader as R
    neo = {d.isoformat() for d in R.danh_sach_ngay()}
    return ngay_du_lieu.astype(str).str[:10].isin(neo)


def chuan_bi(lenh: pd.DataFrame) -> pd.DataFrame:
    """Thêm cờ hành vi cho từng lệnh đã kết thúc."""
    d = lenh[lenh["ts_ket_thuc_ms"].notna() & lenh["tong_pct"].notna()].copy()
    if d.empty:
        return d
    info = d["phieu_json"].apply(_truc)
    sf = d["shortfall_json"].apply(lambda s: json.loads(s) if isinstance(s, str) and s else {})
    d["co_hoi"] = sf.apply(lambda x: x.get("co_hoi", 0.0))
    d["khop_pct"] = sf.apply(lambda x: (x.get("khop_lenh_pct") or 0) + (x.get("cham_tre_pct") or 0))
    mua = d["chieu"] == H.MUA
    td = pd.to_numeric(info.apply(lambda x: x.get("thay_doi_5p")), errors="coerce")   # toàn None -> kiểu object: ép số
    cung_chieu = np.where(mua, td.fillna(0) > 0, td.fillna(0) < 0)
    # Đuổi giá: giá vừa chạy cùng chiều lệnh (5 phút >= ngưỡng %, hoặc trục Biến động từ vàng) rồi mới đặt; hoặc sát trần/sàn
    chay = (td.abs().fillna(0) >= CH.tham_so("huan_luyen", "duoi_gia_pct_5p")) | \
        (info.apply(lambda x: _d(x, "R4")) >= 75)
    d["h1"] = (chay & cung_chieu) | (info.apply(lambda x: _d(x, "R5")) >= 90)
    d["co_phieu"] = info.apply(lambda x: bool(x.get("mau")))   # lệnh có phiếu chấm được: người dùng đã thấy cảnh báo
    d["h2"] = info.apply(lambda x: "do" in (x.get("mau") or {}).values())
    d["r1_cao"] = (info.apply(lambda x: _d(x, "R1")) >= 75) & so_lenh_that(d["ngay_du_lieu"])
    d["h3"] = d["r1_cao"] & (info.apply(lambda x: _d(x, "R3")) >= 50)
    d["khung"] = [x.get("khung") or CS.khung_cua_phut(CS.phut_cua([t])[0]) for x, t in zip(info, d["ts_dat_ms"])]
    d["gia_tri"] = d["kl"] * d["p_d"].fillna(d["gia_tb_tt"])
    d["spread_pct"] = pd.to_numeric(info.apply(lambda x: x.get("spread_pct")), errors="coerce")
    return d


def _hang_c2(row) -> float | None:
    if not row.get("c2_json"):
        return None
    bang = json.loads(row["c2_json"])
    if not bang:
        return None
    med = [b["trung_vi_pct"] for b in bang if b.get("trung_vi_pct") is not None and not math.isnan(b["trung_vi_pct"])]
    if not med:
        return None
    return 100 * sum(m < row["tong_pct"] for m in med) / len(med)


def bo_sung_c2(nk, conn_th, d: pd.DataFrame, thu_muc: Path | None = None, toi_da: int = 30) -> None:
    """Tính bảng C2 cho các lệnh chưa có (giới hạn số lệnh mỗi lần để giao diện không chậm)."""
    if conn_th is None:
        return
    can = d[d["c2_json"].isna()].tail(toi_da)
    cache: dict = {}
    for _, r in can.iterrows():
        try:
            bang = DB.so_sanh_cach_dat(conn_th, r["symbol"], r["chieu"], float(r["gia_tri"]),
                                       date.fromisoformat(r["ngay_du_lieu"]), r["khung"], r["spread_pct"], thu_muc,
                                       toi_da=10, _cache=cache)
        except Exception:  # noqa: BLE001
            bang = None
        nk.luu_c2(int(r["id"]), bang.to_dict("records") if bang is not None else [])


def radar(d: pd.DataFrame, kho: KhoMoc | None = None) -> dict:
    if d.empty:
        return {ma: None for ma, _ in TRUC_HL}
    # H3 chỉ đo được khi đã gặp lúc spread rộng: chưa gặp thì để trống (không phải 0 điểm)
    # H2 chỉ tính trên lệnh có phiếu: lệnh không có phiếu thì không có cảnh báo để bỏ qua
    out = {"H1": 100 * d["h1"].mean(),
           "H2": 100 * d.loc[d["co_phieu"], "h2"].mean() if d["co_phieu"].any() else None,
           "H3": 100 * d["h3"].sum() / d["r1_cao"].sum() if d["r1_cao"].sum() else None}
    h4 = [x for x in d.apply(_hang_c2, axis=1) if x is not None and not math.isnan(x)]
    out["H4"] = float(np.median(h4)) if h4 else None
    duong = d["tong_dong"].clip(lower=0).sum()
    out["H5"] = min(100.0, 100 * d["co_hoi"].clip(lower=0).sum() / duong) if duong > 0 else None
    out["H6"] = None
    if kho is not None:
        kem, tong = 0.0, 0.0
        for _, r in d.iterrows():
            hs = kho.ho_so_khung(r["symbol"], date.fromisoformat(r["ngay_du_lieu"]))
            if hs.empty or r["khung"] is None:
                continue
            hai_kem = set(hs["gt_khop"].nsmallest(2).index)
            tong += r["gia_tri"]
            kem += r["gia_tri"] if r["khung"] in hai_kem else 0
        out["H6"] = 100 * kem / tong if tong else None
    return {k: (None if v is None else float(v)) for k, v in out.items()}


def can_cu(d: pd.DataFrame, r: dict) -> dict[str, str]:
    """Căn cứ của từng trục bằng lời: đếm được bao nhiêu lệnh, vì sao trống, làm gì thì điểm tăng."""
    n = len(d)
    if not n:
        return {ma: "Chưa có lệnh nào kết thúc." for ma, _ in TRUC_HL}
    pct = CH.tham_so("huan_luyen", "duoi_gia_pct_5p")
    ok = lambda x: "" if x is None else f" → {x:.0f} điểm"  # noqa: E731
    n_r1 = int(d["r1_cao"].sum())
    return {
        "H1": f"{int(d['h1'].sum())}/{n} lệnh đặt ngay sau khi giá chạy cùng chiều ≥ {pct:g}%/5 phút (hoặc trục Biến động "
              f"vàng/đỏ), hoặc khi sát trần/sàn{ok(r.get('H1'))}. Tăng khi bạn mua lúc giá vừa tăng nhanh, bán lúc vừa giảm nhanh.",
        "H2": (f"{int(d['h2'].sum())}/{int(d['co_phieu'].sum())} lệnh có phiếu kiểm tra vẫn đặt khi phiếu có trục đỏ"
               f"{ok(r.get('H2'))}." if d["co_phieu"].any() else "Trống: chưa lệnh nào có phiếu kiểm tra chấm được."),
        "H3": (f"{int(d['h3'].sum())}/{n_r1} lần spread rộng (trục Chi phí chênh lệch từ vàng) bạn vẫn dùng lệnh khớp ngay"
               f"{ok(r.get('H3'))}." if n_r1 else "Trống: chưa có lệnh nào đặt lúc spread rộng hơn bình thường "
               "(mã thanh khoản cao thường chỉ chênh 1 bước giá)."),
        "H4": ("Trung vị hạng chi phí so với 4 cách đặt khác cùng lúc" + ok(r.get("H4")) + "." if r.get("H4") is not None
               else "Trống: cần dữ liệu tổng hợp nhiều phiên NEO để ước tính chi phí các cách đặt khác (C2)."),
        "H5": (f"Phần chi phí do không khớp rồi giá chạy mất / tổng chi phí{ok(r.get('H5'))}. Tăng khi LO chờ xa giá rồi lỡ."
               if r.get("H5") is not None else "Trống: tổng chi phí các lệnh không dương, không có phần chi phí để chia."),
        "H6": ("Tỷ lệ giá trị lệnh đặt trong 2 khung giờ thanh khoản kém nhất" + ok(r.get("H6")) + "."
               if r.get("H6") is not None else "Trống: cần hồ sơ khung giờ của mã từ ≥5 phiên NEO đạt chất lượng."),
    }


def nhan_xet(d: pd.DataFrame, kho: KhoMoc | None = None) -> list[dict]:
    cfg = CH.thong_so()["huan_luyen"]
    if d.empty:
        return []
    out = []
    tv = lambda s: float(s.median()) if len(s) else 0.0  # noqa: E731

    def them(ma, mask, cau):
        vi = d[mask]
        con = d[~mask]
        if len(vi) < cfg["toi_thieu_bang_chung"]:
            return
        if 100 * len(vi) / len(d) < cfg["nguong_truc_pct"] and ma not in ("H3",):
            return
        if tv(vi["tong_pct"]) <= tv(con["tong_pct"]) and len(con):
            return
        out.append({"ma": ma, "cau": cau(vi, con), "lenh_ids": [int(x) for x in vi["id"]],
                    "tong_chi_phi": float(vi["tong_dong"].sum())})

    mua = d[d["chieu"] == H.MUA]
    them("H1", d["h1"], lambda vi, con: (
        f"{len(vi)}/{len(d)} lệnh của bạn đặt ngay sau khi giá vừa chạy mạnh cùng chiều (hoặc sát trần/sàn). "
        f"Các lệnh này tốn trung vị {_vnp(tv(vi['tong_pct']))}, so với {_vnp(tv(con['tong_pct']))} ở các lệnh khác."))
    them("H2", d["h2"], lambda vi, con: (
        f"Bạn đặt {len(vi)} lệnh khi phiếu có trục đỏ; các lệnh này tốn tổng "
        f"{vi['tong_dong'].sum():,.0f}".replace(",", ".") + f" đồng (trung vị {_vnp(tv(vi['tong_pct']))})."))
    if d["r1_cao"].sum() and 100 * d["h3"].sum() / d["r1_cao"].sum() >= cfg["nguong_truc_pct"]:
        them("H3", d["h3"], lambda vi, con: (
            f"Khi spread rộng, bạn vẫn dùng lệnh khớp ngay {len(vi)}/{int(d['r1_cao'].sum())} lần. "
            f"Chi phí khớp trung vị {_vnp(tv(vi['khop_pct']))}."))
    h4 = d.apply(_hang_c2, axis=1)
    if h4.notna().sum() >= cfg["toi_thieu_bang_chung"]:
        dat_hon = h4.fillna(0) > 50
        def c4(vi, con):
            chenh = []
            for _, r in vi.iterrows():
                bang = json.loads(r["c2_json"])
                tv_c2 = [b["trung_vi_pct"] for b in bang if b.get("trung_vi_pct") is not None]
                if tv_c2:
                    chenh.append(r["tong_pct"] - min(tv_c2))
            return (f"Trong {len(vi)}/{int(h4.notna().sum())} lệnh, cách bạn đặt tốn hơn cách rẻ nhất trong 4 cách "
                    f"cùng lúc trung bình {_vnp(np.mean(chenh))}.")
        them("H4", dat_hon, c4)
    duong = d["tong_dong"].clip(lower=0).sum()
    if duong > 0:
        p = 100 * d["co_hoi"].clip(lower=0).sum() / duong
        if p >= cfg["nguong_truc_pct"]:
            them("H5", d["co_hoi"] > 0, lambda vi, con: (
                f"{p:.0f}% chi phí của bạn đến từ phần lệnh không khớp rồi giá chạy mất."))
    return sorted(out, key=lambda x: -x["tong_chi_phi"])[: cfg["toi_da_nhan_xet"]]


def tong_ket(nk, conn_th=None, che_do: str | None = None, symbol: str | None = None, tu_ngay=None, den_ngay=None,
             tinh_c2: bool = False, thu_muc: Path | None = None) -> dict:
    lenh = nk.ds_lenh(che_do, symbol, tu_ngay, den_ngay)
    d = chuan_bi(lenh)
    kho = KhoMoc(conn_th) if conn_th is not None else None
    if tinh_c2 and len(d):
        bo_sung_c2(nk, conn_th, d, thu_muc)
        lenh = nk.ds_lenh(che_do, symbol, tu_ngay, den_ngay)
        d = chuan_bi(lenh)
    toi_thieu = CH.tham_so("huan_luyen", "toi_thieu_lenh")
    kq = {"so_lenh": len(d), "du_de_ve": len(d) >= toi_thieu, "can_them": max(0, toi_thieu - len(d)),
          "radar": None, "radar_dau": None, "radar_sau": None, "nhan_xet": []}
    ph = nk.ds_phieu(che_do)
    kq["dung_dung_luc"] = int(((ph["quyet_dinh"] == "KHONG_DAT") & (ph["so_truc_do"] > 0)).sum()) if len(ph) else 0
    if len(d):
        kq["tong_chi_phi"] = float(d["tong_dong"].sum())
        kq["tong_co_so"] = float((d["kl"] * d["p_d"]).sum())
        kq["chi_phi_tv_pct"] = float(d["tong_pct"].median())
        sf = d["shortfall_json"].apply(json.loads)
        kq["thanh_phan"] = {k: float(sf.apply(lambda x: x.get(k, 0)).sum())
                            for k in ("cham_tre", "khop_lenh", "co_hoi", "phi", "thue")}
    if kq["du_de_ve"]:
        d = d.sort_values("ts_dat_ms")
        kq["radar"] = radar(d, kho)
        nua = len(d) // 2
        kq["radar_dau"], kq["radar_sau"] = radar(d.iloc[:nua], kho), radar(d.iloc[nua:], kho)
        kq["nhan_xet"] = nhan_xet(d, kho)
        if not kq["nhan_xet"]:
            kq["khong_co_nhan_xet"] = f"Chưa thấy thói quen tốn kém rõ ràng trong {len(d)} lệnh."
    return kq
