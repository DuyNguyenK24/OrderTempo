# 2. Kiến trúc: các phần của hệ thống và cách chúng nối với nhau

> [🏠 README](../README.md) · [1 Đề tài](1_de_tai.md) · **2 Kiến trúc** · [3 Phương pháp](3_phuong_phap.md) · [4 Hướng dẫn](4_huong_dan_su_dung.md) · [5 Nhật ký API](5_nhat_ky_kiem_chung.md) · [6 Nghiệm thu](6_ma_tran_nghiem_thu.md) · [7 Kết quả](7_ket_qua_kiem_thu.md)

## 1. Bốn tiến trình, nối với nhau chỉ qua file

```mermaid
flowchart LR
    NEO[(NEO API<br/>VPBankS)] -->|chỉ GET + WebSocket| P1
    SSIs[(SSI luồng trade)] -->|có chiều chủ động| P1
    subgraph P1[thu_thap.py · 08:45–15:05]
        A1[ket_noi/neo + ket_noi/ssi] --> A2[thu_thap] --> A3[du_lieu/store]
    end
    A3 -->|ghi| D[(data/YYYY-MM-DD.sqlite<br/>sổ lệnh + khớp lệnh SSI)]
    P1 -->|15:05 gọi| P4
    SSI[(SSI FastConnect<br/>/api/v3/data)] -->|chỉ GET| P4
    subgraph P4[cong_cu/tai_lich_su.py · sau 15:05]
        L1[ket_noi/ssi/rest] --> L2[thu_thap/tai_lich_su] --> L3[du_lieu/lich_su]
    end
    L3 -->|ghi| LS[(data/ssi_lich_su.sqlite<br/>nến 1 năm, tổng hợp ngày)]
    P4 --> P2
    subgraph P2[cong_cu/phan_tich.py · ngoại tuyến]
        B1[thi_truong/tong_hop] --> B2[thi_truong/du_bao] --> B3[kiem_chung K1–K12]
    end
    D -->|đọc| P2
    LS -->|đọc| P2
    P2 -->|ghi| TH[(data/tong_hop.sqlite<br/>+ data/mo_hinh/)]
    subgraph P3[app.py · giao diện]
        C1[giao_dien] --> C2[phan_tich]
    end
    D -->|chỉ đọc| P3
    LS -->|chỉ đọc| P3
    TH -->|chỉ đọc| P3
    P3 -->|ghi| NK[(data/nhat_ky.sqlite<br/>lệnh ẢO, bài tập cắt lỗ)]
```

- **Mỗi file chỉ có một tiến trình ghi.** Giao diện đọc file ngày và kho lịch sử ở chế độ chỉ đọc.
- **Giao diện và phân tích không gọi API nào** → chạy được trên máy không có tài khoản (chế độ phát lại, dữ liệu mẫu).
- Không có đường nào gửi lệnh: client NEO chỉ có GET và chặn đường đặt/sửa/hủy; client SSI chỉ gọi `/api/v3/data/*`,
  đăng nhập không OTP (token không có quyền giao dịch), không đọc Private Key.

## 2. Cây thư mục

Ba nguyên tắc sắp xếp: **(1)** ở thư mục gốc chỉ có hai thứ chạy hằng ngày (`app.py`, `thu_thap.py`); công cụ chạy tay
nằm trong `cong_cu/`, file nhấp đúp của Windows nằm trong `windows/`. **(2)** `src/` chia theo 5 lớp, lớp trên chỉ gọi
lớp dưới. **(3)** trong `phan_tich/` và `giao_dien/`, mỗi thư mục con là một nhóm chức năng.

```
huan-luyen-ky-luat-dat-lenh/
├── app.py                    Giao diện Streamlit (mở bằng windows/mo_giao_dien.bat)
├── thu_thap.py               Bộ thu thập mỗi ngày (lịch Windows gọi lúc 08:45); xong tự gọi cong_cu/tai_lich_su.py
│                             rồi cong_cu/phan_tich.py
├── cong_cu/                  CÔNG CỤ CHẠY TAY: py cong_cu/<tên>.py
│   ├── tai_lich_su.py          tải/cập nhật lịch sử SSI -> data/ssi_lich_su.sqlite
│   ├── phan_tich.py            tổng hợp, huấn luyện, kiểm chứng K1–K12, sinh dữ liệu mẫu
│   ├── kiem_tra_neo.py         kiểm tra NEO API (đăng nhập, 11 API, WebSocket)
│   ├── kiem_tra_websocket.py   chẩn đoán WebSocket NEO (giao thức Avro)
│   └── kiem_tra_ssi.py         kiểm tra SSI (đăng nhập, các API dữ liệu, luồng khớp lệnh)
├── windows/                  NHẤP ĐÚP: cai_dat.bat, mo_giao_dien.bat, mo_giao_dien_mau.bat,
│                             cai_lich_tu_dong.ps1, go_lich_tu_dong.ps1
├── config/                   thong_so.json (mọi tham số) · luat_hose.json (luật sàn) · ngay_nghi.json
├── docs/                     1_de_tai · 2_kien_truc · 3_phuong_phap · 4_huong_dan_su_dung · 5_nhat_ky_kiem_chung
├── tests/                    174 kiểm thử; máy chủ NEO, SSI giả (fake_neo.py, fake_ssi.py); không gọi API thật
├── src/
│   ├── cau_hinh.py           đường dẫn + đọc config (dùng chung)
│   │
│   ├── ket_noi/              LỚP 1 · KẾT NỐI (chỉ đọc, chặn mọi đường đặt lệnh)
│   │   ├── neo/                auth, rest (chỉ GET), stream (WebSocket Avro), rate_limit, logs
│   │   └── ssi/                config, rest (chỉ /api/v3/data, không OTP), stream (topic trade có chiều chủ động)
│   ├── thu_thap/             LỚP 2 · THU THẬP: collector (trong phiên, NEO), thu_ssi (trong phiên, SSI khi không có NEO), tai_lich_su (SSI sau 15:05), schedule, keep_awake,
│   │                         khoa (nhịp tim: không cho hai tiến trình cùng ghi),
│   │                         kiem_tra_neo (chương trình kiểm thử NEO API)
│   ├── du_lieu/              LỚP 3 · LƯU TRỮ
│   │   ├── normalize, store, reader, quality    file ngày data/YYYY-MM-DD.sqlite (ghi / đọc / báo cáo chất lượng)
│   │   ├── lich_su                              kho lịch sử SSI data/ssi_lich_su.sqlite
│   │   ├── phien_ssi                            dựng phiên sàn mô phỏng từ nến 1 phút SSI (data/ssi_phien/)
│   │   └── gia_lap, gia_lap_lich_su             dữ liệu GIẢ LẬP cho data_mau/ (không bao giờ ghi vào data/)
│   ├── luat/hose.py          luật HOSE: phiên, bước giá, kiểm tra lệnh L01–L08, MTL, T+2
│   ├── phan_tich/            LỚP 4 · PHÂN TÍCH (không biết API nào tồn tại)
│   │   ├── thi_truong/         đo thị trường: chi_so (spread, độ sâu, Lee–Ready), moc (mức bình thường M1–M3),
│   │   │                       tong_hop (data/tong_hop.sqlite), so_ngang (toàn HOSE), boi_canh (lịch sử SSI), nhan_dinh,
│   │   │                       du_bao (B2, C1, C2)
│   │   ├── lenh/               chấm một lệnh: khop (máy khớp ảo), chi_phi (shortfall, VWAP), phieu (phiếu kiểm tra),
│   │   │                       lenh_ao (vòng đời lệnh ảo), lenh_dieu_kien (dừng lỗ/chốt lời ảo, điểm kỷ luật)
│   │   ├── mo_phong/           sàn mô phỏng: dong_ho (giờ sàn ảo), san_ao (mở/đóng lần tập, danh sách phiên),
│   │   │                       danh_muc (tài khoản ảo, mang sang phiên sau), lenh_dk (dừng lỗ/chốt lời trên sàn),
│   │   │                       rui_ro (HHI, VaR/ES lịch sử, thời gian thanh lý của danh mục ảo)
│   │   ├── huan_luyen/         nhan_xet (thói quen + nhận xét có bằng chứng), tien_trien (tổng kết, khẩu vị rủi ro)
│   │   └── kiem_chung.py       K1–K12 + kiểm định phiếu (Mann–Whitney)
│   ├── nhat_ky/store.py      data/nhat_ky.sqlite: phiếu, lệnh ảo, buổi tập (chuỗi phiên), trọn vòng, lệnh điều kiện
│   └── giao_dien/            LỚP 5 · GIAO DIỆN (không chứa công thức)
│       ├── trang/              mỗi file một trang: chu, san_mo_phong (+ san_lam_viec), xem_lai,
│       │                       thi_truong, ho_so, du_lieu, dang_nhap
│       └── thanh_phan/         dùng lại nhiều trang: khung (thanh trên, CSS), chung (định dạng, bộ nhớ đệm), bang_gia,
│                               bieu_do, radar, ho_so_ma, nhan_dinh (nhận định, chân dung mã), phieu,
│                               dang_nhap_neo,
│                               tu_dong (mở trang là tự chạy nền tai_lich_su / thu_thap khi cần)
│
└── (tự sinh, không nộp) data/  data_mau/  logs/  bao_cao_chat_luong/  bao_cao_kiem_chung/  ket_qua_kiem_thu/  .env
```

## 3. Ai gọi ai (phụ thuộc một chiều, đã kiểm bằng phân tích import)

```mermaid
flowchart TD
    GD[giao_dien: trang → thanh_phan] --> PT[phan_tich]
    GD --> NK[nhat_ky]
    PT --> DL[du_lieu]
    PT --> LU[luat]
    NK --> PT
    TT[thu_thap] --> KN[ket_noi: neo, ssi]
    TT --> DL
    DL --> LU
    CC[cong_cu/*] --> TT & PT & KN
```

Bên trong `phan_tich`: `lenh` và `mo_phong` dùng `thi_truong` (mức bình thường, chỉ số); `huan_luyen` đọc kết quả của
`lenh`; `kiem_chung` kiểm tra tất cả. Quy tắc: `phan_tich` không gọi API; `giao_dien` không chứa công thức, chỉ gọi
`phan_tich`. Ngoại lệ có chủ đích: `kiem_chung` K10 đọc bộ chặn đường dẫn của `ket_noi` để chứng minh chặn được.

## 4. Vòng đời một lệnh ảo

0. Sàn mô phỏng: `san_ao.mo_san` tạo lần mô phỏng (vốn ảo, phí, ngưỡng) → `san_lam_viec` chạy đồng hồ sàn ảo.
1. `san_lam_viec._form` → `YDinh` (mã, chiều, KL, loại, giá); `danh_muc.kiem_tra` thêm L09/L10 theo tài khoản ảo.
2. `phieu.lap_phieu` → luật (`luat.hose.kiem_tra_lenh`) + 6 trục (`chi_so`, `moc`, `du_bao`) + ước tính (`khop.uoc_tinh_chu_dong`, C1).
3. Bấm **Đặt lệnh ảo** → `lenh_ao.dat_lenh` → `nhat_ky.store` (bảng `phieu`, `lenh`).
4. Mỗi nhịp giao diện → `lenh_ao.cap_nhat` tính lại lệnh từ đầu trên dữ liệu đến `bay_gio` bằng `khop.chay`.
5. Lệnh kết thúc → `chi_phi.shortfall` (TT và LQ), VWAP → ghi `lenh`; `nhat_ky.tinh_lai_vong` ghép trọn vòng.
6. Kết thúc → `san_ao.ket_thuc` (đóng lệnh còn chờ) → trang Xem lại: `tien_trien.tong_ket_buoi`.
7. Trang Sàn mô phỏng: `tien_trien.tong_hop` + `tien_trien.tien_trien`; Hồ sơ: `tien_trien.khau_vi`.

---

[← 1 Đề tài](1_de_tai.md) · [🧭 Bản đồ tài liệu](../README.md#-bản-đồ-tài-liệu) · [3 Phương pháp →](3_phuong_phap.md)
