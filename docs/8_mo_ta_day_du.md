# 8. Mô tả đầy đủ OrderTempo

> Bản mô tả chi tiết (trước đây là README). Bản tóm tắt nằm ở `README.md`; kết quả chạy thật ở `docs/7_ket_qua_kiem_thu.md`.

*Master the Rhythm of Execution.*

![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.13-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.66-FF4B4B?logo=streamlit&logoColor=white)
![Data](https://img.shields.io/badge/D%E1%BB%AF%20li%E1%BB%87u-NEO%20API%20%C2%B7%20SSI%20FastConnect-0A7E8C)
![Market](https://img.shields.io/badge/S%C3%A0n-HOSE-1F6FEB)
![Orders](https://img.shields.io/badge/L%E1%BB%87nh-100%25%20%E1%BA%A3o%2C%20kh%C3%B4ng%20ti%E1%BB%81n%20th%E1%BA%ADt-2EA043)
![Tests](https://img.shields.io/badge/Ki%E1%BB%83m%20th%E1%BB%AD-174%20passed-2EA043)
![Deploy](https://img.shields.io/badge/Deploy-Streamlit%20Cloud-FF4B4B)

**🌐 Dùng ngay trên web:** <https://ordertempo-rzjnkrc8bt4hzcrmltihha.streamlit.app/>

| Thông tin đồ án | |
|---|---|
| **Người thực hiện** | Nguyễn Anh Duy |
| **Giáo viên hướng dẫn** | ThS. Ngô Phú Thanh — Khoa Tài Chính – Ngân Hàng |
| **Học phần** | Gói phần mềm ứng dụng cho tài chính 1 (UEL) |
| **Đề tài** | Thử thách đổi mới công nghệ tài chính với NEO API |

---

## Mục lục

1. [Tổng quan hệ thống](#-tổng-quan-hệ-thống)
2. [Mục tiêu](#-mục-tiêu)
3. [Tính năng nổi bật](#-tính-năng-nổi-bật)
4. [Luồng hoạt động](#-luồng-hoạt-động)
5. [Kiến trúc dự án](#️-kiến-trúc-dự-án)
6. [Cấu trúc thư mục](#-cấu-trúc-thư-mục)
7. [Cấu trúc dữ liệu](#️-cấu-trúc-dữ-liệu)
8. [Bắt đầu sử dụng](#-bắt-đầu-sử-dụng)
9. [Hướng dẫn sử dụng](#-hướng-dẫn-sử-dụng)
10. [Đặc tả kỹ thuật](#-đặc-tả-kỹ-thuật)
11. [Kiểm chứng và kiểm thử](#-kiểm-chứng-và-kiểm-thử)
12. [Bản chạy trên web](#️-bản-chạy-trên-web)
13. [An toàn và bảo mật](#-an-toàn-và-bảo-mật)
14. [Giới hạn](#️-giới-hạn)
15. [Tài liệu chi tiết](#-tài-liệu-chi-tiết)
16. [Tuyên bố miễn trừ trách nhiệm](#️-tuyên-bố-miễn-trừ-trách-nhiệm)

---

## 📌 Tổng Quan Hệ Thống

Kết quả đầu tư của nhà đầu tư cá nhân phụ thuộc vào hai quyết định: **mua/bán mã nào** và **đặt lệnh thế nào**.
Phần thứ hai thường bị bỏ qua nhưng tốn tiền thật: mua đuổi bằng lệnh thị trường khi sổ lệnh mỏng, dồn hết vốn một
lần, gồng lỗ, chốt lời non. Khoản mất đó không hiện trên sao kê, nên người đặt lệnh không thấy.

**OrderTempo** là nền tảng mô phỏng giao dịch và phân tích **chất lượng thực thi lệnh** trên sàn HOSE, dùng dữ liệu
thị trường thật từ **NEO API (VPBankS)** và **SSI FastConnect**:

- **Kiểm tra trước khi đặt:** phiếu kiểm tra 6 trục cho biết đặt lệnh này *lúc này* có bất lợi hơn bình thường của
  chính mã hay không.
- **Tập trên sàn ảo:** đặt lệnh ảo trên sổ lệnh thật của các phiên đã ghi, hoặc trên mọi phiên trong một năm dựng lại
  từ nến 1 phút; máy khớp lệnh theo đúng luật HOSE.
- **Đo chi phí thực hiện:** mỗi lệnh được tách thành chậm trễ, trượt giá khi khớp, phần lỡ không khớp, phí và thuế.
- **Luyện kỷ luật:** lệnh điều kiện (dừng lỗ, chốt lời, OCO, trailing stop), điểm kỷ luật thoát lệnh, nhận xét thói
  quen có bằng chứng.

> Hệ thống đánh giá **cách đặt lệnh**, không chấm việc chọn mã, không dự báo giá, không đưa khuyến nghị mua bán.
> Mọi lệnh đều là **lệnh ảo**: không gửi đến sàn, không dùng tiền thật.

---

## 🎯 Mục Tiêu

| Mục tiêu | Cách hệ thống đáp ứng |
|---|---|
| Biến chi phí vô hình thành con số đo được | Implementation shortfall 4 thành phần cho từng lệnh, VWAP khoảng, so với 4 cách đặt khác |
| Cho người mới nơi tập không mất tiền | Sàn mô phỏng nhiều phiên, T+2, danh mục và tiền ảo mang sang phiên sau |
| Rèn kỷ luật thoát lệnh | Lệnh điều kiện trên sàn ảo, điểm kỷ luật 6 tiêu chí cho từng vị thế |
| Chỉ ra thói quen làm mất tiền | Nhận xét có bằng chứng (đuổi giá, bỏ qua cảnh báo, chọn giờ kém...), radar khẩu vị rủi ro |
| Đáp ứng 4 điều kiện của đề bài | API là cốt lõi · logic tài chính có căn cứ · chạy được hằng ngày · có kiểm chứng |

---

## ✨ Tính Năng Nổi Bật

| | Tính năng | Mô tả |
|---|---|---|
| 📊 | **Bảng giá điện tử** | VN-Index, VN30 trong phiên; bảng giá 3 bước giá hai bên kiểu công ty chứng khoán; dải *Xu hướng* dòng tiền; hộp chi tiết mã 9 thẻ |
| 🧭 | **Phiếu kiểm tra 6 trục** | Chi phí chênh lệch · độ mỏng sổ lệnh · độ mạnh tay · biến động · sát trần/sàn · thời điểm; xếp hạng phân vị so với lịch sử chính mã |
| 🏦 | **Sàn mô phỏng** | Tua 1×–5×, nhiều phiên nối tiếp, T+2, lệnh LO/ATO/ATC/MTL, lệnh điều kiện; lệnh còn chờ vẫn khớp tới hết phiên như sàn thật |
| 💸 | **Chi phí thực hiện** | Perold (1988): chậm trễ + khớp lệnh + cơ hội + phí/thuế; VWAP khoảng; phần do VN30 biến động chung (β) |
| 🧠 | **Huấn luyện viên** | Tổng kết từng lần tập, radar thói quen, "Bạn đã thay đổi thế nào", đề xuất cụ thể |
| 🔎 | **Thị trường chuyên sâu** | Toàn cảnh HOSE, bản đồ nhiệt theo ngành, khung giờ thanh khoản, *Xem nhanh* phát lại cả phiên trong 30 giây, nhận định thị trường 6 khía cạnh |
| 🔐 | **Két nhật ký mã hóa** | Nhật ký luyện tập của từng tài khoản NEO được mã hóa riêng, đăng nhập ở máy nào cũng có, người khác không đọc được |
| ☁️ | **Chạy trên web** | Tự mở gói dữ liệu đã ghi khi khởi động, tự ghi phiên mới trong giờ giao dịch, tự lưu lên GitHub |

---

## 🔄 Luồng Hoạt Động

### Luồng dữ liệu

```mermaid
flowchart LR
    NEO[(NEO API<br/>VPBankS)] -->|chỉ GET + WebSocket| TT
    SSIt[(SSI FastConnect<br/>luồng trực tiếp)] -->|khi không có NEO| TT
    TT[thu_thap.py<br/>08:55–15:05] -->|sổ lệnh từng giây| D[(data/YYYY-MM-DD.sqlite)]
    SSI[(SSI FastConnect<br/>/api/v3/data)] -->|chỉ GET| LS[cong_cu/tai_lich_su.py]
    LS --> H[(data/ssi_lich_su.sqlite<br/>1 năm nến, tổng hợp ngày)]
    D --> PT[cong_cu/phan_tich.py<br/>tổng hợp · mô hình · kiểm chứng]
    H --> PT
    PT --> TH[(data/tong_hop.sqlite<br/>data/mo_hinh/)]
    D --> APP[app.py<br/>giao diện]
    H --> APP
    TH --> APP
    APP --> NK[(Nhật ký lệnh ảo<br/>theo tài khoản)]
```

- Mỗi tệp dữ liệu chỉ có **một** tiến trình ghi. Giao diện đọc dữ liệu thị trường ở chế độ chỉ đọc.
- Giao diện và phần phân tích **không gọi API nào**, nên chạy được cả khi không có tài khoản (dữ liệu mẫu).

### Một vòng luyện tập

```mermaid
flowchart LR
    A[Mở sàn mô phỏng<br/>chọn phiên, vốn ảo] --> B[Chọn mã, nhập lệnh]
    B --> C{Phiếu kiểm tra<br/>6 trục}
    C -->|đặt lệnh ảo| D[Máy khớp lệnh<br/>theo sổ lệnh thật]
    D --> E[Chi phí thực hiện<br/>từng lệnh]
    E --> F[Kết thúc / sang phiên kế]
    F --> G[Xem lại: radar,<br/>nhận xét, kỷ luật thoát lệnh]
    G --> A
```

---

## 🏗️ Kiến Trúc Dự Án

Mã nguồn chia thành **5 lớp**, lớp trên chỉ gọi lớp dưới (đã kiểm bằng phân tích import):

```mermaid
flowchart TD
    GD[5 · giao_dien<br/>trang + thành phần] --> PT[4 · phan_tich<br/>thị trường · lệnh · mô phỏng · huấn luyện · kiểm chứng]
    GD --> NK[nhat_ky]
    PT --> DL[3 · du_lieu<br/>lưu trữ, gói dữ liệu, két]
    PT --> LU[luat HOSE]
    TT[2 · thu_thap] --> KN[1 · ket_noi<br/>NEO · SSI, chỉ đọc]
    TT --> DL
    DL --> LU
```

| Lớp | Thư mục | Trách nhiệm |
|---|---|---|
| 1 · Kết nối | `src/ket_noi/` | Client NEO (đăng nhập, REST chỉ GET, WebSocket Avro) và SSI (REST `/api/v3/data`, luồng trực tiếp); chặn mọi đường đặt lệnh |
| 2 · Thu thập | `src/thu_thap/` | Bộ ghi trong phiên (NEO, tự chuyển SSI), tải lịch sử SSI, lịch giờ, nhịp tim chống chạy trùng |
| 3 · Lưu trữ | `src/du_lieu/` | Tệp ngày, kho lịch sử SSI, dựng phiên từ nến 1 phút, gói dữ liệu đã ghi, két nhật ký mã hóa |
| 4 · Phân tích | `src/phan_tich/` | Chỉ số vi cấu trúc, mức bình thường, máy khớp, chi phí, phiếu kiểm tra, sàn mô phỏng, huấn luyện viên, mô hình dự báo, kiểm chứng |
| 5 · Giao diện | `src/giao_dien/` | 8 trang Streamlit và các thành phần dùng chung; không chứa công thức |

**Công nghệ:** Python · Streamlit 1.66 · pandas · NumPy · SciPy · scikit-learn · Plotly · SQLite · httpx/websockets ·
fastavro · cryptography (Fernet).

---

## 📂 Cấu Trúc Thư Mục

```
OrderTempo/
├── app.py                     Giao diện Streamlit (8 trang)
├── thu_thap.py                Bộ ghi dữ liệu trong phiên; hết phiên tự cập nhật lịch sử, phân tích, lưu GitHub
├── requirements.txt           Thư viện cần cài
├── .env.example               Mẫu cấu hình khi chạy trên máy (sao chép thành .env)
├── .streamlit/                config.toml + mẫu Secrets cho bản chạy trên web
├── config/                    thong_so.json (mọi tham số) · luat_hose.json (luật sàn) · ngay_nghi.json
├── cong_cu/                   Công cụ chạy tay: py cong_cu/<tên>.py
│   ├── tai_lich_su.py           tải/cập nhật 1 năm lịch sử SSI
│   ├── phan_tich.py             tổng hợp phiên, huấn luyện mô hình, kiểm chứng, sinh dữ liệu mẫu
│   ├── goi_du_lieu.py           đóng / mở gói dữ liệu đã ghi, lưu phiên mới lên GitHub
│   ├── kiem_tra_neo.py          kiểm tra NEO API (đăng nhập, REST, WebSocket)
│   ├── kiem_tra_ssi.py          kiểm tra SSI FastConnect
│   └── kiem_tra_websocket.py    chẩn đoán WebSocket NEO
├── windows/                   Nhấp đúp: cai_dat.bat, mo_giao_dien.bat, mo_giao_dien_mau.bat, lịch tự động
├── du_lieu_goc/               Gói dữ liệu đã ghi (nén xz): các phiên sổ lệnh thật, lịch sử SSI, tổng hợp, mô hình
├── docs/                      Tài liệu chi tiết, đọc theo số thứ tự
├── tests/                     174 kiểm thử tự động, máy chủ NEO/SSI giả
└── src/
    ├── cau_hinh.py            Đường dẫn và đọc cấu hình
    ├── ket_noi/               Lớp 1: neo/ (auth, rest, stream), ssi/ (rest, stream)
    ├── thu_thap/              Lớp 2: collector, thu_ssi, tai_lich_su, schedule, khoa
    ├── du_lieu/               Lớp 3: store, reader, lich_su, phien_ssi, goi_du_lieu, ket_nhat_ky, quality
    ├── luat/hose.py           Luật HOSE: phiên, bước giá, lô, biên độ, loại lệnh, T+2
    ├── phan_tich/             Lớp 4
    │   ├── thi_truong/          chỉ số, mức bình thường, tổng hợp, so ngang, nhận định, dự báo
    │   ├── lenh/                máy khớp, chi phí, phiếu kiểm tra, lệnh ảo, lệnh điều kiện
    │   ├── mo_phong/            đồng hồ sàn ảo, sàn ảo, danh mục, rủi ro
    │   ├── huan_luyen/          nhận xét thói quen, tiến triển, khẩu vị rủi ro
    │   └── kiem_chung.py        K1–K12 + P1
    ├── nhat_ky/store.py       Nhật ký lệnh ảo, buổi tập, trọn vòng
    └── giao_dien/             Lớp 5: trang/ (mỗi tệp một trang), thanh_phan/ (dùng chung)
```

Thư mục tự sinh khi chạy, không đưa lên kho: `data/`, `data_mau/`, `logs/`, `bao_cao_*`, `.env`.

---

## 🗄️ Cấu Trúc Dữ Liệu

Mọi dữ liệu lưu bằng SQLite, dấu thời gian theo giờ Việt Nam (`Asia/Ho_Chi_Minh`, UTC+7): cột `ts` dạng ISO 8601 có
`+07:00`, cột `ts_ms` là mili-giây Unix. Mỗi tệp chỉ có một tiến trình ghi.

| Tệp | Ghi bởi | Bảng chính | Nội dung |
|---|---|---|---|
| `data/YYYY-MM-DD.sqlite` | `thu_thap.py` | `quote`, `trade`, `idx`, `static`, `session`, `raw`, `event`, `meta` | Một phiên ghi trực tiếp: ảnh chụp giá và sổ lệnh 3 bước giá từng mã, khớp lệnh có chiều chủ động, chỉ số, tham chiếu/trần/sàn, trạng thái phiên, bản ghi gốc của API, sự kiện bộ ghi |
| `data/ssi_lich_su.sqlite` | `cong_cu/tai_lich_su.py` | `nen_phut`, `nen_ngay`, `ngay_ma`, `ngay_chi_so`, `tran_san`, `su_kien`, `dm_ma` | Lịch sử 1 năm: nến 1 phút và nến ngày, tổng hợp ngày từng mã và chỉ số (khối ngoại, tự doanh, thỏa thuận), trần/sàn, sự kiện quyền, danh mục và ngành |
| `data/tong_hop.sqlite` | `cong_cu/phan_tich.py` | `phien`, `phut`, `khung`, `ngay_ma`, `mau_c1`, `mo_hinh`, `kiem_chung` | Chất lượng từng phiên, chỉ số vi cấu trúc theo phút và khung 30 phút, mẫu huấn luyện, sổ đăng ký mô hình, kết quả kiểm chứng |
| `data/mo_hinh/` | `cong_cu/phan_tich.py` | — | Mô hình đã huấn luyện và thẻ mô tả |
| `data/ssi_phien/` | giao diện | như tệp phiên | Phiên dựng lại từ nến 1 phút cho các ngày không ghi trực tiếp (sổ lệnh ước tính, `meta.nguon = ssi_phut`) |
| `data/nguoi_dung/<mã>/nhat_ky.sqlite` | giao diện | `phieu`, `lenh`, `khop`, `buoi_tap`, `vong`, `lenh_dk`, `ke_hoach`, `cai_dat` | Nhật ký luyện tập của một tài khoản: phiếu kiểm tra, lệnh ảo, khớp mô phỏng, lần tập, trọn vòng mua–bán, lệnh điều kiện |

Trường chính của bảng `quote` (một dòng là một ảnh chụp một mã):

| Nhóm | Trường |
|---|---|
| Thời gian, nguồn | `ts`, `ts_ms`, `symbol`, `session`, `src`: `ws` (WebSocket NEO), `rest_vn30`/`rest_hose` (REST NEO), `ssi_vn30`/`ssi_hose` (luồng SSI) |
| Sổ lệnh 3 bước giá | `bid_price1..3`, `bid_vol1..3`, `ask_price1..3`, `ask_vol1..3`, `total_bid_qtty`, `total_ask_qtty` |
| Khớp lệnh | `last_price`, `last_vol`, `total_vol`, `total_val`, `avg_price`, `open_price`, `high_price`, `low_price` |
| Khối ngoại | `f_buy_vol`, `f_sell_vol`, `f_buy_val`, `f_sell_val`, `f_net_val`, `f_remain` |
| Chất lượng | `avg_check` (giá bình quân nhất quán với lũy kế khớp), `partial` (tin chỉ gửi phần thay đổi, đã ghép với ảnh chụp trước) |

Quy trình làm sạch (chuẩn hóa kiểu số, bỏ bản ghi trùng, đánh dấu thiếu trường, phát hiện mất kết nối và dữ liệu đến
muộn, đối chiếu với tổng hợp ngày SSI) và báo cáo chất lượng từng phiên: [docs/3_phuong_phap.md](3_phuong_phap.md),
trang *Dữ liệu & kiểm chứng*.

---

## 🚀 Bắt Đầu Sử Dụng

### Cách 1 · Mở nhanh trên web (không cần cài gì)

1. Mở <https://ordertempo-rzjnkrc8bt4hzcrmltihha.streamlit.app/>.
2. Nếu thấy màn hình *"Yes, get this app back up!"*: ứng dụng đang ngủ, bấm nút đó rồi chờ khoảng 1 phút.
   Lần khởi động đầu, trang hiện *"Đang chuẩn bị dữ liệu thị trường"* kèm thanh tiến độ, xong tự mở bảng giá.
3. Trang chủ và Giới thiệu xem được ngay. Các mục khác: bấm **Tiếp tục với tư cách khách** (không cần tài khoản),
   hoặc đăng nhập bằng tài khoản NEO API của VPBankS để nhật ký luyện tập được lưu lâu dài.

### Cách 2 · Chạy trên máy (localhost)

**Yêu cầu:** Windows 10/11 (hoặc macOS/Linux), Python 3.11 trở lên (khuyến nghị 3.13), có mạng.
Tài khoản NEO API và khóa SSI FastConnect là tùy chọn; không có thì dùng dữ liệu giả lập.

**Bước 1 · Lấy mã nguồn**

```powershell
git clone https://github.com/DuyNguyenK24/OrderTempo.git
cd OrderTempo
```

Kho đang ở chế độ riêng tư: cần được chủ kho mời vào (GitHub → *Settings → Collaborators*) mới tải được.

**Bước 2 · Cài thư viện** (hoặc nhấp đúp `windows\cai_dat.bat`, tự làm cả bước 2 và 3)

```powershell
py -m pip install -r requirements.txt
```

**Bước 3 · Tạo tệp cấu hình**

```powershell
copy .env.example .env
notepad .env
```

Điền những gì bạn có (để trống phần không có):

| Biến | Dùng để | Lấy ở đâu |
|---|---|---|
| `NEO_USERNAME`, `NEO_PASSWORD` | Ghi sổ lệnh thật từ NEO (máy phải có IP đã đăng ký với VPBankS) | Tài khoản NEO API VPBankS |
| `SSI_API_KEY`, `SSI_API_SECRET` | Lịch sử 1 năm, tổng hợp ngày, luồng trực tiếp dự phòng | SSI iBoard → Quản lý API (**không** cần Private Key) |
| `GITHUB_TOKEN`, `NHAT_KY_KHOA` | Tùy chọn: lưu phiên mới và két nhật ký lên GitHub | Xem mục [Bản chạy trên web](#️-bản-chạy-trên-web) |

**Bước 4 · Xem thử ngay bằng dữ liệu giả lập** (không cần tài khoản nào)

```powershell
windows\mo_giao_dien_mau.bat
```

Lần đầu sinh 10 ngày dữ liệu giả lập vào `data_mau/` (5–9 phút) rồi mở giao diện. Mọi màn hình gắn nhãn đỏ
**DỮ LIỆU GIẢ LẬP**; dữ liệu này không bao giờ trộn vào `data/`.

**Bước 5 · Dùng dữ liệu thật**

```powershell
py cong_cu/kiem_tra_ssi.py        # kiểm tra khóa SSI
py cong_cu/tai_lich_su.py         # tải 1 năm lịch sử SSI (lần đầu 5–8 phút, các lần sau chỉ phần thiếu)
py cong_cu/kiem_tra_neo.py        # có tài khoản NEO: kiểm tra đăng nhập, REST, WebSocket
py cong_cu/goi_du_lieu.py --mo    # tùy chọn: mở gói dữ liệu đã ghi (các phiên sổ lệnh thật) vào data/
```

**Bước 6 · Mở giao diện**

```powershell
py -m streamlit run app.py        # hoặc nhấp đúp windows\mo_giao_dien.bat
```

Trình duyệt mở <http://localhost:8501>. Mở trang trong giờ giao dịch là hệ thống tự bật bộ ghi phiên, tự tải phần
lịch sử còn thiếu; không cần chạy thêm gì.

**Bước 7 · Tự ghi phiên mỗi ngày** (tùy chọn, Windows)

```powershell
powershell -ExecutionPolicy Bypass -File .\windows\cai_lich_tu_dong.ps1   # chạy thu_thap.py 08:45 thứ Hai–thứ Sáu
powershell -ExecutionPolicy Bypass -File .\windows\go_lich_tu_dong.ps1    # gỡ lịch
```

Chạy tay: `py thu_thap.py` (chờ đến 08:55) hoặc chạy thử 5 phút: `py thu_thap.py --chay-ngay --toi-da-phut 5`.

**Các lệnh phân tích thường dùng**

```powershell
py cong_cu/phan_tich.py --cap-nhat      # tổng hợp các phiên mới ghi
py cong_cu/phan_tich.py --huan-luyen    # huấn luyện và đánh giá ngoài mẫu các mô hình (cần ≥ 8 phiên đạt)
py cong_cu/phan_tich.py --kiem-chung    # chạy K1–K12 + P1, báo cáo vào bao_cao_kiem_chung/
py cong_cu/tai_lich_su.py --xem         # xem độ phủ lịch sử đã có
py -m pytest                            # chạy toàn bộ kiểm thử tự động
```

---

## 📖 Hướng Dẫn Sử Dụng

| Trang | Dùng để |
|---|---|
| **Giới thiệu** | Sản phẩm làm gì, một vòng luyện tập, cách đo chi phí, nguồn dữ liệu, cam kết an toàn |
| **Trang chủ** | Chỉ số VN-Index/VN30, bảng chỉ số, khối ngoại, dải xu hướng, bảng giá 3 bước giá (VN30 · Toàn HOSE · Danh mục của tôi); bấm mã để mở hộp chi tiết |
| **Sàn mô phỏng** | Mở sàn (phiên đã qua hoặc thời điểm hiện tại, vốn ảo, danh mục ban đầu, điều chỉnh phí/kịch bản khớp); đặt lệnh, lệnh điều kiện, tua giờ, sang phiên kế tiếp; nhật ký huấn luyện |
| **Xem lại** | Từng lần mô phỏng: lệnh trên biểu đồ, chi phí từng lệnh, radar, nhận xét, điểm kỷ luật thoát lệnh |
| **Thị trường chuyên sâu** | Toàn cảnh, xem nhanh cả phiên, xu hướng dòng tiền, vi cấu trúc, khung giờ thanh khoản, chỉ số, lịch sử 1 năm |
| **Hồ sơ của tôi** | Khẩu vị rủi ro khi đặt lệnh, điều chỉnh mặc định, xuất/xóa nhật ký, đăng xuất |
| **Dữ liệu & kiểm chứng** | Nguồn dữ liệu, sơ đồ hoạt động, phiên dữ liệu, cách tính, máy khớp lệnh, kết quả kiểm chứng, mô hình, hạn chế |
| **Đăng nhập** | Tài khoản NEO VPBankS (mật khẩu không bao giờ hiện, không lưu) hoặc khách |

**Một buổi tập điển hình:** Sàn mô phỏng → *Mở sàn mô phỏng* → chọn phiên và vốn ảo → *Vào sàn* → chọn mã trên
bảng giá → nhập lệnh, đọc phiếu kiểm tra → *Đặt mua/Đặt bán* → đặt dừng lỗ/chốt lời cho vị thế → *Sang phiên kế tiếp*
hoặc *Kết thúc mô phỏng* → đọc phần Xem lại và nhận xét.

---

## 🧮 Đặc Tả Kỹ Thuật

### Dữ liệu

| Nguồn | Lấy gì | Ghi vào |
|---|---|---|
| NEO API (WebSocket + REST, chỉ đọc) | Sổ lệnh 3 bước giá, khớp lệnh, chỉ số, trạng thái phiên, khối ngoại trong phiên | `data/YYYY-MM-DD.sqlite` |
| SSI FastConnect (luồng trực tiếp) | Như trên khi không có NEO; khớp lệnh có chiều chủ động | `data/YYYY-MM-DD.sqlite` |
| SSI FastConnect (REST) | Nến 1 phút và nến ngày 1 năm, tổng hợp ngày từng mã và chỉ số, trần/sàn, sự kiện quyền, danh mục ngành | `data/ssi_lich_su.sqlite` |

Phiên không có bộ ghi được **dựng lại từ nến 1 phút SSI**: giá và khối lượng là thật, sổ lệnh 3 bước giá là ước
tính; chỉ sổ lệnh được ước tính, mọi số liệu còn lại đều lấy từ API.

### Phiếu kiểm tra 6 trục

Mỗi chỉ số được xếp hạng phân vị 0–100 so với ba mốc: **M1** lịch sử chính mã cùng khung 30 phút (10 phiên đạt gần
nhất), **M2** các phút đã qua hôm nay, **M3** các mã khác cùng lúc. Dưới 75 xanh, 75–90 vàng, từ 90 đỏ.

| Trục | Đo gì |
|---|---|
| R1 · Chi phí chênh lệch | Spread hiện tại so với bình thường của chính mã |
| R2 · Độ mỏng sổ lệnh | Độ sâu 3 bước giá và tỷ lệ khối lượng lệnh / độ sâu |
| R3 · Độ mạnh tay | Số bước giá lệnh phải "ăn" để khớp ngay |
| R4 · Biến động hiện tại | Biến động 5 phút gần nhất |
| R5 · Sát trần/sàn | Khoảng cách tới giá trần/sàn |
| R6 · Thời điểm | Phiên không hủy được, sát giờ nghỉ, khung giờ thanh khoản kém |

### Máy khớp lệnh ảo

Khớp trên sổ lệnh tại từng thời điểm theo luật HOSE (bước giá, lô 100, biên độ, ATO/LO/ATC/MTL theo phiên); lệnh chờ
xếp hàng ở giá của mình, khớp một phần, hủy, hết hạn. Lệnh điều kiện: dừng lỗ, chốt lời, OCO, stop limit, trailing
stop. Mỗi lệnh chạy song song hai kịch bản khớp: thận trọng (số dùng để chấm) và lạc quan (cận trên); độ trễ hiệu lực
lệnh chỉnh được.

### Chi phí thực hiện

Implementation shortfall (Perold, 1988) so với **giá quyết định** $P_d$ (giá giữa lúc chốt ý định lệnh), $s$ là
chiều lệnh (+1 mua, −1 bán), $q_i$ và $p_i$ là khối lượng và giá từng lần khớp, $X$ là khối lượng đặt:

- Chậm trễ $= s \sum q_i (P_a - P_d)$
- Khớp lệnh $= s \sum q_i (p_i - P_a)$
- Cơ hội $= s (X - \sum q_i)(P_e - P_d)$
- Cộng phí giao dịch và thuế bán

Kèm VWAP khoảng (Berkowitz, Logue & Noser, 1988) và phần do VN30 biến động chung $\beta \cdot \Delta VN30$
(β điều chỉnh Blume, 1971).

### Mô hình dự báo điều kiện thực hiện

**B2** khung giờ thanh khoản · **C1** xác suất khớp lệnh chờ (hồi quy logistic có phạt L2) · **C2** chi phí của 4 cách
đặt lệnh. Chia theo thời gian 70% huấn luyện / 30% kiểm tra ngoài mẫu; mô hình chỉ được dùng khi thắng mốc đơn giản.

Mọi tham số nằm trong `config/thong_so.json`; mỗi kết quả ghi kèm mã băm cấu hình đã dùng.

---

## ✅ Kiểm Chứng Và Kiểm Thử

| Mã | Kiểm tra | Tiêu chí |
|---|---|---|
| K1 | Luật giao dịch HOSE | Bước giá, lô, biên độ, loại lệnh đúng quy định; mọi giá trong dữ liệu đúng bước giá |
| K2 | Máy khớp lệnh | Kịch bản dựng tay đúng; bất biến đúng trên lệnh ngẫu nhiên |
| K3 | Chi phí cộng đúng | Bốn thành phần cộng bằng tổng ở mọi lệnh |
| K4 | VWAP | Trùng giá bình quân của sàn (lệch ≤ 1 bước giá) |
| K5 | Chất lượng phiên | Đủ phiên đạt chuẩn để làm mức bình thường |
| K6 | Chiều giao dịch | Chiều chủ động ổn định khi lấy dữ liệu thưa hơn |
| K7 | Độ nhạy | Kết luận không đổi chiều khi tham số thay đổi trong khoảng hợp lý |
| K8 | Tái lập | Chạy lại hai lần ra kết quả giống hệt |
| K9 | Không nhìn trước | Phiếu kiểm tra giống hệt khi cắt bỏ dữ liệu sau thời điểm đặt |
| K10 | An toàn | Mọi đường đặt lệnh thật bị chặn; không có mật khẩu, khóa, token, IP trong mã và báo cáo |
| K11 | Đối chiếu NEO ↔ SSI | Khối lượng cả ngày lệch ≤ 0,5%, mở/cao/thấp trùng ở ≥ 95% mã-ngày (chỉ các phiên ghi tới hết phiên; phiên dừng giữa chừng được liệt kê riêng) |
| K12 | Chiều chủ động hai nguồn | Lee–Ready trên sổ lệnh NEO so với nhãn của luồng khớp lệnh SSI |
| P1 | Phiếu báo trước chi phí | Lệnh đặt khi trục đỏ tốn hơn (Mann–Whitney một phía, ngoài mẫu) |

**Kiểm thử tự động:** 174 bài (`py -m pytest`), dùng máy chủ NEO giả (`tests/fake_neo.py`) và SSI giả
(`tests/fake_ssi.py`), không gọi API thật.

Các bài K1–K12, P1 **chạy một lần trên toàn bộ dữ liệu đã ghi** (`py cong_cu/phan_tich.py --kiem-chung`), không
chạy lại mỗi ngày: kết quả đóng gói trong `du_lieu_goc/tong_hop.sqlite.xz` và hiện ở trang *Dữ liệu & kiểm chứng*.

---

## ☁️ Bản Chạy Trên Web

Ứng dụng được deploy trên **Streamlit Community Cloud** từ kho này (tệp chính `app.py`, Python 3.13).

- **Secrets** (mục *Settings → Secrets* của ứng dụng, mẫu ở [.streamlit/secrets.toml.example](../.streamlit/secrets.toml.example)):
  `SSI_API_KEY`, `SSI_API_SECRET`; tùy chọn `GITHUB_TOKEN` (khóa chỉ có quyền *Contents: Read and write* trên kho này)
  và `NHAT_KY_KHOA` (chuỗi ngẫu nhiên, tạo bằng `py -c "import secrets; print(secrets.token_urlsafe(32))"`).
- **NEO API** chỉ trả dữ liệu cho IP đã đăng ký với VPBankS, nên trên máy chủ web bộ ghi tự dùng luồng trực tiếp SSI.
  Đăng nhập bằng tài khoản NEO vẫn hoạt động.
- **Gói dữ liệu đã ghi** ([du_lieu_goc/](../du_lieu_goc/)): máy chủ web khởi động với ổ đĩa trống, nên mỗi lần khởi động
  ứng dụng tự giải nén gói này (khoảng 1 phút) rồi chỉ tải thêm từ SSI các phiên mới hơn.
- **Tự ghi, tự lưu phiên mới:** có người mở trang trong giờ giao dịch thì máy chủ tự bật bộ ghi; 15:05 bộ ghi dừng và
  lưu phiên vào `du_lieu_goc/` trên GitHub (cần `GITHUB_TOKEN`).
- **Két nhật ký:** nhật ký của mỗi tài khoản NEO được mã hóa riêng và lưu ở nhánh `ket-nhat-ky`
  ([src/du_lieu/ket_nhat_ky.py](../src/du_lieu/ket_nhat_ky.py)). Tài khoản khách không có két.

---

## 🔐 An Toàn Và Bảo Mật

- **Không có đường đặt lệnh thật:** client NEO chỉ có GET và chặn đường đặt/sửa/hủy lệnh; client SSI chỉ gọi
  `/api/v3/data/*`, đăng nhập không OTP (token không có quyền giao dịch), không đọc Private Key. Kiểm chứng K10 tự
  kiểm tra điều này.
- **Không lưu thông tin tài khoản:** mật khẩu không bao giờ hiện trên màn hình, chỉ dùng để xác thực với máy chủ
  VPBankS rồi bỏ; token chỉ nằm trong bộ nhớ; log tự che token, khóa, địa chỉ IP.
- **Khóa và mật khẩu** chỉ nằm trong `.env` (trên máy) hoặc Secrets (trên web), không bao giờ đưa lên kho.
- **Két nhật ký:** tên két và khóa mã hóa suy ra từ chìa bí mật + mã băm tài khoản (HMAC-SHA256), nội dung mã hóa
  Fernet (AES-128-CBC + HMAC). Nhìn tên tệp không đoán được tài khoản; không có chìa thì không đọc được; ứng dụng chỉ
  mở két của tài khoản vừa đăng nhập thành công.
- **Gói dữ liệu** chỉ chứa dữ liệu thị trường; không có nhật ký luyện tập, tài khoản, mật khẩu hay khóa.

---

## ⚠️ Giới Hạn

- Sổ lệnh chỉ có 3 bước giá và ảnh chụp theo thời gian, không phải từng lệnh trong sổ; không mô phỏng tác động của
  lệnh lớn lên thị trường.
- Phiên dựng từ nến 1 phút: sổ lệnh là ước tính, thứ tự giá trong một phút theo quy ước; chấm chi phí trên các phiên
  này kém tin cậy hơn phiên có sổ lệnh thật.
- Kết quả trên lệnh ảo không chứng minh hiệu quả trên lệnh thật.
- Bản chạy trên web: phiên chỉ được ghi khi có người mở trang trong giờ giao dịch; máy chủ miễn phí có tài nguyên giới
  hạn nên thao tác có thể chậm hơn khi chạy trên máy.

---

## 📚 Tài Liệu Chi Tiết

1. [Đề tài](1_de_tai.md): vấn đề, người dùng, giải pháp, đáp ứng đề bài, ý nghĩa, giới hạn
2. [Kiến trúc](2_kien_truc.md): luồng dữ liệu, cây thư mục, phụ thuộc giữa các lớp, vòng đời một lệnh ảo
3. [Phương pháp](3_phuong_phap.md): công thức, mốc so sánh, máy khớp, chi phí, bối cảnh, lệnh điều kiện, kiểm chứng
4. [Hướng dẫn sử dụng](4_huong_dan_su_dung.md): cài đặt, thu thập, từng trang giao diện, lệnh, tham số, dữ liệu
5. [Nhật ký kiểm chứng](5_nhat_ky_kiem_chung.md): các lần chạy thật với NEO, SSI và kết luận rút ra
6. [Ma trận nghiệm thu](6_ma_tran_nghiem_thu.md): từng yêu cầu của đề bài → chỗ đáp ứng → bằng chứng → trạng thái
7. [Kết quả kiểm thử và kiểm chứng](7_ket_qua_kiem_thu.md): số liệu của lần chạy thật gần nhất

---

## ⚖️ Tuyên Bố Miễn Trừ Trách Nhiệm

- OrderTempo là **đồ án học tập**, phục vụ mục đích giáo dục và nghiên cứu về chất lượng thực thi lệnh.
- **Không phải khuyến nghị đầu tư.** Mọi số liệu, nhận định thị trường, phiếu kiểm tra, nhận xét và mô hình trong hệ
  thống chỉ mô tả dữ liệu quá khứ và cách đặt lệnh; không phải lời khuyên mua, bán hay nắm giữ bất kỳ chứng khoán nào.
- **Không giao dịch thật:** hệ thống không gửi lệnh đến sàn, không quản lý tiền hay tài khoản chứng khoán của người
  dùng. Mọi lệnh, vốn, lãi lỗ trong hệ thống là ảo.
- Dữ liệu lấy từ NEO API (VPBankS) và SSI FastConnect; tác giả không bảo đảm dữ liệu đầy đủ, chính xác hay kịp thời.
  Sổ lệnh của các phiên dựng lại từ nến là ước tính.
- Dự án không liên kết với, và không được bảo trợ bởi, VPBankS, SSI hay Sở Giao dịch Chứng khoán TP.HCM. Tên và nhãn
  hiệu thuộc về chủ sở hữu tương ứng.
- Người dùng tự chịu trách nhiệm về mọi quyết định đầu tư của mình.

---

<p align="center">
  <b>OrderTempo</b> · Đồ án cuối kỳ · Người thực hiện: <b>Nguyễn Anh Duy</b><br/>
  Giáo viên hướng dẫn: <b>ThS. Ngô Phú Thanh</b> — Khoa Tài Chính – Ngân Hàng
</p>
