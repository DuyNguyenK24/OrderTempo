# Dữ liệu đã ghi

Gói dữ liệu thị trường mà OrderTempo đã thu thập, nén xz từng tệp. Danh sách tệp và kích thước gốc nằm trong
[danh_muc.json](danh_muc.json).

| Tệp | Nội dung |
|---|---|
| `YYYY-MM-DD.sqlite.xz` | Một phiên giao dịch ghi trực tiếp: sổ lệnh 3 bước giá từng mã ghi liên tục trong phiên, khớp lệnh, chỉ số, trạng thái phiên, bản ghi gốc API (bảng `raw`). Nguồn NEO API (VPBankS); phiên nào NEO lỗi thì bộ ghi chuyển sang luồng SSI FastConnect (cột `src`). |
| `ssi_lich_su.sqlite.xz` | Lịch sử một năm từ SSI FastConnect: nến 1 phút, nến ngày, tổng hợp ngày từng mã và chỉ số, trần/sàn/tham chiếu, sự kiện quyền, danh mục mã. |
| `tong_hop.sqlite.xz` | Tổng hợp từng phiên đã ghi (chất lượng phiên, theo phút, theo khung giờ), kết quả 13 bài kiểm chứng, sổ đăng ký mô hình. |
| `mo_hinh.tar.xz` | Các mô hình dự báo điều kiện thực hiện đã huấn luyện trên các phiên trên. |

Không có nhật ký luyện tập của người dùng, tài khoản, mật khẩu hay khóa API nào trong gói.

**Dùng:** ứng dụng tự giải nén gói này vào `data/` khi khởi động trên máy chưa có dữ liệu (bản chạy trên mạng mỗi lần
thức dậy), rồi chỉ tải thêm từ SSI các phiên mới hơn. Giải nén tay: `py cong_cu/goi_du_lieu.py --mo`.
Đóng gói lại từ máy ghi dữ liệu: `py cong_cu/goi_du_lieu.py --dong`.

Mở xem bằng bất kỳ công cụ SQLite nào sau khi giải nén (ví dụ DB Browser for SQLite).
