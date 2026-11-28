# 4. Hướng dẫn sử dụng

> [🏠 README](../README.md) · [1 Đề tài](1_de_tai.md) · [2 Kiến trúc](2_kien_truc.md) · [3 Phương pháp](3_phuong_phap.md) · **4 Hướng dẫn** · [5 Nhật ký API](5_nhat_ky_kiem_chung.md) · [6 Nghiệm thu](6_ma_tran_nghiem_thu.md) · [7 Kết quả](7_ket_qua_kiem_thu.md)

Mọi lệnh chạy trong PowerShell, tại thư mục dự án. File nhấp đúp nằm trong `windows\`; công cụ chạy tay nằm trong
`cong_cu\` (chạy bằng `py cong_cu/<tên>.py`).

## 1. Cài đặt (một lần)

1. Cài Python 3.11 trở lên (tích "Add Python to PATH"). Giao diện cần **Streamlit 1.50 trở lên**; nếu máy đã có
   bản cũ (ví dụ đi kèm Anaconda), chạy `py -m pip install -U -r requirements.txt` để cập nhật.
2. Nhấp đúp **`windows/cai_dat.bat`**: cài thư viện, tạo thư mục, tạo file `.env`.
3. Nếu có tài khoản NEO API: mở `.env` bằng Notepad, điền `NEO_USERNAME`, `NEO_PASSWORD`. Máy phải dùng mạng có IP
   đã đăng ký với VPBankS.
4. Nếu có khóa SSI (iBoard > Quản lý API): thêm `SSI_API_KEY`, `SSI_API_SECRET` vào `.env`. **Không** điền Private Key
   (chỉ dùng để ký lệnh thật). Nên bỏ hết quyền giao dịch trong tab "Nhóm quyền" của khóa, chỉ giữ quyền dữ liệu.
   Rồi chạy `py cong_cu/kiem_tra_ssi.py` (kiểm tra) và `py cong_cu/tai_lich_su.py` (tải 1 năm lịch sử, lần đầu khoảng 5–8 phút).

## 2. Thử ngay bằng dữ liệu giả lập (không cần tài khoản)

Nhấp đúp **`windows/mo_giao_dien_mau.bat`**. Lần đầu nó sinh 10 ngày **dữ liệu giả lập** vào `data_mau/` kèm 1 năm lịch sử
giả lập dạng SSI (5–9 phút), tổng hợp, huấn luyện mô hình, rồi mở giao diện. Mọi màn hình hiện nhãn đỏ **DỮ LIỆU GIẢ LẬP**. Dữ liệu giả lập không bao giờ
trộn vào `data/`.

## 3. Thu thập dữ liệu thật mỗi ngày

```powershell
py cong_cu/kiem_tra_neo.py                                                       # kiểm tra API (lần đầu, hoặc khi đổi mạng)
powershell -ExecutionPolicy Bypass -File .\windows\cai_lich_tu_dong.ps1      # đặt lịch tự chạy 08:45 thứ Hai–thứ Sáu
```

**Nguồn trực tiếp.** `thu_thap.py` chọn nguồn tự động: `.env` có tài khoản NEO → ghi từ NEO (kèm luồng khớp lệnh
SSI); không có tài khoản NEO, hoặc NEO từ chối (sai IP, hết quyền) → ghi trực tiếp từ **SSI FastConnect** (chỉ cần
`SSI_API_KEY`, `SSI_API_SECRET`, không cần IP tĩnh): sổ lệnh 3 bước giá, khớp lệnh kèm chiều chủ động,
chỉ số, trạng thái phiên, ghi cùng định dạng file ngày. Khối ngoại theo thời gian thực chỉ có khi ghi bằng NEO: luồng
SSI không gửi kênh `room` (cả phiên 17/11/2026: 0 tin). Khi dùng SSI, cột NN mua/NN bán và dải khối ngoại, tự doanh,
thỏa thuận dưới bảng chỉ số có số sau phiên, khi tổng hợp ngày của SSI về đủ mã (trang tự hỏi lại đến 19:00);
mã khối ngoại không giao dịch trong ngày hiện 0. Hộp chi tiết mã (Chân dung & dòng tiền) cũng lấy khối ngoại của mã từ
tổng hợp ngày SSI sau 14:45, room còn lại từ ngày gần nhất SSI có số, KL niêm yết từ danh mục mã SSI. Tự doanh có
ngày SSI chỉ bổ sung vào phiên hôm sau: trang hỏi lại riêng phần chỉ số (vài lần gọi) đến 19:00, lần tải lịch sử
kế tiếp tải lại ngày đó. Máy không đặt lịch (ví dụ máy của người chấm) thì chỉ cần mở
giao diện trong giờ giao dịch: giao diện tự bật bộ ghi, không cần ai đăng nhập. Ép một nguồn: `py thu_thap.py --nguon ssi`.
Luồng chỉ số của SSI chỉ gửi tổng khối lượng khớp (không có điểm), nên khi chạy bằng SSI điểm VN-Index/VN30 được
ước tính theo vốn hóa từ giá các mã (thẻ chỉ số ghi "ước tính"; đối chiếu phiên 09/11/2026: lệch 0,06–0,2%).
Masterdata trần/sàn/tham chiếu của SSI có thể chưa đủ mã lúc 08:55: mã thiếu tạm lấy tham chiếu = giá đóng cửa phiên
trước, trần/sàn ±7%, và được thay bằng số chính thức ngay khi SSI công bố.

**Trạng thái kết nối và giờ dữ liệu.** Thanh trên cùng ghi trạng thái: "Trực tiếp" (xanh), "chưa có dữ liệu trực
tiếp" (vàng, kèm lý do đọc từ nhật ký bộ thu thập), "Sàn đang mở · giờ sàn ảo" hoặc tên phiên. Tiêu đề bảng giá ghi giờ
của bản ghi mới nhất ("dữ liệu lúc 10:32:15"). Trong phiên khớp liên tục, nếu file hôm nay không có bản ghi mới quá
30 giây (`giao_dien > canh_bao_tre_giay`), bảng giá hiện thêm "trễ N giây" và một dòng cảnh báo; quá 60 giây
(`du_lieu_cham_giay`) trang chuyển từ TRỰC TIẾP sang CUỐI NGÀY; nếu bộ thu thập đã dừng, trang tự khởi động lại nó. Nghỉ trưa, ATO, ATC
và ngày cũ không bị coi là trễ.

Từ 08:00 đến 09:00 ngày giao dịch, Trang chủ hiện bảng điện trống của phiên hôm nay (chỉ tham chiếu/trần/sàn, chỉ số
đứng ở tham chiếu) giống bảng điện các công ty chứng khoán.

Từ đó mỗi ngày giao dịch: 08:45 tự chạy → trong phiên ghi sổ lệnh NEO (và luồng khớp lệnh SSI nếu có khóa) →
15:05 dừng, ghi báo cáo chất lượng → cập nhật lịch sử SSI của ngày → tổng hợp phiên. Kiểm chứng và huấn luyện mô hình
không chạy hằng ngày: chạy một lần trên toàn bộ dữ liệu khi cần chốt kết quả (mục 5), rồi đóng gói. Máy cần bật và đã đăng nhập Windows. Ngày nghỉ lễ trong
`config/ngay_nghi.json` tự bỏ qua.

Kiểm tra riêng WebSocket (thử giao thức Avro của thư viện chính thức NeoInvestSDK và cách theo tài liệu):
`py cong_cu/kiem_tra_websocket.py` (nên chạy trong giờ giao dịch; kết quả ở `ket_qua_kiem_thu/websocket_*.md`).

Chạy tay: `py thu_thap.py` (chờ đến 08:55), hoặc chạy thử 5 phút: `py thu_thap.py --chay-ngay --toi-da-phut 5`.

## 4. Dùng giao diện

**Giao diện chung.** Thanh trên cùng chạy liền sát mép trên (trang đang mở có gạch chân xanh); công tắc mặt trời/mặt
trăng đổi giao diện tối/sáng. Phông chữ Inter cho cả chữ và số (số đều cột). Trang **Giới thiệu** (ai cũng xem được,
không cần đăng nhập) trình bày sản phẩm làm gì, một vòng luyện tập, cách đo chi phí thực hiện, nguồn dữ liệu và cam kết
an toàn; phiếu kiểm tra trên trang đó là ví dụ minh họa. Ở Trang chủ và Thị trường chuyên sâu, bấm một mã sẽ mở hộp
chi tiết gồm các thẻ theo thứ tự **Giao dịch, Hồ sơ, Cổ đông, Lịch sử, Thống kê, Biến động, Dòng tiền, Điều kiện đặt
lệnh, Xếp hạng** (chỉ từ dữ liệu SSI và NEO; thứ gì hai nguồn không có thì ghi rõ là không có). Trên thanh điều hướng,
**Giới thiệu** đứng trước Trang chủ.

**Mở trang là tự có dữ liệu.** Mỗi lần mở giao diện (dữ liệu thật, không phải mẫu), hệ thống tự kiểm tra và chạy nền:
- lịch sử SSI cũ hơn phiên gần nhất đã kết thúc → tự chạy `cong_cu/tai_lich_su.py` (lần đầu 5–8 phút, có thông báo trên
  trang, xong thì trang tự làm mới; các lần sau vài chục giây);
- đang trong giờ thu thập (08:55–15:05 ngày giao dịch), `.env` có tài khoản NEO mà bộ thu thập chưa chạy → tự bật
  `thu_thap.py` (dự phòng khi máy bật muộn hoặc lịch 08:45 không chạy).
Không bao giờ có hai bộ thu thập cùng ghi: mỗi tiến trình để lại nhịp tim trong `data/.thu_thap.dang_chay`
(`data/.tai_lich_su.dang_chay`); tiến trình đến sau thấy nhịp tim còn mới thì không chạy. Nhật ký: `logs/tu_dong_*.log`.

**Trực tiếp đến đâu:** trong phiên, rổ VN30 và chỉ số cập nhật theo từng thay đổi qua WebSocket NEO; các mã HOSE khác
mỗi 10 giây (REST); trang chủ vẽ lại mỗi giây. Mở giao diện muộn (ví dụ 09:35) vẫn thấy diễn biến từ 09:00: giao diện tự lấy nến 1 phút hôm nay từ SSI ngay khi mở (rồi 5 phút một lần trong phiên) để lấp khoảng trước khi bộ thu thập NEO chạy, sau đó mới bù lịch sử xa hơn. Ngoài phiên, trang chủ hiện phiên mới nhất (từ SSI nếu SSI mới hơn).

Nhấp đúp **`windows/mo_giao_dien.bat`** → trình duyệt mở `http://localhost:8501` (chỉ máy này truy cập được).
Giao diện nền đen, nhấn xanh rêu. Điều hướng bằng **thanh trên cùng**; nút **☰ (3 gạch)** mở menu đầy đủ.

| Trang | Dùng để |
|---|---|
| Trang chủ | Nguồn: đang trong phiên → NEO trực tiếp; ngoài phiên → phiên mới nhất, lấy từ SSI nếu SSI mới hơn file NEO (số liệu cuối ngày, không có sổ lệnh). Chỉ số VN-Index/VN30 + **bảng giá điện tử** (màu trần/sàn/tham chiếu/tăng/giảm, ô khớp nhấp nháy khi có giao dịch, tự cập nhật 2 giây khi có dữ liệu trực tiếp). Chọn một mã: sổ lệnh 3 bước giá, "Điều kiện đặt lệnh lúc này"; bật **Xem chi tiết** để thấy bảng chỉ số vi cấu trúc |
| Sàn mô phỏng | Giới thiệu các chức năng + **nhật ký huấn luyện** (thẻ tổng kết, radar thói quen, kết luận, nhận xét có bằng chứng, đề xuất, "Bạn đã thay đổi thế nào", thông tin tài chính, danh sách các lần mô phỏng). Mặc định đánh giá **toàn bộ** các lần tập; trên 10 lần thì chọn được 10, 20 hoặc 50 lần gần nhất sang 20, 50 lần hoặc toàn bộ (Hồ sơ của tôi cũng vậy). Sàn **không tự chạy**: bấm **Mở sàn mô phỏng** |
| Mở sàn | Chọn **Phiên đã qua** (ngày + giờ mở sàn ảo; phiên NEO có sổ lệnh thật, các phiên khác trong 1 năm dựng từ nến 1 phút SSI với sổ lệnh ước tính, có nhãn) hoặc **Thời điểm hiện tại** (cần dữ liệu trực tiếp); vốn ảo; danh mục ban đầu; **Điều chỉnh**: phí giao dịch, kịch bản khớp, độ trễ, ngưỡng cảnh báo, phiếu kiểm tra, hỏi lại khi đóng trang |
| Đang giao dịch | Bố cục kiểu bảng điện công ty chứng khoán, nền đen xám. Trên cùng: đồng hồ sàn ảo (tua 1×/2×/3×/5×, tạm dừng, +5 phút, thanh kéo), dải **VN-Index · VN30 · tài khoản ảo**. Giữa: bảng giá 3 bước giá hai bên, ô tìm mã, VN30/Toàn HOSE, **mã gợi ý để luyện tập** (dễ khớp / dao động mạnh, không phải khuyến nghị). Dưới: **khung đặt lệnh** (Mua xanh / Bán đỏ, loại lệnh, giá với nút +/− đúng 1 bước giá HOSE, khối lượng, giá trị lệnh, sức mua, nút Đặt mua/Đặt bán), **độ sâu + phiếu kiểm tra** (radar 6 trục) cạnh khung đặt lệnh, và các thẻ **Sổ lệnh thường · Sổ lệnh điều kiện · Danh mục · Tài sản** (OCO, stop, stop limit, trailing stop cho cổ phiếu đang nắm; sửa/hủy được, mọi lần sửa được chấm). **Sang phiên kế tiếp** giữ tiền, cổ phiếu, lệnh điều kiện sang phiên sau (cổ phiếu mua về 13:00 phiên T+2). Bố cục giống bảng giá VPBS: bên trái là chỉ số, bảng giá và các thẻ thông tin mã đang chọn (**Biểu đồ, Thống kê** — lịch sử giá, giao dịch khối ngoại, thống kê đặt lệnh —, **Hồ sơ, Cổ đông** — tỷ lệ sở hữu nước ngoài —, **Biến động, Xếp hạng** — mức độ dễ giao dịch so với toàn HOSE, không phải khuyến nghị); số liệu ngày chỉ tới hết phiên liền trước ngày đang tập, lấy từ SSI FastConnect. Bên phải là khung đặt lệnh và các thẻ **Đánh giá lệnh** (phiếu kiểm tra), **Khớp lệnh**, **Giao dịch** (độ sâu), **Thống kê** (khối lượng theo giá, mua/bán chủ động). **Tua đến ngày** đi thẳng tới một phiên sau trong cùng lần tập (các phiên ở giữa vẫn chạy hết: T+2, lệnh điều kiện). Bấm một mã trên bảng giá là khung đặt lệnh đổi sang mã đó ngay; nút 🔍 cạnh tên mã để tìm mã khác, nút ⓘ để mở chi tiết mã. Mỗi lần mở sàn mới là một lần tập riêng: tiền và cổ phiếu chỉ nối qua "Sang phiên kế tiếp"/"Tua đến ngày" của cùng lần tập. **Kết thúc mô phỏng** hỏi xác nhận |
| Xem lại | **Kỷ luật thoát lệnh**: điểm 6 tiêu chí cho từng vị thế của chuỗi phiên; nút Sang phiên kế tiếp. Giờ sàn ảo mở/đóng, lệnh tại giờ sàn ảo tương ứng trên biểu đồ, chi phí từng lệnh, radar lần này, nhận xét, kết luận; xem chi tiết chuyên sâu |
| Thị trường chuyên sâu | **Xu hướng**: tiền đang đổ vào / rời khỏi mã, nhóm ngành nào — tỷ trọng giá trị khớp toàn sàn so với khung liền trước (10 phút, 30 phút, phiên chiều so với sáng, 1 phiên, 1 tuần), kèm % mua chủ động (trong phiên) hoặc khối ngoại ròng (theo ngày); trang chủ có dải chạy ngang "Xu hướng 10 phút". **Xem nhanh**: chọn một phiên đã kết thúc (cả phiên bộ ghi không chạy, dựng từ nến 1 phút toàn sàn SSI của 30 ngày gần nhất) rồi bấm ▶ Phát, cả phiên 09:15 → 15:00 chạy lại trong khoảng 30 giây; bên trái giờ, VN-Index (đường xanh khi trên tham chiếu, đỏ khi dưới), số mã tăng/đứng/giảm, nhóm ngành mạnh/yếu lúc đó, thanh thời gian kéo được, tốc độ 1×/2×/4×; bên phải bản đồ nhiệt toàn HOSE theo 15 nhóm ngành (ô theo vốn hóa, màu theo %, tím trần · xanh lơ sàn), ô nào đổi màu thì lật lại. So ngang toàn HOSE, bản đồ khung giờ thanh khoản, chỉ số; tab **Lịch sử 1 năm (SSI)** (mã chưa có lịch sử thì giao diện tự tải riêng mã đó từ SSI ở chế độ nền, vài giây): **nhận định thị trường** (6 khía cạnh, Tích cực/Trung tính/Thận trọng, ngành mạnh/yếu), nến VN-Index, khối ngoại và tự doanh ròng theo ngày, đường A/D, bản đồ ngành theo kỳ, so ngang nhiều phiên |
| Hồ sơ của tôi | Tên, số lưu ký đã che, **khẩu vị rủi ro khi đặt lệnh** (radar + kết luận), điều chỉnh mặc định, xuất/xóa nhật ký, đăng xuất. **Mật khẩu không bao giờ hiển thị** |
| Dữ liệu & kiểm chứng | Nguồn dữ liệu (NEO hay SSI, vì sao), độ phủ lịch sử, chất lượng từng phiên, K1–K12, thẻ mô hình dự báo, phương pháp |
| Đăng nhập | Không bắt buộc để xem bảng giá: Trang chủ luôn trực tiếp trong giờ giao dịch. Các mục khác cần đăng nhập: **tài khoản VPBankS** (`.env` hoặc form; nhật ký gắn với tài khoản, mật khẩu không lưu) hoặc **khách** (không cần tài khoản, đầy đủ tính năng; mã khách ngẫu nhiên trong cookie phiên nên bấm F5 vẫn giữ tiến trình; đăng xuất hoặc đóng hẳn trình duyệt là dữ liệu khách bị xóa) |

Bảng giá (Trang chủ, Sàn mô phỏng) giãn hết bề ngang; rê chuột cả dòng sáng lên; rê vào mã hiện "HOSE - tên công ty" và sự kiện quyền sắp tới (🔔: ngày GD không hưởng quyền, ngày đăng ký cuối cùng); bấm ☆ để ghim mã, xem riêng các mã đã ghim ở nhóm **Danh mục của tôi** (lưu theo tài khoản).

Bấm một mã trên bảng giá (Trang chủ, Sàn mô phỏng, Thị trường chuyên sâu) mở **hộp chi tiết mã**: giá, sàn/TC/trần/TB/cao/thấp, tổng KL, GT khớp, khối ngoại ròng; thẻ **Giao dịch** (mặc định nến ngày 1 năm + nến hôm nay, MA20/MA50; chuyển sang nến/đường trong ngày; độ sâu thị trường, danh sách khớp lệnh mua/bán chủ động), **Điều kiện đặt lệnh** (radar + phân tích sơ bộ), **Chân dung & dòng tiền** (khối ngoại, quy mô, radar so với toàn HOSE) và **Lịch sử 1 năm (SSI)** (mã chưa có lịch sử thì giao diện tự tải riêng mã đó từ SSI ở chế độ nền, vài giây): nến ngày, ATR, khối lượng đến giờ
so với cùng giờ 20 phiên trước, lịch thanh khoản theo khung 15 phút, khối ngoại ròng, tỷ lệ đặt mua/đặt bán, sự kiện
quyền. Dưới phiếu kiểm tra trên sàn mô phỏng có thêm **khả năng giá chạm mức LO** trong 15/30/60 phút theo lịch sử.

Rê chuột lên bất kỳ trục nào của radar để xem điểm, mức hiện tại và ý nghĩa của từng mức.
Tên hiển thị: thêm `NEO_TEN_HIEN_THI=Tên` vào `.env` (tùy chọn).

Sự thay đổi được so theo **từng lần mở sàn ảo**, bất kể tập ngày nào hay phiên dữ liệu nào. Chỉ **kết luận** khi có
≥ 6 lần tập (mỗi lần ≥ 3 lệnh đã kết thúc) và có trục đổi ≥ 15 điểm giữa nhóm lần đầu và nhóm lần gần nhất
(`config/thong_so.json` > `tien_trien`); chưa đủ thì chỉ nhận xét theo từng lần.

## 5. Lệnh phân tích

```powershell
py cong_cu/phan_tich.py --cap-nhat          # tổng hợp các ngày chưa có
py cong_cu/phan_tich.py --xay-lai           # xây lại toàn bộ data/tong_hop.sqlite từ file ngày
py cong_cu/phan_tich.py --huan-luyen        # huấn luyện + đánh giá ngoài mẫu B2, C1, C2 (cần >= 8 phiên ĐẠT)
py cong_cu/phan_tich.py --kiem-chung        # K1–K12 + kiểm định phiếu -> bao_cao_kiem_chung/
py cong_cu/tai_lich_su.py                   # cập nhật lịch sử SSI (chỉ phần còn thiếu)
py cong_cu/tai_lich_su.py --xem             # xem độ phủ lịch sử đã có
py cong_cu/phan_tich.py --ep 2026-11-03 CAN_XEM_LAI "mất mạng 40 phút"
py cong_cu/phan_tich.py --tao-du-lieu-mau 10
```

Thêm `--thu-muc data_mau` để làm việc với dữ liệu giả lập.

**Chốt kết quả một lần** (trước khi nộp hoặc khi đã có thêm nhiều phiên): chạy kiểm chứng và huấn luyện trên toàn bộ
dữ liệu đã ghi, rồi đóng gói để bản chạy trên mạng hiện đúng kết quả đó mà không phải tự chạy lại:

```powershell
py cong_cu/phan_tich.py --kiem-chung --huan-luyen
py cong_cu/goi_du_lieu.py --dong
```

## 6. Tham số

Mọi con số chỉnh được nằm ở `config/thong_so.json` (ngưỡng màu, số phiên làm mốc, khung giờ, phí mặc định, tham số
mô hình...). Luật HOSE ở `config/luat_hose.json`. Mỗi kết quả ghi kèm mã băm cấu hình đã dùng.
Tùy chọn thu thập ở `.env`: `NEO_MODE` (auto/ws/rest), `NEO_RPS` (4), `NEO_VN30_SECONDS` (2), `NEO_HOSE_SECONDS` (10),
`NEO_INDEX_SECONDS` (5), `NEO_DATA_DIR` (data); SSI: `SSI_RPS` (8, máy chủ cho 20), `SSI_STREAM` (auto/off).
Khi WebSocket NEO chạy, REST tự giãn: VN30 và chỉ số 30 giây (chỉ để đối chiếu); toàn HOSE giữ 10 giây.
Phạm vi và độ dài lịch sử SSI: `config/thong_so.json` > `lich_su`; điểm kỷ luật thoát lệnh: `ke_hoach`; bối cảnh: `boi_canh`.

## 7. Dữ liệu ở đâu

| Tệp | Ghi bởi | Nội dung |
|---|---|---|
| `data/YYYY-MM-DD.sqlite` | thu_thap.py | Ảnh chụp thô một ngày (quote, static, idx, session, raw, event) + khớp lệnh SSI có chiều (trade) |
| `data/ssi_lich_su.sqlite` | tai_lich_su.py | Lịch sử SSI: nến phút/ngày, tổng hợp ngày từng mã và chỉ số, trần/sàn, sự kiện quyền, danh mục ngành |
| `data/tong_hop.sqlite` | phan_tich.py | Chất lượng phiên, chỉ số theo phút/khung, mẫu & thẻ mô hình, kiểm chứng |
| `data/mo_hinh/` | phan_tich.py | Mô hình đã huấn luyện + thẻ mô tả |
| `data/nhat_ky.sqlite` | giao diện | Phiếu, lệnh ảo, khớp mô phỏng, buổi tập, trọn vòng, bài tập cắt lỗ (thói quen của bạn, chỉ lưu trên máy) |
| `bao_cao_chat_luong/`, `bao_cao_kiem_chung/`, `ket_qua_kiem_thu/`, `logs/` | | Báo cáo và nhật ký chạy |

## 8. Kiểm thử tự động

```powershell
py -m pytest
```

Không gọi API thật: dùng máy chủ NEO giả (`tests/fake_neo.py`), máy chủ SSI giả (`tests/fake_ssi.py`: REST + luồng)
và dữ liệu giả lập nhỏ.

## 9. An toàn và riêng tư

- Tài khoản, mật khẩu, khóa SSI chỉ trong `.env` (đã `.gitignore`); token chỉ trong bộ nhớ; không ghi ra log/báo cáo.
- Token SSI cấp KHÔNG kèm OTP nên không có quyền giao dịch kể cả khi bị lộ; dự án không đọc Private Key.
- Không ghi địa chỉ IP vào báo cáo; báo cáo kiểm thử che tên đăng nhập, số tài khoản.
- Dữ liệu tài khoản chỉ được `cong_cu/kiem_tra_neo.py` đọc để xác nhận API, chỉ ghi số bản ghi và tên trường.
- Khi chia sẻ thư mục dự án: KHÔNG kèm `.env`; chỉ kèm `data/nhat_ky.sqlite` nếu bạn muốn chia sẻ thói quen của mình.

---

[← 3 Phương pháp](3_phuong_phap.md) · [🧭 Bản đồ tài liệu](../README.md#-bản-đồ-tài-liệu) · [5 Nhật ký API →](5_nhat_ky_kiem_chung.md)
