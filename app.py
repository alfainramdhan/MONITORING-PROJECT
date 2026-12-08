"""Dashboard Proyek – 360° Spatial / Gallery / Documents (Glass UI)."""
from __future__ import annotations

import hmac
import io
import json
from datetime import date
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, ImageDraw

import storage as sto


def _check_admin_param() -> bool:
    val = str(st.query_params.get("admin", "")).lower().strip()
    return ("admin" in st.query_params) and val not in ("0", "false", "no")


ADMIN_MODE = _check_admin_param()

st.set_page_config(
    page_title="Project Dashboard – 360° Spatial",
    page_icon="🏗️",
    layout="wide",
    initial_sidebar_state="expanded" if ADMIN_MODE else "collapsed",
)

ROOT = Path(__file__).parent

# ───────────────────────── tampilan fullscreen ─────────────────────────
CSS_FULLSCREEN = (
    "<style>"
    "html, body, .stApp { background:#0b1220 !important; }"
    "header[data-testid='stHeader'] { background:transparent !important; z-index:1000002 !important; height:3.2rem; }"
    "header[data-testid='stHeader'] * { color:#fff !important; }"
    "[data-testid='stDecoration'], [data-testid='stMainMenu'], [data-testid='stAppDeployButton'],"
    "[data-testid='stToolbarActions'], [data-testid='stStatusWidget'], #MainMenu, footer { display:none !important; }"
    "[data-testid='stExpandSidebarButton'], [data-testid='collapsedControl'] {"
    "  pointer-events:auto !important; position:fixed !important; left:18px !important; top:18px !important;"
    "  width:46px !important; height:46px !important; border-radius:50% !important;"
    "  background:rgba(79,124,255,.9) !important; border:2px solid #fff !important;"
    "  box-shadow:0 6px 24px rgba(0,0,0,.5) !important; display:flex !important;"
    "  align-items:center !important; justify-content:center !important; z-index:1000005 !important; }"
    "[data-testid='stExpandSidebarButton'] *, [data-testid='collapsedControl'] * { color:#fff !important; }"
    "[data-testid='stMainBlockContainer'], .block-container, [data-testid='stMain'] > div { padding:0 !important; max-width:100% !important; }"
    "[data-testid='stMain'] iframe { position:fixed !important; inset:0 !important; width:100vw !important; height:100vh !important; height:100dvh !important; border:0 !important; z-index:1 !important; }"
    "[data-testid='stSidebar'] { z-index:1000004 !important; }"
    "[data-testid='stSidebar'][aria-expanded='true'] { min-width:min(420px,100vw); }"
    "</style>"
)
st.markdown(CSS_FULLSCREEN, unsafe_allow_html=True)


# ───────────────────────── util UI ─────────────────────────
def _ensure_default_floors(db: dict) -> None:
    """Pastikan Lantai 1-5 serta Facade dan Kawasan selalu tersedia."""
    floors = db.setdefault("floors", [])
    existing_names = {f.get("name", "").strip().lower() for f in floors}
    existing_ids = {f.get("id", "").strip() for f in floors}
    defaults = [
        ("f1", "Lantai 1"),
        ("f2", "Lantai 2"),
        ("f3", "Lantai 3"),
        ("f4", "Lantai 4"),
        ("f5", "Lantai 5"),
        ("facade_kawasan", "Facade dan Kawasan"),
    ]
    changed = False
    for fid, fname in defaults:
        if fname.lower() not in existing_names and fid not in existing_ids:
            floors.append({"id": fid, "name": fname, "plan": "", "invert": True})
            changed = True
    if changed:
        sto.save_db(db)


def render_viewer(html: str) -> None:
    if hasattr(st, "iframe"):
        st.iframe(html, height=800)
    else:
        components.html(html, height=800, scrolling=False)


def _img_src(rel: str):
    if not rel:
        return ""
    if sto._r2_cfg():
        return sto.url(rel)
    return sto.STATIC_DIR / rel


def plan_preview(floor: dict | None, x: float, y: float) -> Image.Image:
    if floor and floor.get("plan"):
        raw = sto._get_bytes(floor["plan"])
        if raw:
            im = Image.open(io.BytesIO(raw)).convert("RGBA")
        else:
            im = Image.new("RGBA", (800, 500), (30, 41, 59, 255))
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg.convert("RGB")
    else:
        im = Image.new("RGB", (800, 500), (30, 41, 59))
    im.thumbnail((700, 500))
    d = ImageDraw.Draw(im)
    cx, cy = im.width * x / 100, im.height * y / 100
    r = max(6, im.width // 60)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(34, 197, 94), outline="white", width=2)
    return im


def is_admin() -> bool:
    try:
        pw = st.secrets["ADMIN_PASSWORD"]
    except Exception:
        pw = ""
    if not pw:
        st.warning("⚠️ ADMIN_PASSWORD belum diatur di Settings ▸ Secrets.")
        return True
    if st.session_state.get("admin_ok"):
        return True
    st.markdown("### 🔐 Login Admin")
    typed = st.text_input("Password admin", type="password", key="admin_pw")
    if st.button("Masuk", key="admin_login"):
        if hmac.compare_digest(typed, str(pw)):
            st.session_state["admin_ok"] = True
            st.rerun()
        else:
            st.error("Password salah.")
    return False


def commit(db: dict, msg: str | None = None) -> None:
    sto.save_db(db)
    if msg:
        st.toast(msg)
    st.rerun()


# ───────────────────────── panel admin (sidebar) ─────────────────────────
def admin_panel(db: dict) -> None:
    st.markdown("## ⚙️ Admin")
    r2 = sto._r2_cfg()
    if r2:
        st.success(f"☁️ Terhubung ke Cloudflare R2 (`{r2['bucket']}`)")
    else:
        st.warning("⚠️ Mode penyimpanan sementara (R2 Secrets belum terbaca).")

    if not db["floors"] and not db["scenes"]:
        st.info("Mulai dari tab **Denah** (opsional) → lalu **360°** untuk upload foto panorama.")

    t360, tfoto, tdoc, tdenah, tproj, tbak = st.tabs(
        ["360°", "Foto Harian", "Dokumen", "Denah", "Proyek", "Backup"]
    )
    floor_names = {f["id"]: f["name"] for f in db["floors"]}
    floor_ids = [""] + list(floor_names)

    def floor_label(fid):
        return floor_names.get(fid, "— tanpa lantai —")

    # ---- 360 ----
    with t360:
        st.caption("Foto 360° equirectangular (rasio 2:1) dari kamera 360 / HP (mode panorama sphere).")
        with st.form("f_scene", clear_on_submit=True):
            files = st.file_uploader(
                "Foto 360° (boleh banyak)", type=["jpg", "jpeg", "png", "webp"],
                accept_multiple_files=True,
            )
            title = st.text_input(
                "Nama titik (sama = timeline/compare)",
                placeholder="mis. Koridor Lt.3 – Titik A",
                help="Foto dengan nama titik yang sama tapi tanggal berbeda otomatis jadi "
                     "timeline & bisa dibandingkan (Compare). Kosongkan untuk pakai nama file.",
            )
            c1, c2 = st.columns(2)
            fid = c1.selectbox("Lantai / Area", floor_ids, format_func=floor_label, key="sc_floor")
            d = c2.date_input("Tanggal pengambilan", value=sto.now_jkt().date())
            ok = st.form_submit_button("⬆️ Upload foto 360°")
        if ok:
            if not files:
                st.warning("Pilih file dulu.")
            else:
                bar = st.progress(0.0, "Mengunggah ke Cloudflare R2…")
                warn = []
                for i, f in enumerate(files):
                    nm = title.strip() or Path(f.name).stem
                    s = sto.add_scene(db, f.getvalue(), nm, fid, d.isoformat())
                    if not s["ratio_ok"]:
                        warn.append(f.name)
                    bar.progress((i + 1) / len(files), f"{i + 1}/{len(files)}")
                sto.save_db(db)
                if warn:
                    st.session_state["_warn"] = "Rasio bukan 2:1 (mungkin bukan panorama penuh): " + ", ".join(warn)
                st.rerun()
        if st.session_state.get("_warn"):
            st.warning(st.session_state.pop("_warn"))

        st.markdown("**Daftar foto 360°**")
        if not db["scenes"]:
            st.caption("Belum ada.")
        for s in sorted(db["scenes"], key=lambda s: (s["title"], s["date"])):
            with st.expander(f"{s['title']} · {s['date']}"):
                st.image(_img_src(s["thumb"]))
                with st.form(f"e_{s['id']}"):
                    nt = st.text_input("Nama titik", s["title"])
                    c1, c2 = st.columns(2)
                    idx = floor_ids.index(s["floor_id"]) if s["floor_id"] in floor_ids else 0
                    nf = c1.selectbox("Lantai / Area", floor_ids, index=idx, format_func=floor_label)
                    nd = c2.date_input("Tanggal", value=date.fromisoformat(s["date"]))
                    x = st.slider("Posisi X di denah (%)", 0.0, 100.0, float(s["x"]))
                    y = st.slider("Posisi Y di denah (%)", 0.0, 100.0, float(s["y"]))
                    yaw_up = st.number_input(
                        "Yaw saat menghadap ke ATAS denah (°)", -180.0, 180.0,
                        float(-s.get("north", 0)), step=5.0,
                    )
                    nn = -yaw_up
                    st.image(plan_preview(next((f for f in db["floors"] if f["id"] == nf), None), x, y),
                             caption="Pratinjau posisi (simpan untuk menerapkan)")
                    if st.form_submit_button("💾 Simpan"):
                        old_t, old_f = s["title"], s["floor_id"]
                        s.update(title=nt.strip() or s["title"], floor_id=nf, date=nd.isoformat(),
                                 x=x, y=y, north=nn)
                        for o in db["scenes"]:
                            if o is not s and o["title"] == old_t and o["floor_id"] == old_f:
                                o.update(title=s["title"], floor_id=nf, x=x, y=y, north=nn)
                        commit(db, "Tersimpan")

                st.markdown("**Hotspot di dalam foto**")
                for h in s.get("hotspots", []):
                    c1, c2 = st.columns([4, 1])
                    c1.write(f"{ {'photo': '🖼️', 'doc': '📄', 'note': '⛑️'}[h['type']] } "
                             f"{h.get('label') or h['type']} (yaw {h['yaw']:.0f}°, pitch {h['pitch']:.0f}°)")
                    if c2.button("🗑", key=f"dh_{h['id']}"):
                        sto.delete_hotspot(s, h["id"])
                        commit(db)
                with st.form(f"h_{s['id']}", clear_on_submit=True):
                    kind = st.selectbox("Jenis", ["photo", "doc", "note"],
                                        format_func=lambda k: {"photo": "🖼️ Foto", "doc": "📄 Dokumen",
                                                               "note": "⛑️ Catatan K3/Info"}[k])
                    lab = st.text_input("Judul hotspot")
                    c1, c2 = st.columns(2)
                    yaw = c1.number_input("Yaw (°)", -180.0, 360.0, 0.0, step=5.0)
                    pit = c2.number_input("Pitch (°)", -90.0, 90.0, 0.0, step=5.0)
                    txt = st.text_area("Catatan / keterangan", height=70)
                    att = st.file_uploader("Lampiran (foto/dokumen) – opsional", key=f"att_{s['id']}")
                    if st.form_submit_button("➕ Tambah hotspot"):
                        sto.add_hotspot(s, kind, yaw, pit, lab, txt, att.name if att else "",
                                        att.getvalue() if att else None)
                        commit(db, "Hotspot ditambahkan")

                if st.button("🗑 Hapus foto 360° ini", key=f"ds_{s['id']}", type="secondary"):
                    sto.delete_scene(db, s["id"])
                    commit(db, "Dihapus")

    # ---- foto harian ----
    with tfoto:
        with st.form("f_photo", clear_on_submit=True):
            files = st.file_uploader("Foto dokumentasi", type=["jpg", "jpeg", "png", "webp"],
                                     accept_multiple_files=True, key="up_photo")
            pfid = st.selectbox("Lantai / Area", floor_ids, format_func=floor_label, key="ph_floor")
            c1, c2 = st.columns(2)
            pdate = c1.date_input("Tanggal", value=sto.now_jkt().date(), key="ph_date")
            pslot = c2.radio("Waktu", ["pagi", "sore"], horizontal=True, format_func=str.title,
                             index=0 if sto.now_jkt().hour < 12 else 1, key="ph_slot")
            cap = st.text_input("Keterangan (opsional)")
            ok = st.form_submit_button("⬆️ Upload foto")
        if ok and files:
            for f in files:
                sto.add_photo(db, f.getvalue(), cap, pdate.isoformat(), pslot, pfid)
            commit(db, f"{len(files)} foto ditambahkan")
        for p in sorted(db["photos"], key=lambda p: p["ts"], reverse=True)[:40]:
            c1, c2, c3 = st.columns([2, 3, 1])
            c1.image(_img_src(p["thumb"]))
            pd_, ps_ = sto.photo_date_slot(p)
            fl_lbl = floor_names.get(p.get("floor_id", ""), "Umum")
            c2.caption(f"**{fl_lbl}** · {pd_} · {ps_.title()}\n\n{p.get('caption', '')}")
            if c3.button("🗑", key=f"dp_{p['id']}"):
                sto.delete_photo(db, p["id"])
                commit(db)

    # ---- dokumen ----
    with tdoc:
        with st.form("f_doc", clear_on_submit=True):
            files = st.file_uploader("Dokumen (PDF, DWG, XLSX, DOCX, dll.)",
                                     accept_multiple_files=True, key="up_doc")
            ok = st.form_submit_button("⬆️ Upload dokumen")
        if ok and files:
            for f in files:
                sto.add_doc(db, f.name, f.getvalue())
            commit(db, f"{len(files)} dokumen ditambahkan")
        for d in sorted(db["docs"], key=lambda d: d["ts"], reverse=True):
            c1, c2 = st.columns([5, 1])
            c1.write(f"📎 {d['name']}  \n:gray[{sto.fmt_size(d['size'])} · {sto.fmt_ts(d['ts'])}]")
            if c2.button("🗑", key=f"dd_{d['id']}"):
                sto.delete_doc(db, d["id"])
                commit(db)

    # ---- denah ----
    with tdenah:
        st.caption("Denah per lantai / area (PNG/JPG). Titik hijau & kerucut pandang tampil di pojok kiri bawah viewer.")
        with st.form("f_floor", clear_on_submit=True):
            nm = st.text_input("Nama lantai / area", placeholder="Lt.3 atau Facade dan Kawasan")
            pl = st.file_uploader("Gambar denah", type=["png", "jpg", "jpeg", "webp"], key="up_plan")
            inv = st.checkbox("Garis gelap di atas putih → balik jadi putih (cocok untuk tampilan glass)", True)
            ok = st.form_submit_button("➕ Tambah lantai / area")
        if ok:
            if not nm.strip():
                st.warning("Isi nama lantai / area.")
            else:
                sto.add_floor(db, nm.strip(), pl.getvalue() if pl else None, inv)
                commit(db, "Lantai / area ditambahkan")
        for f in db["floors"]:
            c1, c2 = st.columns([5, 1])
            c1.write(f"🗺️ {f['name']} {'(dengan denah)' if f['plan'] else '(tanpa gambar)'}")
            if c2.button("🗑", key=f"df_{f['id']}"):
                sto.delete_floor(db, f["id"])
                commit(db)

    # ---- proyek ----
    with tproj:
        p = db["project"]
        with st.form("f_proj"):
            p["company"] = st.text_input("Nama perusahaan", p["company"])
            p["company_sub"] = st.text_input("Sub-label perusahaan", p["company_sub"])
            p["title"] = st.text_input("Judul proyek", p["title"])
            p["subtitle"] = st.text_input("Lokasi / gedung", p["subtitle"])
            p["user_name"] = st.text_input("Nama pengguna", p["user_name"])
            p["user_role"] = st.text_input("Jabatan", p["user_role"])
            logo = st.file_uploader("Logo (PNG transparan disarankan)", type=["png", "jpg", "jpeg", "webp"])
            if st.form_submit_button("💾 Simpan"):
                if logo:
                    sto.set_logo(db, logo.getvalue())
                commit(db, "Tersimpan")

    # ---- backup ----
    with tbak:
        if sto._r2_cfg():
            st.info("Data sudah tersimpan permanen di Cloudflare R2.")
        if st.button("📦 Siapkan backup (.zip)"):
            st.session_state["bak"] = sto.make_backup()
        if st.session_state.get("bak"):
            st.download_button("⬇️ Unduh backup", st.session_state["bak"],
                               file_name=f"backup-{sto.now_jkt():%Y%m%d-%H%M}.zip",
                               mime="application/zip")
        up = st.file_uploader("Restore dari backup (.zip)", type=["zip"], key="up_bak")
        if up and st.button("♻️ Restore sekarang", type="primary"):
            try:
                sto.restore_backup(up.getvalue())
                st.session_state.pop("bak", None)
                st.rerun()
            except Exception as e:
                st.error(str(e))


# ───────────────────────── main ─────────────────────────
db = sto.load_db()
_ensure_default_floors(db)

if ADMIN_MODE:
    with st.sidebar:
        if is_admin():
            admin_panel(db)
else:
    st.markdown(
        "<style>[data-testid='stSidebar'],[data-testid='stExpandSidebarButton'],"
        "[data-testid='stSidebarCollapsedControl']{display:none !important}</style>",
        unsafe_allow_html=True,
    )

payload = sto.build_payload(db)
html = (ROOT / "viewer.html").read_text(encoding="utf-8")
blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
three = (ROOT / "static" / "vendor" / "three.min.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
html = html.replace("/*__THREE__*/", "").replace("<script></script>", f"<script>{three}</script>", 1)
render_viewer(html.replace("/*__DATA__*/null", blob))
