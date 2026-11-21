"""
NHẬN ĐỊNH tự động từ lịch sử SSI — mô tả trạng thái, KHÔNG dự báo giá, không khuyến nghị mua bán.

1. nhan_dinh_thi_truong: 6 khía cạnh của thị trường (xu hướng chỉ số, độ rộng, thanh khoản, khối ngoại, tự doanh,
   biến động), mỗi khía cạnh chấm +1 / 0 / −1 kèm một câu có số liệu; tổng hợp thành Thuận lợi / Trung tính / Thận trọng.
   Kèm ngành mạnh nhất, yếu nhất 20 phiên.
2. chan_dung_ma: radar 6 trục so một mã với TOÀN HOSE cùng thời điểm (hạng phân vị 0–100):
   thanh khoản, biến động, động lượng 20 phiên, xu hướng 60 phiên, dòng tiền khối ngoại, tỷ lệ đặt mua/đặt bán.

Căn cứ: đường trung bình động và độ rộng thị trường (Murphy 1999, Technical Analysis of the Financial Markets);
phân tích khối lượng xác nhận xu hướng (slide môn Phân tích chứng khoán); dòng tiền khối ngoại/tự doanh là thông tin
mô tả hành vi các nhóm nhà đầu tư, không phải tín hiệu.
"""

import numpy as np
import pandas as pd

TOT, TRUNG, XAU = "tot", "trung", "xau"


def _s(x: float, le: int = 1) -> str:
    return f"{x:,.{le}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _ty(x: float) -> str:
    return f"{'+' if x > 0 else '−' if x < 0 else ''}{_s(abs(x) / 1e9, 0)} tỷ"


def _chuoi_cung_dau(x: pd.Series) -> int:
    """Số phiên liên tiếp gần nhất cùng dấu (dương: mua ròng, âm: bán ròng)."""
    s = np.sign(x.fillna(0).to_numpy())
    if not len(s) or s[-1] == 0:
        return 0
    n = 0
    for v in s[::-1]:
        if v != s[-1]:
            break
        n += 1
    return int(n * s[-1])


# ---------------------------------------------------------------- thị trường
def nhan_dinh_thi_truong(cs: pd.DataFrame, ma: pd.DataFrame, dm: pd.DataFrame | None = None) -> dict:
    """cs: ngay_chi_so của VNINDEX (sắp theo ngày, đến phiên đang xét). ma: ngay_ma toàn HOSE ~80 phiên gần nhất."""
    y: list[dict] = []
    if cs is None or len(cs) < 20:
        return {"muc": None, "diem": 0, "y": [], "nganh_manh": [], "nganh_yeu": []}
    v = cs["gia_tri"].astype(float).reset_index(drop=True)
    c = v.iloc[-1]
    ma20, ma50 = v.tail(20).mean(), v.tail(50).mean() if len(v) >= 50 else np.nan
    r20 = 100 * (c / v.iloc[-21] - 1) if len(v) > 20 else np.nan
    if not np.isnan(ma50) and c > ma20 > ma50:
        d, cau = 1, "VN-Index trên đường trung bình 20 và 50 phiên, MA20 nằm trên MA50: xu hướng tăng."
    elif not np.isnan(ma50) and c < ma20 < ma50:
        d, cau = -1, "VN-Index dưới đường trung bình 20 và 50 phiên, MA20 nằm dưới MA50: xu hướng giảm."
    else:
        d, cau = 0, "VN-Index nằm giữa các đường trung bình 20/50 phiên: chưa có xu hướng rõ."
    y.append({"chu_de": "Xu hướng chỉ số", "diem": d,
              "cau": cau + (f" Thay đổi 20 phiên: {'+' if r20 > 0 else ''}{_s(r20, 2)}%." if not np.isnan(r20) else "")})

    # Độ rộng: % mã HOSE đóng cửa trên MA20 của chính mã (phiên cuối)
    if ma is not None and len(ma):
        p = bang_gia_dieu_chinh(ma)
        du = p.notna().sum() >= 20
        p = p.loc[:, du]
        if p.shape[1]:
            tren = float((p.iloc[-1] > p.tail(20).mean()).mean() * 100)
            ad10 = float((cs["so_tang"].tail(10) - cs["so_giam"].tail(10)).sum())
            d = 1 if tren >= 60 else -1 if tren <= 40 else 0
            y.append({"chu_de": "Độ rộng", "diem": d,
                      "cau": f"{_s(tren, 0)}% cổ phiếu HOSE đang trên đường trung bình 20 phiên của chính nó; "
                             f"10 phiên qua số mã tăng {'nhiều hơn' if ad10 > 0 else 'ít hơn'} số mã giảm "
                             f"{_s(abs(ad10), 0)} lượt. " + ("Đà tăng lan tỏa." if d > 0 else "Đà giảm lan rộng." if d < 0
                                                              else "Phân hóa.")})
    # Thanh khoản xác nhận
    gt = cs["gt_khop"].astype(float)
    if gt.notna().sum() >= 20:
        ty = gt.tail(5).mean() / gt.tail(20).mean()
        r5 = 100 * (c / v.iloc[-6] - 1) if len(v) > 5 else 0
        if ty >= 1.15:
            d = 1 if r5 > 0 else -1
            cau = (f"Giá trị khớp 5 phiên bằng {_s(ty, 2)} lần bình quân 20 phiên, đi cùng chỉ số "
                   f"{'tăng' if r5 > 0 else 'giảm'} {_s(abs(r5), 2)}%: thanh khoản xác nhận chiều {'tăng' if r5 > 0 else 'giảm'}.")
        elif ty <= 0.85:
            d = 0
            cau = (f"Giá trị khớp 5 phiên chỉ bằng {_s(ty, 2)} lần bình quân 20 phiên: dòng tiền thận trọng, biến động "
                   f"giá thiếu khối lượng xác nhận.")
        else:
            d, cau = 0, f"Thanh khoản ổn định ({_s(ty, 2)} lần bình quân 20 phiên)."
        y.append({"chu_de": "Thanh khoản", "diem": d, "cau": cau})
    # Khối ngoại, tự doanh
    for ten, mua, ban in (("Khối ngoại", "nn_gt_mua", "nn_gt_ban"), ("Tự doanh", "td_gt_mua", "td_gt_ban")):
        if mua not in cs or (cs[mua].fillna(0) + cs[ban].fillna(0)).gt(0).sum() < 5:     # SSI trả 0 = không có số
            continue
        rong = cs[mua].fillna(0) - cs[ban].fillna(0)
        r5_, r20_ = rong.tail(5).sum(), rong.tail(20).sum()
        chuoi = _chuoi_cung_dau(rong)
        d = 1 if r5_ > 0 and r20_ > 0 else -1 if r5_ < 0 and r20_ < 0 else 0
        y.append({"chu_de": ten, "diem": d,
                  "cau": f"Ròng 5 phiên {_ty(r5_)}, 20 phiên {_ty(r20_)}"
                         + (f"; {abs(chuoi)} phiên liên tiếp {'mua' if chuoi > 0 else 'bán'} ròng." if abs(chuoi) >= 3 else ".")})
    # Biến động
    lr = np.log(v).diff().dropna()
    if len(lr) >= 60:
        bd20, bd_dai = lr.tail(20).std() * np.sqrt(250) * 100, lr.tail(120).std() * np.sqrt(250) * 100
        ty = bd20 / bd_dai if bd_dai else 1
        d = -1 if ty >= 1.3 else 1 if ty <= 0.8 else 0
        y.append({"chu_de": "Biến động", "diem": d,
                  "cau": f"Biến động năm hóa 20 phiên {_s(bd20, 1)}% so với {_s(bd_dai, 1)}% của 120 phiên: "
                         + ("thị trường dao động mạnh hơn thường lệ, rủi ro khi đặt lệnh cao." if d < 0 else
                            "thị trường êm hơn thường lệ." if d > 0 else "ở mức thường lệ.")})
    diem = sum(x["diem"] for x in y)
    # "Thuận lợi" cho việc giao dịch (xu hướng, độ rộng, thanh khoản, biến động thấp), không phải dự báo giá tăng
    muc = "Thuận lợi" if diem >= 2 else "Thận trọng" if diem <= -2 else "Trung tính"
    manh, yeu = _nganh(ma, dm)
    return {"muc": muc, "diem": diem, "y": y, "nganh_manh": manh, "nganh_yeu": yeu, "ngay": cs["ngay"].iloc[-1]}


def _nganh(ma: pd.DataFrame | None, dm: pd.DataFrame | None, so_phien: int = 20):
    if ma is None or not len(ma) or dm is None or not len(dm):
        return [], []
    p = bang_gia_dieu_chinh(ma).tail(so_phien + 1)          # giá điều chỉnh: không dính ngày không hưởng quyền
    g = pd.DataFrame({"dau": p.bfill().iloc[0], "cuoi": p.ffill().iloc[-1],
                      "gt": ma[ma["ngay"].isin(p.index)].groupby("symbol")["gt_khop"].sum()}).reset_index(names="symbol")
    g = g[(g["dau"] > 0) & (g["gt"] > 0)]
    g["pct"] = 100 * (g["cuoi"] / g["dau"] - 1)
    g["nganh"] = g["symbol"].map(dm.set_index("symbol")["nganh"]).fillna("Khác")
    ng = g.groupby("nganh").apply(lambda t: pd.Series({"pct": np.average(t["pct"], weights=t["gt"]),
                                                      "gt": t["gt"].sum()}), include_groups=False)
    ng = ng[ng["gt"] >= ng["gt"].quantile(0.25)].sort_values("pct")      # bỏ ngành quá nhỏ
    return ([(n, float(p)) for n, p in ng["pct"].tail(2)[::-1].items()],
            [(n, float(p)) for n, p in ng["pct"].head(2).items()])


# ---------------------------------------------------------------- chân dung một mã
TRUC_MA = [
    ("thanh_khoan", "Thanh khoản", "Giá trị khớp bình quân 20 phiên. Cao = dễ mua bán khối lượng lớn, ít trượt giá."),
    ("bien_dong", "Biến động", "Độ lệch chuẩn tỷ suất sinh lời ngày, 20 phiên. Cao = giá dao động mạnh, rủi ro cao."),
    ("dong_luong", "Động lượng 20 phiên", "Thay đổi giá 20 phiên gần nhất."),
    ("xu_huong", "Xu hướng 60 phiên", "Giá đóng cửa so với trung bình 60 phiên của chính mã."),
    ("khoi_ngoai", "Khối ngoại", "Giá trị mua ròng của khối ngoại 20 phiên chia cho tổng giá trị giao dịch 20 phiên "
                                 "(khớp lệnh + thỏa thuận, cùng phạm vi với số liệu khối ngoại của SSI)."),
    ("dat_mua", "Tỷ lệ đặt mua/đặt bán", "Tổng KL đặt mua / tổng KL đặt bán 20 phiên (mọi lệnh đã đặt, kể cả lệnh chờ "
                                  "không khớp). Cao = bên mua đặt lệnh nhiều hơn bên bán."),
]
NAC_MA = [(0, 25, "Thấp", "Thuộc 1/4 thấp nhất toàn HOSE."), (25, 75, "Trung bình", "Ở khoảng giữa toàn HOSE."),
          (75, 101, "Cao", "Thuộc 1/4 cao nhất toàn HOSE.")]


def bang_gia_dieu_chinh(ma: pd.DataFrame) -> pd.DataFrame:
    """Bảng (ngày × mã) giá đóng cửa đã điều chỉnh của mọi mã: cùng cách với gia_dieu_chinh, tính một lần cho cả sàn."""
    p = ma.pivot_table(index="ngay", columns="symbol", values="dong").sort_index()
    if "thay_doi" not in ma or not len(p):
        return p
    td = ma.pivot_table(index="ngay", columns="symbol", values="thay_doi").reindex(index=p.index, columns=p.columns)
    r = (td / (p - td)).where(td.notna() & ((p - td) > 0), p.pct_change(fill_method=None))
    sau = (1 + r.fillna(0)).iloc[::-1].cumprod().iloc[::-1].shift(-1).fillna(1.0)
    return (p.ffill().iloc[-1] / sau).where(p.notna())


def gia_dieu_chinh(g: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """(giá đóng cửa đã điều chỉnh, lợi suất ngày) của MỘT mã, `g` sắp theo ngày.

    Lợi suất ngày = thay đổi so với GIÁ THAM CHIẾU của sàn (thay_doi / (dong − thay_doi)), không phải so với giá đóng
    cửa hôm trước: ngày giao dịch không hưởng quyền (cổ tức, cổ phiếu thưởng, chia tách) sàn đã hạ giá tham chiếu, nên
    cách này không tạo ra một phiên "giảm 13%" giả làm sai biến động, động lượng, xu hướng. Thiếu thay_doi thì dùng
    thay đổi giá đóng cửa. Giá điều chỉnh = nối ngược các lợi suất đó từ giá đóng cửa phiên cuối."""
    c = g["dong"].astype(float).reset_index(drop=True)
    r = c.pct_change()
    if "thay_doi" in g:
        td = pd.to_numeric(g["thay_doi"], errors="coerce").reset_index(drop=True)
        tc = c - td
        r = (td / tc).where(td.notna() & (tc > 0), r)
    sau = (1 + r.fillna(0)).iloc[::-1].cumprod().iloc[::-1].shift(-1).fillna(1.0)     # tích lợi suất các phiên sau t
    return c.iloc[-1] / sau, r


def chi_so_cac_ma(ma: pd.DataFrame) -> pd.DataFrame:
    """Chỉ số 6 trục cho MỌI mã HOSE từ ngay_ma (~80 phiên gần nhất). Mã có dưới 20 phiên bị bỏ."""
    if ma is None or not len(ma):
        return pd.DataFrame()
    x = ma.sort_values("ngay")
    out = []
    for sym, g in x.groupby("symbol"):
        if len(g) < 20 or not g["dong"].iloc[-1]:
            continue
        c, r = gia_dieu_chinh(g)
        g20 = g.tail(20)
        lr = np.log1p(r).tail(20)
        gt20 = g20["gt_khop"].sum()
        # số liệu khối ngoại của SSI gồm cả giao dịch thỏa thuận: chia cho tổng giá trị (khớp + thỏa thuận) cho cùng phạm vi
        tong20 = gt20 + (pd.to_numeric(g20["gt_tt"], errors="coerce").fillna(0).sum() if "gt_tt" in g20 else 0)
        out.append({"symbol": sym, "thanh_khoan": g20["gt_khop"].mean(), "bien_dong": lr.std() * 100,
                    "dong_luong": 100 * (c.iloc[-1] / c.iloc[-21] - 1) if len(c) > 20 else np.nan,
                    "xu_huong": 100 * (c.iloc[-1] / c.tail(60).mean() - 1),
                    "khoi_ngoai": 100 * (g20["nn_gt_mua"].fillna(0).sum() - g20["nn_gt_ban"].fillna(0).sum()) / tong20
                    if tong20 else np.nan,
                    "dat_mua": g20["kl_dat_mua"].sum() / g20["kl_dat_ban"].sum() if g20["kl_dat_ban"].sum() else np.nan,
                    # Amihud (2002): trung bình |lợi suất ngày| (%) trên giá trị khớp (tỷ đồng), 20 phiên
                    "amihud": float((100 * r.abs().tail(20).to_numpy() /
                                     (g20["gt_khop"].astype(float) / 1e9).where(lambda v: v > 0)).mean())})
    return pd.DataFrame(out).set_index("symbol") if out else pd.DataFrame()


def chan_dung_ma(symbol: str, bang: pd.DataFrame) -> dict | None:
    """Hạng phân vị của mã trên từng trục so với toàn HOSE + câu nhận định ngắn."""
    if bang is None or not len(bang) or symbol not in bang.index:
        return None
    hang = bang.rank(pct=True) * 100
    r, h = bang.loc[symbol], hang.loc[symbol]
    dv = {"thanh_khoan": lambda v: f"{_s(v / 1e9, 1)} tỷ/phiên", "bien_dong": lambda v: f"{_s(v, 2)}%/ngày",
          "dong_luong": lambda v: f"{'+' if v > 0 else ''}{_s(v, 1)}%", "xu_huong": lambda v: f"{'+' if v > 0 else ''}{_s(v, 1)}%",
          "khoi_ngoai": lambda v: f"{'+' if v > 0 else ''}{_s(v, 1)}% GT giao dịch", "dat_mua": lambda v: f"{_s(v, 2)} lần"}
    truc = []
    for k, ten, mota in TRUC_MA:
        d = None if pd.isna(h[k]) else float(h[k])
        truc.append({"khoa": k, "ten": ten, "diem": d, "gia_tri": None if pd.isna(r[k]) else dv[k](float(r[k])),
                     "mota": mota + (f" Hiện: {dv[k](float(r[k]))}, xếp hạng {100 - d:.0f}% từ trên xuống." if d is not None else "")})
    cau = []
    t = {x["khoa"]: x for x in truc}

    def top(k):
        return t[k]["diem"] is not None and t[k]["diem"] >= 75

    def day(k):
        return t[k]["diem"] is not None and t[k]["diem"] <= 25

    if top("thanh_khoan"):
        cau.append(f"Thanh khoản cao ({t['thanh_khoan']['gia_tri']}): đặt lệnh khối lượng lớn ít bị trượt giá.")
    elif day("thanh_khoan"):
        cau.append(f"Thanh khoản thấp ({t['thanh_khoan']['gia_tri']}): nên dùng lệnh giới hạn và chia nhỏ khối lượng.")
    if top("bien_dong"):
        cau.append(f"Biến động cao ({t['bien_dong']['gia_tri']}): đặt dừng lỗ rộng hơn và giảm khối lượng để giữ rủi ro.")
    elif day("bien_dong"):
        cau.append(f"Biến động thấp ({t['bien_dong']['gia_tri']}): giá thường đi chậm.")
    if t["dong_luong"]["diem"] is not None and t["xu_huong"]["diem"] is not None:
        if top("dong_luong") and t["xu_huong"]["diem"] >= 60:
            cau.append(f"Động lượng mạnh hơn phần lớn HOSE ({t['dong_luong']['gia_tri']} trong 20 phiên), giá trên trung bình 60 phiên.")
        elif day("dong_luong") and t["xu_huong"]["diem"] <= 40:
            cau.append(f"Động lượng yếu hơn phần lớn HOSE ({t['dong_luong']['gia_tri']} trong 20 phiên), giá dưới trung bình 60 phiên.")
    if top("khoi_ngoai") or day("khoi_ngoai"):
        cau.append(f"Khối ngoại {'mua' if top('khoi_ngoai') else 'bán'} ròng đáng kể ({t['khoi_ngoai']['gia_tri']}, 20 phiên).")
    if not cau:
        cau.append("Các chỉ số đều ở khoảng giữa toàn HOSE: không có đặc điểm nổi bật.")
    return {"truc": truc, "cau": cau}


if __name__ == "__main__":     # tự kiểm trên dữ liệu dựng tay
    rng = np.random.default_rng(1)
    ngay = pd.bdate_range("2026-01-01", periods=80).strftime("%Y-%m-%d")
    rows = []
    for i, s in enumerate(["AAA", "BBB", "CCC", "DDD"]):
        c = 10000 * np.exp(np.cumsum(rng.normal(0.002 * (i - 1.5), 0.01 * (i + 1), len(ngay))))
        for d, v in zip(ngay, c):
            rows.append({"symbol": s, "ngay": d, "dong": v, "gt_khop": 1e9 * (i + 1), "nn_gt_mua": 1e8 * i,
                         "nn_gt_ban": 1e8, "kl_dat_mua": 100 + 10 * i, "kl_dat_ban": 120})
    b = chi_so_cac_ma(pd.DataFrame(rows))
    cd = chan_dung_ma("DDD", b)
    assert cd and {x["khoa"]: x["diem"] for x in cd["truc"]}["thanh_khoan"] == 100
    cs = pd.DataFrame({"ngay": ngay, "gia_tri": np.linspace(1200, 1300, 80), "so_tang": 200, "so_giam": 100,
                       "gt_khop": 1e13, "nn_gt_mua": 2e11, "nn_gt_ban": 1e11, "td_gt_mua": 1e11, "td_gt_ban": 2e11})
    nd = nhan_dinh_thi_truong(cs, pd.DataFrame(rows))
    assert nd["muc"] in ("Thuận lợi", "Trung tính") and nd["y"][0]["diem"] == 1, nd
    print("ok", nd["muc"], cd["cau"][0])
