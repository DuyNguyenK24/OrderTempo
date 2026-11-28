# OrderTempo — Thấu hiểu nhịp điệu thực thi lệnh

[![Kiểm thử](https://github.com/DuyNguyenK24/OrderTempo/actions/workflows/kiem_thu.yml/badge.svg)](https://github.com/DuyNguyenK24/OrderTempo/actions/workflows/kiem_thu.yml)

| Thông tin đồ án | |
|---|---|
| Người thực hiện | Nguyễn Anh Duy |
| Giáo viên hướng dẫn | ThS. Ngô Phú Thanh — Khoa Tài chính – Ngân hàng |
| Học phần | Gói phần mềm ứng dụng cho tài chính 1 (UEL) |
| Đề tài | Thử thách đổi mới công nghệ tài chính với NEO API |
| Bản chạy trên web | <https://ordertempo-rzjnkrc8bt4hzcrmltihha.streamlit.app/> |

OrderTempo là ứng dụng web giúp nhà đầu tư cá nhân trên HOSE luyện **cách đặt lệnh** bằng lệnh ảo trên dữ liệu thị
trường thật. Hệ thống không chấm việc chọn mã mà đo **chi phí thực hiện** (implementation shortfall, Perold 1988):
khoản chênh lệch giữa giá lúc quyết định và kết quả thực tế của lệnh, vốn không hiện trên sao kê. Dữ liệu cốt lõi là
sổ lệnh ba bước giá ghi theo giây qua **NEO API (VPBankS)**, với **SSI FastConnect API** làm nguồn thay thế và nguồn
lịch sử. Mọi lệnh là lệnh ảo: không gửi đến sàn, không dùng tiền thật.

## Kết quả chính và bằng chứng

Mọi con số dưới đây lấy từ lần chạy thật; bảng đầy đủ, lệnh chạy lại và nơi lưu kết quả gốc ở
[`docs/7_ket_qua_kiem_thu.md`](docs/7_ket_qua_kiem_thu.md).

| Nội dung | Kết quả | Bằng chứng |
|---|---|---|
| Dữ liệu tự thu | 16 phiên (04–26/11/2026), 4.164.316 bản ghi sổ lệnh, 3.729.527 lệnh khớp có nhãn; 14 phiên đạt chất lượng | Tệp từng phiên trong `du_lieu_goc/`; bảng từng phiên ở docs/7 mục 3 |
| Hai nguồn khớp nhau | Khối lượng NEO lệch ≤ 0,5% so với tổng hợp SSI ở 99,5% của 4.283 mã–ngày (K11) | Bảng `kiem_chung` trong `du_lieu_goc/tong_hop.sqlite.xz` |
| Phiếu kiểm tra báo trước chi phí | Lệnh MTL khi có trục đỏ tốn trung vị 0,119% so với 0,091% khi toàn xanh; Mann–Whitney một phía p < 0,0001, ngoài mẫu (P1) | Như trên; trang **Dữ liệu & kiểm chứng** |
| Kiểm chứng có ngưỡng | 10/10 bài đạt, 3 bài chỉ báo cáo số liệu (K1–K12, P1, chạy ngày 24/11/2026 trên 14 phiên) | docs/7 mục 2 |
| Mô hình dự báo | B2 thắng mốc ngây thơ ngoài mẫu và được dùng; C1, C2 **không** thắng mốc nên giao diện dùng mốc ngây thơ | Bảng `mo_hinh`; docs/7 mục 2 |
| Kiểm thử tự động | 174/174 đạt, độ phủ 75% dòng mã `src/` (29/11/2026) | `py -m pytest --cov=src`; chạy lại mỗi lần đẩy mã bằng [GitHub Actions](.github/workflows/kiem_thu.yml) |
| An toàn | Chặn 6/6 đường đặt lệnh thật của hai API; 0 thông tin nhạy cảm trong mã nguồn (K10) | docs/7 mục 2; `docs/6_ma_tran_nghiem_thu.md` mục A |

## Các thành phần và cách hiểu đúng

| Thành phần | Làm gì | Không phải là |
|---|---|---|
| Phiếu kiểm tra 6 trục | So điều kiện lúc đặt lệnh (chênh lệch, độ sâu, biến động, sát trần/sàn, thời điểm) với mức bình thường của chính mã | Tín hiệu mua hay bán |
| Sàn mô phỏng và máy khớp ảo | Khớp lệnh ảo theo ưu tiên giá–thời gian trên sổ lệnh thật đã ghi, T+2, lệnh điều kiện | Dự báo kết quả của lệnh thật |
| Chi phí thực hiện | Tách mỗi lệnh thành chậm trễ, khớp lệnh, cơ hội, phí thuế; so với VWAP | Đánh giá mã đã chọn tốt hay xấu |
| Nhận xét thói quen | Chỉ ra thói quen đặt lệnh tốn kém, kèm các lệnh làm căn cứ | Khuyến nghị đầu tư |
| Mô hình dự báo (B2, C1, C2) | Dự báo **điều kiện thực hiện** (thanh khoản theo khung giờ, khả năng khớp); chỉ dùng khi thắng mốc ngoài mẫu | Dự báo giá |

## Ba mức tin cậy của dữ liệu

| Mức | Dữ liệu | Được dùng cho |
|---|---|---|
| 1 | Sổ lệnh ghi theo giây (NEO API hoặc SSI) | Mọi phép tính, kiểm chứng, huấn luyện |
| 2 | Sổ lệnh ước tính từ nến 1 phút của SSI, cho phần phiên bộ ghi không chạy | Chỉ hiển thị và tham khảo, có nhãn "ước tính"; không dùng để kiểm chứng hay huấn luyện |
| 3 | Dữ liệu giả lập cho máy không có tài khoản API | Chạy thử giao diện; luôn có nhãn "DỮ LIỆU GIẢ LẬP" hoặc "LỊCH SỬ GIẢ LẬP", không trộn với dữ liệu thật |

## Khác gì giải pháp tương tự

Tài khoản giao dịch giả lập cho tập không rủi ro nhưng thường khớp ở giá tốt nhất mà không xét độ sâu sổ lệnh (ví dụ
tài khoản giả lập của Interactive Brokers: "Fills are simulated from the top of the book; no deep book access",
[nguồn](https://www.interactivebrokers.com/support/faq/content/limitations-paper-trading-account-35807733)).
Phân tích chi phí giao dịch theo implementation shortfall và VWAP (Perold, 1988; Berkowitz và cộng sự, 1988) đo chi
phí sát thực tế nhưng được xây cho nhà đầu tư tổ chức và dùng sau giao dịch. OrderTempo kết hợp hai hướng cho nhà
đầu tư cá nhân: tập bằng lệnh ảo, khớp theo ba bước giá và hàng đợi của sổ lệnh thật, cảnh báo trước khi đặt và chấm
chi phí ngay sau mỗi lệnh.

## Chạy thử

```
py -m pip install -r requirements.txt
py -m streamlit run app.py          # giao diện; lần đầu tự giải nén dữ liệu trong du_lieu_goc/, không cần tài khoản
py -m pytest                         # kiểm thử với máy chủ NEO/SSI giả lập
py thu_thap.py                       # tự thu dữ liệu (cần điền .env từ .env.example)
```

Trên Windows có thể nhấp đúp `windows/cai_dat.bat` rồi `windows/mo_giao_dien.bat`.

## Cấu trúc

| Thư mục | Vai trò |
|---|---|
| `src/ket_noi/` | Kết nối chỉ đọc NEO API và SSI FastConnect API |
| `src/thu_thap/`, `thu_thap.py` | Bộ ghi sổ lệnh trong phiên, tải lịch sử SSI |
| `src/du_lieu/` | Chuẩn hóa, lưu trữ theo ngày, kiểm soát chất lượng |
| `src/luat/`, `src/phan_tich/` | Luật HOSE, máy khớp, chi phí, phiếu kiểm tra, mô hình, kiểm chứng |
| `src/giao_dien/`, `app.py` | Giao diện Streamlit 8 trang |
| `du_lieu_goc/` | Dữ liệu đã thu (nén), kèm kết quả kiểm chứng |
| `tests/` | 174 kiểm thử tự động |
| `docs/` | Tài liệu chi tiết |

## Giới hạn

Mẫu kiểm chứng mới có 14 phiên trong ba tuần cuối tháng 11/2026 (bốn phiên ngoài mẫu), nên kết quả chỉ có giá trị
trong phạm vi dữ liệu này; P1 chỉ dùng các mã VN30. Sổ lệnh chỉ có ba bước giá dưới dạng ảnh chụp nên vị trí trong
hàng đợi được ước lượng giữa hai kịch bản, và máy khớp không mô phỏng tác động giá của chính lệnh người dùng.
11/16 phiên được ghi bằng SSI vì NEO API chỉ trả dữ liệu cho địa chỉ IP đã đăng ký. Chi tiết ở mục **Hạn chế** của trang
**Dữ liệu & kiểm chứng** và `docs/1_de_tai.md`.

## Tài liệu

1. [Đề tài](docs/1_de_tai.md) · 2. [Kiến trúc](docs/2_kien_truc.md) · 3. [Phương pháp và nguồn học thuật](docs/3_phuong_phap.md)
· 4. [Hướng dẫn sử dụng](docs/4_huong_dan_su_dung.md) · 5. [Nhật ký chạy thật với NEO, SSI](docs/5_nhat_ky_kiem_chung.md)
· 6. [Ma trận nghiệm thu](docs/6_ma_tran_nghiem_thu.md) · 7. [Kết quả kiểm thử và kiểm chứng](docs/7_ket_qua_kiem_thu.md)
· 8. [Mô tả đầy đủ](docs/8_mo_ta_day_du.md)

Công cụ phân tích học thuật, **không phải khuyến nghị đầu tư**. Mọi lệnh trong hệ thống là lệnh ảo.
