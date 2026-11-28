# 7. Kết quả kiểm thử và kiểm chứng (bằng chứng chạy thật)

> [🏠 README](../README.md) · [1 Đề tài](1_de_tai.md) · [2 Kiến trúc](2_kien_truc.md) · [3 Phương pháp](3_phuong_phap.md) · [4 Hướng dẫn](4_huong_dan_su_dung.md) · [5 Nhật ký API](5_nhat_ky_kiem_chung.md) · [6 Nghiệm thu](6_ma_tran_nghiem_thu.md) · **7 Kết quả**

Tệp này ghi lại **kết quả của lần chạy thật gần nhất**, không phải mô tả. Mỗi mục ghi lệnh để chạy lại và
nơi lưu kết quả gốc, để người chấm tự kiểm tra.

## 1. Kiểm thử tự động

Lần chạy: 29/11/2026 00:55 (UTC+7), Python 3.13.18, pytest 9.1.1, pandas 3.0.5, Streamlit 1.66.1.
Lệnh: `py -m pytest --cov=src`. Kiểm thử dùng máy chủ NEO và SSI giả lập (`tests/fake_neo.py`,
`tests/fake_ssi.py`), không cần tài khoản và không gọi API thật.

**Kết quả: 174 bài, 174 đạt, 0 lỗi, 0 bỏ qua, 226 giây.**

| Tệp kiểm thử | Số bài | Nội dung chính |
|---|---|---|
| `tests/test_units.py` | 82 | Chuẩn hóa dữ liệu, lưu trữ, lịch phiên, giới hạn tần suất, máy khách REST, chất lượng phiên, an toàn |
| `tests/test_phan_tich.py` | 25 | Luật HOSE, máy khớp, chi phí thực hiện (ví dụ tính tay), phân vị, Lee–Ready, phiếu kiểm tra |
| `tests/test_ssi.py` | 19 | Máy khách SSI chỉ đọc, kho lịch sử, tải tăng dần, luồng khớp lệnh có chiều chủ động |
| `tests/test_giao_dien.py` | 14 | Chạy qua mọi trang giao diện, một lần mô phỏng trọn vẹn, trạng thái dữ liệu, bảng giá NEO API |
| `tests/test_san_nhieu_phien.py` | 11 | Sàn nhiều phiên, T+2, lệnh điều kiện, dựng phiên từ nến phút |
| `tests/test_e2e.py` | 10 | Bộ ghi đầu-cuối với máy chủ NEO giả: WebSocket Avro, chuyển sang REST, báo cáo kiểm tra kết nối |
| `tests/test_ke_hoach.py` | 8 | Lệnh điều kiện ảo (OCO, trailing stop, stop limit), T+2, chấm kỷ luật thoát lệnh |
| `tests/test_mo_phong.py` | 5 | Tài khoản ảo, sức mua, cảnh báo dồn vốn, tiến triển qua các lần tập |

**Độ phủ mã (coverage): 75% số dòng của `src/`** (14.514 dòng, 3.562 dòng chưa chạy tới).

| Gói | Số dòng | Độ phủ |
|---|---|---|
| `src/du_lieu` (chuẩn hóa, lưu trữ, chất lượng) | 1.620 | 90% |
| `src/nhat_ky` (nhật ký lệnh ảo) | 206 | 92% |
| `src/luat` (luật HOSE) | 140 | 88% |
| `src/phan_tich/mo_phong` (máy khớp, sàn ảo) | 978 | 87% |
| `src/phan_tich/lenh` (chi phí, lệnh điều kiện) | 1.036 | 85% |
| `src/ket_noi/neo`, `src/ket_noi/ssi` (kết nối API) | 842 | 82% |
| `src/thu_thap` (bộ ghi) | 1.613 | 82% |
| `src/phan_tich/huan_luyen` (phiếu, nhận xét) | 631 | 80% |
| `src/giao_dien` (giao diện) | 5.467 | 62–75% |
| `src/phan_tich/thi_truong` (thị trường, dự báo) | 1.523 | 65% |
| `src/phan_tich` (tệp kiểm chứng K1–K12, P1) | 408 | 40% |

Phần độ phủ thấp nhất là mã kiểm chứng K1–K12 và P1: phần này chạy trên dữ liệu thật đã thu (mục 2), không chạy
trong pytest. Mỗi lần đẩy mã lên GitHub, workflow `.github/workflows/kiem_thu.yml` chạy lại pyflakes và toàn bộ
kiểm thử, lưu `ket_qua_pytest.xml` và `coverage.xml` thành artifact của lần chạy.

## 2. Kiểm chứng trên dữ liệu thật (K1–K12, P1)

Lần chạy: 24/11/2026 15:53–16:47 (UTC+7), trên 14 phiên 04/11–23/11/2026, mã băm cấu hình `b54009cbc9`.
Lệnh: `py cong_cu/phan_tich.py --kiem-chung`. Kết quả gốc: bảng `kiem_chung` và `mo_hinh` trong
`du_lieu_goc/tong_hop.sqlite.xz`; xem trên giao diện ở trang **Dữ liệu & kiểm chứng → Kiểm chứng**.

| Mã | Kết quả | Số liệu ghi trong kết quả gốc |
|---|---|---|
| K1 | ĐẠT | 23/23 ca luật đúng; 0/1.860.313 giá trong dữ liệu không đúng bước giá |
| K2 | ĐẠT | 6/6 kịch bản máy khớp dựng tay đúng; bất biến đúng ở 143/143 lệnh ngẫu nhiên |
| K3 | ĐẠT | Ví dụ tính tay = 1.975.450 đồng; bốn thành phần chi phí cộng đúng tổng ở 66/66 lệnh |
| K4 | ĐẠT | VWAP tính từ lũy kế khớp giá bình quân của sàn ở 100% của 5.122 mã–ngày |
| K5 | ĐẠT | 12/14 phiên đạt tiêu chí chất lượng |
| K6 | Báo cáo | Chiều chủ động đồng thuận 86,0% giữa dữ liệu đầy đủ và lấy mẫu thưa 1/5 (2.104 phút) |
| K7 | Báo cáo | Chi phí trung vị 0,245% / 0,245% / 0,241% với độ trễ 0 / 1 / 3 ảnh chụp (57 lệnh) |
| K8 | ĐẠT | Tổng hợp và máy khớp chạy 2 lần cho kết quả giống hệt |
| K9 | ĐẠT | 20/20 phiếu giống hệt khi cắt dữ liệu tại thời điểm đặt (không nhìn trước) |
| K10 | ĐẠT | Chặn 6/6 đường đặt lệnh thật; 0 thông tin nhạy cảm trong mã nguồn, tài liệu, báo cáo |
| K11 | ĐẠT | 4.283 mã–ngày: khối lượng NEO lệch ≤ 0,5% so với tổng hợp SSI ở 99,5%; mở/cao/thấp trùng 98,6% |
| K12 | Báo cáo | Lee–Ready trùng nhãn chiều của SSI ở 94,8% trên 266.459 mã–phút (3.055.291 lệnh khớp) |
| P1 | ĐẠT | Lệnh MTL khi phiếu có trục đỏ tốn trung vị 0,119% so với 0,091% khi toàn xanh; Mann–Whitney một phía p = 1,3·10⁻³⁵, rank-biserial 0,28 (1.702 và 1.023 lệnh); gộp theo mã–ngày p = 0,034 (240 nhóm) |

P1 theo từng trục (lệnh có trục đó đỏ so với không đỏ, chi phí trung vị): R1 0,226% so với 0,106% (172 lệnh đỏ,
rank-biserial 0,77); R2 0,121% so với 0,106% (680 lệnh); R3 0,291% so với 0,108% (13 lệnh); R4 0,117% so với 0,106%
(536 lệnh); R6 0,115% so với 0,106%, p = 0,36, không có ý nghĩa; R5 không có lệnh đỏ nên không kiểm định được.

**Mô hình dự báo** (huấn luyện 8 phiên 04–13/11, kiểm tra ngoài mẫu 4 phiên 17, 18, 19, 23/11):

| Mô hình | Chỉ số ngoài mẫu | Mốc ngây thơ | Thắng mốc, được dùng? |
|---|---|---|---|
| B2 (giá trị khớp từng khung 30 phút) | Sai số tuyệt đối tương đối trung vị 0,458 | 0,519 và 0,501 | Có |
| C1 (xác suất lệnh chờ khớp đủ trong 5 phút) | Brier 0,2107; AUC 0,82 | Brier 0,2123; AUC 0,80 | Không (thua ở khung 15 và 30 phút) |
| C2 (khoảng chi phí 10–90%) | 56,9% chi phí thực tế nằm trong khoảng (480 mẫu) | yêu cầu 70–90% | Không |

C1 và C2 không đạt quy tắc đặt trước nên giao diện dùng mốc ngây thơ thay cho hai mô hình này.

## 3. Dữ liệu đã thu

Kiểm tra lại toàn bộ gói `du_lieu_goc/` ngày 26/11/2026 bằng `src/du_lieu/quality.py`:

| Ngày | Nguồn | Giờ ghi | Độ phủ | Bản ghi sổ lệnh | Lệnh khớp có nhãn | Kết luận |
|---|---|---|---|---|---|---|
| 04/11 | NEO REST | đến 15:01 | 100% | 288.784 | – | ĐẠT |
| 05/11 | NEO | 09:35–14:50 | 91,1% | 339.580 | 11.779 | ĐẠT (công nhận thủ công: 358/358 mã khớp tổng hợp SSI) |
| 06/11 | NEO | 08:55–14:53 | 98,7% | 424.119 | 16.375 | ĐẠT |
| 09/11 | SSI | 09:00–14:45 | 100% | 214.945 | 309.127 | ĐẠT |
| 10/11 | NEO | 09:01–14:49 | 100% | 385.671 | 370.540 | ĐẠT |
| 11/11 | NEO | 08:55–14:51 | 100% | 344.215 | 307.454 | ĐẠT |
| 12/11 | SSI | 09:00–14:45 | 100% | 206.242 | 294.656 | ĐẠT |
| 13/11 | SSI | 09:00–14:45 | 100% | 201.614 | 257.852 | ĐẠT |
| 16/11 | SSI | 11:05–14:45 | 51,1% | 105.702 | 162.316 | Không đạt (bộ ghi bắt đầu muộn) |
| 17/11 | SSI | 09:00–14:45 | 100% | 211.609 | 283.629 | ĐẠT |
| 18/11 | SSI | 09:00–14:45 | 100% | 279.442 | 339.763 | ĐẠT |
| 19/11 | SSI | 09:00–14:45 | 100% | 272.046 | 304.166 | ĐẠT |
| 20/11 | SSI | 10:05–13:21 | 47,6% | 106.282 | 125.470 | Không đạt (bộ ghi dừng giữa phiên) |
| 23/11 | SSI | 09:00–14:45 | 100% | 250.252 | 272.164 | ĐẠT |
| 25/11 | SSI | 09:00–14:45 | 100% | 228.823 | 254.858 | ĐẠT (ghi sau lần kiểm chứng) |
| 26/11 | SSI | 09:00–14:45 | 100% | 304.990 | 419.378 | ĐẠT (ghi sau lần kiểm chứng) |

Tổng: 16 phiên, 4.164.316 bản ghi sổ lệnh, 3.729.527 lệnh khớp có nhãn; 0 bản ghi lỗi ở mọi phiên. Ngày 24/11/2026 là
ngày nghỉ lễ. Hai phiên không đạt bị loại khỏi mức so sánh, huấn luyện và kiểm định, không nội suy.

## 4. Ba mức tin cậy của dữ liệu

| Mức | Dữ liệu | Dùng cho | Nhãn trên giao diện |
|---|---|---|---|
| 1 | Sổ lệnh ghi theo giây (NEO API hoặc SSI) | Mọi phép tính, kiểm chứng, huấn luyện | Không nhãn |
| 2 | Sổ lệnh ước tính dựng từ nến 1 phút của SSI (phần phiên bộ ghi không chạy) | Hiển thị, chấm chi phí để tham khảo; không dùng cho kiểm chứng, huấn luyện | "ước tính", dấu * ở ô chọn ngày |
| 3 | Dữ liệu giả lập (máy không có tài khoản API) | Chạy thử giao diện | "DỮ LIỆU GIẢ LẬP" / "LỊCH SỬ GIẢ LẬP"; không bao giờ ghi vào thư mục dữ liệu thật |

---

[← 6 Nghiệm thu](6_ma_tran_nghiem_thu.md) · [🧭 Bản đồ tài liệu](../README.md#-bản-đồ-tài-liệu) · [Về README →](../README.md)
