"""TRANG GIỚI THIỆU: sản phẩm là gì, giải quyết việc gì, một vòng luyện tập diễn ra thế nào, đo cái gì, dữ liệu từ đâu.

Trang tĩnh, ai cũng xem được (không cần đăng nhập). Hình minh họa vẽ bằng SVG/HTML ngay trong trang (đường giá cắt
đường tham chiếu in chìm sau phần mở đầu, sổ lệnh in chìm ở phần dữ liệu): không dùng ảnh ngoài, không nguồn thứ ba.
Phiếu kiểm tra trên trang là VÍ DỤ MINH HỌA (mã ABC không có thật), có ghi rõ ngay trên phiếu.
"""

import streamlit as st

from src.giao_dien.thanh_phan import khung as KG

# Đường giá in chìm: cùng dáng với thẻ chỉ số ở trang chủ (đường 1 phút, tô nhạt tới đường tham chiếu chấm, mốc giờ).
_GIA = ("M0 300 L40 286 L80 292 L120 250 L160 262 L200 214 L240 232 L280 190 L320 204 L360 168 L400 186 L440 150 "
        "L480 172 L520 176 L560 158 L600 196 L640 180 L680 138 L720 152 L760 112 L800 130 L840 96 L880 118 L920 84 "
        "L960 102 L1000 66 L1040 82 L1080 52 L1120 70 L1160 40 L1200 56")
_NEN = "".join(
    f"<g stroke='{m}' fill='{m}'><path d='M{x} {a}V{b}' stroke-width='1.5'/><rect x='{x - 6}' y='{c}' width='12' "
    f"height='{d}' rx='1.5'/></g>"
    for x, a, b, c, d, m in [(720, 176, 268, 196, 48, "rgba(69,212,131,.13)"), (760, 150, 240, 168, 40, "rgba(69,212,131,.13)"),
                             (800, 160, 250, 178, 52, "rgba(255,92,92,.12)"), (840, 120, 214, 136, 58, "rgba(69,212,131,.13)"),
                             (880, 132, 226, 150, 44, "rgba(255,92,92,.12)"), (920, 96, 196, 112, 60, "rgba(69,212,131,.13)"),
                             (960, 104, 190, 122, 38, "rgba(255,92,92,.12)"), (1000, 70, 168, 84, 62, "rgba(69,212,131,.13)"),
                             (1040, 78, 160, 94, 40, "rgba(255,92,92,.12)"), (1080, 46, 142, 62, 58, "rgba(69,212,131,.13)"),
                             (1120, 58, 134, 74, 36, "rgba(255,92,92,.12)"), (1160, 30, 120, 46, 54, "rgba(69,212,131,.13)")])
_NEN_CHIM = (
    "<svg class='gt-chim' viewBox='0 0 1200 340' preserveAspectRatio='none' aria-hidden='true'>"
    "<defs><linearGradient id='gtTo' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='rgba(79,140,255,.11)'/>"
    "<stop offset='1' stop-color='rgba(79,140,255,0)'/></linearGradient></defs>"
    + _NEN + f"<path d='{_GIA} L1200 340 L0 340 Z' fill='url(#gtTo)'/>"
    f"<path d='{_GIA}' fill='none' stroke='rgba(79,140,255,.30)' stroke-width='2' vector-effect='non-scaling-stroke' stroke-linejoin='round'/>"
    "<path d='M0 214H1200' stroke='rgba(154,163,180,.34)' stroke-width='1.2' stroke-dasharray='3 6'/>"
    + "".join(f"<text x='{x}' y='332' font-size='12' fill='rgba(154,163,180,.42)'>{g}</text>"
              for x, g in ((8, "09h"), (206, "10h"), (404, "11h"), (602, "12h"), (800, "13h"), (998, "14h"), (1168, "15h")))
    + "</svg>")

# Sổ lệnh in chìm (phần dữ liệu): ba bước giá mỗi bên, thanh dài theo khối lượng.
_SO_CHIM = (
    "<svg class='gt-chim so' viewBox='0 0 420 260' preserveAspectRatio='xMaxYMid meet' aria-hidden='true'>"
    + "".join(f"<rect x='{210 - w}' y='{y}' width='{w}' height='22' rx='3' fill='rgba(69,212,131,.10)'/>"
              for y, w in ((34, 150), (66, 96), (98, 190)))
    + "".join(f"<rect x='218' y='{y}' width='{w}' height='22' rx='3' fill='rgba(255,92,92,.10)'/>"
              for y, w in ((34, 120), (66, 178), (98, 84)))
    + "".join(f"<rect x='{210 - w}' y='{y}' width='{w}' height='22' rx='3' fill='rgba(69,212,131,.06)'/>"
              for y, w in ((150, 70), (182, 132), (214, 104)))
    + "".join(f"<rect x='218' y='{y}' width='{w}' height='22' rx='3' fill='rgba(255,92,92,.06)'/>"
              for y, w in ((150, 160), (182, 60), (214, 140)))
    + "<path d='M214 20V246' stroke='rgba(154,163,180,.25)' stroke-dasharray='3 5'/></svg>")

CSS = """<style>
.gt{max-width:1240px;margin:0 auto;color:#c9cfdb;}
.gt h1,.gt h2,.gt h3,.gt p{margin:0;padding:0;}
.gt-chim{position:absolute;left:0;right:0;bottom:0;width:100%;height:64%;pointer-events:none;
  mask-image:linear-gradient(90deg,transparent 4%,#000 62%);-webkit-mask-image:linear-gradient(90deg,transparent 4%,#000 62%);}
/* mở đầu */
.gt-mo{position:relative;overflow:hidden;border:1px solid #222938;border-radius:12px;background:#0d1118;
  display:grid;grid-template-columns:minmax(0,1.15fr) minmax(360px,.85fr);gap:56px;align-items:center;
  padding:64px 60px;margin-top:12px;}
.gt-mo > div{position:relative;}
.gt-mo .ten{font-size:13.5px;font-weight:600;color:#7aa7ff;margin-bottom:14px;}
.gt-mo h1{font-size:46px;line-height:1.12;font-weight:700;letter-spacing:-.03em;color:#e9ecf2;max-width:13.5em;}
.gt-mo .dan{font-size:17px;line-height:1.75;color:#b6bdcb;max-width:34em;margin-top:22px;}
.gt-nut{display:flex;gap:12px;flex-wrap:wrap;margin-top:36px;}
.gt-nut a{display:inline-flex;align-items:center;height:42px;padding:0 18px;border-radius:8px;font-size:14.5px;
  font-weight:600;text-decoration:none !important;border:1px solid #2f384a;color:#e9ecf2 !important;background:#11151d;}
.gt-nut a.chinh{background:#2f6bea;border-color:#2f6bea;color:#fffffe !important;}
.gt-nut a:hover{border-color:#4f8cff;} .gt-nut a:focus-visible{outline:2px solid #7aa7ff;outline-offset:2px;}
/* phiếu kiểm tra minh họa */
.gt-phieu{background:#11151d;border:1px solid #2f384a;border-radius:12px;box-shadow:0 24px 60px rgba(0,0,0,.35);
  overflow:hidden;font-size:13px;}
.gt-phieu .dau{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:12px 16px;
  border-bottom:1px solid #222938;background:#141923;}
.gt-phieu .dau b{color:#e9ecf2;font-size:14px;} .gt-phieu .dau span{font-size:11.5px;color:#8a93a5;
  border:1px solid #2f384a;border-radius:5px;padding:1px 7px;white-space:nowrap;}
.gt-phieu .lenh{display:flex;gap:18px;flex-wrap:wrap;padding:12px 16px;border-bottom:1px solid #222938;}
.gt-phieu .lenh div span{display:block;font-size:11.5px;color:#8a93a5;} .gt-phieu .lenh div b{color:#e9ecf2;font-size:15px;}
.gt-truc{display:grid;grid-template-columns:150px 1fr 76px;gap:10px;align-items:center;padding:8px 16px;
  border-bottom:1px solid #171c26;}
.gt-truc span{color:#c9cfdb;} .gt-truc em{font-style:normal;font-size:12px;text-align:right;font-weight:600;}
.gt-truc i{display:block;height:6px;border-radius:3px;background:#1e2430;overflow:hidden;}
.gt-truc i u{display:block;height:100%;border-radius:3px;}
.gt-phieu .cuoi{padding:12px 16px;color:#9aa3b4;line-height:1.6;} .gt-phieu .cuoi b{color:#e9ecf2;}
/* dải thông số */
.gt-dai{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border:1px solid #222938;border-radius:12px;
  margin-top:24px;background:#11151d;}
.gt-dai div{padding:22px 26px;} .gt-dai div+div{border-left:1px solid #222938;}
.gt-dai span{display:block;font-size:12.5px;color:#8a93a5;margin-bottom:4px;}
.gt-dai b{font-size:15.5px;color:#e9ecf2;font-weight:600;}
/* các phần */
.gt-phan{display:grid;grid-template-columns:minmax(0,.8fr) minmax(0,1.2fr);gap:72px;padding:96px 8px 0;}
.gt-phan h2{font-size:28px;line-height:1.2;font-weight:700;letter-spacing:-.025em;color:#e9ecf2;}
.gt-phan .chu{font-size:15.5px;line-height:1.8;color:#9aa3b4;margin-top:16px;max-width:30em;}
.gt-thoi{border-top:1px solid #222938;}
.gt-thoi div{display:grid;grid-template-columns:190px 1fr;gap:24px;padding:22px 0;border-bottom:1px solid #222938;
  font-size:14.5px;line-height:1.6;}
.gt-thoi b{color:#e9ecf2;font-weight:600;} .gt-thoi span{color:#9aa3b4;}
/* vòng luyện tập: bốn bước nối nhau trên một trục */
.gt-vong{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));margin-top:40px;border-top:1px solid #2f384a;}
.gt-vong div{position:relative;padding:30px 32px 6px 0;}
.gt-vong > div::before{content:'';position:absolute;left:0;top:-5px;width:9px;height:9px;border-radius:50%;
  background:#4f8cff;box-shadow:0 0 0 4px #0a0d13;}
.gt-vong .so{position:absolute;right:18px;top:6px;font-size:112px;font-weight:700;line-height:1;
  color:rgba(122,167,255,.07);letter-spacing:-.05em;}
.gt-vong h3{position:relative;font-size:17px;font-weight:600;color:#e9ecf2;margin-bottom:10px;}
.gt-vong p{position:relative;font-size:14.5px;line-height:1.75;color:#9aa3b4;max-width:19em;}
.gt-vong a{position:relative;display:inline-block;margin-top:10px;font-size:13.5px;font-weight:600;}
/* chi phí thực hiện */
.gt-cp{border:1px solid #222938;border-radius:12px;background:#11151d;padding:28px 30px;}
.gt-cp .thanh{display:flex;height:34px;border-radius:6px;overflow:hidden;gap:2px;margin:20px 0 18px;}
.gt-cp .thanh i{display:flex;align-items:center;justify-content:center;font-style:normal;font-size:12px;font-weight:600;
  color:#0a0d13;}
.gt-cp .chu-giai{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px 32px;font-size:13.5px;line-height:1.65;}
.gt-cp .chu-giai b{display:flex;align-items:center;gap:8px;color:#e9ecf2;font-weight:600;}
.gt-cp .chu-giai b u{width:10px;height:10px;border-radius:3px;display:inline-block;}
.gt-cp .chu-giai span{display:block;color:#9aa3b4;padding-left:18px;}
.gt-cp .tong{display:flex;justify-content:space-between;align-items:baseline;gap:12px;}
.gt-cp .tong b{font-size:15px;color:#e9ecf2;} .gt-cp .tong span{font-size:12.5px;color:#8a93a5;}
/* dữ liệu và an toàn */
.gt-an{position:relative;overflow:hidden;border:1px solid #222938;border-radius:12px;background:#0d1118;
  padding:52px 60px;margin-top:96px;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr) 200px;gap:56px;}
.gt-an > div{position:relative;}
.gt-an h2{font-size:24px;font-weight:700;letter-spacing:-.02em;color:#e9ecf2;margin-bottom:18px;}
.gt-an li{font-size:14.5px;line-height:1.65;color:#b6bdcb;margin:0 0 12px 0;} .gt-an ul{margin:0;padding-left:18px;}
.gt-an li b{color:#e9ecf2;font-weight:600;}
.gt-chim.so{left:auto;right:-150px;top:0;width:420px;height:100%;mask-image:none;-webkit-mask-image:none;}
.gt-cuoi{font-size:13px;color:#8a93a5;line-height:1.7;padding:40px 8px 24px !important;max-width:62em;}
@media (max-width:1050px){
  .gt-mo,.gt-phan,.gt-an{grid-template-columns:1fr;gap:28px;} .gt-chim.so{display:none;} .gt-mo{padding:32px 24px;} .gt-mo h1{font-size:34px;}
  .gt-dai,.gt-vong{grid-template-columns:repeat(2,minmax(0,1fr));} .gt-dai div+div{border-left:0;}
  .gt-vong div{padding-bottom:22px;}
}
@media (max-width:640px){.gt-dai,.gt-vong{grid-template-columns:1fr;} .gt-thoi div{grid-template-columns:1fr;gap:2px;}
  .gt-truc{grid-template-columns:110px 1fr 64px;}}
</style>"""

XANH, VANG = "#45d483", "#f2c94c"
# (trục, mô tả ngắn, độ dài thanh %, màu, nhãn): ví dụ minh họa, đúng 6 trục của phiếu kiểm tra thật
_TRUC = [("Chi phí chênh lệch", 22, XANH, "1 bước giá"), ("Độ mỏng sổ lệnh", 68, VANG, "mỏng"),
         ("Độ mạnh tay", 30, XANH, "hợp lệ"), ("Biến động 5 phút", 61, VANG, "cao"),
         ("Sát trần, sàn", 14, XANH, "còn xa"), ("Thời điểm", 20, XANH, "hủy được")]


def _phieu() -> str:
    truc = "".join(f"<div class='gt-truc'><span>{t}</span><i><u style='width:{w}%;background:{m}'></u></i>"
                   f"<em style='color:{m}'>{n}</em></div>" for t, w, m, n in _TRUC)
    return ("<div class='gt-phieu' role='img' aria-label='Ví dụ minh họa một phiếu kiểm tra lệnh'>"
            "<div class='dau'><b>Phiếu kiểm tra trước khi đặt</b><span>Ví dụ minh họa</span></div>"
            "<div class='lenh'><div><span>Lệnh</span><b style='color:#45d483'>Mua</b></div><div><span>Mã</span><b>ABC</b></div>"
            "<div><span>Khối lượng</span><b>2.000</b></div><div><span>Loại, giá</span><b>LO 25,40</b></div></div>"
            + truc +
            "<div class='cuoi'>Sau khi khớp, lệnh này tốn <b>0,16%</b> so với giá lúc bạn quyết định: chậm trễ 0,03 · "
            "khớp lệnh 0,09 · cơ hội 0,00 · phí 0,04.</div></div>")


def hien(ctx, dn) -> None:
    san, chu, tt, hs = (KG.TRANG[k].url_path for k in ("san", "trang_chu", "thi_truong", "ho_so"))
    lien = lambda duong, chu_, lop="": f"<a class='{lop}' href='/{duong}' target='_self'>{chu_}</a>"  # noqa: E731
    st.markdown(         # st.html lọc bỏ thẻ svg nên dùng markdown
        CSS + "<div class='gt'>"
        # ---- mở đầu
        "<section class='gt-mo'>" + _NEN_CHIM +
        "<div><div class='ten'>OrderTempo · Master the Rhythm of Execution</div>"
        "<h1>Luyện cách đặt lệnh, trước khi đặt bằng tiền thật.</h1>"
        "<p class='dan'>Sàn tập đặt lệnh trên dữ liệu thật của HOSE. Mỗi lệnh ảo được kiểm tra trước khi đặt, khớp theo "
        "đúng luật sàn, rồi được đo xem cách đặt đó tốn của bạn bao nhiêu. Dành cho nhà đầu tư cá nhân muốn rèn kỷ "
        "luật đặt lệnh, người mới cần nơi tập không mất tiền, giảng viên và môi giới cần minh họa chi phí thực hiện.</p>"
        f"<div class='gt-nut'>{lien(san, 'Mở sàn mô phỏng', 'chinh')}{lien(chu, 'Xem bảng giá')}</div></div>"
        f"<div>{_phieu()}</div></section>"
        # ---- dải thông số
        "<div class='gt-dai'><div><span>Nguồn dữ liệu</span><b>NEO API (VPBankS), SSI FastConnect</b></div>"
        "<div><span>Thị trường</span><b>Cổ phiếu HOSE</b></div>"
        "<div><span>Lịch sử để tua lại</span><b>1 năm, từng phút</b></div>"
        "<div><span>Tiền thật</span><b>Không dùng, mọi lệnh là lệnh ảo</b></div></div>"
        # ---- vì sao
        "<section class='gt-phan'><div><h2>Thua vì cách đặt lệnh, không chỉ vì chọn sai mã</h2>"
        "<p class='chu'>Hai người cùng mua một mã trong một ngày có thể mua ở hai giá rất khác nhau. Khoản chênh đó "
        "đến từ cách đặt lệnh, và thường không ai đo nó cho nhà đầu tư cá nhân.</p></div>"
        "<div class='gt-thoi'>"
        "<div><b>Mua đuổi khi sổ lệnh mỏng</b><span>Lệnh lớn hơn khối lượng đang chờ bán sẽ tự đẩy giá lên và khớp ở "
        "các mức ngày càng đắt.</span></div>"
        "<div><b>Dồn hết vốn một lần</b><span>Một lệnh lớn vào một thời điểm chịu trọn mức giá xấu của thời điểm đó.</span></div>"
        "<div><b>Gồng lỗ</b><span>Không đặt mức dừng lỗ từ trước, tới lúc giá giảm thì khó tự tay cắt.</span></div>"
        "<div><b>Chốt lời non</b><span>Bán ngay khi vừa có lãi, bỏ phần tăng còn lại của chính kế hoạch đã đặt ra.</span></div>"
        "</div></section>"
        # ---- vòng luyện tập
        "<section style='padding:96px 8px 0'><div class='gt-phan' style='padding:0;display:block'>"
        "<h2>Một vòng luyện tập</h2></div><div class='gt-vong'>"
        "<div><span class='so'>1</span><h3>Xem thị trường</h3><p>Bảng giá trực tiếp, sổ lệnh ba bước giá, dòng tiền "
        f"khối ngoại, bản đồ nhiệt toàn sàn.</p>{lien(tt, 'Thị trường chuyên sâu')}</div>"
        "<div><span class='so'>2</span><h3>Đặt lệnh ảo</h3><p>Chọn một phiên trong 1 năm qua để tua, hoặc tập theo giờ "
        f"thật. Trước mỗi lệnh có phiếu kiểm tra 6 trục.</p>{lien(san, 'Sàn mô phỏng')}</div>"
        "<div><span class='so'>3</span><h3>Khớp theo luật HOSE</h3><p>Phiên ATO, liên tục, ATC; bước giá, trần sàn, "
        "T+2. Lệnh chờ xếp cuối hàng như trên sàn thật. Có dừng lỗ, chốt lời.</p></div>"
        "<div><span class='so'>4</span><h3>Nhận đánh giá</h3><p>Chi phí thực hiện của từng lệnh, điểm kỷ luật thoát "
        f"lệnh, radar thói quen qua nhiều lần tập.</p>{lien(hs, 'Hồ sơ của tôi')}</div>"
        "</div></section>"
        # ---- đo cái gì
        "<section class='gt-phan'><div><h2>Chấm cách đặt lệnh, không chấm việc chọn mã</h2>"
        "<p class='chu'>Hệ thống không dự báo giá và không gợi ý mua bán mã nào. Nó chỉ trả lời một câu: với quyết "
        "định bạn đã có, cách bạn đặt lệnh làm bạn mất thêm hay tiết kiệm được bao nhiêu.</p></div>"
        "<div class='gt-cp'><div class='tong'><b>Chi phí thực hiện của một lệnh</b>"
        "<span>Implementation shortfall, Perold (1988)</span></div>"
        "<div class='thanh'><i style='flex:19;background:#7aa7ff'>Chậm trễ</i><i style='flex:56;background:#f2c94c'>Khớp lệnh</i>"
        "<i style='flex:10;background:#ff7a6b'>Cơ hội</i><i style='flex:25;background:#9aa3b4'>Phí, thuế</i></div>"
        "<div class='chu-giai'>"
        "<div><b><u style='background:#7aa7ff'></u>Chậm trễ</b><span>Giá đã đi bao xa từ lúc bạn quyết định tới lúc lệnh vào sổ.</span></div>"
        "<div><b><u style='background:#f2c94c'></u>Khớp lệnh</b><span>Giá khớp thật so với giá lúc lệnh vào sổ.</span></div>"
        "<div><b><u style='background:#ff7a6b'></u>Cơ hội</b><span>Phần lệnh không khớp, trong khi giá chạy mất.</span></div>"
        "<div><b><u style='background:#9aa3b4'></u>Phí, thuế</b><span>Phí giao dịch và thuế bán.</span></div>"
        "</div></div></section>"
        # ---- dữ liệu và an toàn
        "<section class='gt-an'>" + _SO_CHIM +
        "<div><h2>Dữ liệu</h2><ul>"
        "<li><b>Chỉ hai nguồn chính thức:</b> NEO API của VPBankS và SSI FastConnect. Không dùng nguồn thứ ba.</li>"
        "<li><b>Trong phiên:</b> giá và sổ lệnh ba bước giá, VN30 cập nhật mỗi 2 giây.</li>"
        "<li><b>Lịch sử:</b> nến 1 phút và tổng hợp ngày của 1 năm, kèm giao dịch khối ngoại.</li>"
        "<li>Thứ gì hai nguồn này không cung cấp thì trang ghi rõ là không có, không tự suy ra.</li></ul></div>"
        "<div><h2>An toàn</h2><ul>"
        "<li><b>Không đặt lệnh thật.</b> Hệ thống chỉ đọc dữ liệu thị trường, đường đặt lệnh bị chặn trong mã nguồn.</li>"
        "<li><b>Không dùng tiền thật.</b> Vốn trong sàn mô phỏng là vốn ảo.</li>"
        "<li><b>Mật khẩu</b> không hiển thị trên màn hình và không được lưu lại.</li>"
        "<li><b>Không phải khuyến nghị đầu tư.</b> Mọi nhận xét chỉ mô tả điều đã xảy ra.</li></ul></div>"
        "</section>"
        "<p class='gt-cuoi'>Cách tính từng chỉ số và phần kiểm chứng số liệu nằm ở trang "
        f"{lien(KG.TRANG['du_lieu'].url_path, 'Dữ liệu & kiểm chứng')}.</p>"
        "</div>", unsafe_allow_html=True)
