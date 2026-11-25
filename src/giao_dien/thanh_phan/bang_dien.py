"""
BẢNG ĐIỆN dạng HTML (Streamlit components v2, không cần build): hiện một lần cả bảng, giãn hết bề ngang, cột tự rộng
theo số (không cắt số), rê chuột cả dòng sáng lên, con trỏ dạng bấm, rê vào mã hiện "sàn - tên công ty" và sự kiện
quyền sắp tới (biểu tượng chuông), ngôi sao để ghim mã vào "Danh mục của tôi". Ô khớp lệnh nháy xanh/đỏ khi tổng
khối lượng tăng (so với lần vẽ trước, giữ trong trình duyệt).

Python chỉ chuẩn bị chữ và màu của từng ô; JS vẽ lại tbody mỗi lần dữ liệu đổi và giữ nguyên vị trí cuộn.
Trả về mã vừa bấm (hoặc None). Bấm ngôi sao thì đổi trạng thái ghim (lưu theo tài khoản, xem chung.ghim_doi).
"""

import html

import streamlit as st

CSS = """
:host{display:block;}
.vo{max-height:var(--cao,560px);overflow:auto;border:1px solid #262b35;border-radius:8px;background:#000;}
/* bề rộng cột cố định (colgroup, table-layout:fixed): số dài/ngắn đổi liên tục nhưng bảng không co giãn */
/* margin-bottom: Chrome (bảng gộp viền + tiêu đề dính) vẽ các hàng lệch xuống ~14px so với bố cục, nên cuộn hết cỡ
   hàng cuối vẫn bị cắt nửa (đo trên Chrome 1920x919 ngày 25/11/2026); chừa thêm khoảng trống để cuộn tới hết hàng cuối */
table{border-collapse:collapse;width:100%;min-width:1560px;table-layout:fixed;margin-bottom:16px;font-family:'Inter',system-ui,sans-serif;
  font-variant-numeric:tabular-nums;font-size:12px;font-weight:500;white-space:nowrap;color:#ffffff;}
thead th{position:sticky;background:#12161e;color:#a3abba;font-weight:500;font-family:'Inter',system-ui,sans-serif;
  font-size:11.5px;padding:6px 5px;border-bottom:1px solid #2c323d;border-right:1px solid #232831;text-align:center;z-index:2;}
thead tr.nhom th{top:0;font-size:11px;letter-spacing:.08em;font-weight:600;text-align:center;border-bottom:2px solid #2f384a;}
thead tr.cot th{top:var(--h1,0px);}
thead th.trai, td.trai{text-align:left;}
th.mua{border-bottom-color:#1f9d5c !important;} th.khop{border-bottom-color:#4f8cff !important;}
th.ban{border-bottom-color:#d1373b !important;}
/* kẻ ô rõ như bảng điện CTCK: đường dọc mỗi cột, đường dọc đậm hơn giữa các nhóm (mua | khớp | bán | thống kê),
   dòng chẵn tô nền rất nhạt để mắt dò theo hàng */
td{padding:4px 4px;text-align:right;border-bottom:1px solid #191c22;border-right:1px solid #1c2028;overflow:hidden;}
tbody tr:nth-child(even) td{background:#0e1015;}
th.gb, td.gb{border-left:2px solid #2f3541;}   /* 2px: thắng đường 1px của ô bên trái khi gộp viền */
td.ma{text-align:left;font-weight:700;}
td.k{font-weight:600;background:#11141a;}   /* cột khớp lệnh tô nền nhạt: tách rõ bên mua / bên bán */
tbody tr:nth-child(even) td.k{background:#171a21;}
td.sao{width:22px;padding:0 2px 0 8px;text-align:center;color:#566074;font-size:15px;}
td.sao:hover{color:#f2c94c;} td.sao.on{color:#f2c94c;}
tbody tr{cursor:pointer;}
tbody tr:hover td{background:#1a2338 !important;}
tbody tr.chon td{background:#182033 !important;}
.chuong{color:#f2c94c;font-size:11px;margin-left:3px;}
/* ô nào vừa đổi số (giá/khối lượng ở 3 bước giá, khớp lệnh, tổng KL, cao/thấp, khối ngoại) bật nền đúng màu của ô
   (xanh tăng, đỏ giảm, vàng tham chiếu, tím trần, xanh lơ sàn, trắng xám nếu là ô không màu), chữ tối, rồi tắt dần */
@keyframes fl{0%,50%{background:var(--fl);color:#0b0c0e;}100%{background:transparent;}}
td.fl{animation:fl 1s ease-out;font-weight:700;}
.tip{position:fixed;z-index:9999;pointer-events:none;background:#283041;color:#e9ecf2;border:1px solid #3a4458;
  border-radius:6px;padding:7px 10px;font:12.5px/1.55 'Inter',system-ui,sans-serif;white-space:pre-line;
  max-width:440px;box-shadow:0 6px 20px rgba(0,0,0,.45);display:none;}
.rong{padding:18px;color:#8a93a5;font:13px 'Inter',system-ui,sans-serif;}
"""

JS = """
export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  let vo = parentElement.querySelector('.vo');
  if (!vo) {
    vo = document.createElement('div'); vo.className = 'vo';
    const tip = document.createElement('div'); tip.className = 'tip';
    parentElement.appendChild(vo); parentElement.appendChild(tip);
    vo.__truoc = {};
    vo.addEventListener('click', (e) => {
      const tr = e.target.closest('tr[data-ma]'); if (!tr) return;
      const ma = tr.getAttribute('data-ma');
      if (e.target.closest('td.sao')) { vo.__set('ghim', ma + '|' + Date.now()); return; }
      // sáng dòng ngay khi bấm; chỉ báo về máy chủ khi đã ngừng bấm 0,15 giây: bấm đổi mã liên tục không dồn hàng
      // chục lượt vẽ lại (mỗi lượt vài trăm ms) mà chỉ chạy một lượt cho mã cuối cùng
      vo.querySelectorAll('tbody tr.chon').forEach(x => x.classList.remove('chon'));
      tr.classList.add('chon');
      clearTimeout(vo.__hen);
      vo.__hen = setTimeout(() => vo.__set('chon', ma + '|' + Date.now()), 150);
    });
    vo.addEventListener('mouseover', (e) => {
      const td = e.target.closest('td[data-tip]');
      if (!td) { tip.style.display = 'none'; return; }
      tip.textContent = td.getAttribute('data-tip');
      const r = td.getBoundingClientRect();
      tip.style.left = (r.right + 8) + 'px'; tip.style.top = (r.top - 2) + 'px'; tip.style.display = 'block';
    });
    vo.addEventListener('mouseleave', () => { tip.style.display = 'none'; });
    vo.addEventListener('scroll', () => { tip.style.display = 'none'; });
  }
  vo.__set = setTriggerValue;
  // cao = 0: bảng lấp phần còn lại của màn hình (trang không cuộn, chỉ bảng cuộn), chừa `duoi` px cho dòng chú thích
  vo.__cao = data.cao; vo.__duoi = data.duoi || 0;
  if (!vo.__vua) {
    vo.__vua = () => {
      if (vo.__cao) return;
      const sc = document.querySelector('[data-testid="stMain"]');
      const top = vo.getBoundingClientRect().top + (sc ? sc.scrollTop : 0);
      let cao = Math.max(220, Math.floor(window.innerHeight - top - vo.__duoi));
      vo.style.setProperty('--cao', cao + 'px');
      // phần dưới bảng (chú thích xuống dòng ở màn hẹp...) còn làm trang cuộn: co bảng đúng bằng phần dư
      const du = sc ? sc.scrollHeight - sc.clientHeight : 0;
      if (du > 0 && cao - du >= 220) vo.style.setProperty('--cao', (cao - du) + 'px');
    };
    window.addEventListener('resize', vo.__vua);
  }
  if (data.cao) vo.style.setProperty('--cao', data.cao + 'px');
  else { vo.__vua(); requestAnimationFrame(vo.__vua); setTimeout(vo.__vua, 400); }
  if (!data.hang.length) { vo.innerHTML = '<div class="rong">' + data.rong + '</div>'; vo.__khung = null; return; }
  const khung = JSON.stringify([data.nhom, data.cot]);
  if (vo.__khung !== khung) {
    const ts = data.cot.map(c => c[3] || 4), tong = ts.reduce((a, b) => a + b, 0);
    vo.__gb = new Set(); let j = 0;
    (data.nhom || []).forEach((n, k) => { if (k > 0) vo.__gb.add(j); j += n[1]; });
    let h = '<table><colgroup>' + ts.map(w => `<col style="width:${(100 * w / tong).toFixed(3)}%">`).join('') + '</colgroup><thead>';
    if (data.nhom) h += '<tr class="nhom">' + data.nhom.map((n, k) => `<th colspan="${n[1]}" class="${n[2] || ''}${k ? ' gb' : ''}">${n[0]}</th>`).join('') + '</tr>';
    h += '<tr class="cot">' + data.cot.map((c, i) => `<th class="${c[1] || ''}${vo.__gb.has(i) ? ' gb' : ''}">${c[0]}</th>`).join('') + '</tr></thead><tbody></tbody></table>';
    vo.innerHTML = h; vo.__khung = khung;
    const r1 = vo.querySelector('tr.nhom');
    vo.style.setProperty('--h1', (r1 ? r1.getBoundingClientRect().height : 0) + 'px');
  }
  const truoc = vo.__truoc, moi = {};
  const SANG = {'#45d483': '#1ee36a', '#ff5c5c': '#ff3d3d', '#f2c94c': '#ffd526', '#d77cff': '#f15cff', '#4fc8e8': '#28d8f0', '#e9ecf2': '#ffffff'};
  const dong = data.hang.map(r => {
    const p = truoc[r.ma]; moi[r.ma] = r.o.map(o => o[0]);
    return `<tr data-ma="${r.ma}" class="${r.chon ? 'chon' : ''}">` + r.o.map((o, i) => {
      const cls = (data.cot[i][2] || '') + (vo.__gb.has(i) ? ' gb' : '');
      const mau = SANG[(o[1] || '').toLowerCase()] || o[1];
      const doi = p && p[i] !== o[0] && o[0] !== '' && !cls.includes('sao') && !cls.includes('ma');
      const tip = o[2] ? ` data-tip="${o[2]}"` : '';
      const nen = doi ? `;--fl:${mau && mau.startsWith('#') && mau !== '#ffffff' ? mau : '#d6dbe5'}` : '';
      const st = (mau ? `color:${mau}` : '') + nen;
      return `<td class="${cls}${doi ? ' fl' : ''}"${tip}${st ? ` style="${st}"` : ''}>${o[0]}</td>`;
    }).join('') + '</tr>';
  }).join('');
  vo.querySelector('tbody').innerHTML = dong;
  vo.__truoc = moi;
}
"""


@st.cache_resource(show_spinner=False)
def _thanh_phan(css: str, js: str):   # CSS/JS là tham số: khóa đệm đổi khi chúng đổi
    return st.components.v2.component("bang_dien_kl", html="", css=css, js=js)


def co_san() -> bool:
    """Streamlit đủ mới để có components v2 (>= 1.51)."""
    return hasattr(st, "components") and hasattr(getattr(st.components, "v2", None), "component")


def ve(nhom: list | None, cot: list, hang: list[dict], key: str, cao: int = 560, rong: str = "Không có mã nào.",
       duoi: int = 0, khi_chon=None) -> tuple:
    """cao = 0: lấp phần còn lại của màn hình (chừa `duoi` px bên dưới). nhom: [(tên, số cột, lớp)]; cot: [(tên, lớp tiêu đề, lớp ô, độ rộng tương đối)] — lớp ô: 'ma', 'k', 'sao', 'trai';
    hang: [{"ma", "chon", "tong", "gia", "mau" (màu giá, dùng làm nền khi nháy), "o": [(chữ, màu, chú thích)]}]. Trả (mã vừa bấm, mã vừa bấm ghim)."""
    for r in hang:
        r["o"] = [(html.escape(str(t)), m, html.escape(tip, quote=True) if tip else None) for t, m, tip in r["o"]]
    lay = lambda v: v.split("|")[0] if isinstance(v, str) and v else None  # noqa: E731

    def bam():
        # `khi_chon(mã)` chạy ngay khi bấm, TRƯỚC lượt vẽ lại: nơi gọi đổi mã và chạy lại cả trang luôn, khỏi vẽ phần
        # chứa bảng một lượt rồi mới chạy lại cả trang (bấm đổi mã liên tục đỡ khựng)
        if khi_chon is not None:
            try:
                v = st.session_state[key]
                ma = lay(v.get("chon") if hasattr(v, "get") else getattr(v, "chon", None))
            except (KeyError, AttributeError):
                ma = None
            if ma:
                khi_chon(ma)
    kq = _thanh_phan(CSS, JS)(data={"nhom": nhom, "cot": cot, "hang": hang, "cao": cao, "rong": rong, "duoi": duoi}, key=key,
                       on_chon_change=bam, on_ghim_change=lambda: None)
    return lay(getattr(kq, "chon", None)), lay(getattr(kq, "ghim", None))
