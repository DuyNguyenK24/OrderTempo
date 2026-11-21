# OrderTempo — thấu hiểu nhịp điệu thực thi lệnh

*Master the Rhythm of Execution.* Nền tảng mô phỏng giao dịch và phân tích chất lượng thực thi lệnh trên
dữ liệu NEO API và SSI FastConnect.

Đồ án cá nhân cuối kỳ, học phần *Gói phần mềm ứng dụng cho tài chính 1* (UEL), đề "Thử thách đổi mới công nghệ tài
chính với NEO API".

**Vấn đề:** nhà đầu tư cá nhân mất tiền không chỉ vì chọn sai mã mà vì *cách* đặt lệnh (mua đuổi khi sổ lệnh mỏng,
dồn hết vốn một lần, gồng lỗ, chốt lời non) — và không ai đo khoản mất đó cho họ.
**Sản phẩm:** kiểm tra một lệnh trước khi đặt, cho tập đặt lệnh ảo trên dữ liệu thị trường thật, đo chi phí thực hiện
của từng lệnh, và luyện thói quen cắt lỗ/chốt lời trên 1 năm lịch sử. Đánh giá *chất lượng thực hiện*, không đánh
giá việc chọn mã, không dự báo giá. Chi tiết: [docs/1_de_tai.md](docs/1_de_tai.md).

> **An toàn:** chỉ đọc dữ liệu thị trường. Mọi lệnh là **lệnh ảo**, không gửi đến sàn, không dùng tiền thật.
> Client NEO chỉ có GET và chặn đường đặt/sửa/hủy lệnh; client SSI chỉ gọi `/api/v3/data/*`, đăng nhập không OTP.
> **Không phải khuyến nghị đầu tư.**

## Thư mục

| Ở đâu | Là gì | Ai chạy |
|---|---|---|
| `app.py` | Giao diện (8 trang) | `windows\mo_giao_dien.bat` |
| `thu_thap.py` | Thu thập dữ liệu mỗi ngày, rồi tự cập nhật lịch sử SSI và phân tích | Lịch Windows 08:45 |
| `cong_cu/` | Công cụ chạy tay: tải lịch sử SSI, phân tích, kiểm tra NEO/SSI/WebSocket | Bạn: `py cong_cu/<tên>.py` |
| `windows/` | File nhấp đúp: cài đặt, mở giao diện, đặt/gỡ lịch tự động | Bạn |
| `src/` | Mã nguồn, 5 lớp: `ket_noi` → `thu_thap` → `du_lieu` → `phan_tich` → `giao_dien` | — |
| `config/` | Mọi tham số chỉnh được, luật HOSE, ngày nghỉ | — |
| `docs/` | Tài liệu, đọc theo số thứ tự | — |
| `tests/` | Khoảng 160 kiểm thử tự động (máy chủ NEO, SSI giả) | `py -m pytest` |

Sơ đồ đầy đủ và ai gọi ai: [docs/2_kien_truc.md](docs/2_kien_truc.md).

## Bắt đầu nhanh

```powershell
windows\cai_dat.bat                       # 1. cài thư viện, tạo .env (điền NEO_USERNAME/NEO_PASSWORD, SSI_API_KEY/SECRET)
windows\mo_giao_dien_mau.bat              # 2. xem thử ngay bằng dữ liệu GIẢ LẬP (không cần tài khoản)

py cong_cu/kiem_tra_neo.py                # 3. có tài khoản: kiểm tra NEO API
py cong_cu/kiem_tra_ssi.py                #    và SSI
py cong_cu/tai_lich_su.py                 # 4. tải 1 năm lịch sử SSI (lần đầu 5–8 phút)
powershell -ExecutionPolicy Bypass -File .\windows\cai_lich_tu_dong.ps1   # 5. tự thu thập 08:45 mỗi ngày giao dịch
windows\mo_giao_dien.bat                  # 6. mở giao diện: http://localhost:8501
```

## Bản chạy trên mạng (Streamlit Community Cloud)

Kho này deploy thẳng lên [Streamlit Community Cloud](https://share.streamlit.io) (tệp chính `app.py`, Python 3.13).

- **Khóa SSI** chỉ nằm trong mục *Secrets* của ứng dụng trên Streamlit (được mã hóa, không nằm trong kho, người xem
  không thấy); mẫu ở [.streamlit/secrets.toml.example](.streamlit/secrets.toml.example). Các khóa ở cấp gốc của Secrets
  được Streamlit đưa vào biến môi trường, nên mã đọc `SSI_API_KEY`, `SSI_API_SECRET` y như khi chạy với `.env`.
- **NEO API** chỉ trả dữ liệu cho máy có IP đã đăng ký với VPBankS. Máy chủ Streamlit không có IP đó, nên trên bản chạy
  mạng, dữ liệu trực tiếp được ghi từ SSI (ứng dụng tự chuyển, không cần cấu hình). Trang Đăng nhập NEO vẫn hoạt động
  (mật khẩu chỉ dùng để kiểm tra với máy chủ VPBankS, không lưu). Trên máy cá nhân có IP đã đăng ký, NEO là nguồn chính.
- **Dữ liệu đã ghi đi kèm kho: [du_lieu_goc/](du_lieu_goc/).** Các phiên sổ lệnh thật ghi bằng NEO API (mỗi phiên một
  tệp `YYYY-MM-DD.sqlite.xz`), lịch sử một năm từ SSI, tổng hợp phiên + kết quả kiểm chứng và mô hình, nén xz từng tệp
  (danh sách trong `danh_muc.json`). Không gồm nhật ký luyện tập, `.env`, log. Ổ đĩa của Streamlit không lưu lâu dài
  (ứng dụng ngủ sau 12 giờ không có người vào, thức dậy với ổ đĩa trống): mỗi lần khởi động, ứng dụng tự mở gói này
  vào `data/` (khoảng một phút) rồi chỉ tải thêm từ SSI các phiên mới hơn gói. Đóng gói lại từ máy ghi dữ liệu:
  `py cong_cu/goi_du_lieu.py --dong`.
- **Tự ghi, tự lưu phiên mới:** trong giờ giao dịch, mở trang là máy chủ tự bật bộ ghi (luồng trực tiếp SSI, sổ lệnh 3
  bước giá thật); hết phiên, phiên vừa ghi được nén và đẩy vào `du_lieu_goc/` trên GitHub (cần khóa `GITHUB_TOKEN` chỉ
  có quyền ghi nội dung kho này, đặt trong Secrets; bộ ghi dừng lúc 15:05 là lưu ngay, không cần ai mở trang lại).
  Phải có người mở trang trong giờ giao dịch thì phiên mới được ghi.
- **Két nhật ký luyện tập:** có thêm `NHAT_KY_KHOA` (chuỗi ngẫu nhiên) trong Secrets thì nhật ký của mỗi tài khoản
  NEO được mã hóa riêng ([src/du_lieu/ket_nhat_ky.py](src/du_lieu/ket_nhat_ky.py)) và lưu ở nhánh `ket-nhat-ky`;
  đăng nhập ở máy nào cũng có, người khác không đọc được. Khách không có két.
- **Không đưa lên kho:** `.env`, mật khẩu, khóa, thư mục `data/` đang chạy, nhật ký luyện tập, log, báo cáo sinh ra
  (xem `.gitignore`). Nhật ký luyện tập trên bản mạng mất khi máy chủ khởi động lại.

## Tài liệu

1. [Đề tài](docs/1_de_tai.md) — vấn đề, người dùng, giải pháp, đáp ứng đề bài thế nào, ý nghĩa, giới hạn
2. [Kiến trúc](docs/2_kien_truc.md) — luồng dữ liệu, cây thư mục, phụ thuộc giữa các lớp, vòng đời một lệnh ảo
3. [Phương pháp](docs/3_phuong_phap.md) — công thức, mốc so sánh, máy khớp, chi phí, bối cảnh, lệnh điều kiện, kiểm chứng
4. [Hướng dẫn sử dụng](docs/4_huong_dan_su_dung.md) — cài đặt, thu thập, từng trang giao diện, lệnh, tham số, dữ liệu
5. [Nhật ký kiểm chứng](docs/5_nhat_ky_kiem_chung.md) — các lần chạy thật với NEO, SSI và kết luận rút ra
