"""
BIỂU ĐỒ CẬP NHẬT TẠI CHỖ (Streamlit components v2 + plotly.js): thay cho st.plotly_chart ở các phần tự làm mới.

st.plotly_chart tính mã phần tử từ cả nội dung hình, nên mỗi lần số liệu đổi (mỗi giây) biểu đồ bị gỡ ra và vẽ lại từ
đầu: thấy rõ chớp trắng/giật. Ở đây giữ nguyên một khung <div> và gọi Plotly.react: chỉ phần số liệu đổi, không chớp,
giữ được mức phóng to (uirevision).

plotly.js nạp một lần từ CDN jsDelivr (cùng phiên bản lớn với gói plotly đang cài). Không nạp được (mất mạng): báo về
Python và từ lần vẽ sau quay lại st.plotly_chart.
"""


import plotly.io as pio
import streamlit as st



@st.cache_resource(show_spinner=False)
def _phien_ban_js() -> str:
    """Đúng phiên bản plotly.js mà gói plotly (Python) đang cài đi kèm, để JSON hình khớp với bộ vẽ."""
    import re
    from pathlib import Path

    import plotly
    try:
        dau = (Path(plotly.__file__).parent / "package_data" / "plotly.min.js").open(encoding="utf-8").read(200)
        return re.search(r"plotly\.js v(\d+\.\d+\.\d+)", dau).group(1)
    except (OSError, AttributeError):
        return "3.0.1"

JS = """
function napPlotly(url) {
  if (window.Plotly) return Promise.resolve(window.Plotly);
  if (!window.__klPlotly) window.__klPlotly = new Promise((ok, loi) => {
    const s = document.createElement('script'); s.src = url; s.async = true;
    s.onload = () => ok(window.Plotly); s.onerror = () => { window.__klPlotly = null; loi(new Error('khong nap duoc plotly.js')); };
    document.head.appendChild(s);
  });
  return window.__klPlotly;
}
const BO_NUT = ['toImage', 'zoom2d', 'pan2d', 'select2d', 'lasso2d', 'autoScale2d', 'hoverClosestCartesian',
                'hoverCompareCartesian', 'toggleSpikelines'];
export default function(component) {
  const { data, parentElement, setTriggerValue } = component;
  let el = parentElement.querySelector('div.kl-bd');
  if (!el) {
    el = document.createElement('div'); el.className = 'kl-bd'; el.style.width = '100%'; parentElement.appendChild(el);
    // vẽ lúc khung còn ẩn (thẻ tab chưa mở) thì plotly lấy sai bề rộng: khung đổi cỡ (mở thẻ) -> co giãn lại cho vừa
    new ResizeObserver(() => { if (window.Plotly && el.data) window.Plotly.Plots.resize(el); }).observe(el);
  }
  el.style.height = data.cao + 'px';
  napPlotly(data.url).then((P) => {
    const f = JSON.parse(data.fig);
    f.layout = f.layout || {}; f.layout.autosize = true; delete f.layout.width; f.layout.uirevision = data.key;
    const cot = f.layout.meta && f.layout.meta.cot_hover;
    // chỉ giữ +/− và nút về khung ban đầu. Dùng danh sách PHẲNG (modeBarButtonsToRemove): mảng lồng mảng
    // (modeBarButtons) bị Plotly.react coi là cấu hình đổi ở mọi lần cập nhật -> vẽ lại từ đầu mỗi giây = chớp
    P.react(el, f.data || [], f.layout, {responsive: true, displaylogo: false, modeBarButtonsToRemove: BO_NUT});
    el.__goc = {shapes: f.layout.shapes || [], annotations: f.layout.annotations || []};
    if (cot && !el.__cot) {            // cột sáng nhạt theo chuột (rộng 9px), nằm dưới đường giá
      el.__cot = true;
      el.on('plotly_hover', (e) => {
        const p = e.points && e.points[0]; if (!p) return;
        const ngang = el.layout && el.layout.meta && el.layout.meta.ngang;
        const g = el.__goc, yr = (p.yaxis && p.yaxis._id) || 'y';
        const sh = [{type: 'line', xref: 'x', yref: 'paper', x0: p.x, x1: p.x, y0: 0, y1: 1,
          line: {color: 'rgba(255,255,255,0.10)', width: 9}, layer: 'below'}];
        const an = [];
        if (ngang && typeof p.y === 'number') {      // đường gióng ngang: điểm đang xem nằm ở mức nào trên trục
          sh.push({type: 'line', xref: 'paper', yref: yr, x0: 0, x1: 1, y0: p.y, y1: p.y,
                   line: {color: 'rgba(255,255,255,0.45)', width: 1, dash: 'dot'}});
          // nhãn nằm trên trục số bên phải (như VPBS/SSI) khi lề phải đủ chỗ; lề hẹp thì đặt vào trong vùng vẽ để không
          // bị cắt mất phần số
          const ngoai = ((el._fullLayout && el._fullLayout.margin && el._fullLayout.margin.r) || 0) >= 54;
          an.push({xref: 'paper', yref: yr, x: 1, y: p.y, xanchor: ngoai ? 'left' : 'right', showarrow: false, borderpad: 2,
                   text: p.y.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}),
                   font: {size: 10, color: '#0e1015'}, bgcolor: '#c9cfdb'});
        }
        if (el.layout.meta.o_goc && typeof p.y === 'number') {   // giờ · điểm · thay đổi: một dòng cố định góc trên trái
          const gio = String(p.x).slice(11, 16), cd = p.customdata || '';
          const mau = String(cd).startsWith('-') ? '#ff5c5c' : String(cd).startsWith('+0.00') ? '#f2c94c' : '#45d483';
          an.push({xref: 'paper', yref: 'paper', x: 0, y: 1, xanchor: 'left', yanchor: 'top', showarrow: false,
                   align: 'left', borderpad: 3, bgcolor: 'rgba(23,28,38,0.92)', bordercolor: '#2a4070',
                   text: `<b>${gio}</b> · ${p.y.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2})}`
                         + ` <span style="color:${mau}">${cd}</span>`, font: {size: 11, color: '#e9ecf2'}});
        }
        // dòng góc trên trái đè lên nhãn điểm tham chiếu: ẩn nhãn đó khi đang rê chuột, rời chuột thì hiện lại
        const goc = el.layout.meta.o_goc ? [] : g.annotations;
        P.relayout(el, {shapes: g.shapes.concat(sh), annotations: goc.concat(an)});
      });
      el.on('plotly_unhover', () => P.relayout(el, {shapes: el.__goc.shapes, annotations: el.__goc.annotations}));
    }
  }).catch(() => setTriggerValue('loi', String(Date.now())));
}
"""


@st.cache_resource(show_spinner=False)
def _thanh_phan(js: str):      # JS là tham số: khóa đệm đổi khi mã JS đổi
    return st.components.v2.component("bieu_do_song_kl", js=js, isolate_styles=False)


def dung_duoc() -> bool:
    return (hasattr(st, "components") and hasattr(getattr(st.components, "v2", None), "component")
            and not st.session_state.get("_bd_song_loi"))


_JSON: dict = {}


def ve(fig, key: str) -> None:
    """Vẽ `fig` (chiều cao lấy từ layout.height) vào khung giữ nguyên giữa các lần làm mới."""
    cao = int(fig.layout.height or 300)
    x = _JSON.get(key)
    if x is None or x[0] is not fig:        # cùng một hình (đã giữ sẵn) thì khỏi chuyển sang JSON lại
        fig.update_layout(template="plotly_dark")    # nền tối như giao diện (st.plotly_chart tự áp giao diện Streamlit)
        x = _JSON[key] = (fig, pio.to_json(fig, validate=False))
    kq = _thanh_phan(JS)(data={"fig": x[1], "cao": cao, "key": key,
                             "url": f"https://cdn.jsdelivr.net/npm/plotly.js-dist-min@{_phien_ban_js()}/plotly.min.js"},
                       key=f"bds_{key}", on_loi_change=lambda: None)
    if getattr(kq, "loi", None):
        st.session_state["_bd_song_loi"] = True       # mất mạng tới CDN: các lần sau dùng st.plotly_chart
