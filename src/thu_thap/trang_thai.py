"""
TRẠNG THÁI DỮ LIỆU TRỰC TIẾP: một chỗ duy nhất trả lời "dữ liệu trên màn hình lúc này đang ở tình trạng nào, vì sao".

"Có file hôm nay" hay "bộ ghi đang chạy" một mình không chứng minh dữ liệu đang về: xét cả lịch sàn (ngày nghỉ, phiên),
nhịp tim bộ ghi (tệp .thu_thap.dang_chay, ghi lại mỗi 20 giây) và giờ của bản ghi mới nhất trong file hôm nay.
Dữ liệu đứng yên lúc nghỉ trưa, ngoài giờ hay ngày nghỉ là BÌNH THƯỜNG, không gọi là trễ.

Mã trạng thái (theo thứ tự xét):
  NGAY_NGHI      cuối tuần / lễ: hiện phiên giao dịch gần nhất
  TRUOC_PHIEN    trước 09:00
  NGHI_TRUA      11:30–13:00: giá đứng ở lúc 11:30 là đúng
  DA_DONG_CUA    sau 14:45 (ATC xong): giá đóng cửa là giá cuối
  BO_GHI_DUNG    trong giờ khớp lệnh mà bộ ghi không còn nhịp tim và không có bản ghi mới: mắt xích hỏng là bộ ghi
  CHO_DU_LIEU    trong giờ, bộ ghi chạy nhưng chưa có bản ghi nào của phiên/nửa phiên này (vừa mở cửa, vừa hết nghỉ trưa)
  TRE            trong giờ khớp liên tục, bộ ghi chạy nhưng bản ghi mới nhất cũ hơn ngưỡng
  DINH_KY        ATO 09:00–09:15 / ATC 14:30–14:45: chỉ khớp một lần cuối đợt, giá đứng yên là bình thường
  TRUC_TIEP      đang về đều
"""

from dataclasses import dataclass
from datetime import datetime, time

from src import cau_hinh as CH
from src.luat import hose as H


@dataclass(frozen=True)
class TrangThai:
    ma: str
    nhan: str              # ngắn, cho chip trên thanh điều hướng
    giai_thich: str        # một câu: đang thế nào, có cần làm gì không
    muc: str               # tot | binh_thuong | canh_bao | loi  (màu: xanh | xám | vàng | đỏ)
    tre_giay: float | None = None

    @property
    def co_van_de(self) -> bool:
        return self.muc in ("canh_bao", "loi")


_BAT_DAU = {"ATO": time(9, 0), "LT_SANG": time(9, 15), "LT_CHIEU": time(13, 0), "ATC": time(14, 30)}


def _gio(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, CH.VN_TZ).strftime("%H:%M:%S")


def phan_loai(now: datetime, moi_ms: int | None, bo_ghi: bool, nguong_giay: float = 30,
              an_han_giay: float = 120) -> TrangThai:
    """`now`: giờ Việt Nam; `moi_ms`: giờ bản ghi mới nhất trong file HÔM NAY (None nếu chưa có); `bo_ghi`: nhịp tim
    bộ ghi còn mới. `an_han_giay`: đầu mỗi đợt khớp lệnh, chưa có bản ghi mới thì là "đang chờ", chưa phải trễ."""
    now = now.astimezone(CH.VN_TZ)
    if not CH.la_ngay_giao_dich(now.date()):
        return TrangThai("NGAY_NGHI", "Ngày nghỉ giao dịch",
                         "Hôm nay sàn không giao dịch; số liệu là của phiên giao dịch gần nhất.", "binh_thuong")
    ph = H.phien_luc(now)
    if ph == "TRUOC_GIO":
        return TrangThai("TRUOC_PHIEN", "Chưa mở phiên",
                         "Phiên mở lúc 09:00; bộ ghi tự bật từ 08:55. Bảng giá hiện tham chiếu, trần, sàn của hôm nay.",
                         "binh_thuong")
    if ph == "NGHI_TRUA":
        return TrangThai("NGHI_TRUA", "Giờ nghỉ trưa",
                         "Sàn tạm nghỉ 11:30–13:00 nên giá đứng ở lúc kết thúc phiên sáng là bình thường.",
                         "binh_thuong")
    if ph == "SAU_GIO":
        return TrangThai("DA_DONG_CUA", "Đã đóng cửa",
                         "Phiên khớp lệnh đã kết thúc lúc 14:45; giá trên bảng là giá đóng cửa.", "binh_thuong")
    bat_dau = datetime.combine(now.date(), _BAT_DAU[ph], CH.VN_TZ)
    moc_dot = int(bat_dau.timestamp() * 1000)
    moi_trong_dot = moi_ms is not None and moi_ms >= moc_dot - 60_000       # bản ghi thuộc đợt khớp lệnh hiện tại
    # đứng yên trước khi đợt này bắt đầu (nghỉ trưa, ATO) không tính vào độ trễ: đo từ max(bản ghi cuối, đầu đợt)
    tre = None if moi_ms is None else max(0.0, now.timestamp() - max(moi_ms, moc_dot) / 1000)
    ten_dot = H.ten_phien(ph)
    if not bo_ghi and (tre is None or tre > nguong_giay):
        return TrangThai("BO_GHI_DUNG", "Bộ ghi chưa chạy",
                         "Đang giờ khớp lệnh nhưng bộ ghi dữ liệu không hoạt động"
                         + (f" (bản ghi cuối lúc {_gio(moi_ms)})" if moi_ms else "")
                         + ". Trang đang tự khởi động lại bộ ghi.", "loi", tre)
    if not moi_trong_dot and (now - bat_dau).total_seconds() <= an_han_giay:
        return TrangThai("CHO_DU_LIEU", "Đang chờ dữ liệu",
                         f"{ten_dot} vừa bắt đầu; bộ ghi đang chạy và đang chờ bản ghi đầu tiên.", "binh_thuong", tre)
    if ph in H.PHIEN_DINH_KY:
        return TrangThai("DINH_KY", f"Trực tiếp · {ten_dot}",
                         "Khớp lệnh định kỳ: giá chỉ khớp một lần cuối đợt, sổ lệnh vẫn cập nhật.", "tot", tre)
    if moi_ms is None:
        return TrangThai("CHO_DU_LIEU", "Đang chờ dữ liệu",
                         "Bộ ghi đang chạy nhưng chưa nhận được bản ghi nào của hôm nay.", "canh_bao", tre)
    if tre > nguong_giay:
        p, g = divmod(int(tre), 60)
        return TrangThai("TRE", f"Dữ liệu trễ {f'{p} phút ' if p else ''}{g} giây",
                         f"Bộ ghi vẫn chạy nhưng bản ghi mới nhất lúc {_gio(moi_ms)}; giá trên bảng là giá tại thời "
                         "điểm đó. Thường do nguồn tạm ngừng gửi hoặc mạng chập chờn.", "canh_bao", tre)
    return TrangThai("TRUC_TIEP", f"Trực tiếp · {ten_dot}", f"Dữ liệu về đều, bản ghi mới nhất lúc {_gio(moi_ms)}.",
                     "tot", tre)
