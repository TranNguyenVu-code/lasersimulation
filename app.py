"""Ứng dụng Streamlit — Mô phỏng nhiệt độ trong da khi triệt lông bằng laser
và đề xuất cửa sổ thông số an toàn theo tông da.

Chạy:  streamlit run app.py
Chỉ phục vụ học tập — KHÔNG dùng để chọn thông số điều trị.
"""
from __future__ import annotations

import io
import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import sys
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="Mô phỏng nhiệt laser triệt lông", page_icon="🔬", layout="wide")

# Đảm bảo Python tìm thấy thư mục core/ nằm cạnh app.py (cần trên Streamlit Cloud)
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_need = ["__init__.py", "params.py", "sources.py", "thermal.py", "analysis.py", "validation.py", "spectra.py"]
_missing = [f for f in _need if not (ROOT / "core" / f).exists()]
if _missing:
    st.error("❌ Thiếu thư mục **core/** hoặc file bên trong, nằm cạnh app.py trên GitHub.\n\n"
             f"Đang tìm trong: `{ROOT / 'core'}`\n\nFile còn thiếu: " + ", ".join(f"`core/{f}`" for f in _missing) +
             "\n\nHãy tải lên đúng cấu trúc: `app.py`, `requirements.txt` và thư mục `core/` (7 file).")
    st.stop()

from core.params import (SimParams, LASERS, SKIN_TYPES, HAIR_COLORS, PARAM_TABLE,  # noqa: E402
                         LASER_SOURCE, mua_melanin, mua_skin_baseline)
from core.sources import SOURCES  # noqa: E402
from core import analysis as A  # noqa: E402
from core import thermal as TH  # noqa: E402
from core import validation as V  # noqa: E402
from core import spectra as SP  # noqa: E402

LASER_COLORS = {"Ruby 694 nm": "#d62728", "Alexandrite 755 nm": "#ff7f0e",
                "Diode 800 nm": "#9467bd", "Nd:YAG 1064 nm": "#1f77b4"}
SKIN_COLORS = {"Da sáng": "#f3d9c4", "Da trung bình": "#c68e65", "Da sẫm": "#6b4430"}


def src(key: str) -> str:
    """Nhãn nguồn ngắn, vd. '[5]'."""
    return SOURCES[key]["id"]


# ============================================================================
# Bộ nhớ đệm
# ============================================================================

@st.cache_resource(max_entries=12, show_spinner=False)
def cached_run(pjson: str) -> A.Outcome:
    return A.run(SimParams(**json.loads(pjson)))


@st.cache_data(max_entries=64, show_spinner=False)
def cached_light(pjson: str):
    return A.run_light(SimParams(**json.loads(pjson)))


@st.cache_data(max_entries=32, show_spinner=False)
def cached_threshold(pjson: str):
    return A.fmel_threshold(SimParams(**json.loads(pjson)))


@st.cache_data(max_entries=8, show_spinner=False)
def cached_energy(pjson: str):
    return V.energy_conservation(SimParams(**json.loads(pjson)))


@st.cache_data(show_spinner=False)
def cached_cylinder():
    return V.analytic_cylinder()


@st.cache_data(max_entries=8, show_spinner=False)
def cached_svaasand(pjson: str):
    return V.compare_svaasand(SimParams(**json.loads(pjson)))


def pj(p: SimParams) -> str:
    return json.dumps(p.to_dict(), sort_keys=True)


# ============================================================================
# Thanh bên — đầu vào (Bảng 5)
# ============================================================================

PRESETS = {
    "— Tự chọn —": None,
    "Hình 6a: Ruby, da trung bình, 100 ms": dict(skin="Da trung bình", laser="Ruby 694 nm", tau=100, F=25.1),
    "Hình 6b: Nd:YAG, da trung bình, 100 ms": dict(skin="Da trung bình", laser="Nd:YAG 1064 nm", tau=100, F=47.0),
    "Da sáng, Diode 800 nm, 30 ms": dict(skin="Da sáng", laser="Diode 800 nm", tau=30, F=30.0),
    "Da sẫm, Nd:YAG, 200 ms": dict(skin="Da sẫm", laser="Nd:YAG 1064 nm", tau=200, F=55.0),
}

with st.sidebar:
    st.header("⚙️ Thông số")
    preset_name = st.selectbox("Kịch bản mẫu", list(PRESETS))
    pre = PRESETS[preset_name] or {}

    st.subheader("Da và lông")
    skin_opts = list(SKIN_TYPES) + ["Tự nhập f_mel"]
    skin = st.radio("Tông da", skin_opts, index=skin_opts.index(pre.get("skin", "Da trung bình")),
                    help=f"Tỉ lệ melanosome trong thượng bì theo Jacques (1998) {src('JACQUES1998')}.")
    if skin == "Tự nhập f_mel":
        fmel = st.slider("f_mel (%)", 1.0, 45.0, 13.5, 0.5) / 100
    else:
        fmel = SKIN_TYPES[skin]["fmel"]
        lo, hi = SKIN_TYPES[skin]["range"]
        st.caption(f"f_mel = {fmel*100:.1f}% (khoảng {lo*100:.1f}–{hi*100:.0f}%, Fitzpatrick "
                   f"{SKIN_TYPES[skin]['fitz']}) {src('JACQUES1998')}")
    hair = st.selectbox("Màu lông", list(HAIR_COLORS),
                        help="Hệ số nhân vào melanin của thân/hành lông — GIẢ ĐỊNH của mô hình.")

    st.subheader("Laser")
    laser_opts = list(LASERS) + ["Tùy chỉnh bước sóng"]
    laser = st.selectbox("Loại laser", laser_opts, index=laser_opts.index(pre.get("laser", "Diode 800 nm")))
    if laser == "Tùy chỉnh bước sóng":
        lam = float(st.slider("Bước sóng (nm)", 650, 1100, 810, 5))
        st.caption("µa máu và µa khác được nội suy giữa 4 bước sóng của [5].")
    else:
        lam = LASERS[laser]["lam"]
    tau = st.select_slider("Độ rộng xung τ (ms)", [3, 5, 10, 20, 30, 50, 100, 150, 200, 300, 400],
                           value=pre.get("tau", 100))
    F = st.slider("Mật độ năng lượng F (J/cm²)", 5.0, 200.0, float(pre.get("F", 30.0)), 0.5)

    st.subheader("Làm mát bề mặt")
    cooling = st.toggle("Bật làm mát", value=True, help=f"Theo [5]: giữ bề mặt 5 °C, làm lạnh trước 0,5 s.")
    T_cool, precool, h_cool, cool_after = 5.0, 500.0, None, True
    if cooling:
        T_cool = st.slider("Nhiệt độ đầu làm lạnh (°C)", -5.0, 20.0, 5.0, 0.5)
        precool = st.slider("Thời gian làm lạnh trước (ms)", 0, 2000, 500, 50)
        mode = st.radio("Kiểu tiếp xúc", ["Lý tưởng (giữ đúng nhiệt độ) [5]", "Hệ số truyền nhiệt h"], index=0)
        if mode.startswith("Hệ số"):
            h_cool = float(st.number_input("h (W/m²·K)", 500.0, 1e6, 2e4, 1000.0))
        cool_after = st.checkbox("Tiếp tục làm mát sau xung", value=True)

    with st.expander("🔧 Thông số nâng cao"):
        k_back = st.slider("Tán xạ ngược k", 1.5, 3.5, 2.5, 0.1, help=src("SVAASAND2004"))
        c_cal = st.slider("Hệ số hiệu chỉnh c", 0.40, 0.90, 0.614, 0.001, help="Hiệu chỉnh theo [5]")
        epi_um = st.slider("Bề dày thượng bì (µm)", 40, 120, 60, 5, help=src("JACQUES1998"))
        bulb_depth = st.slider("Độ sâu hành lông (mm)", 1.5, 3.8, 3.0, 0.1, help="Giả định; [5] dùng 2–4 mm")
        bulb_d = st.slider("Đường kính hành lông (µm)", 150, 400, 300, 10, help=src("SVAASAND2004"))
        mua_bulb = st.slider("Melanin hành lông ở 694 nm (cm⁻¹)", 10.0, 60.0, 35.0, 1.0, help=src("SVAASAND2004"))
        shaft_r = st.slider("Bán kính thân lông (µm)", 20, 60, 40, 5, help="Giả định")
        f_blood = st.slider("Tỉ lệ máu trung bì (%)", 0.5, 5.0, 2.0, 0.5, help=src("SVAASAND2004")) / 100
        T_epi = st.slider("Ngưỡng tổn thương thượng bì (°C)", 55.0, 70.0, 60.0, 0.5, help=src("SVAASAND2004"))
        T_foll = st.slider("Ngưỡng phá nang lông (°C)", 60.0, 75.0, 65.0, 0.5, help=src("SVAASAND2004"))
        dx = st.select_slider("Bước lưới (µm)", [20.0, 10.0, 5.0], value=10.0,
                              help="10 µm như báo cáo; 20 µm nhanh gấp ~16 lần; 5 µm để kiểm tra hội tụ.")
        probe = st.radio("Điểm đo 'mép hành lông'", ["Ô ngoài cùng của hành lông (như báo cáo)",
                                                     "Nội suy tại đúng r = R_hành lông"], index=0)

p = SimParams(
    lam_nm=lam, tau_ms=float(tau), fluence=F, fmel=fmel, hair_factor=HAIR_COLORS[hair],
    epi_um=float(epi_um), f_blood=f_blood, mua_bulb_694=mua_bulb, bulb_d_um=float(bulb_d),
    shaft_r_um=float(shaft_r), bulb_depth_mm=bulb_depth, k_back=k_back, c_cal=c_cal,
    T_epi_dmg=T_epi, T_foll_dmg=T_foll, cooling=cooling, T_cool=T_cool, precool_ms=float(precool),
    h_cool=h_cool, cool_after=cool_after, dx_um=float(dx),
    edge_probe="cell" if probe.startswith("Ô") else "interp",
)

# ============================================================================
# Đầu trang + chỉ số chính
# ============================================================================

st.title("🔬 Mô phỏng nhiệt độ trong da khi triệt lông bằng laser")
st.caption("Mô hình 2D trục đối xứng: ánh sáng theo lý thuyết khuếch tán (hiệu chỉnh theo Svaasand & Nelson 2004) "
           "+ phương trình truyền nhiệt giải bằng sai phân hữu hạn. Mọi thông số có nguồn — xem thẻ **📚 Nguồn dữ liệu**.")
st.warning("⚠️ Công cụ phục vụ **học tập và nghiên cứu**. Giá trị tuyệt đối chỉ để so sánh; "
           "KHÔNG dùng để chọn thông số điều trị trên người.", icon="⚠️")

with st.spinner("Đang mô phỏng (2 lần giải: nền làm mát + đáp ứng đơn vị)…"):
    out = cached_run(pj(p))

pk = out.peaks(F)
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("T max thượng bì", f"{pk['T_epi']:.1f} °C", f"{pk['T_epi']-p.T_epi_dmg:+.1f} so với ngưỡng",
          delta_color="inverse")
c2.metric("T max mép hành lông", f"{pk['T_bulb_edge']:.1f} °C", f"{pk['T_bulb_edge']-p.T_foll_dmg:+.1f} so với ngưỡng")
c3.metric("F_min (phá nang lông)", f"{out.Fmin:.1f} J/cm²")
c4.metric("F_max (chưa bỏng)", f"{out.Fmax:.1f} J/cm²")
c5.metric("Hệ số cửa sổ W", f"{out.W:.2f}", "có cửa sổ" if out.W >= 1 else "không có cửa sổ",
          delta_color="normal" if out.W >= 1 else "inverse")

kind, msg = out.verdict(F)
getattr(st, kind)(f"**Kết luận tự động:** {msg}")

# Thanh trực quan F so với [Fmin, Fmax]
fig_bar = go.Figure()
xmax = max(F, out.Fmax, out.Fmin) * 1.25
if out.W >= 1:
    fig_bar.add_shape(type="rect", x0=out.Fmin, x1=out.Fmax, y0=0, y1=1, fillcolor="rgba(44,160,44,0.35)", line_width=0)
fig_bar.add_shape(type="rect", x0=0, x1=min(out.Fmin, out.Fmax), y0=0, y1=1, fillcolor="rgba(255,193,7,0.25)", line_width=0)
fig_bar.add_shape(type="rect", x0=out.Fmax, x1=xmax, y0=0, y1=1, fillcolor="rgba(214,39,40,0.25)", line_width=0)
fig_bar.add_vline(x=F, line_width=3, line_color="black")
fig_bar.add_annotation(x=F, y=1.15, text=f"F = {F:g}", showarrow=False)
fig_bar.add_annotation(x=out.Fmin, y=-0.35, text=f"F_min {out.Fmin:.1f}", showarrow=False, font_color="#b8860b")
fig_bar.add_annotation(x=out.Fmax, y=-0.35, text=f"F_max {out.Fmax:.1f}", showarrow=False, font_color="#d62728")
fig_bar.update_layout(height=110, margin=dict(l=10, r=10, t=25, b=30), xaxis=dict(range=[0, xmax], title="J/cm²"),
                      yaxis=dict(visible=False, range=[-0.6, 1.3]), plot_bgcolor="white")
st.plotly_chart(fig_bar)

tabs = st.tabs(["🔥 Bản đồ nhiệt", "📈 Theo thời gian", "🌈 So sánh bước sóng", "🗺️ Bản đồ cửa sổ an toàn",
                "⏱️ Độ rộng xung", "🎯 Ngưỡng sắc tố da", "🔬 Độ nhạy", "✅ Kiểm chứng",
                "🧪 Phổ hấp thụ", "📖 Mô hình", "📚 Nguồn dữ liệu"])

grid = TH.Grid.build(p)
masks = TH.build_masks(p, grid)

# ============================================================================
# 1) Bản đồ nhiệt
# ============================================================================
with tabs[0]:
    field_peak, t_peak = out.field_at_bulb_peak(F)
    snap_ms = (out.unit.snap_t * 1e3).round(1)
    colA, colB = st.columns([3, 2])
    with colA:
        t_sel = st.select_slider("Thời điểm (ms, tính từ lúc bắt đầu xung)", options=[float(x) for x in snap_ms],
                                 value=float(snap_ms[np.argmin(np.abs(snap_ms - t_peak * 1e3))]),
                                 help="Mặc định: lúc mép hành lông nóng nhất.")
        field, t_show = out.field_at(F, t_sel / 1e3)
        r_mm = grid.r * 1e3
        z_mm = grid.z * 1e3
        x_full = np.concatenate([-r_mm[::-1], r_mm])
        Z_full = np.hstack([field[:, ::-1], field])
        zmax = st.slider("Giới hạn thang màu (°C)", 40, 150, int(min(150, max(70, np.nanmax(Z_full)))), 5)
        fig = go.Figure()
        fig.add_trace(go.Heatmap(x=x_full, y=z_mm, z=Z_full, colorscale="Inferno", zmin=float(np.nanmin(Z_full)),
                                 zmax=zmax, colorbar=dict(title="°C"), zsmooth="best",
                                 hovertemplate="r=%{x:.3f} mm<br>z=%{y:.3f} mm<br>T=%{z:.1f} °C<extra></extra>"))
        for lvl, dash, name in [(p.T_foll_dmg, "solid", f"{p.T_foll_dmg:g} °C"), (p.T_epi_dmg, "dash", f"{p.T_epi_dmg:g} °C")]:
            fig.add_trace(go.Contour(x=x_full, y=z_mm, z=Z_full, showscale=False, name=name,
                                     contours=dict(start=lvl, end=lvl, size=1, coloring="none"),
                                     line=dict(color="cyan", dash=dash, width=2), hoverinfo="skip", showlegend=True))
        rb = p.bulb_d_um / 2e3
        fig.add_shape(type="circle", x0=-rb, x1=rb, y0=p.bulb_depth_mm - rb, y1=p.bulb_depth_mm + rb,
                      line=dict(color="white", dash="dot"))
        fig.add_hline(y=p.epi_um / 1e3, line=dict(color="white", dash="dot", width=1))
        fig.update_yaxes(autorange="reversed", title="Độ sâu z (mm)")
        fig.update_xaxes(title="Bán kính r (mm) — đối xứng quanh trục sợi lông")
        fig.update_layout(height=680, title=f"Nhiệt độ trong da tại t = {t_show*1e3:.1f} ms (F = {F:g} J/cm²)",
                          legend=dict(orientation="h", y=-0.12), margin=dict(t=50))
        st.plotly_chart(fig)
    with colB:
        st.markdown("**Phóng to thượng bì (0–0,3 mm)**")
        nz_zoom = int(np.searchsorted(z_mm, 0.3))
        fz = go.Figure(go.Heatmap(x=x_full, y=z_mm[:nz_zoom], z=Z_full[:nz_zoom], colorscale="Inferno",
                                  zmin=float(np.nanmin(Z_full[:nz_zoom])), zmax=max(p.T_epi_dmg + 10, float(np.nanmax(Z_full[:nz_zoom]))),
                                  colorbar=dict(title="°C")))
        fz.add_trace(go.Contour(x=x_full, y=z_mm[:nz_zoom], z=Z_full[:nz_zoom], showscale=False,
                                contours=dict(start=p.T_epi_dmg, end=p.T_epi_dmg, size=1, coloring="none"),
                                line=dict(color="cyan", dash="dash", width=2), hoverinfo="skip"))
        fz.update_yaxes(autorange="reversed", title="z (mm)")
        fz.update_layout(height=300, margin=dict(t=10, b=30))
        st.plotly_chart(fz)

        st.markdown("**Mật độ năng lượng ánh sáng φ(z) và nhiệt độ theo độ sâu**")
        phi = TH.fluence_rate_profile(p, grid.z, F)
        fp = make_subplots(specs=[[{"secondary_y": True}]])
        fp.add_trace(go.Scatter(x=z_mm, y=phi, name="φ(z) (J/cm²)", line=dict(color="#2ca02c")), secondary_y=False)
        fp.add_trace(go.Scatter(x=z_mm, y=field[:, 0], name="T trên trục lông", line=dict(color="#d62728")), secondary_y=True)
        fp.add_trace(go.Scatter(x=z_mm, y=field[:, -1], name="T giữa hai nang lông", line=dict(color="#ff7f0e", dash="dot")),
                     secondary_y=True)
        fp.add_trace(go.Scatter(x=[z_mm[0], z_mm[-1]], y=[F, F], name="φ = F", mode="lines",
                                line=dict(color="#2ca02c", dash="dot", width=1)), secondary_y=False)
        fp.add_vrect(x0=p.bulb_depth_mm - rb, x1=p.bulb_depth_mm + rb, fillcolor="gray", opacity=0.15, line_width=0,
                     annotation_text="hành lông")
        fp.update_xaxes(title="Độ sâu z (mm)")
        fp.update_yaxes(title_text="φ (J/cm²)", secondary_y=False)
        fp.update_yaxes(title_text="T (°C)", secondary_y=True)
        fp.update_layout(height=340, legend=dict(orientation="h", y=-0.3), margin=dict(t=10))
        st.plotly_chart(fp)
        st.caption(f"µa thượng bì = {p.mua_epi:.2f} cm⁻¹ · µa hành lông = {p.mua_hair:.2f} cm⁻¹ · "
                   f"µ_eff trung bì = {p.mu_eff:.2f} cm⁻¹ · µs' = {p.musp:.1f} cm⁻¹ · "
                   f"φ = F ở độ sâu {TH.depth_where_phi_equals_F(p):.2f} mm")
    buf = io.StringIO()
    pd.DataFrame(field, index=np.round(z_mm, 4), columns=np.round(r_mm, 4)).to_csv(buf)
    st.download_button("⬇️ Tải trường nhiệt độ (CSV: hàng = z mm, cột = r mm)", buf.getvalue(),
                       file_name=f"truong_nhiet_t{t_show*1e3:.0f}ms.csv", mime="text/csv")

# ============================================================================
# 2) Theo thời gian
# ============================================================================
with tabs[1]:
    t, s = out.series(F)
    show_pre = st.checkbox("Hiện giai đoạn làm lạnh trước", value=False)
    m = np.ones_like(t, bool) if show_pre else t >= -0.01
    fig = go.Figure()
    for key, name, color, dash in [("bulb_edge", "Mép hành lông", "#d62728", "solid"),
                                   ("bulb_center", "Tâm hành lông", "#8c564b", "dot"),
                                   ("epi_far", "Thượng bì (giữa các nang lông)", "#1f77b4", "solid"),
                                   ("shaft_top", "Thân lông ngay dưới thượng bì", "#9467bd", "dash")]:
        fig.add_trace(go.Scatter(x=t[m] * 1e3, y=s[key][m], name=name, line=dict(color=color, dash=dash)))
    fig.add_vrect(x0=0, x1=p.tau_ms, fillcolor="gold", opacity=0.15, line_width=0, annotation_text="xung laser")
    fig.add_hline(y=p.T_foll_dmg, line=dict(color="#d62728", dash="dot"), annotation_text=f"ngưỡng nang lông {p.T_foll_dmg:g} °C")
    fig.add_hline(y=p.T_epi_dmg, line=dict(color="#1f77b4", dash="dot"), annotation_text=f"ngưỡng thượng bì {p.T_epi_dmg:g} °C",
                  annotation_position="bottom right")
    fig.update_layout(height=520, xaxis_title="Thời gian (ms)", yaxis_title="Nhiệt độ (°C)",
                      legend=dict(orientation="h", y=-0.2), hovermode="x unified")
    st.plotly_chart(fig)
    k_edge = int(np.argmax(s["bulb_edge"]))
    k_epi = int(np.argmax(s["epi_far"]))
    st.markdown(f"- Mép hành lông đạt cực đại **{s['bulb_edge'][k_edge]:.1f} °C** lúc **{t[k_edge]*1e3:.0f} ms** "
                f"({'sau' if t[k_edge] > p.tau_ms/1e3 else 'trong'} xung).\n"
                f"- Thượng bì đạt cực đại **{s['epi_far'][k_epi]:.1f} °C** lúc **{t[k_epi]*1e3:.0f} ms**.\n"
                f"- Thời gian hồi nhiệt (Anderson & Parrish {src('ANDERSON1983')}): thân lông Ø{2*p.shaft_r_um:g} µm ≈ "
                f"**{A.thermal_relaxation_ms(2*p.shaft_r_um):.1f} ms**, hành lông Ø{p.bulb_d_um:g} µm ≈ "
                f"**{A.thermal_relaxation_ms(p.bulb_d_um, geom='cầu'):.0f} ms**, thượng bì {p.epi_um:g} µm ≈ "
                f"**{A.thermal_relaxation_ms(p.epi_um, geom='tấm'):.1f} ms**.")
    df_t = pd.DataFrame({"t_ms": t * 1e3, **{k: v for k, v in s.items()}})
    st.download_button("⬇️ Tải chuỗi thời gian (CSV)", df_t.to_csv(index=False), "chuoi_thoi_gian.csv", "text/csv")

# ============================================================================
# 3) So sánh bước sóng
# ============================================================================
with tabs[2]:
    st.markdown("Chạy **4 loại laser** với cùng tông da, màu lông, độ rộng xung và cách làm mát hiện tại.")
    rows = []
    for L, v in LASERS.items():
        q = p.with_(lam_nm=v["lam"])
        Fmin, Fmax, W = cached_light(pj(q))
        rows.append({"Laser": L, "λ (nm)": v["lam"], "F_min (J/cm²)": Fmin, "F_max (J/cm²)": Fmax, "W": W,
                     "Độ rộng cửa sổ (J/cm²)": max(0.0, Fmax - Fmin)})
    dfw = pd.DataFrame(rows)
    best = dfw.loc[dfw["W"].idxmax()]
    c1, c2 = st.columns(2)
    with c1:
        fig = go.Figure()
        for _, r in dfw.iterrows():
            ok = r["W"] >= 1
            fig.add_trace(go.Bar(y=[r["Laser"]], x=[abs(r["F_max (J/cm²)"] - r["F_min (J/cm²)"])],
                                 base=[min(r["F_min (J/cm²)"], r["F_max (J/cm²)"])], orientation="h",
                                 marker_color="rgba(44,160,44,0.7)" if ok else "rgba(214,39,40,0.6)",
                                 name="cửa sổ an toàn" if ok else "chồng lấn (không an toàn)", showlegend=False,
                                 hovertemplate=f"F_min {r['F_min (J/cm²)']:.1f} – F_max {r['F_max (J/cm²)']:.1f}<extra></extra>"))
        fig.add_vline(x=F, line=dict(color="black", width=2), annotation_text=f"F hiện tại = {F:g}")
        fig.update_layout(title="Khoảng [F_min, F_max] — xanh: có cửa sổ, đỏ: F_min > F_max", height=380,
                          xaxis_title="J/cm²")
        st.plotly_chart(fig)
    with c2:
        fig = go.Figure(go.Bar(x=dfw["Laser"], y=dfw["W"], marker_color=[LASER_COLORS[L] for L in dfw["Laser"]],
                               text=dfw["W"].round(2), textposition="outside"))
        fig.add_hline(y=1, line=dict(dash="dash"), annotation_text="W = 1")
        fig.update_layout(title="Hệ số cửa sổ an toàn W = F_max / F_min", height=380, yaxis_title="W")
        st.plotly_chart(fig)
    st.dataframe(dfw.style.format({"F_min (J/cm²)": "{:.1f}", "F_max (J/cm²)": "{:.1f}", "W": "{:.2f}",
                                   "Độ rộng cửa sổ (J/cm²)": "{:.1f}", "λ (nm)": "{:.0f}"})
                 .highlight_max(subset=["W"], color="#c8f7c5"), hide_index=True)
    st.info(f"Laser có W lớn nhất: **{best['Laser']}** (W = {best['W']:.2f}).")

# ============================================================================
# 4) Bản đồ cửa sổ an toàn
# ============================================================================
with tabs[3]:
    st.markdown("Quét có hệ thống **tông da × bước sóng × độ rộng xung × làm mát** (mục 3.3). "
                "Các thông số nâng cao, màu lông… lấy theo thanh bên.")
    c1, c2, c3 = st.columns(3)
    taus_sel = c1.multiselect("Độ rộng xung (ms)", [3, 10, 30, 100, 200, 400], default=[100])
    cool_sel = c2.multiselect("Làm mát", ["Có", "Không"], default=["Có", "Không"])
    fast = c3.toggle("Lưới nhanh 20 µm", value=False, help="Nhanh hơn ~16 lần, sai lệch vài %.")
    n_jobs = len(taus_sel) * len(cool_sel) * 12
    st.caption(f"{n_jobs} cấu hình × 2 lần giải.")
    if st.button("▶️ Chạy quét", type="primary", disabled=n_jobs == 0):
        bar = st.progress(0.0)
        base_p = p.with_(dx_um=20.0 if fast else p.dx_um)
        df = A.sweep_window(base_p, taus=taus_sel, coolings=[c == "Có" for c in cool_sel],
                            progress=lambda f, txt: bar.progress(f, text=txt))
        st.session_state["sweep"] = df
        bar.empty()
    if "sweep" in st.session_state:
        df = st.session_state["sweep"]
        for (cool, tau_v), sub in df.groupby(["Làm mát", "τ (ms)"]):
            piv = sub.pivot(index="Tông da", columns="Laser", values="W").reindex(index=list(SKIN_TYPES), columns=list(LASERS))
            txt = sub.pivot(index="Tông da", columns="Laser", values="Fmin").reindex(index=list(SKIN_TYPES), columns=list(LASERS))
            txt2 = sub.pivot(index="Tông da", columns="Laser", values="Fmax").reindex(index=list(SKIN_TYPES), columns=list(LASERS))
            labels = np.empty(piv.shape, dtype=object)
            for i in range(piv.shape[0]):
                for j in range(piv.shape[1]):
                    w = piv.values[i, j]
                    rng = f"{txt.values[i,j]:.1f}–{txt2.values[i,j]:.1f}" if w >= 1 else f"không có<br>({txt.values[i,j]:.1f} > {txt2.values[i,j]:.1f})"
                    labels[i, j] = f"<b>W = {w:.2f}</b><br>{rng}"
            fig = go.Figure(go.Heatmap(z=piv.values, x=piv.columns, y=piv.index, text=labels, texttemplate="%{text}",
                                       colorscale=[[0, "#b2182b"], [0.5, "#f7f7f7"], [1, "#1a9850"]], zmid=1,
                                       zmin=0, zmax=2, colorbar=dict(title="W")))
            fig.update_yaxes(autorange="reversed")
            fig.update_layout(title=f"W và khoảng an toàn [F_min–F_max] (J/cm²) — τ = {tau_v:g} ms, làm mát: {cool}", height=360)
            st.plotly_chart(fig)
        st.download_button("⬇️ Tải kết quả quét (CSV)", df.to_csv(index=False), "quet_cua_so_an_toan.csv", "text/csv")
    else:
        st.info("Bấm **Chạy quét** để lập bản đồ (giống Hình 8 và Bảng 7 của báo cáo).")

# ============================================================================
# 5) Độ rộng xung
# ============================================================================
with tabs[4]:
    st.markdown("Hệ số W và F_min theo độ rộng xung, với tông da hiện tại (Hình 9).")
    taus_all = [3, 10, 30, 100, 200, 400]
    lasers_sel = st.multiselect("Laser", list(LASERS), default=list(LASERS), key="pulse_lasers")
    if st.button("▶️ Tính theo độ rộng xung", key="run_pulse"):
        bar = st.progress(0.0)
        rows, n, k = [], len(lasers_sel) * len(taus_all), 0
        for L in lasers_sel:
            for tv in taus_all:
                Fmin, Fmax, W = cached_light(pj(p.with_(lam_nm=LASERS[L]["lam"], tau_ms=float(tv))))
                rows.append({"Laser": L, "τ (ms)": tv, "Fmin": Fmin, "Fmax": Fmax, "W": W})
                k += 1
                bar.progress(k / n, text=f"{L} · {tv} ms")
        st.session_state["pulse"] = pd.DataFrame(rows)
        bar.empty()
    if "pulse" in st.session_state:
        df = st.session_state["pulse"]
        fig = make_subplots(rows=1, cols=2, subplot_titles=("Hệ số W", "F_min (J/cm²)"))
        for L, sub in df.groupby("Laser"):
            fig.add_trace(go.Scatter(x=sub["τ (ms)"], y=sub["W"], name=L, mode="lines+markers",
                                     line=dict(color=LASER_COLORS[L])), 1, 1)
            fig.add_trace(go.Scatter(x=sub["τ (ms)"], y=sub["Fmin"], name=L, mode="lines+markers", showlegend=False,
                                     line=dict(color=LASER_COLORS[L], dash="dot")), 1, 2)
        fig.add_hline(y=1, line=dict(dash="dash"), row=1, col=1)
        tr_shaft = A.thermal_relaxation_ms(2 * p.shaft_r_um)
        tr_bulb = A.thermal_relaxation_ms(p.bulb_d_um, geom="cầu")
        for x, lab in [(tr_shaft, "τ hồi nhiệt thân lông"), (tr_bulb, "τ hồi nhiệt hành lông")]:
            fig.add_vline(x=x, line=dict(color="gray", dash="dot"), annotation_text=lab, row=1, col=1)
        fig.update_xaxes(type="log", title="τ (ms)")
        fig.update_layout(height=460, legend=dict(orientation="h", y=-0.25))
        st.plotly_chart(fig)
        first = df[df["W"] >= 1].groupby("Laser")["τ (ms)"].min()
        if len(first):
            st.markdown("**Độ rộng xung nhỏ nhất (trong các mức đã tính) cho W ≥ 1:** " +
                        ", ".join(f"{L}: {v:g} ms" for L, v in first.items()))
        st.download_button("⬇️ Tải CSV", df.to_csv(index=False), "W_theo_do_rong_xung.csv", "text/csv")

# ============================================================================
# 6) Ngưỡng sắc tố da
# ============================================================================
with tabs[5]:
    st.markdown("Mức sắc tố thượng bì **f_mel lớn nhất còn có cửa sổ an toàn (W ≥ 1)** — tìm bằng phương pháp chia đôi (Hình 10).")
    taus_thr = st.multiselect("Độ rộng xung (ms)", [30, 100, 200, 400], default=[100, 200], key="thr_tau")
    if st.button("▶️ Tìm ngưỡng", key="run_thr"):
        bar = st.progress(0.0)
        rows, n, k = [], len(taus_thr) * 4, 0
        for tv in taus_thr:
            for L, v in LASERS.items():
                f = cached_threshold(pj(p.with_(lam_nm=v["lam"], tau_ms=float(tv))))
                rows.append({"τ (ms)": tv, "Laser": L, "f_mel tối đa (%)": f * 100})
                k += 1
                bar.progress(k / n, text=f"{L} · {tv} ms")
        st.session_state["thr"] = pd.DataFrame(rows)
        bar.empty()
    if "thr" in st.session_state:
        df = st.session_state["thr"]
        fig = go.Figure()
        for s_name, sv in SKIN_TYPES.items():
            lo, hi = sv["range"]
            fig.add_hrect(y0=lo * 100, y1=hi * 100, fillcolor=SKIN_COLORS[s_name], opacity=0.45, line_width=0,
                          annotation_text=f"{s_name} {src('JACQUES1998')}", annotation_position="right")
        for tv, sub in df.groupby("τ (ms)"):
            fig.add_trace(go.Bar(x=sub["Laser"], y=sub["f_mel tối đa (%)"], name=f"τ = {tv:g} ms",
                                 text=sub["f_mel tối đa (%)"].round(1), textposition="outside"))
        fig.update_layout(barmode="group", height=500, yaxis=dict(title="f_mel tối đa (%)", range=[0, 45]),
                          title="Ngưỡng sắc tố da còn điều trị an toàn")
        st.plotly_chart(fig)
        st.dataframe(df.pivot(index="Laser", columns="τ (ms)", values="f_mel tối đa (%)").round(1))

# ============================================================================
# 7) Độ nhạy
# ============================================================================
with tabs[6]:
    st.markdown("Kiểm tra kết luận có đổi không khi thay đổi các giả định không chắc chắn (Bảng 8). "
                "Tông da, độ rộng xung, làm mát theo thanh bên.")
    if st.button("▶️ Chạy phân tích độ nhạy (~1–2 phút)", key="run_sens"):
        bar = st.progress(0.0)
        st.session_state["sens"] = A.sensitivity(p, progress=lambda f, txt: bar.progress(f, text=txt))
        bar.empty()
    if "sens" in st.session_state:
        df = st.session_state["sens"]
        Ls = [c for c in df.columns if c in LASERS]
        fig = go.Figure()
        for L in Ls:
            fig.add_trace(go.Bar(y=df["Giả định"], x=df[L], name=L, orientation="h", marker_color=LASER_COLORS[L]))
        fig.add_vline(x=1, line=dict(dash="dash"))
        fig.update_layout(barmode="group", height=620, xaxis_title="W", yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig)
        st.dataframe(df.style.format({L: "{:.2f}" for L in Ls}), hide_index=True)
        if (df["Thứ tự λ dài > λ ngắn giữ nguyên?"] == "✔").all():
            st.success("Ở mọi biến thể, thứ tự W: bước sóng dài > bước sóng ngắn **không đổi** (ủng hộ giả thuyết H3).")
        else:
            st.warning("Có biến thể làm đảo thứ tự bước sóng.")

# ============================================================================
# 8) Kiểm chứng
# ============================================================================
with tabs[7]:
    st.subheader("1. Bảo toàn năng lượng")
    e = cached_energy(pj(p))
    c1, c2, c3 = st.columns(3)
    c1.metric("Năng lượng hấp thụ", f"{e['Năng lượng hấp thụ (mJ, F=1 J/cm²)']:.4f} mJ")
    c2.metric("Nhiệt tích trong da", f"{e['Nhiệt tích trong da (mJ)']:.4f} mJ")
    c3.metric("Sai số", f"{e['Sai số (%)']:.2e} %")
    st.caption("Không làm mát, mọi biên cách nhiệt. Phương pháp thể tích hữu hạn bảo toàn năng lượng tới sai số làm tròn.")

    st.subheader("2. So với nghiệm giải tích: trụ nóng nguội dần")
    cyl = cached_cylinder()
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=cyl["t"], y=cyl["ana"], name="Giải tích 1 − exp(−a²/4κt)", line=dict(width=4, color="#aaa")))
    fig.add_trace(go.Scatter(x=cyl["t"], y=cyl["num"], name="Sai phân hữu hạn", line=dict(dash="dash", color="#d62728")))
    fig.update_layout(height=320, xaxis_title="t (ms)", yaxis_title="T_tâm / T₀")
    st.plotly_chart(fig)
    st.markdown(f"Thời gian giảm một nửa: **{cyl['t_half_num_ms']:.3f} ms** (số) so với **{cyl['t_half_ana_ms']:.3f} ms** "
                f"(giải tích); sai số lớn nhất **{cyl['max_err_pct']:.2f}%** (a = 40 µm, κ = 1,2×10⁻⁷ m²/s).")

    st.subheader("3. Độ hội tụ lưới")
    if st.button("▶️ So sánh lưới 10 µm và 5 µm (~20–40 s)", key="run_grid"):
        with st.spinner("Đang chạy lưới mịn…"):
            st.session_state["gridconv"] = V.grid_convergence(p.with_(dx_um=10.0))
    if "gridconv" in st.session_state:
        df, rel = st.session_state["gridconv"]
        st.dataframe(df.round(3), hide_index=True)
        st.markdown("Sai lệch tương đối (10 µm so với 5 µm): " + ", ".join(f"{k}: {v:+.2f}%" for k, v in rel.items()))

    st.subheader(f"4. Đối chiếu Svaasand & Nelson (2004) {src('SVAASAND2004')}")
    st.dataframe(cached_svaasand(pj(p.with_(dx_um=max(p.dx_um, 10.0)))).round(2), hide_index=True)
    st.caption("Độ sâu φ = F và tỉ lệ F_min so với 755 nm tính cho da sáng, có làm mát. Mô hình ánh sáng cho cùng xu hướng "
               "với [5] nhưng nông hơn một chút → giá trị tuyệt đối chỉ nên dùng để so sánh.")

# ============================================================================
# 9) Phổ hấp thụ
# ============================================================================
with tabs[8]:
    st.markdown(f"Phổ hấp thụ của các chất mang màu (Hình 3). Melanin và nền da: công thức của Jacques {src('JACQUES1998')}. "
                f"Máu: bảng Prahl (1999); nước: Hale & Querry (1973) {src('PRAHL1999')}.")
    c1, c2 = st.columns([1, 3])
    with c1:
        dl = st.button("🌐 Tải dữ liệu gốc từ OMLC", help="Tải bảng gốc và lưu vào thư mục data/ để dùng ngoại tuyến.")
        sat = st.slider("Độ bão hòa oxy của máu (%)", 0, 100, 80, 5, help="[5] dùng 80%") / 100
        logy = st.checkbox("Trục tung logarit", value=True)
    hb, hb_status = SP.load_hemoglobin(download=dl)
    water, w_status = SP.load_water(download=dl)
    with c1:
        st.caption(f"**Hemoglobin:** {hb_status}")
        st.caption(f"**Nước:** {w_status}")
    tab = SP.chromophore_table(hb, water, sat=sat)
    with c2:
        fig = go.Figure()
        colors = {"Melanin": "#5b3a29", "Nền": "#e6a57e", "Máu": "#d62728", "Nước": "#1f77b4"}
        for col in tab.columns[1:]:
            ccol = next((v for k, v in colors.items() if col.startswith(k)), None)
            fig.add_trace(go.Scatter(x=tab["lam_nm"], y=tab[col], name=col, line=dict(color=ccol),
                                     mode="lines" if len(hb) > 10 or not col.startswith("Máu") else "lines+markers"))
        for L, v in LASERS.items():
            fig.add_vline(x=v["lam"], line=dict(color=LASER_COLORS[L], dash="dot"), annotation_text=L.split()[0])
        fig.update_layout(height=520, xaxis_title="Bước sóng (nm)", yaxis_title="µa (cm⁻¹)",
                          yaxis_type="log" if logy else "linear", legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(fig)
    rows = []
    for L, v in LASERS.items():
        lamv = v["lam"]
        row = {"Laser": L, "µa melanosome [4]": float(mua_melanin(lamv)), "µa nền da [4]": float(mua_skin_baseline(lamv)),
               "µa máu 80% dùng trong mô hình [5]": v["mua_blood"]}
        if lamv <= hb["lam_nm"].max():
            eps = sat * np.interp(lamv, hb["lam_nm"], hb["eps_HbO2"]) + (1 - sat) * np.interp(lamv, hb["lam_nm"], hb["eps_Hb"])
            row[f"µa máu {int(sat*100)}% tính từ bảng Prahl [7]"] = float(SP.eps_to_mua(eps))
        if water is not None:
            row["µa nước [7]"] = float(np.interp(lamv, water["lam_nm"], water["mua_water"]))
        rows.append(row)
    st.dataframe(pd.DataFrame(rows).round(3), hide_index=True)
    st.caption("Đổi ε → µa theo ghi chú của Prahl: µa = ln(10)·ε·(150 g/L)/(64 500 g/mol). "
               "Melanin hấp thụ mạnh hơn máu hàng chục lần và mạnh hơn nước hàng trăm–hàng chục nghìn lần → cơ sở để laser 'chọn' melanin.")
    st.download_button("⬇️ Tải bảng phổ (CSV)", tab.to_csv(index=False), "pho_hap_thu.csv", "text/csv")

# ============================================================================
# 10) Mô hình
# ============================================================================
with tabs[9]:
    st.subheader("Bước 1 — Ánh sáng")
    st.latex(r"\mu_{a,tb} = f_{mel}\,\mu_{a,mel} + (1-f_{mel})\,\mu_{a,nen}, \qquad \mu_{eff} = \sqrt{3\mu_a(\mu_a+\mu_s')}")
    st.latex(r"\varphi(z)=\begin{cases}k F e^{-\mu_{a,tb} z} & z<d \\ k F e^{-\mu_{a,tb} d}\, e^{-c\,\mu_{eff}(z-d)} & z\ge d\end{cases}")
    st.markdown(f"k = {p.k_back} (tán xạ ngược {src('SVAASAND2004')}), d = {p.epi_um:g} µm {src('JACQUES1998')}, "
                f"c = {p.c_cal:.3f} (hiệu chỉnh để φ = F ở 2 mm, 800 nm, theo [5]).")
    st.subheader("Bước 2 — Sinh nhiệt và truyền nhiệt")
    st.latex(r"Q=\frac{\mu_a\,\varphi}{\tau_p},\qquad \frac{\partial T}{\partial t}=\kappa\left[\frac1r\frac{\partial}{\partial r}\left(r\frac{\partial T}{\partial r}\right)+\frac{\partial^2T}{\partial z^2}\right]+\frac{Q}{\rho c}")
    st.markdown(f"Lưới {grid.nr} × {grid.nz} ô ({p.dx_um:g} µm), miền r ≤ {p.R_mm} mm, z ≤ {p.Z_mm} mm; bước thời gian hiện, "
                f"điều kiện ổn định Δt ≤ 2/λ_max (≈ {0.9*2/(p.kappa*(8/(p.dx_um*1e-6)**2))*1e3:.3f} ms ở lưới này). "
                "Biên: trục r = 0 đối xứng; r = R và đáy cách nhiệt; mặt da giữ T_làm lạnh (hoặc Robin với h) khi bật làm mát, "
                "cách nhiệt khi tắt.")
    st.subheader("Bước 3 — Tiêu chí và cửa sổ an toàn")
    st.latex(r"T(\mathbf{x},t;F)=T_{nen}(\mathbf{x},t)+F\,u(\mathbf{x},t)\;\Rightarrow\; F_{min}=\min_t\frac{T_{nang}-T_{nen}}{u_{hanh\,long}},\quad W=\frac{F_{max}}{F_{min}}")
    st.markdown("Nhờ phương trình tuyến tính, chỉ **2 lần giải** cho ra F_min, F_max **chính xác** (không cần dò F).")
    st.subheader("Máy tính thời gian hồi nhiệt τ ≈ d²/(g·κ) " + src("ANDERSON1983"))
    cc1, cc2 = st.columns(2)
    d_in = cc1.number_input("Kích thước d (µm)", 1.0, 1000.0, 80.0)
    geom = cc2.selectbox("Hình dạng", ["tấm", "trụ", "cầu"], index=1)
    st.metric("τ hồi nhiệt", f"{A.thermal_relaxation_ms(d_in, p.kappa, geom):.2f} ms")
    st.subheader("Hạn chế")
    st.markdown("- Ánh sáng mô tả bằng công thức gần đúng hiệu chỉnh theo [5], chưa dùng Monte Carlo; da coi là các lớp đồng nhất.\n"
                "- Ngưỡng tổn thương dùng nhiệt độ cố định, chưa dùng tích phân Arrhenius.\n"
                "- Kích thước thân lông, độ sâu hành lông và hệ số màu lông là giả định (kiểm tra trong thẻ Độ nhạy).\n"
                "- Chưa có thí nghiệm kiểm chứng trực tiếp; công cụ chỉ phục vụ học tập.")

# ============================================================================
# 11) Nguồn dữ liệu
# ============================================================================
with tabs[10]:
    st.subheader("Tài liệu và bộ dữ liệu")
    src_df = pd.DataFrame([{"Mã": v["id"], "Tài liệu": v["cite"], "Loại": v["type"], "DOI": v["doi"] or "",
                            "Liên kết": v["url"] or "", "Dùng cho": v["used_for"]} for v in SOURCES.values()])
    st.dataframe(src_df, hide_index=True,
                 column_config={"Liên kết": st.column_config.LinkColumn("Liên kết")})
    st.subheader("Bảng thông số mô hình và nguồn")
    par_df = pd.DataFrame([{"Đại lượng": a, "Giá trị": b, "Đơn vị": c, "Nguồn": SOURCES[k]["id"], "Ghi chú": n}
                           for a, b, c, k, n in PARAM_TABLE])
    st.dataframe(par_df, hide_index=True)
    st.subheader("Giá trị đang dùng trong lần mô phỏng này")
    blood, other = p.blood_other()
    cur = pd.DataFrame([
        ("Bước sóng", f"{p.lam_nm:g} nm", src(LASER_SOURCE["lam"])),
        ("f_mel thượng bì", f"{p.fmel*100:.1f} %", src("JACQUES1998")),
        ("µa thượng bì", f"{p.mua_epi:.3f} cm⁻¹", src("JACQUES1998")),
        ("µa máu (80% oxy)", f"{blood:.3f} cm⁻¹", src("SVAASAND2004")),
        ("µa khác ở trung bì", f"{other:.3f} cm⁻¹", src("SVAASAND2004")),
        ("µa hành lông", f"{p.mua_hair:.3f} cm⁻¹", f"{src('SVAASAND2004')} × (694/λ)^3,33 {src('JACQUES1998')} × màu lông (GĐ)"),
        ("µs'", f"{p.musp:.2f} cm⁻¹", src("SVAASAND2004")),
        ("µ_eff trung bì", f"{p.mu_eff:.3f} cm⁻¹", "tính từ các giá trị trên"),
        ("ρc", f"{p.rho_c/1e6:.3f} MJ/(m³·K)", src("SVAASAND2004")),
    ], columns=["Đại lượng", "Giá trị", "Nguồn"])
    st.dataframe(cur, hide_index=True)
    c1, c2 = st.columns(2)
    c1.download_button("⬇️ Bảng nguồn (CSV)", par_df.merge(src_df[["Mã", "Tài liệu", "Liên kết"]], left_on="Nguồn",
                                                           right_on="Mã", how="left").to_csv(index=False),
                       "bang_nguon_du_lieu.csv", "text/csv")
    c2.download_button("⬇️ Thông số lần chạy (JSON, để tái lập)", json.dumps(p.to_dict(), ensure_ascii=False, indent=2),
                       "thong_so_mo_phong.json", "application/json")

st.divider()
st.caption("Dự án KHKT · Mô phỏng nhiệt độ trong da và công cụ đề xuất thông số laser triệt lông an toàn theo tông da · "
           "Mã nguồn Python (NumPy, Pandas, Plotly, Streamlit).")
