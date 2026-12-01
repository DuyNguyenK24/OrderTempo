<div align="center">

# OrderTempo

**Thấu hiểu nhịp điệu thực thi lệnh** · *Master the Rhythm of Execution*

[![Kiểm thử](https://github.com/DuyNguyenK24/OrderTempo/actions/workflows/kiem_thu.yml/badge.svg)](https://github.com/DuyNguyenK24/OrderTempo/actions/workflows/kiem_thu.yml)
![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.13-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.66-FF4B4B?logo=streamlit&logoColor=white)
![Data](https://img.shields.io/badge/D%E1%BB%AF%20li%E1%BB%87u-NEO%20API%20%C2%B7%20SSI%20FastConnect-0A7E8C)
![Market](https://img.shields.io/badge/S%C3%A0n-HOSE-1F6FEB)
![Orders](https://img.shields.io/badge/L%E1%BB%87nh-100%25%20%E1%BA%A3o%2C%20kh%C3%B4ng%20ti%E1%BB%81n%20th%E1%BA%ADt-2EA043)

**🌐 [Dùng ngay trên web](https://ordertempo-rzjnkrc8bt4hzcrmltihha.streamlit.app/)** ·
**🎬 [Video demo sản phẩm](video/Video_demo_san_pham.mp4)** ·
**📊 [Kết quả chạy thật](docs/7_ket_qua_kiem_thu.md)** ·
**🧭 [Bản đồ tài liệu](#-bản-đồ-tài-liệu)**

</div>

| Thông tin đồ án | |
|---|---|
| **Người thực hiện** | Nguyễn Anh Duy |
| **Giáo viên hướng dẫn** | ThS. Ngô Phú Thanh — Khoa Tài Chính – Ngân Hàng |
| **Học phần** | Gói phần mềm ứng dụng cho tài chính 1 (UEL) |
| **Đề tài** | Thử thách đổi mới công nghệ tài chính với NEO API |

---

## Mục lục

| Phần | Các mục |
|---|---|
| **I · Hiểu dự án** | [Tổng quan](#-tổng-quan-hệ-thống) · [Kết quả nổi bật](#-kết-quả-nổi-bật) · [Mục tiêu](#-mục-tiêu) · [Tính năng](#-tính-năng-nổi-bật) · [Cách hiểu đúng](#-cách-hiểu-đúng-các-kết-quả) · [So với giải pháp tương tự](#-so-với-giải-pháp-tương-tự) |
| **II · Hệ thống** | [Luồng hoạt động](#-luồng-hoạt-động) · [Kiến trúc](#-kiến-trúc-dự-án) · [Thư mục](#-cấu-trúc-thư-mục) · [Dữ liệu](#-cấu-trúc-dữ-liệu) · [Ba mức tin cậy](#-ba-mức-tin-cậy-của-dữ-liệu) |
| **III · Sử dụng** | [Bắt đầu](#-bắt-đầu-sử-dụng) · [Các trang](#-hướng-dẫn-sử-dụng) · [Bản chạy trên web](#-bản-chạy-trên-web) |
| **IV · Bằng chứng** | [Đặc tả kỹ thuật](#-đặc-tả-kỹ-thuật) · [Kiểm chứng và kiểm thử](#-kiểm-chứng-và-kiểm-thử) · [An toàn](#-an-toàn-và-bảo-mật) · [Mẫu, sai lệch và giới hạn](#-mẫu-sai-lệch-và-giới-hạn) |
| **Tra cứu** | [Bản đồ tài liệu](#-bản-đồ-tài-liệu) · [Miễn trừ trách nhiệm](#-tuyên-bố-miễn-trừ-trách-nhiệm) |

---

# Phần I · Hiểu dự án

## 📌 Tổng Quan Hệ Thống

Kết quả đầu tư của nhà đầu tư cá nhân phụ thuộc vào hai quyết định: **mua/bán mã nào** và **đặt lệnh thế nào**.
Phần thứ hai thường bị bỏ qua nhưng tốn tiền thật: mua đuổi bằng lệnh thị trường khi sổ lệnh mỏng, dồn hết vốn một
lần, gồng lỗ, chốt lời non. Khoản mất đó không hiện trên sao kê, nên người đặt lệnh không thấy.

**OrderTempo** là nền tảng mô phỏng giao dịch và phân tích **chất lượng thực thi lệnh** trên sàn HOSE, dùng dữ liệu
thị trường thật từ **NEO API (VPBankS)** và **SSI FastConnect API**:

- **Kiểm tra trước khi đặt:** phiếu kiểm tra 6 trục cho biết đặt lệnh này *lúc này* có bất lợi hơn bình thường của
  chính mã hay không.
- **Tập trên sàn ảo:** đặt lệnh ảo trên sổ lệnh thật của các phiên đã ghi, hoặc trên mọi phiên trong một năm dựng lại
  từ nến 1 phút; máy khớp lệnh theo đúng luật HOSE.
- **Đo chi phí thực hiện:** mỗi lệnh được tách thành chậm trễ, trượt giá khi khớp, phần lỡ không khớp, phí và thuế
  (implementation shortfall, Perold 1988).
- **Luyện kỷ luật:** lệnh điều kiện (dừng lỗ, chốt lời, OCO, trailing stop), điểm kỷ luật thoát lệnh, nhận xét thói
  quen có bằng chứng.

> Hệ thống đánh giá **cách đặt lệnh**, không chấm việc chọn mã, không dự báo giá, không đưa khuyến nghị mua bán.
> Mọi lệnh đều là **lệnh ảo**: không gửi đến sàn, không dùng tiền thật.

📎 Đọc thêm: [1 · Đề tài](docs/1_de_tai.md) (vấn đề, người dùng, ý nghĩa)

## 🏆 Kết Quả Nổi Bật

Mọi con số dưới đây lấy từ lần chạy thật, không phải mục tiêu. Bảng đầy đủ, lệnh chạy lại và nơi lưu kết quả gốc:
[7 · Kết quả kiểm thử và kiểm chứng](docs/7_ket_qua_kiem_thu.md). Số phiên trong bảng là của lần kiểm chứng; bộ dữ liệu
trong [`du_lieu_goc/`](du_lieu_goc/) vẫn được bổ sung tự động sau mỗi ngày giao dịch.

| Nội dung | Kết quả | Kiểm tra lại ở |
|---|---|---|
| 📥 Dữ liệu tự thu | 16 phiên 04–26/11/2026 · 4.164.316 bản ghi sổ lệnh · 3.729.527 lệnh khớp có nhãn · 14 phiên đạt chất lượng | [`du_lieu_goc/`](du_lieu_goc/) · [docs/7 §3](docs/7_ket_qua_kiem_thu.md#3-dữ-liệu-đã-thu) |
| 🔗 Hai nguồn khớp nhau | Khối lượng NEO lệch ≤ 0,5% so với tổng hợp SSI ở 99,5% của 4.283 mã–ngày (K11) | Bảng `kiem_chung` trong `du_lieu_goc/tong_hop.sqlite.xz` |
| 🧭 Phiếu báo trước chi phí | Lệnh thị trường khi có trục đỏ tốn trung vị **0,119%**, khi toàn xanh **0,091%**; Mann–Whitney một phía p < 0,0001, ngoài mẫu (P1) | [docs/7 §2](docs/7_ket_qua_kiem_thu.md#2-kiểm-chứng-trên-dữ-liệu-thật-k1k12-p1) · trang *Dữ liệu & kiểm chứng* |
| ✅ Kiểm chứng có ngưỡng | 10/10 bài đạt, 3 bài chỉ báo cáo số liệu (K1–K12, P1, chạy 24/11/2026 trên 14 phiên) | [Kiểm chứng và kiểm thử](#-kiểm-chứng-và-kiểm-thử) |
| 🤖 Mô hình dự báo | B2 thắng mốc ngây thơ ngoài mẫu nên được dùng; C1, C2 **không** thắng nên giao diện dùng mốc ngây thơ | [docs/7 §2](docs/7_ket_qua_kiem_thu.md#2-kiểm-chứng-trên-dữ-liệu-thật-k1k12-p1) |
| 🧪 Kiểm thử tự động | 174/174 đạt · độ phủ 75% dòng mã `src/` · chạy lại mỗi lần đẩy mã | [GitHub Actions](https://github.com/DuyNguyenK24/OrderTempo/actions/workflows/kiem_thu.yml) · [docs/7 §1](docs/7_ket_qua_kiem_thu.md#1-kiểm-thử-tự-động) |
| 🔐 An toàn | Chặn 6/6 đường đặt lệnh thật của hai API; 0 thông tin nhạy cảm trong mã nguồn (K10) | [An toàn và bảo mật](#-an-toàn-và-bảo-mật) |

## 🎯 Mục Tiêu

| Mục tiêu | Cách hệ thống đáp ứng |
|---|---|
| Biến chi phí vô hình thành con số đo được | Implementation shortfall 4 thành phần cho từng lệnh, VWAP khoảng, so với 4 cách đặt khác |
| Cho người mới nơi tập không mất tiền | Sàn mô phỏng nhiều phiên, T+2, danh mục và tiền ảo mang sang phiên sau |
| Rèn kỷ luật thoát lệnh | Lệnh điều kiện trên sàn ảo, điểm kỷ luật 6 tiêu chí cho từng vị thế |
| Chỉ ra thói quen làm mất tiền | Nhận xét có bằng chứng (đuổi giá, bỏ qua cảnh báo, chọn giờ kém...), radar khẩu vị rủi ro |
| Đáp ứng 4 điều kiện của đề bài | API là cốt lõi · logic tài chính có căn cứ · chạy được hằng ngày · có kiểm chứng ([6 · Ma trận nghiệm thu](docs/6_ma_tran_nghiem_thu.md)) |

## ✨ Tính Năng Nổi Bật

| | Tính năng | Mô tả | Chi tiết |
|---|---|---|---|
| 📊 | **Bảng giá điện tử** | VN-Index, VN30 trong phiên; bảng giá 3 bước giá hai bên kiểu công ty chứng khoán; dải *Xu hướng* dòng tiền; hộp chi tiết mã 9 thẻ | [docs/4](docs/4_huong_dan_su_dung.md) |
| 🧭 | **Phiếu kiểm tra 6 trục** | Chi phí chênh lệch · độ mỏng sổ lệnh · độ mạnh tay · biến động · sát trần/sàn · thời điểm; xếp hạng phân vị so với lịch sử chính mã | [docs/3](docs/3_phuong_phap.md#phiếu-kiểm-tra-6-trục-không-có-điểm-tổng) |
| 🏦 | **Sàn mô phỏng** | Tua 1×–5×, nhiều phiên nối tiếp, T+2, lệnh LO/ATO/ATC/MTL, lệnh điều kiện; lệnh còn chờ vẫn khớp tới hết phiên như sàn thật | [docs/3](docs/3_phuong_phap.md#máy-khớp-lệnh-ảo) |
| 💸 | **Chi phí thực hiện** | Perold (1988): chậm trễ + khớp lệnh + cơ hội + phí/thuế; VWAP khoảng; phần do VN30 biến động chung (β) | [docs/3](docs/3_phuong_phap.md#chi-phí-thực-hiện) |
| 🧠 | **Huấn luyện viên** | Tổng kết từng lần tập, radar thói quen, "Bạn đã thay đổi thế nào", đề xuất cụ thể | [docs/3](docs/3_phuong_phap.md#huấn-luyện-viên) |
| 🔎 | **Thị trường chuyên sâu** | Toàn cảnh HOSE, bản đồ nhiệt theo ngành, khung giờ thanh khoản, *Xem nhanh* phát lại cả phiên trong 30 giây, nhận định thị trường 6 khía cạnh | [docs/3](docs/3_phuong_phap.md#nhận-định-thị-trường-và-chân-dung-mã-srcphan_tichthi_truongnhan_dinhpy) |
| 🔐 | **Két nhật ký mã hóa** | Nhật ký luyện tập của từng tài khoản NEO được mã hóa riêng, đăng nhập ở máy nào cũng có, người khác không đọc được | [An toàn](#-an-toàn-và-bảo-mật) |
| ☁️ | **Chạy trên web** | Tự mở gói dữ liệu đã ghi khi khởi động, tự ghi phiên mới trong giờ giao dịch, tự lưu lên GitHub | [Bản chạy trên web](#-bản-chạy-trên-web) |

## 🧩 Cách Hiểu Đúng Các Kết Quả

Mọi đầu ra của hệ thống là **thông tin huấn luyện về cách đặt lệnh**, không phải tín hiệu giao dịch.

| Thành phần | Làm gì | Không phải là |
|---|---|---|
| Phiếu kiểm tra 6 trục | So điều kiện lúc đặt lệnh với mức bình thường của chính mã | Tín hiệu mua hay bán |
| Sàn mô phỏng, máy khớp ảo | Khớp lệnh ảo theo ưu tiên giá–thời gian trên sổ lệnh thật đã ghi | Dự báo kết quả của lệnh thật |
| Chi phí thực hiện | Tách mỗi lệnh thành chậm trễ, khớp lệnh, cơ hội, phí thuế; so với VWAP | Đánh giá mã đã chọn tốt hay xấu |
| Nhận xét thói quen | Chỉ ra thói quen đặt lệnh tốn kém, kèm các lệnh làm căn cứ | Khuyến nghị đầu tư |
| Mô hình B2, C1, C2 | Dự báo **điều kiện thực hiện** (thanh khoản theo khung giờ, khả năng khớp, chi phí); chỉ dùng khi thắng mốc ngoài mẫu | Dự báo giá |
| Nhận định thị trường | Mô tả trạng thái phiên đã qua theo 6 khía cạnh | Dự báo xu hướng |

## 🆚 So Với Giải Pháp Tương Tự

| | Tài khoản giao dịch giả lập | Phân tích chi phí giao dịch (TCA) | **OrderTempo** |
|---|---|---|---|
| Người dùng | Cá nhân | Tổ chức | Cá nhân |
| Cách khớp | Thường ở giá tốt nhất, không xét độ sâu¹ | Lệnh thật | Ba bước giá và hàng đợi của sổ lệnh thật |
| Đo chi phí | Không | Có, theo implementation shortfall, VWAP (Perold, 1988; Berkowitz và cộng sự, 1988) | Có, cùng phương pháp |
| Thời điểm | Trong lúc tập | Sau giao dịch | Cảnh báo trước khi đặt, chấm ngay sau mỗi lệnh |
| Rủi ro tiền | Không | Có | Không |

¹ Ví dụ Interactive Brokers: "Fills are simulated from the top of the book; no deep book access"
([nguồn](https://www.interactivebrokers.com/support/faq/content/limitations-paper-trading-account-35807733)).

---

# Phần II · Hệ thống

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

📎 Đọc thêm: [2 · Kiến trúc](docs/2_kien_truc.md) (bốn tiến trình, vòng đời một lệnh ảo)

## 🧱 Kiến Trúc Dự Án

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

| Lớp | Thư mục | Trách nhiệm | Phương pháp |
|---|---|---|---|
| 1 · Kết nối | [`src/ket_noi/`](src/ket_noi/) | Client NEO (đăng nhập, REST chỉ GET, WebSocket Avro) và SSI (REST `/api/v3/data`, luồng trực tiếp); chặn mọi đường đặt lệnh | [docs/5](docs/5_nhat_ky_kiem_chung.md) |
| 2 · Thu thập | [`src/thu_thap/`](src/thu_thap/) | Bộ ghi trong phiên (NEO, tự chuyển SSI), tải lịch sử SSI, lịch giờ, nhịp tim chống chạy trùng | [docs/3](docs/3_phuong_phap.md#dữ-liệu-hai-nguồn-chỉ-tự-thu-thứ-không-lấy-lại-được) |
| 3 · Lưu trữ | [`src/du_lieu/`](src/du_lieu/) | Tệp ngày, kho lịch sử SSI, dựng phiên từ nến 1 phút, gói dữ liệu đã ghi, két nhật ký mã hóa | [docs/3](docs/3_phuong_phap.md#sàn-mô-phỏng-trên-mọi-phiên-trong-1-năm-phiên-dựng-từ-nến-1-phút-ssi) |
| 4 · Phân tích | [`src/phan_tich/`](src/phan_tich/) | Chỉ số vi cấu trúc, mức bình thường, máy khớp, chi phí, phiếu kiểm tra, sàn mô phỏng, huấn luyện viên, mô hình dự báo, kiểm chứng | [docs/3](docs/3_phuong_phap.md) |
| 5 · Giao diện | [`src/giao_dien/`](src/giao_dien/) | 8 trang Streamlit và các thành phần dùng chung; không chứa công thức | [docs/4](docs/4_huong_dan_su_dung.md) |

**Công nghệ:** Python · Streamlit 1.66 · pandas · NumPy · SciPy · scikit-learn · Plotly · SQLite · httpx/websockets ·
fastavro · cryptography (Fernet).

## 📂 Cấu Trúc Thư Mục

```
OrderTempo/
├── app.py                     Giao diện Streamlit (8 trang)
├── thu_thap.py                Bộ ghi dữ liệu trong phiên; hết phiên tự cập nhật lịch sử, phân tích, lưu GitHub
├── requirements.txt           Thư viện cần cài
├── .env.example               Mẫu cấu hình khi chạy trên máy (sao chép thành .env)
├── .github/workflows/         kiem_thu.yml: pyflakes + pytest + độ phủ mỗi lần đẩy mã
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
├── docs/                      Tài liệu chi tiết 1–7, đọc theo số thứ tự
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
Riêng `du_lieu_goc/` được cập nhật liên tục: sau 15:05 mỗi ngày giao dịch, phiên vừa ghi được nén và lưu vào đây, nên
mỗi lần tải mã nguồn về là có dữ liệu đến ngày giao dịch gần nhất.

## 💾 Cấu Trúc Dữ Liệu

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
muộn, đối chiếu với tổng hợp ngày SSI) và báo cáo chất lượng từng phiên: [docs/3](docs/3_phuong_phap.md),
trang *Dữ liệu & kiểm chứng*. Gói dữ liệu đã ghi mô tả ở [du_lieu_goc/README.md](du_lieu_goc/README.md).

## 🎚 Ba Mức Tin Cậy Của Dữ Liệu

| Mức | Dữ liệu | Được dùng cho | Nhãn trên giao diện |
|---|---|---|---|
| 🟢 1 | Sổ lệnh ghi theo giây (NEO API hoặc SSI) | Mọi phép tính, kiểm chứng, huấn luyện | Không nhãn |
| 🟡 2 | Sổ lệnh ước tính dựng từ nến 1 phút SSI, cho phần phiên bộ ghi không chạy; giá và khối lượng vẫn thật | Hiển thị, chấm chi phí để tham khảo; **không** dùng cho kiểm chứng, huấn luyện | "ước tính", dấu * ở ô chọn ngày |
| 🔴 3 | Dữ liệu giả lập cho máy không có tài khoản API | Chạy thử giao diện | "DỮ LIỆU GIẢ LẬP" / "LỊCH SỬ GIẢ LẬP"; không bao giờ ghi vào `data/` |

📎 Đọc thêm: [docs/7 §4](docs/7_ket_qua_kiem_thu.md#4-ba-mức-tin-cậy-của-dữ-liệu)

---

# Phần III · Sử dụng

## 🚀 Bắt Đầu Sử Dụng

### Cách 1 · Mở nhanh trên web (không cần cài gì)

1. Mở <https://ordertempo-rzjnkrc8bt4hzcrmltihha.streamlit.app/>.
2. Nếu thấy màn hình *"Yes, get this app back up!"*: ứng dụng đang ngủ, bấm nút đó rồi chờ khoảng 1 phút.
   Lần khởi động đầu, trang hiện *"Đang chuẩn bị dữ liệu thị trường"* kèm thanh tiến độ, xong tự mở bảng giá.
3. Trang chủ và Giới thiệu xem được ngay. Các mục khác: bấm **Tiếp tục với tư cách khách** (không cần tài khoản),
   hoặc đăng nhập bằng tài khoản NEO API của VPBankS để nhật ký luyện tập được lưu lâu dài.

### Cách 2 · Chạy trên máy (localhost)

**Chạy nhanh: 3 lệnh, không cần khóa API**

```powershell
git clone https://github.com/DuyNguyenK24/OrderTempo.git     # hoặc trên GitHub bấm Code → Download ZIP rồi giải nén
cd OrderTempo
py -m pip install -r requirements.txt
py -m streamlit run app.py
```

Trình duyệt tự mở <http://localhost:8501>. Lần mở đầu tiên, ứng dụng tự giải nén dữ liệu thật đã ghi trong
`du_lieu_goc/` (các phiên sổ lệnh và lịch sử SSI, khoảng 1 phút), nên xem được bảng giá, sàn mô phỏng và kết quả
kiểm chứng mà không cần tài khoản NEO hay khóa SSI. Trên macOS/Linux thay `py` bằng `python3`. Trên Windows có thể
nhấp đúp `windows\cai_dat.bat` rồi `windows\mo_giao_dien.bat` thay cho hai lệnh cuối.

Các bước dưới đây chỉ cần khi muốn tự ghi dữ liệu mới bằng tài khoản NEO API hoặc khóa SSI FastConnect.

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
| `GITHUB_TOKEN`, `NHAT_KY_KHOA` | Tùy chọn: lưu phiên mới và két nhật ký lên GitHub | Xem mục [Bản chạy trên web](#-bản-chạy-trên-web) |

**Bước 4 · Xem thử ngay bằng dữ liệu giả lập** (không cần tài khoản nào)

```powershell
windows\mo_giao_dien_mau.bat
```

Lần đầu sinh 10 ngày dữ liệu giả lập vào `data_mau/` (5–9 phút) rồi mở giao diện. Mọi màn hình gắn nhãn đỏ
**DỮ LIỆU GIẢ LẬP** (mức 3 trong [ba mức tin cậy](#-ba-mức-tin-cậy-của-dữ-liệu)).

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
py -m pytest --cov=src                  # chạy toàn bộ kiểm thử tự động kèm độ phủ
```

📎 Đọc thêm: [4 · Hướng dẫn sử dụng](docs/4_huong_dan_su_dung.md) (mọi lệnh, tham số, xử lý sự cố)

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

## 🌐 Bản Chạy Trên Web

Ứng dụng được deploy trên **Streamlit Community Cloud** từ kho này (tệp chính `app.py`, Python 3.13).

- **Secrets** (mục *Settings → Secrets* của ứng dụng, mẫu ở [.streamlit/secrets.toml.example](.streamlit/secrets.toml.example)):
  `SSI_API_KEY`, `SSI_API_SECRET`; tùy chọn `GITHUB_TOKEN` (khóa chỉ có quyền *Contents: Read and write* trên kho này)
  và `NHAT_KY_KHOA` (chuỗi ngẫu nhiên, tạo bằng `py -c "import secrets; print(secrets.token_urlsafe(32))"`).
- **NEO API** chỉ trả dữ liệu cho IP đã đăng ký với VPBankS, nên trên máy chủ web bộ ghi tự dùng luồng trực tiếp SSI.
  Đăng nhập bằng tài khoản NEO vẫn hoạt động.
- **Gói dữ liệu đã ghi** ([du_lieu_goc/](du_lieu_goc/)): máy chủ web khởi động với ổ đĩa trống, nên mỗi lần khởi động
  ứng dụng tự giải nén gói này (khoảng 1 phút) rồi chỉ tải thêm từ SSI các phiên mới hơn.
- **Tự ghi, tự lưu phiên mới:** có người mở trang trong giờ giao dịch thì máy chủ tự bật bộ ghi; 15:05 bộ ghi dừng và
  lưu phiên vào `du_lieu_goc/` trên GitHub (cần `GITHUB_TOKEN`).
- **Két nhật ký:** nhật ký của mỗi tài khoản NEO được mã hóa riêng và lưu ở nhánh `ket-nhat-ky`
  ([src/du_lieu/ket_nhat_ky.py](src/du_lieu/ket_nhat_ky.py)). Tài khoản khách không có két.

---

# Phần IV · Bằng chứng

## 🧮 Đặc Tả Kỹ Thuật

### Dữ liệu

| Nguồn | Lấy gì | Ghi vào |
|---|---|---|
| NEO API (WebSocket + REST, chỉ đọc) | Sổ lệnh 3 bước giá, khớp lệnh, chỉ số, trạng thái phiên, khối ngoại trong phiên | `data/YYYY-MM-DD.sqlite` |
| SSI FastConnect (luồng trực tiếp) | Như trên khi không có NEO; khớp lệnh có chiều chủ động | `data/YYYY-MM-DD.sqlite` |
| SSI FastConnect (REST) | Nến 1 phút và nến ngày 1 năm, tổng hợp ngày từng mã và chỉ số, trần/sàn, sự kiện quyền, danh mục ngành | `data/ssi_lich_su.sqlite` |

Chỉ dùng hai nguồn này, không dùng nguồn thứ ba. Những điểm thực tế khác với tài liệu API (IP whitelist, giao thức
WebSocket Avro, thời hạn token) ghi ở [5 · Nhật ký kiểm chứng](docs/5_nhat_ky_kiem_chung.md).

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
đặt lệnh. Chia theo thời gian (8 phiên huấn luyện, 4 phiên kiểm tra ngoài mẫu); mô hình chỉ được dùng khi thắng mốc
đơn giản.

Mọi tham số nằm trong `config/thong_so.json`; mỗi kết quả ghi kèm mã băm cấu hình đã dùng.

📎 Đọc thêm: [3 · Phương pháp](docs/3_phuong_phap.md) (công thức đầy đủ, nguồn học thuật, luật HOSE)

## ✅ Kiểm Chứng Và Kiểm Thử

Các bài K1–K12, P1 **chạy một lần trên toàn bộ dữ liệu đã ghi** (`py cong_cu/phan_tich.py --kiem-chung`, lần chạy
24/11/2026 trên 14 phiên, mã băm cấu hình `b54009cbc9`). Kết quả gốc đóng gói trong `du_lieu_goc/tong_hop.sqlite.xz`
và hiện ở trang *Dữ liệu & kiểm chứng*.

| Mã | Kiểm tra | Tiêu chí | Kết quả |
|---|---|---|---|
| K1 | Luật giao dịch HOSE | Bước giá, lô, biên độ, loại lệnh đúng quy định; mọi giá trong dữ liệu đúng bước giá | ✅ 23/23 ca; 0/1.860.313 giá sai bước |
| K2 | Máy khớp lệnh | Kịch bản dựng tay đúng; bất biến đúng trên lệnh ngẫu nhiên | ✅ 6/6 kịch bản; 143/143 lệnh |
| K3 | Chi phí cộng đúng | Bốn thành phần cộng bằng tổng ở mọi lệnh | ✅ 66/66 lệnh |
| K4 | VWAP | Trùng giá bình quân của sàn (lệch ≤ 1 bước giá) | ✅ 100% của 5.122 mã–ngày |
| K5 | Chất lượng phiên | Đủ phiên đạt chuẩn để làm mức bình thường | ✅ 12/14 phiên |
| K6 | Chiều giao dịch | Chiều chủ động ổn định khi lấy dữ liệu thưa hơn | 📋 đồng thuận 86,0% |
| K7 | Độ nhạy | Kết luận không đổi chiều khi tham số thay đổi trong khoảng hợp lý | 📋 0,245% / 0,245% / 0,241% |
| K8 | Tái lập | Chạy lại hai lần ra kết quả giống hệt | ✅ giống hệt |
| K9 | Không nhìn trước | Phiếu kiểm tra giống hệt khi cắt bỏ dữ liệu sau thời điểm đặt | ✅ 20/20 phiếu |
| K10 | An toàn | Mọi đường đặt lệnh thật bị chặn; không có mật khẩu, khóa, token, IP trong mã và báo cáo | ✅ 6/6 đường bị chặn |
| K11 | Đối chiếu NEO ↔ SSI | Khối lượng cả ngày lệch ≤ 0,5%, mở/cao/thấp trùng ở ≥ 95% mã–ngày | ✅ 99,5% / 98,6% |
| K12 | Chiều chủ động hai nguồn | Lee–Ready trên sổ lệnh NEO so với nhãn của luồng khớp lệnh SSI | 📋 trùng 94,8% |
| P1 | Phiếu báo trước chi phí | Lệnh đặt khi trục đỏ tốn hơn (Mann–Whitney một phía, ngoài mẫu) | ✅ 0,119% so với 0,091% |

✅ đạt ngưỡng · 📋 chỉ báo cáo số liệu, không có ngưỡng

**Kiểm thử tự động:** 174 bài, dùng máy chủ NEO giả (`tests/fake_neo.py`) và SSI giả (`tests/fake_ssi.py`), không gọi
API thật. Lần chạy 29/11/2026: 174/174 đạt, độ phủ 75%. Mỗi lần đẩy mã, [GitHub Actions](.github/workflows/kiem_thu.yml)
chạy lại pyflakes và toàn bộ kiểm thử, lưu `ket_qua_pytest.xml` và `coverage.xml` cho từng lần chạy.

📎 Đọc thêm: [7 · Kết quả](docs/7_ket_qua_kiem_thu.md) (số liệu đầy đủ, P1 theo từng trục, mô hình) ·
[6 · Ma trận nghiệm thu](docs/6_ma_tran_nghiem_thu.md) (từng yêu cầu đề bài → bằng chứng)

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

## 🚧 Mẫu, Sai Lệch Và Giới Hạn

**Mẫu dữ liệu.** Kiểm chứng dùng 14 phiên ghi trực tiếp từ 04/11 đến 23/11/2026; mô hình huấn luyện trên 8 phiên đầu
và kiểm tra trên 4 phiên sau. Hai phiên 16/11 (bộ ghi bắt đầu muộn, độ phủ 51,1%) và 20/11 (dừng giữa phiên, 47,6%)
bị loại khỏi mức so sánh, huấn luyện và kiểm định, **không nội suy**. P1 chỉ dùng các mã VN30. Lịch sử 1 năm của SSI
chỉ dùng cho mức bình thường (khối lượng bình quân, biến động, rủi ro) và luôn lấy các ngày **trước** ngày đang xét.

**Sai lệch có thể có.** Ba tuần tháng 11/2026 là một giai đoạn thị trường, chưa đủ để kết luận cho mọi trạng thái.
5 phiên ghi bằng NEO (04, 05, 06, 10, 11/11), 11 phiên bằng SSI vì NEO API chỉ trả dữ liệu cho IP đã đăng ký; K11 cho thấy hai nguồn
khớp nhau ở 99,5% mã–ngày, nhưng tần suất ảnh chụp của hai nguồn khác nhau.

**Giới hạn của mô phỏng.**

- Sổ lệnh chỉ có 3 bước giá và ảnh chụp theo thời gian, không phải từng lệnh trong sổ; vị trí trong hàng đợi được
  ước lượng giữa hai kịch bản; không mô phỏng tác động của lệnh lớn lên thị trường.
- Phiên dựng từ nến 1 phút: sổ lệnh là ước tính (mức 2), thứ tự giá trong một phút theo quy ước; chấm chi phí trên
  các phiên này kém tin cậy hơn phiên có sổ lệnh thật.
- Kết quả trên lệnh ảo không chứng minh hiệu quả trên lệnh thật.
- Bản chạy trên web: phiên chỉ được ghi khi có người mở trang trong giờ giao dịch; máy chủ miễn phí có tài nguyên giới
  hạn nên thao tác có thể chậm hơn khi chạy trên máy.

📎 Đọc thêm: [1 · Đề tài](docs/1_de_tai.md) (giới hạn) · [docs/3](docs/3_phuong_phap.md#hạn-chế) (hạn chế phương pháp)

---

## 🧭 Bản Đồ Tài Liệu

Mỗi tài liệu có thanh điều hướng ở đầu trang để quay về đây hoặc sang tài liệu khác.

```mermaid
flowchart LR
    R([README<br/>tổng quan]) --> D1[1 · Đề tài<br/>vì sao]
    R --> D2[2 · Kiến trúc<br/>gồm những gì]
    D1 --> D3[3 · Phương pháp<br/>tính thế nào]
    D2 --> D4[4 · Hướng dẫn<br/>dùng thế nào]
    D3 --> D7[7 · Kết quả<br/>ra bao nhiêu]
    D5[5 · Nhật ký API thật] --> D7
    D7 --> D6[6 · Ma trận nghiệm thu<br/>đề bài ↔ bằng chứng]
    D7 -.-> G[(du_lieu_goc/<br/>kết quả gốc)]
    D7 -.-> CI[(GitHub Actions<br/>kiểm thử)]
```

| # | Tài liệu | Trả lời câu hỏi | Gắn với |
|---|---|---|---|
| 1 | [Đề tài](docs/1_de_tai.md) | Vấn đề gì, cho ai, đáp ứng đề bài ra sao, giới hạn | [Phần I](#phần-i--hiểu-dự-án) |
| 2 | [Kiến trúc](docs/2_kien_truc.md) | Các tiến trình, cây thư mục, phụ thuộc giữa các lớp, vòng đời một lệnh ảo | [`src/`](src/) |
| 3 | [Phương pháp](docs/3_phuong_phap.md) | Công thức, mốc so sánh, máy khớp, chi phí, lệnh điều kiện, nguồn học thuật | [`src/phan_tich/`](src/phan_tich/) · [`config/`](config/) |
| 4 | [Hướng dẫn sử dụng](docs/4_huong_dan_su_dung.md) | Cài đặt, thu thập, từng trang giao diện, lệnh, tham số | [`cong_cu/`](cong_cu/) · [`windows/`](windows/) |
| 5 | [Nhật ký kiểm chứng](docs/5_nhat_ky_kiem_chung.md) | Các lần chạy thật với NEO, SSI; điểm khác với tài liệu API | [`src/ket_noi/`](src/ket_noi/) |
| 6 | [Ma trận nghiệm thu](docs/6_ma_tran_nghiem_thu.md) | Từng yêu cầu của đề bài → chỗ đáp ứng → bằng chứng → trạng thái | Toàn bộ dự án |
| 7 | [Kết quả kiểm thử và kiểm chứng](docs/7_ket_qua_kiem_thu.md) | Số liệu của lần chạy thật gần nhất | [`tests/`](tests/) · [`du_lieu_goc/`](du_lieu_goc/) |
| – | [Gói dữ liệu đã ghi](du_lieu_goc/README.md) | Trong gói có gì, mở xem thế nào | [`du_lieu_goc/`](du_lieu_goc/) |

**Đọc theo mục đích**

| Bạn muốn | Lối đọc |
|---|---|
| Xem logic tài chính | 1 · Đề tài → 3 · Phương pháp → 7 · Kết quả |
| Kiểm tra phần kỹ thuật | 2 · Kiến trúc → 7 · Kết quả → [GitHub Actions](https://github.com/DuyNguyenK24/OrderTempo/actions/workflows/kiem_thu.yml) → `tests/` |
| Đối chiếu với đề bài | 6 · Ma trận nghiệm thu |
| Dùng thử ngay | [Bản chạy trên web](https://ordertempo-rzjnkrc8bt4hzcrmltihha.streamlit.app/) → 4 · Hướng dẫn |

---

## 📜 Tuyên Bố Miễn Trừ Trách Nhiệm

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
