"""
XU HƯỚNG: mã / nhóm nào đang chiếm tỷ trọng giao dịch nhiều hơn hay ít hơn so với khung liền trước cùng độ dài.

Ý tưởng như bảng "Top Trends" của các trang thống kê game: "tỷ lệ được chọn" ↔ TỶ TRỌNG GIÁ TRỊ KHỚP (mã chiếm bao
nhiêu % tiền giao dịch toàn sàn trong khung), "thứ hạng trung bình" ↔ % GIÁ. Đang lên = tỷ trọng tăng mạnh nhất so với
khung trước, đang xuống = giảm mạnh nhất. Tỷ trọng tăng không đồng nghĩa tiền mới chảy vào (cả sàn có thể đang ít giao dịch đi).

  trong_ngay(lenh, tu, den, truoc)   khung trong phiên từ lệnh khớp (bảng trade của file ngày, có nhãn mua/bán chủ
                                     động): tỷ trọng GT, % giá, % mua chủ động của khung và của khung trước
  theo_ngay(ngay_ma, cac_ngay, n)    khung 1 phiên / 5 phiên từ tổng hợp ngày SSI (có khối ngoại)
  nhom(x, dm)                        gộp theo nhóm ngành (toan_canh.nhom_nganh)
  top(x, cot, n)                     n dòng tăng mạnh nhất và n dòng giảm mạnh nhất theo `cot`

Chỉ mô tả hành vi của thị trường đã xảy ra, không phải khuyến nghị đầu tư.
"""

import pandas as pd

from src.phan_tich.thi_truong.toan_canh import nhom_nganh


def _khung(l: pd.DataFrame, tu: int, den: int) -> pd.DataFrame:
    w = l[(l["ts_ms"] > tu) & (l["ts_ms"] <= den)]
    if w.empty:
        return pd.DataFrame(columns=["gt", "gt_mua", "gt_ban", "gia"])
    gt = w["price"] * w["qty"]
    return pd.DataFrame({"gt": gt.groupby(w["symbol"]).sum(),
                         "gt_mua": gt.where(w["side"] == "B", 0).groupby(w["symbol"]).sum(),
                         "gt_ban": gt.where(w["side"] == "S", 0).groupby(w["symbol"]).sum(),
                         "gia": w.groupby("symbol")["price"].last()})


def trong_ngay(lenh: pd.DataFrame, tu: int, den: int, truoc: int, tc: pd.Series | None = None) -> pd.DataFrame:
    """`lenh`: ts_ms, symbol, price, qty, side (B/S/None) của các cổ phiếu. Khung [tu, den], khung trước [truoc, tu].
    Mỗi mã một dòng: ty_trong, d_ty_trong (điểm %), pct (giá cuối khung so với giá cuối khung trước, chưa khớp thì so
    với tham chiếu `tc`), mcd (% giá trị mua chủ động trong phần có nhãn), d_mcd, gt."""
    lenh = lenh[lenh["ts_ms"] <= den]
    a, b = _khung(lenh, tu, den), _khung(lenh, truoc, tu)
    if a.empty:
        return pd.DataFrame()
    ta, tb = a["gt"].sum(), b["gt"].sum()
    x = a.join(b, rsuffix="_0", how="left")
    x["ty_trong"] = 100 * x["gt"] / ta
    x["d_ty_trong"] = x["ty_trong"] - (100 * x["gt_0"].fillna(0) / tb if tb else 0)
    moc = lenh[lenh["ts_ms"] <= tu].groupby("symbol")["price"].last()          # giá cuối trước khung
    goc = x.index.map(moc)
    if tc is not None:
        goc = pd.Series(goc, index=x.index).fillna(x.index.to_series().map(tc))
    x["pct"] = 100 * (x["gia"] / pd.Series(goc, index=x.index) - 1)
    co = x["gt_mua"] + x["gt_ban"]
    x["mcd"] = (100 * x["gt_mua"] / co).where(co > 0)
    co0 = x["gt_mua_0"] + x["gt_ban_0"]
    x["d_mcd"] = x["mcd"] - (100 * x["gt_mua_0"] / co0).where(co0 > 0)
    return x.reset_index().rename(columns={"index": "symbol"})[
        ["symbol", "gt", "gt_0", "ty_trong", "d_ty_trong", "pct", "mcd", "d_mcd"]]


def theo_ngay(nm: pd.DataFrame, cac_ngay: list[str], n: int) -> pd.DataFrame:
    """`nm`: tổng hợp ngày SSI (symbol, ngay, dong, gt_khop, nn_gt_mua, nn_gt_ban) đủ 2n phiên; `cac_ngay`: các phiên
    tăng dần, phiên cuối là phiên đang xem. Khung = n phiên cuối, khung trước = n phiên liền trước."""
    if len(cac_ngay) < n + 1:
        return pd.DataFrame()
    w, w0 = cac_ngay[-n:], cac_ngay[-2 * n:-n]
    nm = nm.assign(nn=nm["nn_gt_mua"].fillna(0) - nm["nn_gt_ban"].fillna(0))
    a = nm[nm["ngay"].isin(w)].groupby("symbol").agg(gt=("gt_khop", "sum"), nn=("nn", "sum"))
    b = nm[nm["ngay"].isin(w0)].groupby("symbol").agg(gt=("gt_khop", "sum"), nn=("nn", "sum"))
    if a.empty or a["gt"].sum() <= 0:
        return pd.DataFrame()
    x = a.join(b, rsuffix="_0", how="left")
    x["ty_trong"] = 100 * x["gt"] / a["gt"].sum()
    x["d_ty_trong"] = x["ty_trong"] - (100 * x["gt_0"].fillna(0) / b["gt"].sum() if b["gt"].sum() > 0 else 0)
    if "thay_doi_pct" in nm:      # nối % thay đổi so với giá tham chiếu từng phiên: không dính ngày không hưởng quyền
        t = nm[nm["ngay"].isin(w)].assign(k=lambda d: 1 + pd.to_numeric(d["thay_doi_pct"], errors="coerce").fillna(0) / 100)
        x["pct"] = 100 * (t.groupby("symbol")["k"].prod() - 1)
    else:
        dong = nm.pivot_table(index="symbol", columns="ngay", values="dong", aggfunc="last")
        goc = dong[w0[-1]] if w0 and w0[-1] in dong else None
        x["pct"] = 100 * (dong[w[-1]] / goc - 1) if goc is not None else None
    x["d_nn"] = x["nn"] - x["nn_0"].fillna(0)
    return x.reset_index()[["symbol", "gt", "ty_trong", "d_ty_trong", "pct", "nn", "d_nn"]]


def nhom(x: pd.DataFrame, dm: pd.DataFrame) -> pd.DataFrame:
    """Gộp theo nhóm ngành: tỷ trọng cộng lại, % giá bình quân theo giá trị khớp."""
    if x.empty:
        return x
    m = dm.set_index("symbol") if len(dm) else pd.DataFrame(columns=["nganh", "ten"])
    g = x.assign(nhom=[nhom_nganh(m["nganh"].get(s) if "nganh" in m else None, m["ten"].get(s) if "ten" in m else None)
                       for s in x["symbol"]], w=x["gt"].clip(lower=0))
    g["pw"] = g["pct"].fillna(0) * g["w"]
    out = g.groupby("nhom").agg(gt=("gt", "sum"), ty_trong=("ty_trong", "sum"), d_ty_trong=("d_ty_trong", "sum"),
                                pw=("pw", "sum"), w=("w", "sum"), so_ma=("symbol", "size"))
    out["pct"] = out["pw"] / out["w"].where(out["w"] > 0)
    for c in ("nn", "d_nn"):
        if c in g:
            out[c] = g.groupby("nhom")[c].sum()
    return out.drop(columns=["pw", "w"]).reset_index().rename(columns={"nhom": "symbol"})


def top(x: pd.DataFrame, cot: str, n: int = 8) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(đang lên, đang xuống): n dòng `cot` dương lớn nhất và n dòng âm nhỏ nhất."""
    if x.empty or cot not in x:
        return x, x
    y = x.dropna(subset=[cot])
    return y[y[cot] > 0].nlargest(n, cot), y[y[cot] < 0].nsmallest(n, cot)
