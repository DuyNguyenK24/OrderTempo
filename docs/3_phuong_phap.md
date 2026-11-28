# 3. Phương pháp

> [🏠 README](../README.md) · [1 Đề tài](1_de_tai.md) · [2 Kiến trúc](2_kien_truc.md) · **3 Phương pháp** · [4 Hướng dẫn](4_huong_dan_su_dung.md) · [5 Nhật ký API](5_nhat_ky_kiem_chung.md) · [6 Nghiệm thu](6_ma_tran_nghiem_thu.md) · [7 Kết quả](7_ket_qua_kiem_thu.md)

### Hệ thống đánh giá gì

Chất lượng **thực hiện** một quyết định đặt lệnh, không đánh giá việc chọn mã. Không dự báo giá, không khuyến nghị.

### Dữ liệu: hai nguồn, chỉ tự thu thứ không lấy lại được

| Dữ liệu | Nguồn | Cách lấy |
|---|---|---|
| Sổ lệnh 3 bước giá theo thời gian, rổ VN30 | NEO WebSocket (Avro), REST 2 giây dự phòng | Tự thu mỗi phiên |
| Sổ lệnh toàn HOSE | NEO REST 10 giây | Tự thu mỗi phiên |
| Từng lệnh khớp kèm nhãn mua/bán chủ động | Luồng `trade` SSI | Tự thu mỗi phiên (nếu có khóa) |
| Nến 1 phút 1 năm, nến ngày | SSI `data/ohlc` | Tải sau 15:05 |
| Tổng hợp ngày từng mã (giá trị khớp thật, KL đặt mua/bán, số lệnh, khối ngoại, thỏa thuận) | SSI `securitiesSummary` | Tải sau 15:05 |
| Tổng hợp chỉ số (độ rộng, tự doanh, thỏa thuận; khối ngoại chỉ có KL, giá trị = 0 nên khối ngoại ròng toàn sàn cộng từ `securitiesSummary` từng mã khi ngày đã về ≥ 90% số mã) | SSI `indexSummary` | Tải sau 15:05 |
| Trần/sàn/tham chiếu các ngày cũ, sự kiện quyền, ngành ICB | SSI `masterdata`, `corporateActions`, `securitiesByBoard` | Tải sau 15:05 |

Nguyên tắc chọn nguồn: **cái gì SSI cung cấp được thì lấy từ SSI**; NEO chỉ giữ phần SSI không làm được (sổ lệnh theo
thời gian trong phiên, chỉ số và trạng thái phiên trực tiếp). Bộ thu thập không còn chụp ảnh cuối ngày từ NEO; giao
diện ngoài giờ hiển thị phiên mới nhất từ SSI khi SSI mới hơn file NEO.

Lý do: sổ lệnh theo thời gian không nguồn nào lưu lại (API lịch sử của SSI chỉ có nến), nên vẫn phải tự ghi; mọi
thứ khác lấy lại được bất kỳ lúc nào thì không tốn công thu trong phiên. Mỗi ngày NEO được chấm **ĐẠT** khi có dữ
liệu ≥ 95% thời gian phiên liên tục và lỗi ≤ 1%; chỉ phiên ĐẠT được dùng làm mốc và huấn luyện.

Lưu ý đã kiểm chứng (04/11/2026, FPT): cột "value" trong nến của SSI bằng **khối lượng × giá đóng cửa**, không phải
giá trị khớp thật (691,1 tỷ so với 677,2 tỷ của NEO; giá bình quân thật 52.815). Dự án không dùng cột này; giá trị
khớp thật lấy từ `totalMatchValue` của tổng hợp ngày hoặc từ NEO.

**Đối chiếu chéo NEO ↔ SSI.** Báo cáo chất lượng mỗi ngày có mục so bản ghi NEO cuối cùng của từng mã với tổng hợp
cuối ngày của SSI (hai nguồn độc lập): ngày 05/11/2026, tổng khối lượng khớp trùng **358/358 mã**, giá cuối trùng
357/358 mã. Tức là luồng NEO không bỏ sót khớp lệnh nào của sàn; phần "CẦN XEM LẠI" của ngày đó chỉ do bắt đầu ghi
muộn. Mục này được ghi thêm khi `tai_lich_su` chạy sau 15:05.

**Sự kiện quyền.** Giá lịch sử SSI đã được điều chỉnh quyền tính đến ngày tải (giá lẻ như 19.989,12). Các lần tải sau
chỉ nối phiên mới, nên khi một mã qua ngày GDKHQ có hệ số điều chỉnh (`corporateActions.ratio`), phần giá cũ trong
máy sẽ lệch hệ số với phần mới và tạo một bước nhảy giả. Vì vậy `tai_lich_su` tải lại cả chuỗi giá của mã đó (tổng
hợp ngày và nến ngày) để SSI điều chỉnh lại từ đầu; lợi suất, beta, biến động, ATR luôn tính trên chuỗi nhất quán.

### Mức bình thường (ba mốc)

Mỗi chỉ số được xếp hạng phân vị 0–100 so với: **M1** lịch sử của chính mã trong cùng khung 30 phút, 10 phiên ĐẠT
gần nhất trước ngày đang xét; **M2** các phút đã qua hôm nay; **M3** các mã khác cùng lúc. Hướng được xoay để số cao
luôn bất lợi. Màu: dưới 75 xanh, 75–90 vàng, từ 90 đỏ. Spread so trong cùng mã theo số bước giá; spread 1 bước
giá (nhỏ nhất có thể) luôn xanh.

### Phiếu kiểm tra (6 trục, không có điểm tổng)

R1 chi phí chênh lệch · R2 độ mỏng sổ lệnh (kèm tỷ lệ lệnh/độ sâu) · R3 độ mạnh tay (luật) · R4 biến động 5 phút ·
R5 sát trần/sàn · R6 thời điểm (phiên không hủy được, sát giờ nghỉ, khung giờ thanh khoản kém theo B2).

Ba trục R3, R5, R6 tính theo luật (không phải phân vị), nhưng đều ra một thang 0–100 liên tục hoặc theo bậc cố định
và dùng chung ngưỡng màu 75/90 với ba trục còn lại:

**R3 Độ mạnh tay** (`phieu._diem_r3`): mức độ lệnh "trả giá" để khớp ngay, đo bằng số bước giá phải ăn.

| Điểm | Tình huống |
|---|---|
| 0 | LO xếp hàng chờ (giá chưa chạm phía đối ứng) |
| 25 | LO đặt trong khoảng chênh lệch mua–bán (cải thiện giá tốt nhất cùng phía) |
| 50 | Khớp ngay ở bước giá đối ứng tốt nhất; hoặc lệnh ATO/ATC |
| 75 | Ăn sang 2–3 bước giá đối ứng |
| 100 | MTL cần ăn quá 3 bước giá đang hiển thị (phần còn lại thành LO) |

Số bước giá lấy từ ước tính khớp tức thời trên sổ lệnh tại thời điểm đặt (`khop.uoc_tinh_chu_dong`).

**R5 Sát trần/sàn** (`phieu.diem_r5`). Gọi n = số bước giá còn lại đến trần (lệnh mua) hoặc sàn (lệnh bán), g = giá
khớp gần nhất, b(g) = bước giá, B = biên độ của mã (% , HOSE ±7%):

    k = 100 · n · b(g) / g                        (khoảng cách tính bằng % giá)
    R5 = max(0, 100 · (1 − k / (B/2)))             (giảm tuyến tính, về 0 khi cách từ nửa biên độ trở lên)
    R5 = max(R5, 90)  nếu n ≤ 3 bước (r5_buoc_sat)
    R5 = 100          nếu phía đối ứng đã trắng (giá đứng trần/sàn)

**R6 Thời điểm** (`phieu.lap_phieu`): lấy điểm lớn nhất của các điều kiện đang đúng:

| Điều kiện | Điểm |
|---|---|
| Lệnh trong phiên ATO/ATC (không hủy được) | 75 |
| 09:15–09:30, 15 phút đầu phiên liên tục | 50 |
| LO chờ, còn ≤ 5 phút (r6_phut_truoc_nghi) là hết phiên liên tục sáng/chiều | 75 |
| Khung 30 phút hiện tại theo dự báo B2: hạng thanh khoản trong các khung còn lại của ngày, kém nhất = 90, tốt nhất = 0 (`du_bao.diem_r6_khung`) | 0–90 |

**Hiệu chỉnh ngưỡng bằng dữ liệu.** Kiểm định P1 lưu điểm của cả 6 trục cho mỗi lệnh ảo kiểm tra; `hieu_chinh_nguong`
chia điểm từng trục thành các dải 0–25, 25–50, 50–75, 75–90, 90–100, báo trung vị chi phí thực hiện mỗi dải và hệ số
Spearman điểm–chi phí. Ngưỡng 75/90 (và các bậc của R3, R5, R6) được giữ khi chi phí tăng dần theo dải; nếu không, đó là
căn cứ để chỉnh `config/thong_so.json > phieu`. Bảng hiển thị ở trang Dữ liệu & kiểm chứng.

**Số phiên cần để thoát vị thế** (dòng dưới phần tóm tắt của phiếu): khối lượng lệnh ÷ (khối lượng khớp bình quân
20 phiên trước phiên đang xét × tỷ lệ tham gia 10%). Ý nghĩa: nếu không muốn chiếm quá 10% khối lượng khớp mỗi phiên
(để lệnh của mình không tự đẩy giá), thì cần bao nhiêu phiên mới mua đủ hoặc bán hết khối lượng này. Bình quân lấy từ
nến ngày SSI, không gồm phiên đang chạy (không nhìn trước); thiếu một trong 20 phiên thì không ước tính. Màu: ≤ 1 phiên
bình thường, ≤ 5 phiên cần chú ý, hơn 5 phiên bất thường (`config/thong_so.json`, `phieu.ty_le_tham_gia_pct`,
`phieu.thoat_nguong_phien`). Tỷ lệ 10% là quy ước thận trọng thường dùng khi đo thanh khoản danh mục, không phải quy
định của sàn.

### Máy khớp lệnh ảo

Lệnh có hiệu lực từ ảnh chụp kế tiếp. Lệnh chủ động ăn lần lượt các mức đối ứng. Lệnh chờ đứng cuối hàng; khớp khi
có giao dịch xuyên giá, khi bên kia xuống tới giá mình, hoặc khi khối lượng bên kia chủ động đánh vào mức giá của
mình đã vượt hàng đợi. Chiều chủ động: dùng nhãn mua/bán của luồng khớp lệnh SSI khi luồng đó phủ đủ phút ấy (tổng
khối lượng lệch ≤ 10% so với khối lượng sàn), ngược lại suy theo Lee & Ready (1991). Kịch bản **thận trọng** (số chính) không coi hủy lệnh
phía trước là tiến lên; kịch bản **lạc quan** (cận trên) có coi. ATO/ATC khớp tại giá xác định; LO bằng đúng giá:
thận trọng không khớp, lạc quan khớp.

**Đặc tả chi tiết** (`src/phan_tich/lenh/khop.py`, `src/luat/hose.py`, tham số `config/luat_hose.json`, `thong_so.json > khop`):

| Hạng mục | Quy tắc |
|---|---|
| Kiểm tra trước khi nhận lệnh | Bước giá HOSE: 10 đ (giá < 10.000), 50 đ (< 50.000), 100 đ (từ 50.000) — L03. Lô chẵn bội số 100, lô lẻ không mô phỏng — L05. Tối đa 500.000 cổ phiếu/lệnh — L06. Trong biên độ trần/sàn ±7% — L04. Loại lệnh đúng phiên (ATO: LO, ATO; liên tục: LO, MTL; ATC: LO, ATC) — L02. Đủ sức mua ảo — L09; đủ cổ phiếu đã về T+2 để bán — L10 |
| Độ trễ | Lệnh và lệnh hủy có hiệu lực từ ảnh chụp kế tiếp (`do_tre_anh` = 1) |
| Khớp chủ động | Ăn lần lượt 3 bước giá đối ứng, mỗi bước tối đa KL đang hiển thị; mỗi lần ăn là một bản ghi khớp (giá, KL, giờ) |
| Khớp một phần | Lệnh có trạng thái DANG_CHO → KHOP_MOT_PHAN → KHOP_DU; hoặc DA_HUY (người dùng hủy), HUY_TU_DONG, HET_HAN. Phần chưa khớp vẫn chờ ở giá của mình và tính vào chi phí cơ hội |
| MTL | Ăn đến trần (mua) hoặc sàn (bán); phần còn lại thành LO ở giá khớp cuối ±1 bước giá. Không có đối ứng → hủy tự động |
| ATO/ATC | Khớp toàn bộ tại giá mở/đóng cửa xác định nếu phiên có khớp; ATO còn dư bị hủy sau phiên mở cửa. LO đặt đúng giá xác định: TT không khớp, LQ khớp |
| Lệnh chờ | KL đứng trước = KL hiển thị tại giá mình lúc bắt đầu chờ (giá ngoài 3 bước: lấy KL bước cuối, gắn cờ Q_UOC_LUONG). Hàng đợi giảm theo KL chủ động đánh vào đúng giá; khớp hết khi có giao dịch xuyên giá |
| Dữ liệu đứt quãng | Hai ảnh cách nhau > 60 giây (`khoang_trong_giay`): không cho hàng đợi tiến, gắn cờ KHOANG_TRONG |
| Lệnh lớn | KL > 20% KL bước giá đối ứng tốt nhất (`canh_bao_lenh_lon_pct`): gắn cờ LENH_LON, vì máy không mô phỏng tác động giá của chính lệnh |
| Phí, thuế | Phí giao dịch mặc định 0,15% giá trị khớp mỗi chiều (chỉnh khi mở sàn); thuế bán 0,1% giá trị bán. Mua giữ tiền tạm (KL × giá đặt, MTL × giá trần) + phí; bán cộng tiền sau phí và thuế |
| T+2 | Cổ phiếu mua về tài khoản 13:00 phiên T+2; trước đó không bán được (L10) |

### Rủi ro danh mục ảo

`src/phan_tich/mo_phong/rui_ro.py`, hiển thị ở thẻ Danh mục của sàn mô phỏng; tham số `thong_so.json > rui_ro`. Chỉ dùng
lịch sử SSI các phiên **trước** ngày đang mô phỏng (không nhìn trước).

| Chỉ số | Công thức | Đọc |
|---|---|---|
| HHI tập trung | Σ wᵢ², wᵢ = giá trị mã i / tổng giá trị cổ phiếu; số mã hiệu dụng = 1/HHI | < 0,15 phân tán, 0,15–0,25 vừa, > 0,25 tập trung (thang 0–1 của DOJ/FTC 2010) |
| HHI ngành | Như trên với w = tỷ trọng từng ngành (ngành theo SSI masterdata; mã chưa có ngành là một nhóm riêng, không gộp) | Cùng ngưỡng; kèm ngành lớn nhất và tỷ trọng |
| Tỷ trọng tiền mặt | Tiền mặt / tổng tài sản ảo | Phần vốn chưa chịu rủi ro giá |
| Tỷ trọng mã lớn nhất | Giá trị mã lớn nhất / tổng giá trị cổ phiếu | |
| VaR 95% 1 ngày | Mô phỏng lịch sử (Jorion 2007): lãi/lỗ_t = Σ giá trị đang nắmᵢ × lợi suất ngàyᵢ,t trên 250 phiên gần nhất mọi mã đều có giá (tối thiểu 60); VaR = − phân vị 5% | Lỗ 1 ngày chỉ bị vượt ~1 trong 20 ngày nếu tương lai giống quá khứ |
| ES 95% | Lỗ trung bình của các ngày tệ hơn VaR (Artzner và cộng sự 1999) | Đuôi rủi ro mà VaR bỏ qua |
| Thời gian bán hết | KL đang nắm / (20% × KL khớp trung bình 20 phiên) cho từng mã; danh mục = mã lâu nhất | Bán vượt ~10–25% ADV thường làm giá xấu đi rõ (Almgren & Chriss 2000) |

Mã thiếu lịch sử (< 60 phiên) được liệt kê và loại khỏi VaR. Lợi suất dùng giá đã điều chỉnh quyền của SSI.

### Chi phí thực hiện

Implementation shortfall (Perold 1988) so với **giá quyết định** (giá giữa lúc bạn chốt ý định lệnh):
chậm trễ + khớp lệnh + cơ hội + phí/thuế. Kèm VWAP khoảng (Berkowitz, Logue & Noser 1988) tính chính xác từ
lũy kế của sàn, và dòng tham khảo "phần do VN30 biến động chung" = β·ΔVN30, với β của từng mã ước từ lợi suất ngày
60 phiên trước so với VN30, điều chỉnh Blume (1971): 0,67·β + 0,33, chặn [0,2; 2,5]; thiếu lịch sử thì β = 1.
Công thức: chậm trễ = s·Σqᵢ·(P_a − P_d) (chỉ phần đã khớp), khớp lệnh = s·Σqᵢ·(pᵢ − P_a), cơ hội = s·(X − Σqᵢ)·(P_e − P_d);
tổng ba phần + phí/thuế đúng bằng implementation shortfall (kiểm chứng K3). Trọn vòng mua–bán ghép FIFO, tách
phần quyết định (không chấm) khỏi phần thực hiện.

### Huấn luyện viên

Bộ luật có bằng chứng (Barber & Odean 2000, 2008; Harris 2003): đuổi giá, bỏ qua cảnh báo, mạnh tay khi spread
rộng, chi phí so với 4 cách đặt khác, lỡ cơ hội, chọn giờ kém. Cần ≥ 10 lệnh; tối đa 3 nhận xét, mỗi nhận xét chỉ ra
được các lệnh làm căn cứ.

### Dự báo điều kiện thực hiện

B2 khung giờ thanh khoản (hồ sơ trung vị × hệ số hôm nay có co), C1 xác suất khớp lệnh chờ (hồi quy logistic có
phạt L2, nhãn từ máy khớp thận trọng), C2 chi phí 4 cách đặt (mô phỏng tại thời điểm quá khứ tương tự). Chia theo
thời gian: 70% phiên đầu huấn luyện, 30% phiên cuối kiểm tra ngoài mẫu; chỉ dùng khi thắng mốc ngây thơ.

### Kiểm chứng

K1 luật · K2 máy khớp · K3 chi phí · K4 VWAP · K5 chất lượng · K6 chiều giao dịch · K7 độ nhạy · K8 tái lập ·
K9 không nhìn trước · K10 an toàn (chặn đường giao dịch của cả NEO và SSI, quét bí mật) · **K11** số liệu cả ngày NEO
so với tổng hợp ngày SSI (khối lượng khớp lệch ≤ 0,5% và mở/cao/thấp trùng ở ≥ 95% mã-ngày) · **K12** chiều chủ động
theo phút: Lee–Ready trên sổ lệnh NEO so với nhãn mua/bán chủ động của luồng khớp lệnh SSI (báo cáo tỷ lệ trùng) ·
P1 phiếu có báo trước chi phí không (Mann–Whitney một phía, ngoài mẫu).

### Hạn chế

Chỉ 3 bước giá và ảnh chụp (trên HOSE cả NEO và SSI đều chỉ có 3 bước); không mô phỏng tác động của lệnh lớn;
phiên dựng từ nến 1 phút SSI có sổ lệnh ước tính và thứ tự giá trong phút theo quy ước; phí VPBankS và giờ
cổ phiếu về T+2 là tham số chưa xác minh; kết quả trên lệnh ảo không chứng minh hiệu quả trên lệnh thật.

*Không phải khuyến nghị đầu tư.*

## Chia mua, chia bán (không all-in)

Nhà đầu tư chuyên nghiệp không dồn toàn bộ vốn vào một lệnh mà giải ngân và chốt lời theo nhiều phần
(thường 3–5 lần). Lý do: (1) rủi ro chọn sai thời điểm được chia nhỏ, phần vốn còn lại vẫn mua được ở giá tốt
hơn; (2) lệnh nhỏ so với độ sâu sổ lệnh ít bị trượt giá (gắn với trục R2 Độ mỏng sổ lệnh); (3) tránh quyết định
cực đoan theo cảm xúc. Slide môn Phân tích chứng khoán (phần "Chu kỳ tâm lý") minh họa đúng hai trạng thái cực
đoan này: giai đoạn Niềm tin "Time to get fully invested" (dồn hết vốn) và giai đoạn Đầu hàng "I'm getting 100%
out of the market" (bán hết một lần).

Hệ thống áp dụng ở ba chỗ (ngưỡng trong `config/thong_so.json > phan_bo`, tính theo % tổng tài sản ảo):

| Chỗ | Quy tắc |
|---|---|
| Phiếu kiểm tra (trước khi đặt) | C05: một lệnh mua dùng ≥ 50% tổng tài sản ảo (all-in). C06: một lệnh bán ≥ 90% số cổ phiếu đang nắm và ≥ 15% tài sản. Chỉ cảnh báo, không chặn |
| Nhận xét sau mỗi lần tập | Nêu lệnh all-in (kèm số hiệu lệnh); ghi nhận khi bạn chia mua một mã thành ≥ 2 lần với lần lớn nhất ≤ 60% giá trị mua, kèm giá vốn bình quân so với lần mua đầu; tương tự cho chia bán |
| Khẩu vị rủi ro (trục K7 "Dồn vốn một lần") | Lệnh mua lớn nhất / tổng tài sản ảo của mỗi lần tập, ×2, tối đa 100; trung bình các lần tập |

## Khối lượng xác nhận biến động giá (phần phân tích sơ bộ của hồ sơ mã)

Theo nguyên lý phân tích khối lượng (slide môn Phân tích chứng khoán, phần "Phân tích khối lượng"): biến động
giá đi kèm khối lượng tăng được coi là được xác nhận; biến động với khối lượng thấp là thiếu xác nhận. Hệ thống
so giá trị khớp đến hiện tại với mức trung bình cả phiên của 10 phiên trước, nhân với tỷ lệ thời gian khớp lệnh đã
qua; ≥ 1,2 lần là "được xác nhận", ≤ 0,8 lần là "chưa được xác nhận" (chỉ khi giá đổi từ 1% trở lên so với tham
chiếu). Đây là mô tả trạng thái để đặt lệnh cẩn trọng hơn, không phải tín hiệu mua bán.


## Bối cảnh lịch sử (SSI): so với chính mã đó

Không dự báo giá. Chỉ dùng các phiên TRƯỚC ngày đang xét (không nhìn trước). Tham số: `config/thong_so.json > boi_canh`.

| Chỉ số | Cách tính |
|---|---|
| Khối lượng tương đối | KL lũy kế đến giờ hiện tại ÷ trung bình KL lũy kế đến cùng giờ của 20 phiên trước (relative volume). ≥ 1,8 là cao bất thường, ≤ 0,5 là thấp bất thường |
| Biên độ tương đối | (cao − thấp)/giá của 30 phút gần nhất ÷ trung bình cùng cửa sổ giờ của 20 phiên trước |
| Khả năng giá chạm mức LO | Trong 120 phiên trước, mọi phút bắt đầu trong ±30 phút quanh giờ hiện tại: tỷ lệ số lần giá thấp nhất (lệnh mua) / cao nhất (lệnh bán) trong 15, 30, 60 phút kế tiếp đi xa ít nhất bằng khoảng cách từ giá hiện tại đến giá đặt. Chỉ trong cùng phiên. Chạm giá là điều kiện CẦN để khớp, chưa đủ (còn hàng đợi) |
| Lịch thanh khoản | Tỷ trọng KL từng khung 15 phút trong ngày, trung bình 20 phiên; gợi ý chia lệnh vào các khung có tỷ trọng cao nhất còn lại, cách nhau ≥ 30 phút, bỏ ATC |
| ATR 14 phiên | Biên độ thực trung bình (Wilder 1978), làm mượt hàm mũ α = 1/14, theo % giá đóng cửa gần nhất |
| Mất cân bằng sổ lệnh (WOBI) | (Σwᵢ·KL muaᵢ − Σwᵢ·KL bánᵢ) / tổng, trọng số 1 / 0,5 / 0,25 cho bước 1–3 (theo Cont, Kukanov & Stoikov 2014). Mô tả áp lực tức thời, không phải tín hiệu |
| Thanh khoản Amihud | ILLIQ (Amihud 2002) 20 phiên, diễn giải ngược thành "≈ X tỷ đồng giao dịch thì giá đi 1%" |
| Tóm tắt 20 phiên | GT khớp thật bình quân, khối ngoại ròng, tỷ lệ KL đặt mua/đặt bán, KL bình quân mỗi lệnh đặt mua |

## Sàn mô phỏng trên mọi phiên trong 1 năm (phiên dựng từ nến 1 phút SSI)

SSI không lưu sổ lệnh quá khứ, chỉ nến 1 phút. Với ngày không có file NEO, `src/du_lieu/phien_ssi.py` đổi mỗi nến
thành 4 ảnh chụp cùng định dạng NEO theo thứ tự mở → thấp → cao → đóng (nến tăng) hoặc mở → cao → thấp → đóng (nến
giảm), chia đều khối lượng của phút. Sổ lệnh **ước tính**: spread = clip(round((cao − thấp)/bước giá − 1), 1, 4) bước giá, hiệu chỉnh trên
sổ lệnh NEO thật ngày 05/11 (sai số tuyệt đối trung bình 0,27 bước so với 0,33 khi cố định 1 bước; Corwin–Schultz
2012 cho 0,31); giá vừa đi lên thì giá khớp nằm ở bán 1, ngược lại ở mua 1; mỗi bước ~30% khối lượng phút, bên cùng
chiều nến dày hơn (×1,2 / ×0,8). Các trục chấm dựa trên sổ lệnh (K2, K4, nhận xét "mạnh tay khi spread rộng")
bỏ qua lệnh đặt trên phiên này. Trần/sàn/tham chiếu lấy từ SSI. File ghi vào `data/ssi_phien/` (meta `nguon=ssi_phut`),
không trộn với file NEO; ô chọn ngày đánh dấu * các ngày thiếu dữ liệu ghi từng giây. Giá và khối lượng là thật nên lệnh điều kiện (kích hoạt
theo đường giá) đáng tin; chi phí khớp chỉ mang tính tham khảo.

## Nhiều phiên nối tiếp và T+2

"Sang phiên kế tiếp" chạy nốt phiên hiện tại tới hết giờ (lệnh chờ vẫn khớp được như sàn thật; phần chưa khớp hết
hiệu lực sau ATC) rồi mở phiên giao dịch sau trong cùng một **chuỗi**. Bấm "Kết thúc mô phỏng" hoặc đóng tab giữa
phiên quá khứ cũng vậy: lệnh chờ vẫn được khớp tiếp tới hết phiên, giờ đóng sàn ghi lại vẫn là lúc bấm. Mang
sang: tiền mặt và từng lô cổ phiếu kèm giờ về tài khoản (lô mua phiên T về 13:00 phiên T+2, `luat_hose.json`). Lãi/lỗ
mỗi phiên = tài sản cuối phiên − tài sản đầu phiên (cổ phiếu theo giá cuối phiên trước), nên cộng các phiên ra lãi/lỗ
cả chuỗi.

## Lệnh điều kiện trên sàn và điểm kỷ luật thoát lệnh

Mở rộng từ "kỷ luật đặt lệnh" sang "kỷ luật thoát lệnh": lỗi phổ biến của nhà đầu tư cá nhân là **gồng lỗ, chốt lời
non** — hiệu ứng phân bổ (Shefrin & Statman 1985; Odean 1998). Cho cổ phiếu đang nắm, người dùng đặt dừng lỗ (stop),
dừng lỗ giới hạn (stop limit), chốt lời, OCO hoặc trailing stop (`src/phan_tich/mo_phong/lenh_dk.py`). Mỗi nhịp đồng
hồ sàn ảo, máy duyệt giá khớp của các ảnh chụp mới:
- Dừng lỗ/trailing chạm → lệnh bán MTL (ngoài phiên liên tục: LO ở giá sàn). Stop limit → LO ở giá giới hạn.
  Chốt lời → LO ở giá chốt lời. Lệnh bán sinh ra đi qua đúng máy khớp, phí, thuế như lệnh tay.
- Trailing: mức dừng = đỉnh giá khớp kể từ khi đặt − khoảng trailing.
- Một ảnh chạm cả hai mức: dừng lỗ trước (bi quan).
- **T+2:** chạm khi cổ phiếu chưa về → chờ, bán ngay khi về (rủi ro khoảng trống, như thật).
- Mọi lần sửa mức dừng/chốt được ghi lại (kèm "đang lỗ hay không") để chấm D5. **Không gọi API lệnh điều kiện thật.**

Mỗi vị thế trong chuỗi được chấm ở trang Xem lại; mã đã mua mà không đặt lệnh điều kiện nào bị tính "không có dừng lỗ".

**Điểm kỷ luật** = % tiêu chí đạt trong các tiêu chí áp dụng được (tham số `ke_hoach`):

| Mã | Tiêu chí | Căn cứ |
|---|---|---|
| D1 | Có dừng lỗ ngay từ đầu | Quản trị rủi ro cơ bản |
| D2 | Rủi ro mỗi lệnh ≤ 2% vốn: KL × (giá mua − dừng lỗ) | Quy tắc 1–2% vốn (Elder 1993; Tharp 2007) |
| D3 | Khoảng dừng lỗ từ 0,5 đến 3 lần ATR | Dừng lỗ theo biến động (Wilder 1978) |
| D4 | Tỷ lệ lời/lỗ kỳ vọng ≥ 1,5 (khi có chốt lời cố định) | Kỳ vọng dương cần lời/lỗ đủ lớn |
| D5 | Không hạ dừng lỗ khi đang lỗ | Gồng lỗ — hiệu ứng phân bổ |
| D6 | Không bán tay khi lãi < 1R trong khi kế hoạch có mục tiêu xa hơn | Chốt lời non — hiệu ứng phân bổ |

Thư viện `lenh_dieu_kien.py` còn có phép so sánh với các phương án đối chứng và kiểm định trên 80 điểm mua ngẫu
nhiên (dùng trong kiểm thử, không còn trang riêng).

## Nhận định thị trường và chân dung mã (`src/phan_tich/thi_truong/nhan_dinh.py`)

Mô tả trạng thái bằng quy tắc cố định, **không dự báo, không khuyến nghị**. Sáu khía cạnh, mỗi cái +1 / 0 / −1:

| Khía cạnh | +1 | −1 |
|---|---|---|
| Xu hướng VN-Index | Giá > MA20 > MA50 | Giá < MA20 < MA50 |
| Độ rộng | ≥ 60% cổ phiếu HOSE trên MA20 của chính nó | ≤ 40% |
| Thanh khoản | GT khớp TB5 ≥ 1,15 × TB20 và chỉ số tăng 5 phiên | như trên nhưng chỉ số giảm |
| Khối ngoại / Tự doanh | Ròng 5 và 20 phiên cùng dương | cùng âm |
| Biến động | Biến động 20 phiên ≤ 0,8 × 120 phiên | ≥ 1,3 × |

Tổng ≥ 2: Tích cực; ≤ −2: Thận trọng; còn lại Trung tính. Kèm hai ngành mạnh/yếu nhất 20 phiên (bình quân theo giá trị
khớp, bỏ 1/4 ngành nhỏ nhất). Căn cứ: đường trung bình và độ rộng thị trường (Murphy 1999), khối lượng xác nhận xu hướng.

**Chân dung mã:** hạng phân vị (0–100) của mã so với mọi cổ phiếu HOSE có ≥ 20 phiên, trên 6 trục: thanh khoản (GT khớp
TB 20 phiên), biến động (độ lệch chuẩn lợi suất ngày 20 phiên), động lượng 20 phiên, xu hướng (giá / TB 60 phiên),
khối ngoại (mua ròng 20 phiên / GT khớp), áp lực đặt mua (KL đặt mua / KL đặt bán 20 phiên). Mức: < 25 Thấp, 25–75
Trung bình, ≥ 75 Cao; câu nhận xét chỉ nêu các trục ở hai đầu.

## Các điểm đã soát và sửa ngày 16/11/2026

- **Khối lượng đặt và số lệnh đặt (tổng hợp ngày SSI).** Trường `totalBuy`/`totalSell` là SỐ LỆNH, `totalTradeBuy`/
  `totalTradeSell` là KHỐI LƯỢNG (ACB 13/11/2026: 7.918 lệnh, 35,8 triệu cp đặt mua, khớp 10,1 triệu). Bản trước ghi
  ngược hai cột nên "Áp lực đặt mua" thực ra là tỷ lệ số lệnh và "KL mỗi lệnh mua" ra 0. Nay ghi đúng, dòng cũ được đổi
  lại khi mở kho (`lich_su.kl_va_so_lenh`).
- **Lợi suất ngày dùng giá tham chiếu.** Biến động, động lượng 20 phiên, xu hướng 60 phiên, Amihud của chân dung mã,
  độ rộng và ngành mạnh/yếu của nhận định thị trường, % giá khung 1 phiên/5 phiên của Xu hướng: tính trên
  thay đổi so với giá tham chiếu của sàn (`nhan_dinh.gia_dieu_chinh`). Trước đó dùng giá đóng cửa chưa điều chỉnh nên
  ngày giao dịch không hưởng quyền thành một phiên giảm giả (SJD: động lượng −11,1% → +0,4%, biến động 2,82 → 0,74).
- **Xếp hạng.** Điểm và thứ hạng là trung bình 4 trục điều kiện thực hiện (thanh khoản, ổn định thanh khoản, biến
  động giá thấp, tác động giá thấp). Khối ngoại và áp lực đặt mua là chiều dòng tiền, chỉ hiển thị tham khảo.
- **Thanh khoản so với thường lệ đến giờ này** (phân tích sơ bộ): so với khối lượng lũy kế cùng giờ của 20 phiên
  trước (nến 1 phút SSI), không còn giả định khối lượng rải đều theo thời gian.
- **Điểm chỉ số ước tính (bộ ghi SSI).** Chỉ ước tính khi ≥ 80% vốn hóa đã có giá khớp, tính trên phần có giá. Trước
  đó mã chưa có giá bị coi như đứng tham chiếu nên bật bộ ghi giữa giờ nghỉ trưa làm đường chỉ số rơi về tham chiếu.
- **Xu hướng** còn 4 khung: 10 phút, Phiên sáng/Phiên chiều (buổi đang diễn ra so với buổi liền trước), 1 phiên,
  5 phiên. **Xem nhanh** phát lại được mọi ngày có nến 1 phút SSI (ngày cũ hơn 30 ngày chỉ có rổ VN30).

---

[← 2 Kiến trúc](2_kien_truc.md) · [🧭 Bản đồ tài liệu](../README.md#-bản-đồ-tài-liệu) · [4 Hướng dẫn →](4_huong_dan_su_dung.md)
