# 1. Đề tài: OrderTempo — thấu hiểu nhịp điệu thực thi lệnh

> [🏠 README](../README.md) · **1 Đề tài** · [2 Kiến trúc](2_kien_truc.md) · [3 Phương pháp](3_phuong_phap.md) · [4 Hướng dẫn](4_huong_dan_su_dung.md) · [5 Nhật ký API](5_nhat_ky_kiem_chung.md) · [6 Nghiệm thu](6_ma_tran_nghiem_thu.md) · [7 Kết quả](7_ket_qua_kiem_thu.md)

## Vấn đề

Kết quả đầu tư của nhà đầu tư cá nhân phụ thuộc vào hai quyết định: **mua/bán mã nào** và **đặt lệnh thế nào**. Phần
thứ hai thường bị bỏ qua, nhưng tốn tiền thật:

- **Chi phí thực hiện:** mua đuổi bằng lệnh thị trường khi sổ lệnh mỏng, spread rộng, giá đang biến động mạnh → khớp
  ở giá xấu hơn giá lúc quyết định. Khoản chênh này không hiện trên sao kê nên người đặt lệnh không thấy.
- **Dồn vốn một lần (all-in), bán hết một lần:** rủi ro chọn sai thời điểm dồn vào một mức giá.
- **Gồng lỗ, chốt lời non** (hiệu ứng phân bổ, Shefrin & Statman 1985; Odean 1998): không có kế hoạch thoát lệnh
  trước khi mua, rồi để cảm xúc quyết định.

Các ứng dụng giao dịch cho biết giá, không cho biết *lệnh của bạn đã tốt hay tệ đến đâu* và *thói quen nào làm bạn
mất tiền*.

## Người dùng

Nhà đầu tư cá nhân muốn rèn kỷ luật giao dịch; người mới cần nơi tập không mất tiền; giảng viên/môi giới cần công
cụ minh họa chi phí thực hiện. Phụ: chuyên viên phân tích dùng trang Thị trường chuyên sâu.

## Giải pháp

| Chức năng | Trả lời câu hỏi | Dữ liệu |
|---|---|---|
| Phiếu kiểm tra trước khi đặt (radar 6 trục) | "Đặt lệnh này *lúc này* có bất lợi không, so với bình thường của chính mã?" | Sổ lệnh 3 bước giá (NEO) |
| Sàn mô phỏng + máy khớp lệnh ảo, nhiều phiên | "Nếu đặt lệnh này thì khớp ở đâu, tốn bao nhiêu?" | Sổ lệnh theo thời gian (NEO); mọi phiên 1 năm từ nến 1 phút (SSI, sổ lệnh ước tính) |
| Chi phí thực hiện (implementation shortfall, VWAP) | "Mình mất bao nhiêu vì cách đặt lệnh?" | NEO |
| Nhật ký + nhận xét có bằng chứng, khẩu vị rủi ro | "Thói quen nào lặp lại? Mình có tiến bộ không?" | Nhật ký lệnh ảo |
| Lệnh điều kiện trên sàn (dừng lỗ, chốt lời, OCO, trailing) + điểm kỷ luật thoát lệnh | "Mình có giữ kỷ luật thoát lệnh không?" | Giá khớp từng ảnh chụp trên sàn |
| Nhận định thị trường, chân dung mã (radar so với toàn HOSE) | "Thị trường đang ở trạng thái nào? Mã này khác số đông HOSE ở đâu?" | Tổng hợp ngày toàn HOSE (SSI) |
| Bối cảnh lịch sử | "Hôm nay khối lượng, biến động có bất thường không? Giá có hay chạm mức LO này không?" | SSI |

## Đáp ứng bốn điều kiện tối thiểu của đề bài

1. **API là cốt lõi:** sổ lệnh 3 bước giá thu trực tiếp qua WebSocket NEO là nguyên liệu của máy khớp, phiếu kiểm
   tra và chi phí — không có nó sản phẩm không tồn tại. SSI bổ sung phần lịch sử mà NEO không cung cấp.
2. **Logic tài chính:** implementation shortfall 4 thành phần (Perold 1988), VWAP khoảng, phân loại chiều giao dịch
   Lee–Ready (1991), xếp hạng phân vị so với lịch sử chính mã, mô hình xác suất khớp, quản trị rủi ro theo % vốn và ATR.
3. **Chạy được:** thu thập tự động mỗi ngày → lưu trữ → phân tích → giao diện 8 trang; có chế độ dữ liệu giả lập để
   người chấm chạy ngay không cần tài khoản.
4. **Kiểm chứng:** K1–K12 (luật, máy khớp, chi phí, VWAP, chất lượng dữ liệu, tái lập, không nhìn trước, an toàn,
   đối chiếu NEO–SSI, Lee–Ready so với nhãn SSI), kiểm định Mann–Whitney ngoài mẫu cho phiếu kiểm tra, 174 kiểm thử
   tự động, nhật ký các lần chạy thật.

## Ý nghĩa

Biến một khoản mất mát vô hình (chi phí thực hiện, thói quen xấu) thành con số đo được, có bằng chứng, để người dùng
tự sửa — trên lệnh ảo, không rủi ro tiền thật.

## Giới hạn (nói thẳng)

- Chỉ 3 bước giá và ảnh chụp, không phải từng lệnh trong sổ; không mô phỏng tác động của lệnh lớn lên thị trường.
- Kết quả trên lệnh ảo không chứng minh hiệu quả trên lệnh thật.
- Phiên dựng từ nến 1 phút SSI: giá và khối lượng thật nhưng sổ lệnh là ước tính, thứ tự giá trong một phút theo quy
  ước (mở → thấp/cao → cao/thấp → đóng). Chấm chi phí trên các phiên này kém tin cậy hơn phiên NEO và được gắn nhãn.
- Không dự báo giá, không khuyến nghị mua bán.

---

[🧭 Bản đồ tài liệu](../README.md#-bản-đồ-tài-liệu) · [2 Kiến trúc →](2_kien_truc.md)
