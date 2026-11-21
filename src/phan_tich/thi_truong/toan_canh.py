"""
XEM NHANH (khối trong Thị trường chuyên sâu): số liệu phát lại một phiên toàn HOSE theo nhóm ngành.

  nhom_nganh(nganh, ten)     gom ~55 ngành chi tiết của SSI thành 15 nhóm dễ đọc; mã SSI chưa gắn ngành thì đoán theo
                             tên công ty ("Ngân hàng ...", "Chứng khoán ...") — không đoán được thì "Khác"
  bang_ma / bang_nhom        so sánh theo nhóm ngành tại một thời điểm: %, tăng/giảm, giá trị, đóng góp điểm VN-Index
  khung_xem_nhanh(ngay, dm)  phát lại một phiên đã kết thúc: % từng mã và VN-Index theo từng phút

Chỉ mô tả, không phải khuyến nghị đầu tư.
"""

import numpy as np
import pandas as pd

NHOM: dict[str, list[str]] = {
    "Ngân hàng": ["Ngân hàng"],
    "Chứng khoán": ["Môi giới chứng khoán", "Tài chính cá nhân"],
    "Bảo hiểm": ["Bảo hiểm phi nhân thọ", "Bảo hiểm nhân thọ"],
    "Bất động sản": ["Bất động sản", "Tư Vấn, Định giá, Môi giới Bất động sản"],
    "Xây dựng & VLXD": ["Xây dựng", "Vật liệu xây dựng & Nội thất"],
    "Thép": ["Thép và sản phẩm thép"],
    "Dầu khí": ["Sản xuất và Khai thác dầu khí", "Thiết bị và Dịch vụ Dầu khí", "Phân phối xăng dầu & khí đốt"],
    "Điện & nước": ["Sản xuất & Phân phối Điện", "Nước"],
    "Hóa chất & nhựa": ["Sản phẩm hóa dầu, Nông dược & Hóa chất khác", "Nhựa, cao su & sợi", "Containers & Đóng gói",
                        "Sản xuất giấy", "Lốp xe"],
    "Thực phẩm & đồ uống": ["Thực phẩm", "Nuôi trồng nông & hải sản", "Đồ uống & giải khát", "Sản xuất bia"],
    "Bán lẻ & tiêu dùng": ["Bán lẻ phức hợp", "Phân phối hàng chuyên dụng", "Hàng cá nhân", "Hàng May mặc",
                           "Thiết bị gia dụng", "Đồ gia dụng một lần", "Đồ chơi", "Dịch vụ tiêu dùng chuyên ngành",
                           "Sản xuất ô tô", "Lâm sản và Chế biến gỗ", "Khách sạn", "Dịch vụ giải trí",
                           "Giải trí & Truyền thông", "Sách, ấn bản & sản phẩm văn hóa"],
    "Vận tải & logistics": ["Vận tải Thủy", "Kho bãi, hậu cần và bảo dưỡng", "Dịch vụ vận tải", "Chuyển phát nhanh",
                            "Dịch vụ hàng không", "Vận tải hành khách & Du lịch"],
    "Công nghệ & viễn thông": ["Phần mềm", "Internet", "Thiết bị viễn thông", "Hàng điện & điện tử"],
    "Công nghiệp": ["Máy công nghiệp", "Thiết bị điện", "Công nghiệp phức hợp", "Khai khoáng"],
    "Y tế": ["Dược phẩm", "Chăm sóc y tế", "Thiết bị y tế"],
}
_TU_NGANH = {n: k for k, ds in NHOM.items() for n in ds}
# SSI chưa gắn ngành cho một số mã (kể cả ACB, BID, CTG): đoán theo tên công ty, theo thứ tự (từ khóa cụ thể trước)
_TU_TEN = [("ngân hàng", "Ngân hàng"), ("chứng khoán", "Chứng khoán"), ("bảo hiểm", "Bảo hiểm"),
           ("bảo việt", "Bảo hiểm"), ("bảo minh", "Bảo hiểm"), ("thủy điện", "Điện & nước"),
           ("nhiệt điện", "Điện & nước"), ("cấp nước", "Điện & nước"), ("dầu khí", "Dầu khí"), ("xăng", "Dầu khí"),
           ("lọc hóa dầu", "Dầu khí"), ("cng", "Dầu khí"), ("bất động sản", "Bất động sản"), ("địa ốc", "Bất động sản"),
           ("thép", "Thép"), ("xây dựng", "Xây dựng & VLXD"), ("hạ tầng", "Xây dựng & VLXD"),
           ("công trình", "Xây dựng & VLXD"), ("gỗ", "Xây dựng & VLXD"), ("nhựa", "Hóa chất & nhựa"),
           ("hóa chất", "Hóa chất & nhựa"), ("phân bón", "Hóa chất & nhựa"), ("cao su", "Hóa chất & nhựa"),
           ("thủy sản", "Thực phẩm & đồ uống"), ("nông nghiệp", "Thực phẩm & đồ uống"), ("nông sản", "Thực phẩm & đồ uống"),
           ("lương thực", "Thực phẩm & đồ uống"), ("rau quả", "Thực phẩm & đồ uống"), ("bia", "Thực phẩm & đồ uống"),
           ("cảng", "Vận tải & logistics"), ("hàng không", "Vận tải & logistics"), ("vận tải", "Vận tải & logistics"),
           ("công nghệ", "Công nghệ & viễn thông"), ("cmc", "Công nghệ & viễn thông"), ("viễn thông", "Công nghệ & viễn thông"),
           ("khoáng sản", "Công nghiệp"), ("auto", "Bán lẻ & tiêu dùng"), ("du lịch", "Bán lẻ & tiêu dùng"),
           ("khách sạn", "Bán lẻ & tiêu dùng"), ("thương mại", "Bán lẻ & tiêu dùng")]


def nhom_nganh(nganh, ten) -> str:
    if isinstance(nganh, str) and nganh.strip() in _TU_NGANH:
        return _TU_NGANH[nganh.strip()]
    t = str(ten or "").lower()
    return next((nhom for tu, nhom in _TU_TEN if tu in t), "Khác")


def bang_ma(d: pd.DataFrame, dm: pd.DataFrame, cs_tc: float | None, ten_fn=None) -> pd.DataFrame:
    """`d`: ảnh chụp bảng giá (symbol, last_price, tc, total_val); `dm`: danh mục SSI (symbol, nganh, ten, kl_niem_yet).
    Mỗi mã một dòng: pct, vốn hóa, đóng góp điểm VN-Index (ước tính) = chỉ số tham chiếu × (vốn hóa − vốn hóa tham
    chiếu) / Σ vốn hóa tham chiếu (khối lượng niêm yết, chưa điều chỉnh free-float như HOSE), và nhóm ngành."""
    x = d[["symbol", "last_price", "tc"]].copy()
    x["gt"] = pd.to_numeric(d.get("total_val"), errors="coerce").fillna(0).values
    gia = pd.to_numeric(x["last_price"], errors="coerce")
    tc = pd.to_numeric(x["tc"], errors="coerce")
    gia = gia.where(gia > 0, tc)                         # chưa khớp lệnh nào: đứng ở tham chiếu
    x["pct"] = 100 * (gia / tc - 1)
    m = dm.set_index("symbol") if len(dm) else pd.DataFrame(columns=["nganh", "ten", "kl_niem_yet"])
    kl = pd.to_numeric(x["symbol"].map(m["kl_niem_yet"]), errors="coerce")
    x["von_hoa"] = (kl * gia).fillna(0)
    x["vh_tc"] = (kl * tc).fillna(0)
    tong = float(x["vh_tc"].sum())
    x["dong_gop"] = cs_tc * (x["von_hoa"] - x["vh_tc"]) / tong if cs_tc and tong else 0.0
    ten = x["symbol"].map(m["ten"])
    if ten_fn is not None:
        ten = ten.where(ten.notna(), x["symbol"].map(ten_fn))
    x["ten"] = ten.values
    x["nhom"] = [nhom_nganh(n, t) for n, t in zip(x["symbol"].map(m["nganh"]), x["ten"])]
    return x[tc.notna().values].reset_index(drop=True)


def bang_nhom(x: pd.DataFrame) -> pd.DataFrame:
    """Mỗi nhóm: % (bình quân theo vốn hóa tham chiếu = % đổi vốn hóa của nhóm), số mã tăng/giảm/đứng, giá trị khớp,
    đóng góp điểm. Xếp theo đóng góp giảm dần."""
    cot = ["nhom", "pct", "von_hoa", "gt", "tang", "giam", "dung", "dong_gop", "so_ma"]
    if not len(x):
        return pd.DataFrame(columns=cot)
    hang = []
    for k, g in x.groupby("nhom"):
        w = g["vh_tc"]
        hang.append({"nhom": k, "pct": np.average(g["pct"].fillna(0), weights=w) if w.sum() > 0 else g["pct"].mean(),
                     "von_hoa": g["von_hoa"].sum(), "gt": g["gt"].sum(), "tang": int((g["pct"] > 0).sum()),
                     "giam": int((g["pct"] < 0).sum()), "dung": int((g["pct"] == 0).sum()),
                     "dong_gop": g["dong_gop"].sum(), "so_ma": len(g)})
    return pd.DataFrame(hang, columns=cot).sort_values("dong_gop", ascending=False).reset_index(drop=True)


def khung_xem_nhanh(ngay, dm: pd.DataFrame, thu_muc=None, buoc_phut: int = 1) -> dict | None:
    """Dữ liệu cho "Xem nhanh" (phát lại một phiên ĐÃ KẾT THÚC): mỗi phút giao dịch (09:15–11:30, 13:00–15:00) một
    khung gồm % thay đổi của mọi cổ phiếu HOSE so với tham chiếu và điểm VN-Index. Đọc thẳng bảng quote một lần rồi
    lấy giá khớp cuối cùng của từng mã tới mỗi phút (giữ giá phút trước nếu phút đó không khớp) — không nhìn trước.
    Ô (mã) xếp theo nhóm ngành, kích thước theo vốn hóa tham chiếu nên bố cục đứng yên suốt phiên.
    Ngày không có file của bộ ghi: dựng từ nến 1 phút toàn sàn của SSI (xem _tu_lich_su)."""
    from src.du_lieu import reader as R
    if R.dung_ssi_thay(ngay, thu_muc):          # bộ ghi bật muộn: nến 1 phút SSI có đủ cả phiên
        k = _tu_lich_su(ngay, dm, buoc_phut)
        if k is not None:
            return k
    try:
        c = R.mo(ngay, thu_muc)
    except FileNotFoundError:
        return _tu_lich_su(ngay, dm, buoc_phut)
    try:
        st_ = R.doc_static(c)
        q = pd.read_sql(f"SELECT symbol, ts_ms, last_price FROM quote WHERE src IN ({R._IN}) AND last_price > 0", c)
        idx = R.doc_idx(c, "VNINDEX")
    finally:
        c.close()
    if q.empty or st_.empty:
        return _tu_lich_su(ngay, dm, buoc_phut)
    cs_tc = float(idx["value"].iloc[0] - idx["change"].iloc[0]) if len(idx) and pd.notna(idx["change"].iloc[0]) else None
    return _dung_khung(ngay, dm, st_, q, idx, cs_tc, buoc_phut)


def _tu_lich_su(ngay, dm: pd.DataFrame, buoc_phut: int = 1) -> dict | None:
    """Phiên bộ ghi không chạy: dựng từ nến 1 phút toàn sàn của SSI (giá đóng mỗi phút) + trần/sàn/tham chiếu SSI.
    Giá nến SSI đã điều chỉnh quyền tính đến ngày tải: quy về giá thật bằng tỷ lệ giá đóng cửa ngày đó / nến cuối."""
    from datetime import datetime

    from src.du_lieu import lich_su as LS
    from src.ket_noi.neo.config import VN_TZ
    if not LS.co_lich_su():
        return None
    n = LS.nen_phut_ngay(ngay.isoformat())
    dong = LS.ngay_ma(tu=ngay.isoformat(), den=ngay.isoformat())
    ts = LS.tran_san_ngay(ngay.isoformat())
    # Bảng trần/sàn (masterdata SSI) chỉ có cho những ngày đã chạy tải lịch sử. Ngày khác: tham chiếu = đóng cửa −
    # thay đổi của tổng hợp ngày (có đủ 1 năm), trần/sàn suy từ tham chiếu theo biên độ HOSE.
    if len(dong):
        tc = (dong.set_index("symbol")["dong"] - dong.set_index("symbol")["thay_doi"]).dropna()
        tc = tc[(tc > 0) & ~tc.index.isin(ts.index)]
        if len(tc):
            from src.luat import hose as H
            ts2 = pd.DataFrame([H.tran_san_tu_tc(float(v)) for v in tc], index=tc.index, columns=["tran", "san"])
            ts = pd.concat([ts, ts2.assign(tham_chieu=tc)])
    so_ma = n.loc[~n["symbol"].isin(["VNINDEX", "VN30"]), "symbol"].nunique() if len(n) else 0
    if ts.empty or so_ma < 20:
        return None
    if so_ma < 100:      # ngày cũ hơn cửa sổ nến phút toàn sàn: chỉ có rổ VN30 -> chỉ vẽ các mã có nến
        ts = ts[ts.index.isin(n["symbol"])]
    n["ts_ms"] = [int(datetime.strptime(x[:16], "%Y-%m-%d %H:%M").replace(tzinfo=VN_TZ).timestamp() * 1000) + 59_000
                  for x in n["ts"]]
    cuoi = n.drop_duplicates("symbol", keep="last").set_index("symbol")["c"]
    he_so = (dong.set_index("symbol")["dong"] / cuoi).dropna() if len(dong) else pd.Series(dtype=float)
    he_so = he_so[(he_so > 0.2) & (he_so < 5)]          # chặn số lạ; chia tách 2:1, thưởng 1:1 vẫn trong khoảng
    co = n[~n["symbol"].isin(["VNINDEX", "VN30"])]
    q = pd.DataFrame({"symbol": co["symbol"], "ts_ms": co["ts_ms"],
                      "last_price": co["c"] * co["symbol"].map(he_so).fillna(1.0)})
    st_ = pd.DataFrame({"symbol": ts.index, "ref_price": ts["tham_chieu"].values, "ceiling_price": ts["tran"].values,
                        "floor_price": ts["san"].values})
    v = n[n["symbol"] == "VNINDEX"]
    idx = pd.DataFrame({"ts_ms": v["ts_ms"], "value": v["c"], "index_code": "VNINDEX"})
    cs = LS.ngay_chi_so("VNINDEX", tu=ngay.isoformat(), den=ngay.isoformat())
    cs_tc = (float(cs.iloc[-1]["gia_tri"] - cs.iloc[-1]["thay_doi"])
             if len(cs) and pd.notna(cs.iloc[-1]["thay_doi"]) else None)
    k = _dung_khung(ngay, dm, st_, q, idx, cs_tc, buoc_phut)
    if k is not None and so_ma < 100:
        k["chi_vn30"] = True
    return k


def _dung_khung(ngay, dm: pd.DataFrame, st_: pd.DataFrame, q: pd.DataFrame, idx: pd.DataFrame, cs_tc,
                buoc_phut: int) -> dict | None:
    from datetime import datetime, time, timedelta

    from src.du_lieu.lich_su import la_co_phieu
    from src.ket_noi.neo.config import VN_TZ
    phut = []
    for a, b in ((time(9, 15), time(11, 30)), (time(13, 0), time(15, 0))):
        t = datetime.combine(ngay, a, VN_TZ)
        while t.time() <= b:
            phut.append(t)
            t += timedelta(minutes=buoc_phut)
    ms = pd.Index([int(t.timestamp() * 1000) + 59_999 for t in phut])          # hết phút đó

    def theo_phut(ts, val, cot):
        d = pd.DataFrame({"ts": ts, "v": val, "k": cot}).sort_values("ts")
        d["p"] = ms.searchsorted(d["ts"].values)                                   # phút đầu tiên có ts <= mốc
        d = d[d["p"] < len(ms)].drop_duplicates(["k", "p"], keep="last")
        return d.pivot(index="p", columns="k", values="v").reindex(range(len(ms))).ffill()

    st_ = st_.set_index("symbol")
    m = dm.set_index("symbol") if len(dm) else pd.DataFrame(columns=["nganh", "ten", "kl_niem_yet"])
    ma = [s for s in sorted(set(st_.index)) if la_co_phieu(s)                     # cả mã chưa khớp lệnh nào
          and pd.notna(st_.loc[s, "ref_price"]) and st_.loc[s, "ref_price"] > 0]
    gia = theo_phut(q["ts_ms"], q["last_price"], q["symbol"]).reindex(columns=ma)
    tc = st_.loc[ma, "ref_price"].astype(float)
    pct = (100 * (gia / tc - 1)).fillna(0.0)                                       # chưa khớp: đứng ở tham chiếu
    kl = pd.to_numeric(pd.Series(ma, index=ma).map(m["kl_niem_yet"]) if "kl_niem_yet" in m else np.nan,
                       errors="coerce")
    vh = (kl * tc).fillna(0)
    if vh.sum() <= 0:
        return None
    vh = vh.where(vh > 0, vh[vh > 0].min())                                        # thiếu KL niêm yết: ô nhỏ nhất
    ten = {s: (m.loc[s, "ten"] if "ten" in m and s in m.index and isinstance(m.loc[s, "ten"], str) else None)
           or (st_.loc[s, "stock_name"] if "stock_name" in st_ and isinstance(st_.loc[s, "stock_name"], str) else "")
           for s in ma}
    nhom = {s: nhom_nganh(m.loc[s, "nganh"] if "nganh" in m and s in m.index else None, ten[s]) for s in ma}
    tran = (100 * (st_.loc[ma, "ceiling_price"].astype(float) / tc - 1)).round(2)
    san = (100 * (st_.loc[ma, "floor_price"].astype(float) / tc - 1)).round(2)
    nhom_ds = sorted({nhom[s] for s in ma}, key=lambda n: -sum(vh[s] for s in ma if nhom[s] == n))
    thu_tu = [s for n in nhom_ds for s in sorted((x for x in ma if nhom[x] == n), key=lambda x: -vh[x])]
    cs = theo_phut(idx["ts_ms"], idx["value"], idx["index_code"]) if len(idx) else None
    return {
        "ngay": f"{ngay:%d/%m/%Y}", "gio": [t.strftime("%H:%M") for t in phut],
        "nhom": [{"ten": n, "ma": [s for s in thu_tu if nhom[s] == n]} for n in nhom_ds],
        "ma": thu_tu, "ten": [ten[s] for s in thu_tu], "w": [float(vh[s]) for s in thu_tu],
        "tran": [float(tran[s]) if tran[s] == tran[s] else 6.9 for s in thu_tu],
        "san": [float(san[s]) if san[s] == san[s] else -6.9 for s in thu_tu],
        # % × 100, số nguyên: gọn khi gửi xuống trình duyệt (khoảng 260 khung × 400 mã)
        "p": (pct[thu_tu] * 100).round().astype(int).values.tolist(),
        "cs": [None if v != v else round(float(v), 2) for v in (cs["VNINDEX"] if cs is not None else [])],
        "cs_tc": cs_tc,
    }
