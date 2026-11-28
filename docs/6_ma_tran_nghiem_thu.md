# 6. Ma trận nghiệm thu: đối chiếu từng yêu cầu của đề bài

> [🏠 README](../README.md) · [1 Đề tài](1_de_tai.md) · [2 Kiến trúc](2_kien_truc.md) · [3 Phương pháp](3_phuong_phap.md) · [4 Hướng dẫn](4_huong_dan_su_dung.md) · [5 Nhật ký API](5_nhat_ky_kiem_chung.md) · **6 Nghiệm thu** · [7 Kết quả](7_ket_qua_kiem_thu.md)

Bảng này đối chiếu từng yêu cầu trong đề đồ án với chỗ sản phẩm đáp ứng và bằng chứng kiểm tra được. Mục đích là để
người chấm (và chính sinh viên khi bảo vệ) chỉ ra ngay "yêu cầu này nằm ở đâu, chứng minh bằng gì", và nhìn thấy
những chỗ **chưa đạt trọn vẹn** được ghi ra thẳng thắn chứ không bị giấu.

**Trạng thái**

| Ký hiệu | Nghĩa |
|---|---|
| ĐẠT | Có trong sản phẩm và có bằng chứng chạy lại được (kiểm thử tự động, bài kiểm chứng K, trang giao diện). |
| MỘT PHẦN | Có, nhưng còn giới hạn đã biết; giới hạn được ghi ở cột bằng chứng. |
| CHƯA ĐẠT | Chưa có. |
| NGOÀI MÃ | Không nằm trong mã nguồn (báo cáo, video): sinh viên tự chuẩn bị. |

**Bằng chứng dùng trong bảng.** Kiểm thử: `py -m pytest` (174 bài, máy chủ NEO/SSI giả, không cần tài khoản).
Kiểm chứng K1–K12 và P1: chạy **một lần trên toàn bộ dữ liệu** (`py cong_cu/phan_tich.py --kiem-chung`), không chạy lại
mỗi ngày; kết quả đóng gói trong `du_lieu_goc/tong_hop.sqlite.xz`, xem ở trang **Dữ liệu & kiểm chứng → Kiểm chứng**. Lần chạy 24/11/2026 trên 14 phiên (04/11–23/11/2026): **10/10 bài có ngưỡng đạt**, 3 bài báo cáo số liệu. Đường dẫn tệp tính từ thư
mục gốc dự án.

---

## A. Các giới hạn điểm (mục 11, phần "Các giới hạn điểm quan trọng")

| # | Điều kiện | Trạng thái | Bằng chứng |
|---|---|---|---|
| A1 | Có sản phẩm chạy được hoặc bằng chứng trình diễn | ĐẠT | Bản chạy trên mạng (Streamlit Community Cloud); chạy trên máy bằng `windows/mo_giao_dien.bat`; chế độ dữ liệu giả lập `windows/mo_giao_dien_mau.bat` chạy được không cần tài khoản. |
| A2 | API dữ liệu là thành phần cốt lõi | ĐẠT | Giảng viên cho phép dùng NEO, SSI FastConnect hoặc cả hai. Sổ lệnh 3 bước giá ghi từng giây (NEO, tự chuyển sang SSI khi NEO không dùng được) là nguyên liệu của máy khớp, phiếu kiểm tra và chi phí; xem **C1**. |
| A3 | Có lớp logic tài chính, không chỉ hiển thị | ĐẠT | Phiếu kiểm tra 6 trục, chi phí thực hiện (implementation shortfall), máy khớp lệnh ảo, chấm kỷ luật, dự báo điều kiện thực hiện (mục F). |
| A4 | Mã nguồn không lộ thông tin xác thực | ĐẠT | K10: 0 thông tin nhạy cảm trong mã nguồn, tài liệu, báo cáo; `.env` nằm trong `.gitignore`; `test_che_thong_tin_nhay_cam`, `test_log_tu_che_ip_va_token`. |
| A5 | Không phát sinh lệnh giao dịch thật | ĐẠT | `src/ket_noi/neo/rest.py` chặn mọi đường dẫn đặt/sửa/hủy lệnh và chỉ cho GET; K10: chặn 6/6 đường giao dịch của cả NEO và SSI; `test_an_toan_khong_dat_lenh_that`, `test_chi_doc_chan_duong_dan_giao_dich`, `test_persistent_401_relogs_once_and_blocks_orders`. |

## B. Bốn điều kiện tối thiểu (mục 2)

| # | Điều kiện | Trạng thái | Bằng chứng |
|---|---|---|---|
| B1 | API dữ liệu tạo ra giá trị chính | ĐẠT | Như A2. NEO là nguồn mặc định (`thu_thap.py --nguon tu_dong`); không đăng nhập được NEO thì bộ ghi tự dùng SSI, ghi cùng định dạng file. |
| B2 | Có lớp logic tài chính | ĐẠT | `src/phan_tich/` (lệnh, mô phỏng, huấn luyện, thị trường); `docs/3_phuong_phap.md`. |
| B3 | Có sản phẩm chạy được: nhập → xử lý → hiển thị | ĐẠT | Bộ ghi `thu_thap.py` → file ngày SQLite → `cong_cu/phan_tich.py` → giao diện 8 trang (`app.py`); `test_moi_trang_va_mot_lan_mo_phong` chạy qua mọi trang. |
| B4 | Có kiểm chứng, không trình bày vượt khả năng mô hình | ĐẠT | K1–K12, P1 (mục F), 174 kiểm thử; mô hình dự báo chỉ được dùng khi thắng mốc ngây thơ ngoài mẫu; trang **Hạn chế** và `docs/1_de_tai.md` mục "Giới hạn (nói thẳng)". |

## C. Dữ liệu và việc dùng NEO API (mục 4)

| # | Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|---|
| C1 | Nguồn dữ liệu được phép, ghi rõ nguồn | ĐẠT | Theo cho phép của giảng viên (NEO, SSI hoặc cả hai). Phiên ghi bằng NEO: 04, 05, 06, 10, 11/11 (05, 06, 10, 11/11 qua WebSocket). Phiên ghi bằng SSI FastConnect : 09/11 và từ 12/11 trở đi. Mỗi bản ghi có cột `src` cho biết nguồn; `du_lieu_goc/README.md` ghi rõ. Lịch sử 1 năm (nến, tổng hợp ngày) lấy từ SSI vì NEO không cung cấp. |
| C2 | Ít nhất 1 luồng WebSocket có lưu trữ, hoặc 2 nhóm API | ĐẠT | WebSocket thị trường NEO (`src/ket_noi/neo/stream.py`, giải mã Avro) và luồng SSI (`src/ket_noi/ssi/stream.py`), đều ghi vào file ngày. REST NEO: `/stock/stockDetail`, `/stock/stockDetailByIndex`, `/market/marketIndexDetail`, `/market/marketStatus`. `test_collector_uses_websocket_when_auth_works`, `test_collector_websocket_avro_sync_like_official_sdk`. |
| C3 | Ít nhất 3 trường dữ liệu có ý nghĩa kinh tế | ĐẠT | Giá/khối lượng mua–bán 3 bước, giá khớp, tổng khối lượng/giá trị, tham chiếu/trần/sàn, khối ngoại mua/bán/room, chỉ số và độ rộng thị trường. |
| C4 | Tự thu và lưu dữ liệu theo thời gian, khuyến nghị ≥ 5 phiên, ưu tiên ≥ 10 | ĐẠT | 16 phiên tự ghi đến 26/11/2026 (`du_lieu_goc/`), 14 phiên đạt ngưỡng chất lượng (bảng ở `docs/7_ket_qua_kiem_thu.md`); K5 trên 14 phiên đầu: 12/14. Phiên 20/11 bộ ghi dừng 13:21, phiên 16/11 ít bản ghi hơn: được đánh dấu và lấp phần thiếu bằng nến 1 phút có gắn nhãn. |
| C5 | Múi giờ Việt Nam nhất quán | ĐẠT | Một hằng `CH.VN_TZ` (`src/cau_hinh.py`); lưu mốc thời gian dạng ms, hiển thị theo giờ Việt Nam; `test_index_timestamp`, `test_trading_date_formats`. |
| C6 | Xử lý thiếu, lặp, sai kiểu, mất kết nối, đến muộn, bất thường | ĐẠT | Lọc trùng và gộp thông điệp WebSocket rời (`test_store_dedup_static_and_raw`, `test_store_merges_partial_ws_messages`), loại bản ghi thiếu mã (`test_store_rejects_missing_symbol`), WebSocket im lặng thì chuyển REST (`test_collector_rest_fallback_when_ws_silent`), báo cáo chất lượng từng phiên (`test_quality_report`, K5), trạng thái dữ liệu tách từng mắt xích (mục E2). |
| C7 | Không gửi REST dày đặc vượt giới hạn | ĐẠT | `src/ket_noi/neo/rate_limit.py` (≤ 5 yêu cầu/giây, cả khi chạy song song); ưu tiên WebSocket, REST chỉ dự phòng; `test_rate_limit_never_exceeds`, `test_intervals`. |
| C8 | Tái lập: biết dữ liệu từ đâu, biến đổi ra sao | ĐẠT | Bảng `raw` giữ bản ghi gốc API; mã băm cấu hình in trên mọi báo cáo (`CH.ma_bam_cau_hinh()`); K8: tổng hợp và máy khớp chạy 2 lần cho kết quả giống hệt; `cong_cu/goi_du_lieu.py` đóng/mở gói dữ liệu. |

## D. Kiến trúc tối thiểu (mục 5)

| # | Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|---|
| D1 | Đủ các lớp NEO API → thu thập → chuẩn hóa/lưu → logic tài chính → phân tích/mô hình → giao diện | ĐẠT | `src/ket_noi` → `src/thu_thap` → `src/du_lieu` → `src/phan_tich` → `src/giao_dien`; sơ đồ ở `docs/2_kien_truc.md` và trang **Dữ liệu & kiểm chứng → Sơ đồ hoạt động**. Phụ thuộc một chiều (đã kiểm bằng phân tích import). |

## E. Giao diện sản phẩm (mục 6)

| # | Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|---|
| E1 | Tên sản phẩm, mục tiêu, người dùng | ĐẠT | Trang **Giới thiệu**; thanh trên cùng ghi tên và khẩu hiệu. |
| E2 | Thời điểm cập nhật gần nhất và trạng thái kết nối | ĐẠT | Ô trạng thái trên thanh điều hướng, tự cập nhật 15 giây/lần, phân biệt: trực tiếp, đang chờ dữ liệu, dữ liệu trễ (bộ ghi vẫn chạy), bộ ghi chưa chạy, nghỉ trưa, ATO/ATC, chưa mở phiên, đã đóng cửa, ngày nghỉ (`src/thu_thap/trang_thai.py`). Trang **Dữ liệu & kiểm chứng → Nguồn dữ liệu** tách ba mắt xích: lịch sàn, nhịp tim bộ ghi, bản ghi mới nhất. `test_trang_thai_du_lieu_tach_tung_mat_xich`. |
| E3 | Ít nhất 3 chỉ số/kết quả tổng hợp | ĐẠT | Chỉ số và độ rộng thị trường; 6 trục phiếu kiểm tra; chi phí thực hiện; điểm kỷ luật; số phiên cần để thoát vị thế; hồ sơ hành vi. |
| E4 | Ít nhất 2 dạng trực quan hóa | ĐẠT | Biểu đồ giá trong ngày, radar 6 trục, bản đồ nhiệt khung giờ thanh khoản, bảng xếp hạng phân vị, biểu đồ tiến triển qua các lần tập. |
| E5 | Bộ lọc / chọn mã, chỉ số, thời gian | ĐẠT | Nhóm VN30 / Toàn HOSE / Danh mục của tôi, tìm mã, phạm vi và kỳ ở Thị trường chuyên sâu, chọn phiên quá khứ ở sàn mô phỏng. |
| E6 | Khu vực phân tích, cảnh báo, xếp hạng, giải thích | ĐẠT | Phiếu kiểm tra trước khi đặt lệnh, nhận xét của huấn luyện viên sau mỗi lần tập, nhận định thị trường, hồ sơ mã. |
| E7 | Phương pháp tính và giới hạn | ĐẠT | Trang **Dữ liệu & kiểm chứng**: Cách tính, Máy khớp lệnh, Kiểm chứng, Mô hình dự báo, Hạn chế. |
| E8 | Xử lý không có dữ liệu, mất kết nối, lỗi API rõ ràng | ĐẠT | File hôm nay rỗng thì hiện phiên gần nhất (`test_file_hom_nay_trong_thi_xem_phien_gan_nhat`); lý do chưa có dữ liệu trực tiếp đọc từ nhật ký bộ ghi (`test_ly_do_chua_truc_tiep`); nghỉ trưa không bị báo trễ (`test_nghi_trua_van_la_truc_tiep`); bộ ghi dừng giữa phiên thì lấp bằng nến 1 phút (`test_bang_gia_bu_tu_nen_phut_ssi_khi_bo_ghi_tat`). |

## F. Phương pháp tài chính và mô hình (mục 7)

| # | Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|---|
| F1 | Giải thích vì sao chọn biến/chỉ báo | ĐẠT | `docs/3_phuong_phap.md`; mỗi trục phiếu kiểm tra có mô tả ngay trên giao diện. |
| F2 | Công thức đúng, đã kiểm | ĐẠT | K3: ví dụ chi phí thực hiện 14.2 = 1.975.450 đồng, bốn thành phần cộng đúng tổng ở 66/66 lệnh; K4: VWAP khớp 100% mã-ngày; K1: 23/23 ca luật HOSE đúng. Số phiên thoát vị thế = khối lượng ÷ (KL khớp bình quân 20 phiên trước × 10%) (`test_so_phien_thoat_vi_the`). |
| F3 | Ngưỡng cảnh báo có cơ sở, không tùy ý | ĐẠT | Ngưỡng theo phân vị so với chính mã đó ở ba mốc (cùng khung giờ các phiên trước, các phút đã qua hôm nay, các mã khác cùng lúc); trục theo luật (R3, R5, R6) ghi rõ là luật; tham số tập trung ở `config/thong_so.json`. Chưa đủ mẫu thì báo "chưa đủ dữ liệu" thay vì gán nhãn. |
| F4 | Dự báo: tách theo thời gian, không nhìn trước, báo cáo ngoài mẫu | ĐẠT | 70% phiên đầu huấn luyện, 30% phiên cuối kiểm tra; mô hình chỉ được dùng khi thắng mốc ngây thơ: lần huấn luyện 24/11/2026 B2 (khung giờ thanh khoản) thắng mốc và được dùng, C1 (xác suất khớp), C2 (chi phí 4 cách đặt) chưa thắng nên giao diện dùng mốc ngây thơ. K9: 20/20 phiếu giống hệt khi cắt dữ liệu tại thời điểm đặt. P1 (Mann–Whitney một phía, ngoài mẫu): lệnh MTL lúc phiếu có trục đỏ tốn trung vị 0,119% so với 0,091% lúc toàn xanh, p < 0,0001, rank-biserial 0,28 (1.702 và 1.023 lệnh). Giới hạn: 14 phiên vẫn là mẫu nhỏ. |
| F5 | Đối chiếu chéo nguồn | ĐẠT | K11: 4.283 mã-ngày, khối lượng khớp NEO lệch ≤ 0,5% so với tổng hợp ngày SSI ở 99,5%, mở/cao/thấp trùng 98,6%; K12: chiều chủ động Lee–Ready (NEO) trùng nhãn SSI 94,8% trên 266.459 mã-phút. |

## G. An toàn và phạm vi giao dịch (mục 8)

| # | Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|---|
| G1 | Không gửi lệnh thật; mô phỏng bằng dữ liệu thị trường | ĐẠT | Như A5; máy khớp lệnh ảo `src/phan_tich/lenh/khop.py`, K2: 6/6 kịch bản dựng tay, bất biến đúng 143/143 lệnh ngẫu nhiên. |
| G2 | Ghi rõ là công cụ học thuật, không phải khuyến nghị đầu tư | ĐẠT | Chân trang mọi trang; mọi báo cáo kiểm chứng kết thúc bằng "Không phải khuyến nghị đầu tư". |
| G3 | Không công bố dữ liệu tài khoản, không dùng thông tin đăng nhập người khác | ĐẠT | Không lưu mật khẩu; nhật ký luyện tập lưu theo mã băm tài khoản, két trên GitHub mã hóa bằng khóa bí mật (`src/du_lieu/ket_nhat_ky.py`, `test_ket_nhat_ky_ma_hoa_rieng_tung_tai_khoan`); khách xóa sạch khi đăng xuất (`test_khach_dang_xuat_xoa_du_lieu`). |

## H. Mã nguồn (mục 9)

| # | Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|---|
| H1 | Không chứa thông tin xác thực; có tệp cấu hình mẫu | ĐẠT | `.env.example`, `.streamlit/secrets.toml.example`; K10. |
| H2 | Tách lớp kết nối / tài chính / giao diện | ĐẠT | Như D1. |
| H3 | Nhật ký, thông báo lỗi đủ để biết nguyên nhân | ĐẠT | `logs/`, nhật ký tự che IP và token (`test_log_tu_che_ip_va_token`); `test_probe_reports_ws_silent_and_401`. |
| H4 | Kiểm thử tự động cho hàm tính toán quan trọng | ĐẠT | 174 bài trong `tests/`, chạy lại ở mỗi lần đẩy mã (`.github/workflows/kiem_thu.yml`); kết quả và độ phủ ở `docs/7_ket_qua_kiem_thu.md`. |
| H5 | README: cài đặt, cấu hình, chạy, cấu trúc dữ liệu, giới hạn | ĐẠT | `README.md`, `docs/4_huong_dan_su_dung.md`. |

## I. Sản phẩm nộp (mục 10) và liêm chính (mục 13)

| # | Yêu cầu | Trạng thái | Ghi chú |
|---|---|---|---|
| I1 | Mã nguồn đầy đủ, không khóa bí mật, có hướng dẫn | ĐẠT | Như H1, H5. Đặt tên tệp nộp theo quy cách `MSSV_HoTen_NEOAPI_FinTech.zip`. |
| I2 | Sản phẩm chạy được | ĐẠT | Như A1. |
| I3 | Báo cáo 8–12 trang theo khung mục 12 | NGOÀI MÃ | Có thể dùng `docs/1`–`docs/6` làm nguyên liệu cho các phần 1–8 của khung báo cáo. |
| I4 | Video trình diễn | NGOÀI MÃ | |
| I5 | Ghi nguồn tài liệu/mã bên ngoài; công bố dữ liệu mô phỏng | ĐẠT | Perold (1988), Lee–Ready (1991) trích trong `docs/3_phuong_phap.md`; dữ liệu giả lập luôn gắn nhãn "LỊCH SỬ GIẢ LẬP"; phiên dựng từ nến 1 phút gắn nhãn ước tính. |
| I6 | Hiểu và giải thích được mã nguồn khi bảo vệ | NGOÀI MÃ | Đề bài cho phép dùng công cụ AI hỗ trợ lập trình (mục 13), sinh viên chịu trách nhiệm toàn bộ. |

---

## Chỗ cần chủ động giải thích khi bảo vệ

1. **Hai nguồn dữ liệu (A2, C1).** 5/14 phiên ghi bằng NEO, 9 phiên bằng SSI: NEO chỉ trả dữ liệu cho IP đã đăng ký
   với VPBankS (`docs/5_nhat_ky_kiem_chung.md`), nên khi máy ghi không ở IP đó (và mọi phiên trên bản chạy trên mạng)
   bộ ghi tự chuyển sang SSI. Đối chiếu chéo K11, K12 cho thấy hai nguồn khớp nhau, nên kết quả phân tích không phụ
   thuộc phiên đó ghi bằng nguồn nào.
2. **Mẫu dự báo nhỏ (F4).** 14 phiên, chia 70/30 theo thời gian; chỉ B2 thắng mốc ngây thơ nên chỉ B2 được dùng,
   C1 và C2 chưa thắng thì giao diện dùng mốc ngây thơ — đó là cơ chế chống quá khớp đang hoạt động đúng.
3. **Tham số chưa xác minh với VPBankS.** Mức phí giao dịch và giờ cổ phiếu về tài khoản ngày T+2 là tham số trong
   `config/thong_so.json`, chưa có xác nhận chính thức.
4. **Phiên không đủ.** 20/11 bộ ghi dừng 13:21; phần thiếu được lấp bằng nến 1 phút và gắn nhãn, không trộn lẫn với
   dữ liệu ghi từng giây.

*Không phải khuyến nghị đầu tư.*

---

[← 5 Nhật ký API](5_nhat_ky_kiem_chung.md) · [🧭 Bản đồ tài liệu](../README.md#-bản-đồ-tài-liệu) · [7 Kết quả →](7_ket_qua_kiem_thu.md)
