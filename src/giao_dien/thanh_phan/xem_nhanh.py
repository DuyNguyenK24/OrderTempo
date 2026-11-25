"""
XEM NHANH: phát lại MỘT phiên đã kết thúc trên toàn HOSE, kiểu video "toàn cảnh thị trường trong ngày".

  Trái    ngày · giờ đang phát · VN-Index (điểm, ↗/↘ thay đổi) · đường VN-Index cả phiên (trên tham chiếu xanh,
          dưới đỏ) · số mã tăng/đứng/giảm · nhóm ngành mạnh/yếu nhất lúc đó · thanh thời gian (kéo được), Phát/Dừng, tốc độ
  Phải    bản đồ nhiệt mọi cổ phiếu HOSE gom theo nhóm ngành; ô to nhỏ theo vốn hóa tham chiếu (bố cục đứng yên),
          màu theo % so với tham chiếu (tím trần, xanh lơ sàn); ô nào ĐỔI MÀU thì lật lại như bảng lật sân bay

Toàn bộ phát lại chạy trong trình duyệt (Streamlit components v2, không rerun): dữ liệu cả phiên gửi xuống một lần
(khoảng 470 KB cho 260 phút × 360 mã), sau đó kéo/phát mượt. Bố cục treemap kiểu "squarified" (Bruls, Huizing &
van Wijk 2000) tính bằng JS theo kích thước khung, tự vẽ lại khi đổi cỡ cửa sổ. Chỉ mô tả, không khuyến nghị.
"""

import json

import streamlit as st

CSS = """
:host{display:block;}
.xn{display:grid;grid-template-columns:minmax(250px,27%) 1fr;grid-template-rows:100%;gap:12px;height:var(--cao,640px);
  font-family:'Inter',system-ui,sans-serif;font-variant-numeric:tabular-nums;color:#e9ecf2;}
.trai{display:flex;flex-direction:column;gap:10px;background:#0d1118;border:1px solid #222938;border-radius:10px;
  padding:14px;min-width:0;min-height:0;overflow:hidden;}
.ngay{font-size:12px;color:#9aa3b4;letter-spacing:.06em;text-transform:uppercase;}
.gio{font:600 34px/1 'Inter',system-ui,sans-serif;color:#fff;}
.cs b{font:600 22px 'Inter',system-ui,sans-serif;} .cs span{font:600 13px 'Inter',system-ui,sans-serif;margin-left:8px;}
.cs small{display:block;color:#9aa3b4;font-size:11.5px;margin-bottom:2px;}
svg.bd{width:100%;height:120px;display:block;}
.rong{display:flex;height:8px;border-radius:4px;overflow:hidden;background:#222938;}
.rong i{display:block;height:100%;}
.dem{display:flex;justify-content:space-between;font:600 12.5px 'Inter',system-ui,sans-serif;margin-top:4px;}
.nganh{font-size:12.5px;display:flex;flex-direction:column;gap:3px;flex:1;min-height:0;overflow-y:auto;}
.nganh div{display:grid;grid-template-columns:1fr 62px;gap:6px;}
.nganh div b{font:600 12px 'Inter',system-ui,sans-serif;text-align:right;}
.tieu{font-size:11.5px;color:#9aa3b4;font-weight:600;letter-spacing:.05em;margin-top:2px;}
.dk{display:flex;align-items:center;gap:8px;}
.dk button{background:#2b5fd9;color:#fffffe;border:0;border-radius:8px;padding:7px 14px;font:600 13px inherit;cursor:pointer;}
.dk button.phu{background:#171c26;color:#c9cfdb;border:1px solid #2f384a;padding:6px 9px;font-size:12px;}
.dk button.phu.on{border-color:#4f8cff;color:#7aa7ff;}
input[type=range]{width:100%;accent-color:#4f8cff;}
.phai{position:relative;background:#0a0d13;border:1px solid #222938;border-radius:10px;overflow:hidden;}
.n{position:absolute;box-sizing:border-box;border:1px solid #0a0d13;}
.n .t{position:absolute;left:4px;top:1px;right:4px;font-size:11px;font-weight:700;color:#c9cfdb;white-space:nowrap;
  overflow:hidden;text-overflow:ellipsis;pointer-events:none;}
.o{position:absolute;box-sizing:border-box;border:1px solid #0a0d13;display:flex;flex-direction:column;
  align-items:center;justify-content:center;overflow:hidden;color:#fffffe;line-height:1.15;text-align:center;
  backface-visibility:hidden;transition:background-color 0s linear calc(var(--d,320ms) / 2);cursor:default;}
.o.lat{animation:lat var(--d,320ms) ease-in-out;}
@keyframes lat{0%{transform:perspective(500px) rotateX(0)}50%{transform:perspective(500px) rotateX(90deg)}
  100%{transform:perspective(500px) rotateX(0)}}
.o b{font-weight:700;} .o i{font-style:normal;opacity:.9;font-family:'Inter',system-ui,sans-serif;}
.tip{position:fixed;z-index:9999;pointer-events:none;background:#283041;color:#e9ecf2;border:1px solid #3a4458;
  border-radius:6px;padding:6px 9px;font:12.5px/1.5 'Inter',system-ui,sans-serif;display:none;max-width:320px;}
@media (max-width:820px){.xn{grid-template-columns:1fr;height:auto;} .phai{height:520px;}}
"""

JS = r"""
const MAU = [[-1e9,'#8f1d22'],[-300,'#c0262c'],[-150,'#d94a4f'],[-50,'#8a3a3e'],[-0.5,'#4a4d55'],[0.5,'#2f6f4a'],
             [50,'#2f9a5c'],[150,'#24b866'],[300,'#14823f']];
function mau(p, tran, san){            // p = % × 100
  if (p >= tran * 100 - 1) return '#a23fd1';
  if (p <= san * 100 + 1) return '#1f9fc4';
  let c = MAU[0][1]; for (const [n, m] of MAU) if (p >= n) c = m; return c;
}
function squarify(items, x, y, w, h){  // items: [{w, ...}] đã sắp giảm dần; trả [{...item, x,y,w,h}]
  const out = []; let tong = items.reduce((a, b) => a + b.w, 0); if (tong <= 0) return out;
  const k = (w * h) / tong; let i = 0;
  while (i < items.length){
    const ngan = Math.min(w, h); let hang = [], s = 0, xau = Infinity;
    while (i < items.length){
      const a = items[i].w * k, s2 = s + a, mx = Math.max(...hang.map(t => t.w * k), a), mn = Math.min(...hang.map(t => t.w * k), a);
      const r = Math.max(ngan * ngan * mx / (s2 * s2), (s2 * s2) / (ngan * ngan * mn));
      if (hang.length && r > xau) break;
      hang.push(items[i]); s = s2; xau = r; i++;
    }
    const day = s / ngan; let o = 0;
    for (const t of hang){ const d = t.w * k / day;
      if (w >= h) out.push({...t, x: x, y: y + o, w: day, h: d}); else out.push({...t, x: x + o, y: y, w: d, h: day}); o += d; }
    if (w >= h){ x += day; w -= day; } else { y += day; h -= day; }
  }
  return out;
}
function so(v, n){ return v.toLocaleString('vi-VN', {minimumFractionDigits: n, maximumFractionDigits: n}); }

export default function(component){
  const { data, parentElement } = component;
  let g = parentElement.__xn;
  if (g && g.khoa === data.khoa){ return; }               // cùng phiên: giữ nguyên trạng thái phát lại
  if (g){                                                  // đổi phiên: gỡ hẳn phiên cũ (chỉ một phiên trên màn hình)
    clearInterval(g.hen); if (g.ro) g.ro.disconnect(); (g.nut || []).forEach(e => e.remove());
  }
  const D = JSON.parse(data.json);
  const goc = document.createElement('div'); goc.className = 'xn'; goc.style.setProperty('--cao', data.cao + 'px');
  goc.innerHTML = `<div class="trai"><div><div class="ngay">Phiên ${D.ngay} · HOSE</div><div class="gio">--:--</div></div>
    <div class="cs"><small>VN-Index</small><b>—</b><span></span></div><svg class="bd"></svg>
    <div><div class="rong"></div><div class="dem"></div></div>
    <div class="tieu">NHÓM NGÀNH LÚC NÀY (% theo vốn hóa)</div><div class="nganh"></div>
    <input type="range" min="0" max="${D.gio.length - 1}" value="0">
    <div class="dk"><button class="phat">▶ Phát</button><button class="phu" data-v="1">1×</button>
      <button class="phu on" data-v="2">2×</button><button class="phu" data-v="4">4×</button></div></div>
    <div class="phai"></div>`;
  const tip = document.createElement('div'); tip.className = 'tip';
  parentElement.appendChild(goc); parentElement.appendChild(tip);
  const $ = s => goc.querySelector(s), phai = $('.phai'), thanh = $('input'), nut = $('.phat');
  g = parentElement.__xn = {khoa: data.khoa, f: 0, chay: false, toc: 2, hen: null, o: [], truoc: [], nut: [goc, tip]};
  const nhom_cua = {}; D.nhom.forEach((n, j) => n.ma.forEach(s => nhom_cua[s] = j));
  const idx = {}; D.ma.forEach((s, i) => idx[s] = i);
  const w_nhom = D.nhom.map(n => n.ma.reduce((a, s) => a + D.w[idx[s]], 0));

  function bo_cuc(){
    phai.querySelectorAll('.n,.o').forEach(e => e.remove()); g.o = []; g.truoc = [];
    const W = phai.clientWidth, H = phai.clientHeight;
    const ns = squarify(D.nhom.map((n, j) => ({w: w_nhom[j], j})), 0, 0, W, H);
    for (const n of ns){
      const tieu = n.h > 40 && n.w > 50 ? 16 : 0;
      const e = document.createElement('div'); e.className = 'n';
      Object.assign(e.style, {left: n.x + 'px', top: n.y + 'px', width: n.w + 'px', height: n.h + 'px'});
      if (tieu) e.innerHTML = `<div class="t">${D.nhom[n.j].ten}</div>`;
      phai.appendChild(e);
      const con = squarify(D.nhom[n.j].ma.map(s => ({w: D.w[idx[s]], i: idx[s]})), n.x + 1, n.y + 1 + tieu, n.w - 2, n.h - 2 - tieu);
      for (const t of con){
        const o = document.createElement('div'); o.className = 'o';
        Object.assign(o.style, {left: t.x + 'px', top: t.y + 'px', width: t.w + 'px', height: t.h + 'px'});
        const co = Math.max(8, Math.min(18, Math.sqrt(t.w * t.h) / 4.2));
        o.dataset.i = t.i; o.__co = (t.w > 26 && t.h > 16) ? co : 0; o.__hai = t.h > co * 2.6 && t.w > 34;
        phai.appendChild(o); g.o[t.i] = o;
      }
    }
    ve(g.f, false);
  }

  function ve_bd(f){
    const svg = $('svg.bd'), W = svg.clientWidth || 260, H = 120, cs = D.cs, n = D.gio.length;
    const ds = cs.filter(v => v != null); if (!ds.length || !D.cs_tc){ svg.innerHTML = ''; return; }
    const lo = Math.min(D.cs_tc, ...ds), hi = Math.max(D.cs_tc, ...ds), pad = (hi - lo) * 0.1 || 1;
    const X = i => i / (n - 1) * W, Y = v => H - 4 - (v - lo + pad) / (hi - lo + 2 * pad) * (H - 8);
    let p = ''; for (let i = 0; i <= f; i++) if (cs[i] != null) p += (p ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(cs[i]).toFixed(1);
    const yt = Y(D.cs_tc).toFixed(1), id = 'c' + data.khoa.replace(/\W/g, '');
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.innerHTML = `<defs><clipPath id="${id}t"><rect x="0" y="0" width="${W}" height="${yt}"/></clipPath>
      <clipPath id="${id}d"><rect x="0" y="${yt}" width="${W}" height="${H}"/></clipPath></defs>
      <line x1="0" x2="${W}" y1="${yt}" y2="${yt}" stroke="#f2c94c" stroke-dasharray="3 3" stroke-width="1"/>
      <path d="${p}" fill="none" stroke="#45d483" stroke-width="1.6" clip-path="url(#${id}t)"/>
      <path d="${p}" fill="none" stroke="#ff5c5c" stroke-width="1.6" clip-path="url(#${id}d)"/>
      <line x1="${X(f)}" x2="${X(f)}" y1="0" y2="${H}" stroke="rgba(255,255,255,.18)" stroke-width="6"/>`;
  }

  function ve(f, lat){
    g.f = f; thanh.value = f;
    const p = D.p[f]; $('.gio').textContent = D.gio[f];
    let tang = 0, giam = 0, dung = 0;
    for (let i = 0; i < D.ma.length; i++){
      const v = p[i], o = g.o[i]; if (v > 0) tang++; else if (v < 0) giam++; else dung++;
      if (!o) continue;
      const m = mau(v, D.tran[i], D.san[i]);
      if (g.truoc[i] !== m){
        if (lat && g.truoc[i] !== undefined){ o.classList.remove('lat'); void o.offsetWidth; o.classList.add('lat'); }
        else o.classList.remove('lat');
        o.style.backgroundColor = m; g.truoc[i] = m;
      }
      const t = (v > 0 ? '+' : '') + so(v / 100, 2) + '%';
      if (o.__t !== t){ o.__t = t;
        o.innerHTML = o.__co ? `<b style="font-size:${o.__co}px">${D.ma[i]}</b>` + (o.__hai ? `<i style="font-size:${Math.max(8, o.__co * 0.72)}px">${t}</i>` : '') : ''; }
    }
    const cs = D.cs[f];
    if (cs != null && D.cs_tc){
      const ch = cs - D.cs_tc, m = ch > 0 ? '#45d483' : ch < 0 ? '#ff5c5c' : '#f2c94c';
      $('.cs b').textContent = so(cs, 2); $('.cs b').style.color = m;
      $('.cs span').textContent = `${ch > 0 ? '↗' : ch < 0 ? '↘' : '→'} ${so(Math.abs(ch), 2)} (${so(Math.abs(100 * ch / D.cs_tc), 2)}%)`;
      $('.cs span').style.color = m;
    }
    ve_bd(f);
    const n = tang + giam + dung;
    $('.rong').innerHTML = `<i style="width:${100 * tang / n}%;background:#45d483"></i><i style="width:${100 * dung / n}%;background:#f2c94c"></i><i style="width:${100 * giam / n}%;background:#ff5c5c"></i>`;
    $('.dem').innerHTML = `<span style="color:#45d483">↑ ${tang}</span><span style="color:#f2c94c">■ ${dung}</span><span style="color:#ff5c5c">↓ ${giam}</span>`;
    const ng = D.nhom.map((x, j) => { let a = 0, b = 0; for (const s of x.ma){ const i = idx[s]; a += D.w[i] * p[i]; b += D.w[i]; } return [x.ten, b ? a / b / 100 : 0]; })
      .sort((a, b) => b[1] - a[1]);
    $('.nganh').innerHTML = ng.map(([t, v]) => `<div><span>${t}</span><b style="color:${v > 0 ? '#45d483' : v < 0 ? '#ff5c5c' : '#f2c94c'}">${v > 0 ? '+' : ''}${so(v, 2)}%</b></div>`).join('');
  }

  function dung(){ g.chay = false; clearInterval(g.hen); nut.textContent = '▶ Phát'; }
  function phat(){
    if (g.f >= D.gio.length - 1) ve(0, false);
    g.chay = true; nut.textContent = '❚❚ Dừng'; clearInterval(g.hen);
    phai.style.setProperty('--d', Math.min(320, 0.9 * 240 / g.toc) + 'ms');     // lật xong trước khung kế tiếp
    g.hen = setInterval(() => { if (g.f >= D.gio.length - 1) return dung(); ve(g.f + 1, true); }, 240 / g.toc);
  }
  nut.onclick = () => g.chay ? dung() : phat();
  goc.querySelectorAll('button.phu').forEach(b => b.onclick = () => {
    g.toc = +b.dataset.v; goc.querySelectorAll('button.phu').forEach(x => x.classList.toggle('on', x === b)); if (g.chay) phat(); });
  thanh.oninput = () => { dung(); phai.style.setProperty('--d', '320ms'); ve(+thanh.value, true); };
  phai.addEventListener('mousemove', e => {
    const o = e.target.closest('.o'); if (!o){ tip.style.display = 'none'; return; }
    const i = +o.dataset.i, v = D.p[g.f][i];
    tip.innerHTML = `<b>${D.ma[i]}</b> · ${D.ten[i] || ''}<br>${D.gio[g.f]}: <b style="color:${v > 0 ? '#45d483' : v < 0 ? '#ff5c5c' : '#f2c94c'}">${v > 0 ? '+' : ''}${so(v / 100, 2)}%</b>`;
    tip.style.display = 'block'; tip.style.left = Math.min(e.clientX + 14, innerWidth - 330) + 'px'; tip.style.top = (e.clientY + 14) + 'px';
  });
  phai.addEventListener('mouseleave', () => tip.style.display = 'none');
  phai.addEventListener('animationend', e => e.target.classList.remove('lat'));
  g.ro = new ResizeObserver(() => bo_cuc()); g.ro.observe(phai);
  bo_cuc();
}
"""


def co_san() -> bool:
    return hasattr(st, "components") and hasattr(getattr(st.components, "v2", None), "component")


@st.cache_resource(show_spinner=False)
def _thanh_phan(css: str, js: str):   # CSS/JS là tham số: khóa đệm đổi khi chúng đổi
    return st.components.v2.component("xem_nhanh_kl", html="", css=css, js=js)


def ve(du_lieu: dict, key: str, cao: int = 640) -> None:
    _thanh_phan(CSS, JS)(data={"json": json.dumps(du_lieu, ensure_ascii=False, separators=(",", ":")),
                        "khoa": f"{key}_{du_lieu['ngay']}", "cao": cao}, key=key)
