"""
Khung chung của mọi trang: CSS (nền đen, đen xám, nhấn xanh dương), thanh điều hướng trên cùng + nút menu 3 gạch,
chân trang. Điều hướng dùng st.navigation(position="hidden") + st.page_link do ta tự vẽ.
"""

import streamlit as st

from src.phan_tich.mo_phong import dong_ho as DH
from src.luat import hose as H

from src.giao_dien.thanh_phan import bang_gia as BG
from src.giao_dien.thanh_phan.chung import gian, CHAN_TRANG, gio, slug

TRANG: dict = {}          # tên -> st.Page (app.py đăng ký mỗi lần chạy)

MENU = [("gioi_thieu", "Giới thiệu", "Sản phẩm làm gì, đo cái gì, dữ liệu từ đâu"),
        ("trang_chu", "Trang chủ", "Chỉ số thị trường và bảng giá điện tử"),
        ("san", "Sàn mô phỏng", "Giao dịch ảo nhiều phiên, dừng lỗ, chốt lời; nhật ký huấn luyện"),
        ("xem_lai", "Xem lại lần mô phỏng", "Lệnh, radar, nhận xét của từng lần tập"),
        ("thi_truong", "Thị trường chuyên sâu", "So ngang toàn HOSE, lịch sử, dòng tiền khối ngoại, tự doanh"),
        ("ho_so", "Hồ sơ của tôi", "Hồ sơ hành vi đặt lệnh, điều chỉnh mặc định, dữ liệu của bạn"),
        ("du_lieu", "Dữ liệu & kiểm chứng", "Chất lượng phiên, kiểm chứng mô hình, phương pháp"),
        ("dang_nhap", "Đăng nhập", "Tài khoản VPBankS hoặc khách")]
ICON = {"gioi_thieu": "info", "trang_chu": "home", "san": "candlestick_chart", "xem_lai": "history",
        "thi_truong": "monitoring", "ho_so": "person", "du_lieu": "fact_check", "dang_nhap": "login"}
# mục con (thẻ/phần) của từng trang trong mục lục; trang đích đọc ?the=<slug> để mở đúng mục (chung.the_tu_dia_chi)
CON = {"trang_chu": BG.NHOM,
       "san": ["Mở sàn mô phỏng", "Tổng quan & thói quen", "Tiến triển qua các lần tập", "Lịch sử các lần mô phỏng"],
       "thi_truong": ["Toàn cảnh", "Xem nhanh", "Xu hướng", "Thanh khoản & vi cấu trúc", "Khung giờ thanh khoản",
                      "Chỉ số", "Lịch sử"],
       "du_lieu": ["Tổng quan", "Sơ đồ hoạt động", "Nguồn dữ liệu", "Phiên dữ liệu", "Cách tính", "Máy khớp lệnh",
                   "Kiểm chứng", "Mô hình dự báo", "Hạn chế"]}
TIEU_CON = {"trang_chu": "Bảng giá", "san": "Bắt đầu và nhật ký", "thi_truong": "Các thẻ phân tích",
            "du_lieu": "Các phần"}
THANH = ["gioi_thieu", "trang_chu", "san", "thi_truong", "ho_so"]

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');   /* @import phải đứng đầu, nếu không trình duyệt bỏ qua phông */
/* Không làm mờ phần đang cập nhật: trang tự làm mới mỗi giây nên hiệu ứng mờ-sáng của Streamlit gây nhấp nháy */
/* chỉ khung bọc phần tử, KHÔNG ép cả phần tử con: chữ chú thích (vốn mờ 60%) sẽ sáng lên mỗi lượt làm mới = nhấp nháy */
[data-stale="true"], .stale-element {opacity:1 !important; transition:none !important; filter:none !important;}
/* thanh thẻ, đầu mục mở rộng: Streamlit gắn riêng cho khung tablist / summary hiệu ứng mờ dần (opacity 1s, trễ 0.5s) khi lượt vẽ còn chạy; máy chủ
   chậm (lượt vẽ > 0.5s) là thanh thẻ mờ đi rồi sáng lại sau mỗi lượt làm mới = nháy kiểu "đang chờ" */
[data-testid="stTabs"] [role="tablist"], [data-testid="stTabs"] [role="tab"], [data-testid="stExpander"] summary{
  opacity:1 !important;transition:none !important;}
/* con trỏ chữ (caret) chỉ hiện trong ô nhập; nhãn thẻ không bôi đen được */
.stApp *:not(input):not(textarea):not([contenteditable="true"]){caret-color:transparent;}
[data-testid="stTab"]{user-select:none;cursor:pointer;}
/* mốc ẩn, đoạn script: không chiếm chỗ */
[data-testid="stElementContainer"]:has(.kl-an){display:none !important;}
/* màn chờ đổi thẻ (chung.moc_the): nội dung cũ mờ đi, nhãn "Đang tải" ngay dưới thanh thẻ */
[data-testid="stTabs"].kl-doi{position:relative;overflow:visible !important;}
.kl-cho-the{position:absolute;left:50%;top:calc(100% + 14px);transform:translateX(-50%);z-index:20;pointer-events:none;
  padding:0 16px;border-radius:12px;background:#151b26;border:1px solid #2a3446;box-shadow:0 8px 22px rgba(0,0,0,.4);}
.kl-cho-the .kl-cho{padding:10px 2px;gap:12px;font-size:14px;}
.kl-cho-the .kl-cho .nen{height:22px;} .kl-cho-the .kl-cho .nen i{height:22px;width:5px;}
.stApp .kl-doi-nd{opacity:.35 !important;pointer-events:none;transition:opacity .12s;}
.stApp, .stApp p, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp label, .stApp button, .stApp input,
.stApp textarea, .stApp td, .stApp th, .stApp div, .stApp a, .stApp span:not([data-testid="stIconMaterial"]):not([class*="material"])
  {font-family:'Inter',system-ui,sans-serif;}
[data-testid="stIconMaterial"]{font-family:'Material Symbols Rounded' !important;}
.stApp{font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased;}
.stApp code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace !important;font-size:.9em;background:#171c26;
  color:#c9cfdb;border:1px solid #222938;border-radius:5px;padding:1px 5px;}
.stApp h1, .stApp h2, .stApp h3{letter-spacing:-.012em;}
/* Streamlit Cloud gắn nút Share/ghim/sửa vào thanh công cụ, làm khung đầu trang (cao 60px, nằm trên cùng) che hết
   thanh điều hướng riêng: bỏ thanh công cụ và cho mọi cú bấm xuyên qua khung đầu trang. */
[data-testid="stHeader"]{background:transparent;height:0 !important;min-height:0 !important;pointer-events:none !important;}
[data-testid="stToolbar"]{display:none !important;}
.st-key-_ck_khach{display:none !important;}
.st-key-kl_cho_tai{max-width:820px;}
.block-container{padding:0 1.5rem 2rem !important;max-width:none !important;}
[data-testid="stMain"] .block-container > [data-testid="stVerticalBlock"]{gap:.85rem;}
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"]{display:none;}
.stMarkdown a, a{color:#7aa7ff !important;} .stMarkdown a:hover{color:#a9c6ff !important;}
.element-container:has(> .stHtml script), [data-testid="stElementContainer"]:has(script),
[data-testid="stElementContainer"]:has([data-testid="stMarkdownContainer"] > style:only-child){display:none;}
/* chọn chế độ khi mở sàn: hai thẻ */
.st-key-ms_kieu [role="radiogroup"]{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px;}
.st-key-ms_kieu [role="radiogroup"] > label{border:2px solid #2c2e35;background:#11151d;border-radius:12px;padding:18px 18px;
  align-items:flex-start;margin:0;}
.st-key-ms_kieu [role="radiogroup"] > label:has(input:checked){border-color:#4f8cff;background:#141f36;}
.st-key-ms_kieu [role="radiogroup"] > label p{font-size:16.5px;font-weight:700;}
.mono, .kl-mono{font-family:'Inter',system-ui,sans-serif;font-variant-numeric:tabular-nums;}
/* thanh trên cùng */
.st-key-thanh_tren{position:sticky;top:0;z-index:990;background:#0d1118;border-bottom:1px solid #222938;
  width:calc(100% + 3rem) !important;max-width:none !important;margin:0 -1.5rem 6px;padding:0 1.5rem !important;
  min-height:56px;}
.st-key-thanh_tren [data-testid="stPageLink"] a{height:55px;padding:0 12px;display:flex;align-items:center;
  border-radius:0;color:#9aa3b4;background:transparent !important;}
.st-key-thanh_tren [data-testid="stPageLink"] a:hover p{color:#e9ecf2;}
.st-key-thanh_tren [data-testid="stPageLink"] p{font-size:14px;color:#9aa3b4;font-weight:500;}

.st-key-menu button, .st-key-thanh_tren [data-testid="stPopover"] button, .st-key-gd_nut button{width:36px;height:36px;
  min-height:36px;border-radius:8px;border:1px solid #283041;background:transparent;}
.st-key-menu button:hover, .st-key-gd_nut button:hover{background:#171c26;border-color:#2f384a;}
.kl-logo{display:flex;align-items:center;gap:10px;white-space:nowrap;margin-right:14px;}
.kl-logo svg{width:30px;height:30px;flex:none;}
.kl-logo b{font-size:15.5px;color:#e9ecf2;font-weight:700;letter-spacing:-.01em;line-height:1.15;display:block;}
.kl-logo small{display:block;font-size:11px;color:#8a93a5;font-weight:400;}
.kl-chip{display:inline-flex;align-items:center;gap:8px;padding:6px 12px;border-radius:8px;border:1px solid #283041;
  background:transparent;font-size:12.5px;color:#c9cfdb;white-space:nowrap;}
.kl-chip i{width:8px;height:8px;border-radius:50%;display:inline-block;}
.kl-ava{width:30px;height:30px;border-radius:50%;background:#1c2c4d;display:inline-flex;align-items:center;
  justify-content:center;font-weight:700;color:#cfe0ff;font-size:14px;}
/* khối, thẻ */
.kl-panel{background:#11151d;border:1px solid #222938;border-radius:12px;padding:18px 20px;}
.kl-hero{margin:6px 0 4px;padding:22px 0 6px;border:0;background:none;}
.kl-hero .tag{font-size:12.5px;color:#7aa7ff;font-weight:600;}
.kl-hero h1{margin:4px 0 10px;padding:0;font-size:30px;font-weight:700;line-height:1.2;color:#e9ecf2;letter-spacing:-.02em;}
.kl-hero p{font-size:15px;line-height:1.7;color:#b6bdcb;max-width:820px;margin:0;}
.kl-luoi{display:grid;gap:12px;margin:4px 0 18px;}
.kl-the{background:#11151d;border:1px solid #222938;border-radius:10px;padding:12px 14px;display:flex;
  flex-direction:column;gap:4px;min-width:0;}
.kl-the-ten{font-size:12.5px;color:#9aa3b4;}
.kl-the-gt{font-size:22px;font-family:'Inter',system-ui,sans-serif;font-variant-numeric:tabular-nums;line-height:1.2;}
.kl-the-phu{font-size:12px;color:#8a93a5;}
.kl-buoc{display:flex;gap:12px;align-items:flex-start;background:#11151d;border:1px solid #222938;border-radius:12px;
  padding:16px;}
.kl-buoc .so{flex:0 0 34px;height:34px;border-radius:50%;background:#17243f;color:#a9c6ff;display:flex;
  align-items:center;justify-content:center;font-weight:700;}
.kl-ket-luan{background:#171c26;border:1px solid #24365c;border-radius:12px;padding:18px 20px;margin-bottom:14px;}
.kl-ket-luan .nhan{font-size:12.5px;color:#7aa7ff;font-weight:600;}
.kl-ket-luan p{margin:6px 0 0;font-size:15px;line-height:1.75;color:#d6dbe5;}
.kl-nx{display:flex;gap:10px;align-items:flex-start;padding:10px 0;border-bottom:1px solid #222938;font-size:14.5px;
  line-height:1.65;color:#d6dbe5;}
.kl-nx i{flex:0 0 10px;height:10px;border-radius:50%;margin-top:7px;}
.kl-moc{display:flex;gap:14px;padding:10px 0;border-bottom:1px dashed #283041;font-size:14px;line-height:1.65;}
.kl-moc b{flex:0 0 150px;color:#a9c6ff;font-weight:600;}
.kl-hero.gon{margin:0;padding:6px 0 0;}
.kl-hero.gon h1{font-size:26px;margin:0 0 6px;}
.kl-hero.gon p{font-size:14.5px;line-height:1.6;max-width:none;}
.kl-hero .trang-thai{font-size:13px;color:#8a93a5;margin:8px 0 6px;}
.st-key-kpn_nk_kl [data-testid="stMarkdownContainer"]{margin-bottom:0 !important;}
.kl-hero .trang-thai b{color:#c9cfdb;font-weight:600;}
.st-key-gt_mo button{min-height:46px;padding:0 20px;border-radius:10px;}
.st-key-gt_mo button p{font-size:15px !important;font-weight:600;}
a.kl-nut-phu{display:inline-flex;align-items:center;height:46px;padding:0 20px;border:1px solid #2a4070;border-radius:10px;
  font-size:15px;font-weight:600;color:#a9c6ff !important;text-decoration:none !important;box-sizing:border-box;}
.kl-hai-dong{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:13px;color:#c9cfdb;line-height:1.5;}
a.kl-nut-phu:hover{border-color:#4f8cff;background:#121a2a;}
.kl-hero-hinh svg{display:block;width:100%;height:auto;max-height:300px;}
.kl-hero-hinh .ve{stroke-dasharray:900;stroke-dashoffset:900;animation:hhVe 1.8s ease-out .2s forwards;}
@keyframes hhVe{to{stroke-dashoffset:0}}
@media (prefers-reduced-motion:reduce){.kl-hero-hinh .ve{animation:none;stroke-dashoffset:0;}}
@media (max-width:1100px){.kl-hero-hinh{display:none;}}
.kl-tt-dong{display:flex;justify-content:space-between;gap:12px;padding:7px 0;border-bottom:1px dashed #283041;font-size:14px;}
.kl-tt-dong span{color:#9aa3b4;}
.kl-tt-dong b{font-weight:600;font-variant-numeric:tabular-nums;text-align:right;}
.kl-mong{font-size:13px;color:#b6bdcb;background:#121a2a;border:1px solid #24365c;border-radius:8px;padding:6px 10px;margin:8px 0;}
.kl-bang-lan{overflow-x:auto;margin-top:6px;}
.kl-bang-lan table{width:100%;border-collapse:collapse;border:0 !important;font-size:14px;font-variant-numeric:tabular-nums;}
.kl-bang-lan th{font-size:12.5px;font-weight:600;color:#9aa3b4;text-align:right;padding:8px 12px;vertical-align:bottom;
  border-bottom:1px solid #283041;line-height:1.35;}
.kl-bang-lan th small{display:block;font-size:11.5px;font-weight:400;color:#6f788a;}
.kl-bang-lan td{text-align:right;padding:9px 12px;color:#d6dbe5;border-bottom:1px solid #1d2330;white-space:nowrap;}
.kl-bang-lan tr:last-child td{border-bottom:0;}
.kl-bang-lan th, .kl-bang-lan td{border-left:0 !important;border-right:0 !important;border-top:0 !important;background:none !important;}
.kl-bang-lan .trai{text-align:left;}
.kl-bang-lan td.lan{color:#a9c6ff;font-weight:600;}
.kl-bang-lan td.ghi{white-space:normal;font-size:12.5px;color:#8a93a5;min-width:180px;}
.kl-bang-lan tr.it td:not(.ghi){color:#8a93a5;}
.kl-bang-lan .d{display:block;font-size:11.5px;line-height:1.2;}
.kl-bang-lan td:nth-child(3) .d{display:inline;margin-left:4px;}
.kl-bang-lan .d.tot{color:#8fd18a;} .kl-bang-lan .d.xau{color:#e6c35c;}
.kl-chu-y{font-size:12.5px;color:#8a93a5;line-height:1.6;}
.kl-chan{font-size:12px;color:#7a8496;margin-top:22px;padding-top:12px;border-top:1px solid #222938;}
.kl-banner{display:flex;gap:12px;align-items:center;flex-wrap:wrap;background:#1a1d12;border:1px solid #4a4a24;
  border-radius:12px;padding:10px 14px;font-size:13.5px;color:#e8e2bf;margin:4px 0 10px;}
/* bảng giá */
.kl-bang-wrap{overflow-x:auto;border:1px solid #222938;border-radius:12px;background:#0d1118;}
table.kl-bang{border-collapse:collapse;width:100%;font-family:'Inter',system-ui,sans-serif;font-size:12.5px;
  font-variant-numeric:tabular-nums;white-space:nowrap;}
table.kl-bang th{background:#171c26;color:#9aa3b4;font-weight:500;padding:6px 7px;border:1px solid #222938;
  font-family:'Inter',system-ui,sans-serif;font-size:12px;position:sticky;top:0;}
table.kl-bang td{padding:5px 7px;border:1px solid #1a1f2a;text-align:right;}
table.kl-bang td.ma{text-align:left;font-weight:600;}
table.kl-bang tr:hover td{background:#171c26;}
table.kl-bang tr.chon td{background:#152038;}
table.kl-bang td.khop{background:#141923;font-weight:600;}
table.kl-bang td.nhom{background:#0f131b;}
@keyframes klTang{0%{background:rgba(69,212,131,.42);}100%{background:transparent;}}
@keyframes klGiam{0%{background:rgba(255,92,92,.42);}100%{background:transparent;}}
@keyframes klDeu{0%{background:rgba(242,201,76,.35);}100%{background:transparent;}}
td.f-tang{animation:klTang 1.6s ease-out;} td.f-giam{animation:klGiam 1.6s ease-out;} td.f-deu{animation:klDeu 1.6s ease-out;}
.kl-chu-giai{display:flex;flex-wrap:wrap;gap:14px;font-size:12.5px;color:#9aa3b4;margin:6px 0;}
/* chỉ số */
.kl-idx{background:#11151d;border:1px solid #222938;border-radius:12px;padding:14px 16px;}
.kl-idx .t{font-size:13px;color:#9aa3b4;} .kl-idx .v{font-size:24px;font-weight:600;font-family:'Inter',system-ui,sans-serif;}
.kl-idx .d{font-size:13.5px;font-family:'Inter',system-ui,sans-serif;} .kl-idx .p{font-size:12px;color:#8a93a5;}
/* sổ lệnh */
table.kl-so{width:100%;border-collapse:collapse;font-family:'Inter',system-ui,sans-serif;font-size:13px;}
table.kl-so td{padding:4px 6px;}
.st-key-sanbar{background:#0f131b;border:1px solid #24365c;border-radius:12px;padding:16px 20px !important;margin-bottom:8px;
  min-height:76px;}
.st-key-ms_chan{background:#171c26;border:1px solid #24365c;border-radius:12px;padding:12px 18px !important;}
/* đồng hồ sàn ảo: cùng phông, cỡ vừa phải, số đều chiều rộng (không nhảy khi đổi giây); nhãn hai ô cùng một kiểu */
.kl-dong-ho{font-family:'Inter',system-ui,sans-serif;font-size:18px;font-weight:600;color:#e9ecf2;line-height:1.35;
  font-variant-numeric:tabular-nums;letter-spacing:.01em;}
.kl-sb-nhan{font-size:11.5px;font-weight:600;letter-spacing:.06em;color:#8a93a5;line-height:1.5;}
.kl-sanbar{background:#0f131b;border:1px solid #24365c;border-radius:12px;padding:12px 16px !important;}
div[data-testid="stExpander"] details{border-color:#283041;border-radius:12px;background:#0f131b;}
[data-testid="stMetricValue"]{font-family:'Inter',system-ui,sans-serif;}
/* ===== bổ sung: thanh trên cùng một hàng, menu dạng thẻ, khối nội dung, hồ sơ mã ===== */
.st-key-thanh_tren{flex-wrap:nowrap !important;overflow:hidden;}
.st-key-thanh_tren > div{flex-shrink:0;}
.st-key-thanh_tren [data-testid="stPageLink"] p{font-size:14.5px;white-space:nowrap;}
.st-key-nguoi_dung, .st-key-trang_thai{flex:0 0 auto !important;width:auto !important;}
/* khung bọc ngoài của các ô bên phải (đồng hồ, công tắc, trạng thái, người dùng): rộng vừa nội dung, không chồng nhau */
.st-key-thanh_tren > div:has(> [class*="st-key-"]){flex:0 0 auto !important;width:auto !important;}
.st-key-trang_thai{margin-right:4px;}
.st-key-thanh_tren .st-key-nguoi_dung [data-testid="stPageLink"] a{border:1px solid #283041;border-radius:8px;height:36px;
  padding:0 12px 0 6px;}
.st-key-nguoi_dung [data-testid="stPageLink"] a p{color:#e9ecf2;font-weight:600;}
.st-key-nguoi_dung [data-testid="stIconMaterial"]{color:#7aa7ff;font-size:22px;}
/* màn laptop 1280–1536px: thanh trên cùng không đủ chỗ, nút đăng nhập bị đẩy ra ngoài -> thu gọn dần */
@media (max-width:1550px){.kl-logo small{display:none;}
  .st-key-thanh_tren [data-testid="stPageLink"] a{padding:0 8px;}}
@media (max-width:1400px){.st-key-thanh_tren [data-testid="stPageLink"] a{padding:0 6px;}}
@media (max-width:1350px){.st-key-thanh_tren [data-testid="stPageLink"] p{font-size:13.5px;}
  .st-key-thanh_tren{gap:8px !important;}}
/* markdown của Streamlit có lề dưới âm (-16px): trong thanh trên cùng nó kéo logo, đồng hồ lệch xuống ~8px so với hàng */
.st-key-thanh_tren [data-testid="stMarkdownContainer"], .st-key-sanbar [data-testid="stMarkdownContainer"],
.st-key-thanh_tren [data-testid="stMarkdownContainer"] p, .st-key-sanbar [data-testid="stMarkdownContainer"] p{
  margin-bottom:0 !important;}
/* ô trạng thái nằm trong fragment tự làm mới: khung bọc của fragment thêm khoảng trống phía dưới -> gom lại, căn giữa */
.st-key-trang_thai, .st-key-trang_thai [data-testid="stVerticalBlock"]{gap:0 !important;justify-content:center !important;}
/* cửa sổ hẹp (hoặc phóng to trang ≥ 125%): các trang đã có trong mục lục ☰ -> ẩn hàng liên kết thay vì đẩy nút tài
   khoản ra ngoài màn hình */
@media (max-width:1250px){.st-key-thanh_tren > .stElementContainer:has(> [data-testid="stPageLink"]){display:none !important;}}
@media (max-width:760px){.kl-logo span, .st-key-dh_tren{display:none !important;}}
/* thanh sàn ảo: các ô giữ nguyên bề rộng chữ, thiếu chỗ thì xuống hàng thay vì co lại và đè lên nhau */
.st-key-sanbar{flex-wrap:wrap !important;row-gap:10px !important;column-gap:14px !important;}
.st-key-sanbar > div{flex:0 0 auto !important;width:auto !important;min-width:0;}
.st-key-sanbar > div:has(> .st-key-sb_phai), .st-key-sanbar > .st-key-sb_phai{margin-left:auto !important;}
.st-key-sb_phai{flex-wrap:nowrap !important;width:auto !important;}
.st-key-sb_phai > div{flex:0 0 auto !important;width:auto !important;}
/* trang chủ: hẹp hơn 1250px thì hai thẻ chỉ số và bảng chỉ số xếp thành hai tầng, không ép chung một hàng */
@media (max-width:1250px){.st-key-kp_tc_tong [data-testid="stHorizontalBlock"]{flex-wrap:wrap !important;}
  .st-key-kp_tc_tong [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]{flex:1 1 100% !important;
    width:100% !important;min-width:100% !important;}
  .st-key-kp_tc_tong [data-testid="stColumn"] + [data-testid="stColumn"]{border-left:0 !important;
    border-top:1px solid #222938;}}
.kl-cs-chan > div{white-space:normal;}
/* sàn: cột đặt lệnh bên phải giữ tối thiểu 330px (cửa sổ hẹp / phóng to trang), phần bảng giá bên trái nhường chỗ */
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-ws_khung_lenh) > [data-testid="stColumn"]{
  flex:1 1 0 !important;min-width:0 !important;}
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-ws_khung_lenh) > [data-testid="stColumn"]:has(
  .st-key-ws_khung_lenh){flex:0 0 max(330px, 27%) !important;width:auto !important;}
/* thẻ trong cột hẹp của sàn (phải: Đánh giá lệnh…, loại lệnh): chữ và khoảng cách nhỏ hơn để đủ chỗ, không bị cuộn */
[class*="st-key-ws"][class*="_the_phai"] [role="tablist"], [class*="st-key-ws"][class*="_loai_lenh"] [role="tablist"]{
  gap:10px !important;}
[class*="st-key-ws"][class*="_the_phai"] [role="tab"] p, [class*="st-key-ws"][class*="_loai_lenh"] [role="tab"] p{
  font-size:13px !important;}
[data-testid="stPopoverBody"]:has(.st-key-mn){width:min(860px,94vw) !important;min-width:0 !important;max-width:94vw !important;
  padding:10px !important;}
/* mục lục (popover gắn ngoài .stApp: không dùng tiền tố .stApp). Trái: trang lớn; phải: mục con của trang đang trỏ */
.st-key-mn{align-items:stretch !important;border:1px solid #232a38;border-radius:12px;overflow:hidden;}
.st-key-mn_trai{background:#0f131a;border-right:1px solid #232a38;padding:6px !important;}
.st-key-mn_trai [data-testid="stPageLink"] a{display:flex;border-radius:8px;background:transparent !important;padding:11px 14px !important;margin:2px 0;
  transition:background .12s;}
.st-key-mn_trai [data-testid="stPageLink"] a p{font-size:14.5px;font-weight:600;color:#c9cfdb;}
.st-key-mn_trai [data-testid="stPageLink"] a::after{margin-left:auto;padding-left:10px;font-size:20px;line-height:1;color:#6b7487;}
.st-key-mn_trai [data-testid="stPageLink"] a:hover{background:#161b26 !important;}
.st-key-mn_trai .kl-mo [data-testid="stPageLink"] a{background:#1b2232 !important;}
.st-key-mn_trai .kl-mo a p, .st-key-mn_trai .kl-mo a::after{color:#e9ecf2;}
.st-key-mn_trai [data-testid="stPageLink"] a span[data-testid="stIconMaterial"]{color:#7aa7ff;}
.st-key-mn_phai{padding:22px 26px !important;gap:0 !important;justify-content:flex-start !important;}
.st-key-mn_phai [class*="st-key-mn_p_"]{display:none;}
.st-key-mn_phai [class*="st-key-mn_p_"].kl-mo{display:flex;}
.kl-mn-ten{font-size:20px;font-weight:700;color:#e9ecf2;line-height:1.3;}
.kl-mn-mo{font-size:13.5px;color:#9aa3b4;margin-top:6px;line-height:1.55;}
.kl-mn-nhom{font-size:12.5px;color:#8a93a5;font-weight:600;margin:24px 0 12px;padding-top:18px;border-top:1px solid #232a38;}
.st-key-mn_phai [data-testid="stMarkdownContainer"]{margin-bottom:0 !important;}
[class*="st-key-mn_l_"]{flex-wrap:wrap !important;gap:12px !important;}
/* page_link có sẵn lề âm phía trên (-6px): bỏ đi, nếu không các hàng ô dính sát nhau */
[class*="st-key-mn_l_"] > .stElementContainer{flex:0 0 calc(50% - 6px) !important;width:calc(50% - 6px) !important;
  margin:0 !important;}
[class*="st-key-mn_l_"] [data-testid="stPageLink"] a{border:1px solid #283041;background:#11151d;border-radius:8px;
  padding:13px 16px !important;transition:border-color .12s, background .12s;}
[class*="st-key-mn_l_"] [data-testid="stPageLink"] a:hover{border-color:#2f6bea;background:#171c26;}
[class*="st-key-mn_l_"] [data-testid="stPageLink"] a p{font-size:14px;color:#dfe3ea;}
[data-testid="stPopoverBody"]:has(.st-key-mn) [data-testid="stCaptionContainer"] p{font-size:12px;margin-top:2px;}
@media (max-width:640px){.st-key-mn_trai{width:100% !important;border-right:0;border-bottom:1px solid #232a38;}
  [class*="st-key-mn_l_"] > .stElementContainer{flex:0 0 100% !important;width:100% !important;}}
/* khối nội dung (panel) */
[class*="st-key-kp_"]{background:#11151d;border:1px solid #222938;border-radius:12px;padding:16px 18px !important;}
[class*="st-key-kp_"].noi, [class*="st-key-kpn_"]{background:#171c26;border:1px solid #24365c;border-radius:12px;
  padding:16px 18px !important;}
h2.kl-h2, .kl-h2{font-size:19px;font-weight:700;color:#e9ecf2;margin:14px 0 2px;padding:0;letter-spacing:-.015em;}
.kl-h2-phu{font-size:13px;color:#8a93a5;margin:0 0 6px;line-height:1.6;}
.kl-h3{font-size:15.5px;font-weight:700;color:#e9ecf2;margin:0 0 2px;}
.kl-nho-tieu{font-size:13px;color:#e9ecf2;font-weight:600;margin:2px 0 8px;}
.kl-banner.do{background:#2a1414;border-color:#6b2c2c;color:#ffc9c0;}
.kl-cham{width:8px;height:8px;border-radius:50%;display:inline-block;}
.kl-goi-y{display:flex;gap:10px;align-items:flex-start;background:#1a1d12;border:1px solid #4a4a24;border-radius:12px;
  padding:10px 14px;font-size:13.5px;color:#e8e2bf;margin:4px 0 12px;line-height:1.6;}
/* thẻ chỉ số */
/* thẻ chỉ số gọn kiểu bảng điện */
.kl-cs-the .ten{font-size:14px;color:#e9ecf2;font-weight:700;letter-spacing:.02em;white-space:nowrap;}
.kl-cs-the .ten small{font-size:11.5px;font-weight:500;color:#8a93a5;margin-left:8px;letter-spacing:0;}
.kl-cs-the .ten .uoc{font-size:10.5px;font-weight:500;color:#9aa3b4;border:1px solid #3a4458;border-radius:4px;
  padding:0 4px;margin-left:4px;cursor:help;}
.kl-cs-the .gt{font-size:22px;font-weight:600;line-height:1.2;margin-top:2px;}
.kl-cs-the .doi{font-size:13px;font-weight:600;}
.kl-ng-thanh{position:relative;height:8px;background:#171c26;border-radius:4px;min-width:110px;}
.kl-ng-thanh i{position:absolute;top:0;height:8px;border-radius:4px;}
.kl-ng-thanh::after{content:'';position:absolute;left:50%;top:-2px;width:1px;height:12px;background:#566074;}
.kl-cs-chan{font-size:12.5px;color:#c9cfdb;line-height:1.55;font-variant-numeric:tabular-nums;}
.kl-cs-chan span{color:#566074;margin:0 4px;} .kl-cs-chan i{font-style:normal;}
[class*="st-key-kp_cs_"]{gap:0 !important;padding:5px 12px 4px !important;}
.kl-cs-dong{display:grid;grid-template-columns:repeat(3,1fr);border-top:1px solid #222938;}
.kl-cs-dong div{padding:3px 10px;display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;
  column-gap:8px;cursor:help;}
.kl-cs-dong div+div{border-left:1px solid #171c26;}
.kl-cs-dong span{font-size:11px;color:#9aa3b4;} .kl-cs-dong b{font-size:13px;font-weight:600;font-variant-numeric:tabular-nums;}
.kl-bang-cs.gon{margin:0;} .kl-bang-cs.gon td,.kl-bang-cs.gon th{padding:2px 6px;font-size:12px;line-height:1.35;white-space:nowrap;}
@media (max-width:1500px){.kl-bang-cs.gon td,.kl-bang-cs.gon th{padding:3px 4px;font-size:11px;}
  .kl-cs-chan{font-size:11.5px;white-space:nowrap;} .kl-cs-chan span{margin:0 2px;}
  .kl-cs-dong div{flex-direction:column;align-items:flex-start;}}
.kl-cs-dau .ten{font-size:13px;color:#9aa3b4;font-weight:600;letter-spacing:.04em;}
.kl-cs-dau .gt{font-size:30px;font-weight:600;line-height:1.1;}
.kl-cs-dau .doi{font-size:16px;font-weight:600;margin-left:12px;}
/* bảng chỉ số kiểu bảng điện */
.kl-bang-cs{border:1px solid #262b35;border-radius:8px;background:#000;overflow-x:auto;margin:10px 0 4px;}
.kl-bang-cs table{width:100%;border-collapse:collapse;font-family:'Inter',system-ui,sans-serif;font-size:13px;
  font-variant-numeric:tabular-nums;white-space:nowrap;color:#fff;}
.kl-bang-cs th{background:#12161e;color:#9aa3b4;font-weight:500;font-size:12px;padding:6px 10px;text-align:right;
  border-bottom:1px solid #2f384a;}
.kl-bang-cs td{padding:6px 10px;text-align:right;border-bottom:1px solid #171c26;font-weight:500;}
.kl-bang-cs .t{text-align:left;font-weight:700;} .kl-bang-cs td.rong{text-align:left;}
.kl-bang-cs table{margin:0 !important;}
.kl-bang-cs tr:hover td{background:#1f2a44;}
.st-key-dh_tren{flex:0 0 auto !important;width:auto !important;margin-right:6px;}
.st-key-gd_nut button{padding:0 !important;}
.kl-o-luoi{display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:8px;}
.kl-o-luoi.nam{grid-template-columns:repeat(6,minmax(0,1fr));margin:2px 0 10px;}
.kl-o-luoi.ba{grid-template-columns:repeat(3,minmax(0,1fr));}
@media (max-width:700px){.kl-o-luoi.ba{grid-template-columns:repeat(2,minmax(0,1fr));}}
/* thanh thẻ: không để lại viền/vòng xanh ở thẻ đã bấm; bàn phím vẫn thấy vạch dưới */
[role="tab"]:focus{outline:none !important;box-shadow:none !important;border-left:0 !important;border-right:0 !important;}
[role="tab"]:focus-visible{box-shadow:inset 0 -2px 0 #3b78f0 !important;}
@media (max-width:1100px){.kl-o-luoi.nam{grid-template-columns:repeat(3,minmax(0,1fr));}}
.kl-o{background:#0d1118;border:1px solid #222938;border-radius:10px;padding:7px 10px;display:flex;flex-direction:column;
  gap:1px;min-width:0;}
.kl-o span{font-size:11.5px;color:#8a93a5;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.kl-o b{font-family:'Inter',system-ui,sans-serif;font-size:14.5px;font-weight:600;white-space:nowrap;}
.kl-o small{font-size:10.5px;color:#687286;}
.kl-rong .thanh{display:flex;height:8px;border-radius:6px;overflow:hidden;gap:2px;background:#0d1118;}
.kl-rong .thanh i{display:block;height:100%;}
.kl-rong .so{display:flex;gap:14px;flex-wrap:wrap;font-size:12.5px;margin-top:6px;}
/* bảng giá tương tác */
.kl-nhom-cot{display:flex;font-size:11px;letter-spacing:.08em;color:#8a93a5;font-weight:600;margin:0 0 2px;
  white-space:nowrap;overflow:hidden;}
.kl-nhom-cot span{display:inline-block;flex:none;box-sizing:border-box;text-align:center;border-bottom:2px solid #2f384a;padding-bottom:3px;border-right:2px solid transparent;}
.kl-nhom-cot span:nth-child(2){border-color:#2f6a46;} .kl-nhom-cot span:nth-child(3){border-color:#2f6bea;}
.kl-nhom-cot span:nth-child(4){border-color:#7a3434;} .kl-nhom-cot span:first-child{border-color:transparent;}
.st-key-tc_dk_bang{margin-top:-6px;} .st-key-tc_dk_bang .kl-h2{margin-top:0 !important;} .st-key-tc_dk_bang .kl-chu-giai{margin:0;}
/* đầu trang: tên trang + dòng phụ trên cùng một hàng */
.kl-dau{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;margin:10px 0 0;}
.kl-dau b{font-size:22px;font-weight:700;color:#e9ecf2;letter-spacing:-.02em;line-height:1.2;}
.kl-dau span{font-size:13.5px;color:#8a93a5;}
/* trang chủ: hai chỉ số, bảng chỉ số và dải xu hướng là MỘT khối, ngăn bằng đường kẻ mảnh */
.st-key-kp_tc_tong{padding:0 !important;gap:0 !important;}
/* Streamlit đặt lề dưới −16px cho khối văn bản (bù khoảng cách đoạn văn); khối HTML ở đây không có khoảng đó nên phần
   đứng sau bị kéo lên đè 16px (biểu đồ đè dòng thay đổi, dải xu hướng đè hàng khối ngoại) */
.st-key-kp_tc_tong [data-testid="stMarkdownContainer"]{margin-bottom:0 !important;}
/* hai thẻ chỉ số chia đều bề ngang, vạch ngăn; trong thẻ: khối số (rộng theo nội dung) + biểu đồ lấp phần còn lại */
.st-key-tc_hang_the{gap:0 !important;}
.st-key-tc_hang_the > [class*="st-key-kp_cs_"]{flex:1 1 0 !important;min-width:0;}
.st-key-tc_hang_the > [class*="st-key-kp_cs_"] + [class*="st-key-kp_cs_"]{border-left:1px solid #222938 !important;}
[class*="st-key-tc_csh_"]{flex-wrap:nowrap !important;}
[class*="st-key-tc_csh_"] > div:last-child{flex:1 1 auto !important;min-width:0;width:auto !important;}
.st-key-kp_tc_tong [data-testid="stColumn"] > [data-testid="stVerticalBlock"]{gap:0 !important;}
[class*="st-key-tc_csh_"] .kl-cs-the{min-width:118px;}
.st-key-kp_tc_tong > div{flex-shrink:0;}
.st-key-kp_tc_tong [data-testid="stHorizontalBlock"]{gap:0;}
.st-key-kp_tc_tong [class*="st-key-kp_cs_"]{background:transparent;border:0;border-radius:0;}
.st-key-kp_tc_tong [data-testid="stColumn"] + [data-testid="stColumn"]{border-left:1px solid #222938;}
.st-key-kp_tc_tong .kl-bang-cs{border:0;border-radius:0;background:transparent;margin:0;}
.st-key-kp_tc_tong .xh-dai{border:0;border-top:1px solid #222938;border-radius:0;margin:0;background:transparent;height:30px;}
/* hồ sơ mã */
.kl-ma-dau{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;margin-bottom:6px;}
.kl-ma{font-size:28px;font-weight:700;color:#e9ecf2;letter-spacing:.02em;}
/* danh sách các lần mô phỏng */
.kl-ds-dau{display:grid;font-size:12px;color:#8a93a5;font-weight:600;padding:8px 12px;border-bottom:1px solid #2f384a;}
[class*="st-key-dong_"]{border-bottom:1px solid #222938;padding:6px 12px !important;align-items:center;}
[class*="st-key-dong_"]:hover{background:#171c26;}
[class*="st-key-dong_"] p{font-size:13.5px;margin:0;}
/* màn hình giao dịch */
.kl-dh-nhan{font-size:11px;color:#8a93a5;letter-spacing:.04em;}
/* ===== hộp chi tiết mã ===== */
div[data-testid="stDialog"] div[role="dialog"]:has(.kl-hop-dau){width:min(1440px,96vw) !important;max-width:96vw !important;}
.kl-hop-dau{display:flex;flex-wrap:wrap;gap:6px 22px;align-items:flex-end;padding:2px 0 10px;border-bottom:1px solid #222938;
  margin-bottom:6px;}
.kl-hop-dau .gia{margin-right:10px;} .kl-hop-dau .gia b{font-size:34px;font-weight:600;line-height:1;}
.kl-hop-dau .gia span{display:block;font-size:14px;margin-top:3px;}
.kl-hop-dau .o span{display:block;font-size:11.5px;color:#8a93a5;} .kl-hop-dau .o b{font-size:15px;font-weight:600;}
.kl-do-sau .du{display:flex;justify-content:space-between;font-size:12px;color:#9aa3b4;}
.kl-do-sau .du b{color:#e9ecf2;font-weight:600;}
.kl-do-sau .thanh{display:flex;height:5px;border-radius:4px;overflow:hidden;gap:2px;margin:5px 0 6px;}
.kl-do-sau table, .kl-khop table, .kl-so-lenh table{width:100%;border-collapse:collapse;font-family:'Inter',system-ui,sans-serif;
  font-variant-numeric:tabular-nums;font-size:12.5px;}
.kl-do-sau th, .kl-khop th, .kl-so-lenh th{font-family:'Inter',system-ui,sans-serif;font-weight:500;font-size:11.5px;
  color:#8a93a5;text-align:right;padding:4px 6px;border-bottom:1px solid #222938;background:#11151d;position:sticky;top:0;}
.kl-do-sau td, .kl-khop td, .kl-so-lenh td{padding:5px 6px;text-align:right;border-bottom:1px solid #171c26;white-space:nowrap;}
.kl-do-sau td.g{font-weight:600;}
.kl-do-sau .phu{font-size:11.5px;color:#8a93a5;margin-top:5px;}
.kl-khop .tong{display:flex;gap:14px;font-size:12px;color:#9aa3b4;margin-bottom:4px;font-family:'Inter',system-ui,sans-serif;}
.kl-khop .cuon{max-height:370px;overflow-y:auto;border:1px solid #222938;border-radius:8px;}
.kl-so-lenh{max-height:330px;overflow:auto;border:1px solid #222938;border-radius:8px;margin-bottom:8px;}
.kl-so-lenh tr:hover td{background:#171c26;}
/* ===== sàn mô phỏng kiểu bảng điện ===== */
[class*="st-key-ws_cs_"], .st-key-ws_tk_mini, .st-key-ws_khung_lenh, .st-key-ws_khung_phieu, .st-key-ws_khung_nhanh, .st-key-ws_khung_dk,
.st-key-ws_khung_so{background:#11151d;border:1px solid #222938;border-radius:10px;padding:10px 12px !important;gap:10px !important;}
[class*="st-key-ws_cs_"]{padding:8px 12px 2px !important;gap:4px !important;}
.kl-cs-mini > div:first-child{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;font-size:12.5px;}
.kl-cs-mini b{font-size:13px;color:#c9cfdb;} .kl-cs-mini .v{font-size:19px;font-weight:600;}
.kl-cs-mini{padding-bottom:16px;}
.kl-cs-mini{display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap;}
.kl-cs-mini .phai{display:flex;gap:10px;font-size:12px;color:#9aa3b4;white-space:nowrap;}
.kl-hop-vang{white-space:normal;line-height:1.45;font-size:12.5px;color:#e6c35c;background:#e6c35c14;border:1px solid #e6c35c55;
  border-radius:8px;padding:6px 10px;margin:6px 0;} .kl-cs-mini .phu{font-size:11.5px;color:#8a93a5;margin-top:1px;}
.kl-tk-mini{display:grid;grid-template-columns:repeat(auto-fit,minmax(104px,1fr));gap:8px 14px;padding:4px 0;}
.kl-tk-mini span{display:block;font-size:11.5px;color:#8a93a5;} .kl-tk-mini b{font-size:15.5px;font-weight:600;}
.st-key-ws_cong_cu{margin:4px 0 2px;}
.st-key-ws_cong_cu [data-testid="stButtonGroup"] button{min-height:30px;padding:2px 10px;}
.kl-lenh-ma{display:flex;justify-content:space-between;align-items:center;gap:8px;}
.st-key-ws_ma_dong > .st-key-ws_tim_ma{flex:1 1 auto !important;min-width:0;}
.st-key-ws_tim_ma [data-baseweb="select"] > div{padding-left:28px;font-weight:600;
  background:#141923 url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%239aa3b4' stroke-width='2.4'%3E%3Ccircle cx='11' cy='11' r='7'/%3E%3Cpath d='M20 20l-3.5-3.5'/%3E%3C/svg%3E") no-repeat 9px center;}
.st-key-ws_the_lenh [data-baseweb="tab-list"]{gap:14px;}
.st-key-ws_khung_nhanh [data-testid="stHorizontalBlock"]{gap:0 !important;}
.st-key-ws_khung_nhanh [data-testid="stElementContainer"]{margin:0;}
.kl-cho{display:flex;align-items:center;gap:14px;padding:14px 4px;color:#c9cfdb;font-size:15px;font-weight:500;}
.kl-cho .nen{display:flex;align-items:flex-end;gap:4px;height:28px;}
.kl-cho .nen i{display:block;width:6px;height:28px;border-radius:2px;background:#1f9d5c;transform-origin:bottom;
  animation:klNen 1.1s ease-in-out infinite;}
.kl-cho .nen i:nth-child(2n){background:#d1373b;}
.kl-cho .nen i:nth-child(1){animation-delay:0s} .kl-cho .nen i:nth-child(2){animation-delay:.12s}
.kl-cho .nen i:nth-child(3){animation-delay:.24s;background:#4f8cff} .kl-cho .nen i:nth-child(4){animation-delay:.36s}
.kl-cho .nen i:nth-child(5){animation-delay:.48s}
@keyframes klNen{0%,100%{transform:scaleY(.25)}50%{transform:scaleY(1)}}
.kl-cho b{font-weight:600;animation:klCham 1.2s infinite;opacity:.2;} .kl-cho b:nth-of-type(2){animation-delay:.2s}
.kl-cho b:nth-of-type(3){animation-delay:.4s}
@keyframes klCham{0%,100%{opacity:.2}40%{opacity:1}}
@media (prefers-reduced-motion:reduce){.kl-cho .nen i,.kl-cho b{animation:none;opacity:1;transform:scaleY(.7)}}
.kl-dk-tt{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:2px 10px;background:#0b0e14;
  border:1px solid #1d2330;border-radius:6px;padding:6px 10px;margin:4px 0 8px;}
.kl-pk-truc{border-top:1px solid #1d2330;margin:2px 0 4px;}
.kl-pk-truc div{display:grid;grid-template-columns:10px 1fr auto auto;gap:8px;align-items:center;padding:5px 0;
  border-bottom:1px solid #1d2330;font-size:12.5px;color:#d6dbe5;}
.kl-pk-truc i{width:8px;height:8px;border-radius:2px;display:block;}
.kl-pk-truc b{font-weight:600;} .kl-pk-truc em{font-style:normal;font-size:12px;min-width:68px;text-align:right;}
.kl-dk-tt.hai{grid-template-columns:1fr 1fr;}
.kl-dk-tt span{display:block;font-size:11.5px;color:#9aa3b4;} .kl-dk-tt b{font-size:13px;color:#e9ecf2;}
[data-baseweb="tab"]{border-left:0 !important;border-right:0 !important;outline:none !important;}
.kl-thang-dau{font-size:11.5px;color:#9aa3b4;text-align:center;padding:4px 0;border-bottom:1px solid #2a3243;}
.kl-thang-o{font-size:12.5px;font-variant-numeric:tabular-nums;color:#d6dbe5;border-bottom:1px solid #1d2330;
  height:30px;display:flex;align-items:center;justify-content:center;box-sizing:border-box;}
.st-key-ws_khung_nhanh.st-key-ws_khung_nhanh, .st-key-ws_khung_nhanh [data-testid="stVerticalBlock"]{gap:0 !important;}
.st-key-ws_khung_nhanh [data-testid="stMarkdownContainer"]{margin-bottom:0 !important;}
.st-key-ws_khung_nhanh [data-testid="stMarkdownContainer"] p{margin:0;}
.kl-thang-o.gia{font-weight:600;} .kl-thang-o.khop{outline:1px solid #e9ecf2;outline-offset:-1px;}
[class*="st-key-ws"][class*="_nh_m_"] button{background:#14532d;border-color:#1f9d5c;color:#d7ffe6;min-height:30px;height:30px;
  padding:0;border-radius:0;}
[class*="st-key-ws"][class*="_nh_b_"] button{background:#5c1a1c;border-color:#d1373b;color:#ffe1e1;min-height:30px;height:30px;
  padding:0;border-radius:0;}
.st-key-ws_ma_dong{flex-wrap:nowrap !important;} .st-key-ws_ma_dong > div:first-child{min-width:0;flex:0 1 auto !important;}
.st-key-ws_ma_dong button{min-height:30px !important;height:30px;padding:0 8px !important;}
.st-key-ws_tim_ma [data-baseweb="select"] > div{min-height:32px;font-size:13px;}
.kl-ma-o{background:#1a202b;border:1px solid #283041;border-radius:6px;padding:3px 10px;font-weight:700;font-size:13px;}
.kl-tkg-chu{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;margin:4px 0 8px;}
.kl-tkg{display:grid;grid-template-columns:54px 1fr 86px;gap:8px;align-items:center;font-size:12.5px;padding:3px 0;
  font-variant-numeric:tabular-nums;} .kl-tkg b{text-align:right;font-weight:500;color:#c9cfdb;}
.kl-tkg .t{display:flex;height:12px;background:#11151d;border-radius:2px;overflow:hidden;} .kl-tkg .t i{display:block;height:100%;}
.st-key-ws_ma_dong .kl-lenh-ma small{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:190px;}
.kl-lenh-ma b{font-size:19px;color:#e9ecf2;} .kl-lenh-ma small{display:block;font-size:11.5px;color:#8a93a5;}
.kl-lenh-muc{display:flex;justify-content:space-between;font-size:12.5px;color:#9aa3b4;}
.kl-lenh-muc b{font-family:'Inter',system-ui,sans-serif;font-weight:600;color:#e9ecf2;}
.st-key-ws_kl_nhanh button{min-height:28px;padding:0 4px;font-size:12.5px;}
/* Mua xanh / Bán đỏ */
[class*="st-key-ws"][class*="_chieu"] button{font-weight:700;min-height:36px;}
[class*="st-key-ws"][class*="_chieu"] button:first-child[aria-checked="true"]{background:#1f9d5c !important;border-color:#1f9d5c !important;}
[class*="st-key-ws"][class*="_chieu"] button:last-child[aria-checked="true"]{background:#d1373b !important;border-color:#d1373b !important;}
[class*="st-key-ws"][class*="_chieu"] button[aria-checked="true"] p{color:#fffffe !important;font-weight:700;}
.st-key-ws_dat_mua button{background:#1f9d5c !important;border-color:#1f9d5c !important;color:#fffffe !important;min-height:42px;}
.st-key-ws_dat_ban button{background:#d1373b !important;border-color:#d1373b !important;color:#fffffe !important;min-height:42px;}
.st-key-ws_dat_mua button *, .st-key-ws_dat_ban button *{color:#fffffe !important;}
.st-key-ws_dat_mua button:disabled, .st-key-ws_dat_ban button:disabled{opacity:.45;}
.st-key-ws_khung_so [data-baseweb="tab-list"]{gap:4px;}
/* sổ lệnh: khung cao cố định, cuộn bên trong (đặt nhiều lệnh không đẩy trang dài ra); thanh thẻ đứng yên khi cuộn */
.st-key-ws_khung_so{max-height:440px;overflow-y:auto !important;}
.st-key-ws_khung_so [data-testid="stTabs"] [data-baseweb="tab-list"]{position:sticky;top:-10px;z-index:3;background:#11151d;}
.st-key-ws_khung_so .kl-so-lenh{max-height:none;}
</style>
"""


# Dấu hiệu: đường giá cắt qua đường tham chiếu chấm (hình quen thuộc nhất của bảng giá) trên ô xanh.
LOGO = ("<svg viewBox='0 0 32 32' aria-hidden='true'><rect width='32' height='32' rx='8' fill='#2f6bea'/>"
        "<path d='M5 18.5h22' stroke='rgba(255,255,255,.55)' stroke-width='1.4' stroke-dasharray='2 2.6'/>"
        "<path d='M6 22l5-4.5 4 3 5.5-9 5 3.5' fill='none' stroke='#ffffff' stroke-width='2.2' stroke-linecap='round' "
        "stroke-linejoin='round'/><circle cx='25.5' cy='15' r='2.3' fill='#ffffff'/></svg>")

COOKIE_GD = "kl_giao_dien"
def giao_dien() -> str:
    """'toi' (mặc định) hoặc 'sang'. Nhớ theo cookie trình duyệt: F5 hay mở lại vẫn giữ lựa chọn."""
    if "giao_dien" not in st.session_state:
        try:
            v = (st.context.cookies or {}).get(COOKIE_GD)
        except Exception:  # noqa: BLE001  chạy kiểm thử: không có cookie
            v = None
        st.session_state["giao_dien"] = v if v in ("toi", "sang") else "toi"
    return st.session_state["giao_dien"]


def css() -> None:
    from src.giao_dien.thanh_phan import mau as MAU
    MAU.cai_dat()                    # giao diện sáng: đổi màu mọi HTML/CSS ra trình duyệt (xem mau.py)
    sang = giao_dien() == "sang"     # đọc cookie TRƯỚC khi in CSS (bộ đổi màu dựa vào lựa chọn này)
    st.markdown(CSS, unsafe_allow_html=True)
    if sang:
        st.markdown(MAU.CSS_WIDGET, unsafe_allow_html=True)


def _doi_giao_dien() -> None:
    v = "toi" if giao_dien() == "sang" else "sang"
    st.session_state["giao_dien"] = v
    st.session_state["_gd_cookie"] = v


def di(ten: str) -> None:
    st.switch_page(TRANG[ten])


def tinh_trang_phien(now) -> tuple[str, bool]:
    """Nhãn tình trạng thị trường theo giờ Việt Nam và có đang trong giờ khớp lệnh không."""
    from src import cau_hinh as CH
    from datetime import time as gio_
    if not CH.la_ngay_giao_dich(now.date()):
        return "Ngoài phiên giao dịch", False
    t = now.time()
    if t < gio_(8, 0):
        return "Chưa đến giờ mở phiên", False
    if t < gio_(9, 0):
        return "Sắp vào phiên", False
    if t < gio_(11, 30):
        return "Phiên sáng", True
    if t < gio_(13, 0):
        return "Giờ nghỉ trưa", False
    if t < gio_(14, 45):
        return "Phiên chiều", True
    if t < gio_(15, 0):
        return "Thỏa thuận (sau ATC)", False
    return "Đã kết phiên", False


MAU_MUC = {"tot": "#45d483", "binh_thuong": "#9aa3b4", "canh_bao": "#f2c94c", "loi": "#ff5c5c"}


def trang_thai_du_lieu(moi_ms: int | None = -1):
    """Trạng thái dữ liệu trực tiếp lúc này (src/thu_thap/trang_thai.py). `moi_ms` = -1: tự đọc giờ bản ghi mới nhất
    trong file hôm nay."""
    from src import cau_hinh as CH
    from src.du_lieu import reader as R
    from src.giao_dien.thanh_phan import dang_nhap_neo as DN
    from src.thu_thap import trang_thai as TTDL
    now = DH.bay_gio_thuc()
    if moi_ms == -1:
        moi_ms = None
        if now.date() in R.danh_sach_ngay():
            try:
                c = R.mo(now.date())
                moi_ms = R.ts_moi_nhat(c)
                c.close()
            except Exception:  # noqa: BLE001  file đang được dựng lại: coi như chưa có
                pass
    return TTDL.phan_loai(now, moi_ms, DN.thu_thap_dang_chay(), CH.tham_so("giao_dien", "canh_bao_tre_giay"))


def chip_trang_thai(tt) -> str:
    from html import escape
    return (f"<span class='kl-chip' title='{escape(tt.giai_thich, quote=True)}'>"
            f"<i style='background:{MAU_MUC[tt.muc]}'></i>{escape(tt.nhan)}</span>")


def _trang_thai() -> None:
    san = st.session_state.get("san")
    if san:
        dh = san.get("dh")
        t = gio(dh.bay_gio_ms()) if dh else gio(DH.ms(DH.bay_gio_thuc()))
        st.markdown(f"<span class='kl-chip'><i style='background:#7aa7ff'></i>Sàn đang mở · {t}</span>",
                    unsafe_allow_html=True)
        return

    @st.fragment(run_every=15)          # tự cập nhật: trễ / hết nghỉ trưa / đóng cửa mà không cần tải lại trang
    def chip():
        st.markdown(chip_trang_thai(trang_thai_du_lieu()), unsafe_allow_html=True)
    chip()


# rê chuột lên trang bên trái -> hiện mục con bên phải. Không viết thẻ HTML trong mã (DOMPurify xóa cả khối script)
_JS_MUC_LUC = """<script>
if (!window.__klMucLuc) { window.__klMucLuc = true;
  document.addEventListener('pointerover', (e) => {
    const t = e.target.closest && e.target.closest('[class*="st-key-mn_t_"]'); if (!t) return;
    const k = [...t.classList].find((c) => c.startsWith('st-key-mn_t_')).slice(12);
    const goc = t.closest('.st-key-mn'); if (!goc) return;
    const p = goc.querySelector('.st-key-mn_p_' + k); if (!p) return;    // trang không có mục con: chỉ cần bấm
    goc.querySelectorAll('.kl-mo').forEach((x) => x.classList.remove('kl-mo'));
    t.classList.add('kl-mo'); p.classList.add('kl-mo');
  });
  // bấm một mục: đóng mục lục (popover không tự đóng khi chuyển trang)
  document.addEventListener('click', (e) => {
    if (!(e.target.closest && e.target.closest('.st-key-mn a'))) return;
    setTimeout(() => { const n = document.querySelector('.st-key-menu button[aria-expanded="true"]'); if (n) n.click(); }, 50);
  });
}
</script>"""


def _muc_luc(hien) -> None:
    """Mục lục kiểu menu cửa hàng: cột trái các trang lớn (› nếu có mục con), cột phải mục con của trang đang trỏ."""
    ds = [m for m in MENU if not (m[0] == "xem_lai" and not st.session_state.get("xem_buoi"))]
    con = dict(CON)
    if st.session_state.get("san"):       # sàn đang chạy: trang Sàn chỉ hiện bảng làm việc, không có mục con
        con.pop("san")
    cur = next((k for k, *_ in ds if hien is not None and TRANG[k].url_path == hien.url_path), "trang_chu")
    cur = cur if cur in con else "trang_chu"     # bảng bên phải mở sẵn: trang đang xem nếu có mục con
    st.html(f"<style>.st-key-mn_phai:not(:has(.kl-mo)) .st-key-mn_p_{cur}{{display:flex}} "
            + "".join(f".st-key-mn_t_{k} [data-testid='stPageLink'] a::after{{content:'›'}}" for k in con)
            + f".st-key-mn_trai:not(:has(.kl-mo)) .st-key-mn_t_{cur} [data-testid='stPageLink'] a"
              "{background:#1b2232 !important}</style>"
            + _JS_MUC_LUC, unsafe_allow_javascript=True)
    with st.container(key="mn", horizontal=True, gap=None):
        with st.container(key="mn_trai", width=262, gap=None):
            for k, ten, _ in ds:
                with st.container(key=f"mn_t_{k}"):
                    st.page_link(TRANG[k], label=ten, icon=f":material/{ICON[k]}:", width="stretch")
        with st.container(key="mn_phai", width="stretch"):
            for k, ten, mo_ta in ds:
                if k not in con:          # trang không có mục con: bấm ở cột trái là vào thẳng, không cần bảng
                    continue
                with st.container(key=f"mn_p_{k}", gap=None):
                    st.markdown(f"<div class='kl-mn-ten'>{ten}</div><div class='kl-mn-mo'>{mo_ta}</div>"
                                f"<div class='kl-mn-nhom'>{TIEU_CON[k]}</div>", unsafe_allow_html=True)
                    with st.container(key=f"mn_l_{k}", horizontal=True, gap=None):
                        for t in con[k]:
                            st.page_link(TRANG[k], label=t, query_params={"the": slug(t)}, width="stretch")
    st.caption(CHAN_TRANG)


def thanh_tren(ctx, dn: dict | None, hien=None) -> None:
    """`hien`: trang đang mở (st.navigation trả về) để gạch chân mục tương ứng."""
    if hien is not None:   # trang đang mở: gạch chân màu nhấn chạm đáy thanh (Streamlit không đánh dấu thẻ a)
        a = f".st-key-thanh_tren [data-testid='stPageLink'] a[href='{hien.url_path}']"
        st.markdown(f"<style>{a}{{box-shadow:inset 0 -2px 0 #4f8cff;}} {a} p{{color:#e9ecf2;font-weight:600;}}</style>",
                    unsafe_allow_html=True)
    with st.container(key="thanh_tren", horizontal=True, vertical_alignment="center", gap="small"):
        with st.container(key="menu", width=52), st.popover("", icon=":material/menu:"):
            _muc_luc(hien)
        st.markdown(f"<div class='kl-logo'>{LOGO}<span><b>OrderTempo</b>"
                    "<small>Thấu hiểu nhịp điệu thực thi lệnh</small></span></div>", unsafe_allow_html=True)
        for k in THANH:
            st.page_link(TRANG[k], label=next(t for kk, t, _ in MENU if kk == k))
        gian()
        with st.container(key="dh_tren"):
            dong_ho()
        with st.container(key="gd_nut", width=44):      # một chạm như công tắc: đang tối -> bấm thành sáng và ngược lại
            toi = giao_dien() == "toi"
            st.button("", icon=":material/light_mode:" if toi else ":material/dark_mode:", key="gd_doi",
                      on_click=_doi_giao_dien, help="Chuyển sang giao diện sáng" if toi else "Chuyển sang giao diện tối")
        v = st.session_state.pop("_gd_cookie", None)
        if v:                  # nhớ lựa chọn trên trình duyệt này (1 năm)
            st.html(f"<script>document.cookie='{COOKIE_GD}={v};path=/;max-age=31536000;SameSite=Strict';</script>",
                    unsafe_allow_javascript=True)
        with st.container(key="trang_thai"):
            _trang_thai()
        with st.container(key="nguoi_dung"):
            if dn:
                st.page_link(TRANG["ho_so"], label=dn["ten"], icon=":material/account_circle:",
                             help=f"Đăng nhập bằng {dn['mo_ta']}. Mở hồ sơ của tôi.")
            else:
                st.page_link(TRANG["dang_nhap"], label="Đăng nhập", icon=":material/login:")


_DH_JS = """
export default function({ parentElement }) {
  let el = parentElement.querySelector('.dh');
  if (el) return;
  el = document.createElement('div'); el.className = 'dh'; parentElement.appendChild(el);
  const tz = {timeZone: 'Asia/Ho_Chi_Minh'};
  const f = () => { const n = new Date();
    el.innerHTML = '<b>' + n.toLocaleTimeString('en-GB', {...tz, hour12: false}) + '</b><span>'
      + n.toLocaleDateString('en-GB', tz) + '</span>'; };
  f(); const iv = setInterval(() => el.isConnected ? f() : clearInterval(iv), 1000);
}
"""
_DH_CSS = """:host{display:block;}
.dh{display:flex;flex-direction:column;align-items:flex-end;line-height:1.25;font-family:'Inter',system-ui,sans-serif;
  font-variant-numeric:tabular-nums;color:#e9ecf2;}
.dh b{font-size:14px;font-weight:600;} .dh span{font-size:11.5px;color:#8a93a5;}"""


@st.cache_resource(show_spinner=False)
def _dong_ho_tp(css: str, js: str):   # CSS/JS là tham số: khóa đệm đổi khi chúng đổi
    return st.components.v2.component("dong_ho_kl", html="", css=css, js=js)


def dong_ho() -> None:
    """Giờ và ngày Việt Nam, chạy từng giây ngay trong trình duyệt (luôn hiện, không phụ thuộc phiên, không rerun)."""
    if hasattr(getattr(st.components, "v2", None), "component"):
        _dong_ho_tp(_DH_CSS, _DH_JS)(key="dh_kl")


def chan_trang() -> None:
    st.markdown(f"<div class='kl-chan'>{CHAN_TRANG}</div>", unsafe_allow_html=True)


def tieu_de(chu: str, phu: str = "") -> None:
    st.markdown(f"<h2 class='kl-h2'>{chu}</h2>" + (f"<p class='kl-h2-phu'>{phu}</p>" if phu else
                                                   "<div style='height:10px'></div>"), unsafe_allow_html=True)
