"""Penyimpanan sederhana berbasis file (JSON + folder static/).

Semua file media disimpan di ./static supaya bisa disajikan langsung oleh
Streamlit (server.enableStaticServing = true) pada URL /app/static/...
"""
from __future__ import annotations

import base64
import io
import json
import re
import shutil
import uuid
import zipfile
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 600_000_000  # foto 360 resolusi tinggi

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
STATIC_DIR = ROOT / "static"
DB_FILE = DATA_DIR / "project.json"
TZ = ZoneInfo("Asia/Jakarta")
URL_PREFIX = "/app/static"

DEFAULT_DB = {
    "project": {
        "company": "Nama Kontraktor",
        "company_sub": "KSO",
        "title": "Nama Proyek – Central Medical Unit",
        "subtitle": "Kota / Lokasi  |  Nama Gedung",
        "user_name": "Nama Anda",
        "user_role": "Project Manager",
        "logo": "",
    },
    "floors": [],   # {id, name, plan, invert}
    "scenes": [],   # {id, title, floor_id, date, file, file_lo, thumb, x, y, north, hotspots[]}
    "photos": [],   # {id, file, thumb, caption, ts}
    "docs": [],     # {id, name, file, size, ts}
}


# ───────────────────────────── helpers ─────────────────────────────
def _uid() -> str:
    return uuid.uuid4().hex[:10]


def now_jkt() -> datetime:
    return datetime.now(TZ)


def safe_name(name: str) -> str:
    name = Path(name).name
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "file"
    ext = re.sub(r"[^A-Za-z0-9]+", "", ext).lower()
    return f"{stem}.{ext}" if ext else stem


def fmt_size(n: int) -> str:
    if n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.1f} MB"
    return f"{max(n / 1024, 0.1):.0f} KB"


def fmt_ts(iso: str) -> str:
    try:
        d = datetime.fromisoformat(iso).astimezone(TZ)
        return d.strftime("%b %d, %Y %H:%M WIB")
    except Exception:
        return iso


def url(rel: str) -> str:
    return f"{URL_PREFIX}/{rel}" if rel else ""


# ───────────────────────────── database ────────────────────────────
def load_db() -> dict:
    if DB_FILE.exists():
        try:
            db = json.loads(DB_FILE.read_text(encoding="utf-8"))
        except Exception:
            db = {}
    else:
        db = {}
    out = json.loads(json.dumps(DEFAULT_DB))
    for k, v in db.items():
        if k == "project":
            out["project"].update(v)
        else:
            out[k] = v
    return out


def save_db(db: dict) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    tmp = DB_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(db, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(DB_FILE)


def _rm(rel: str) -> None:
    if rel:
        try:
            (STATIC_DIR / rel).unlink(missing_ok=True)
        except Exception:
            pass


# ───────────────────────────── images ──────────────────────────────
def _open(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(data))
    im = ImageOps.exif_transpose(im)
    return im.convert("RGB")


def _save_jpg(im: Image.Image, rel: str, max_w: int, q: int = 85) -> None:
    im = im.copy()
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    path = STATIC_DIR / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, "JPEG", quality=q, optimize=True, progressive=True)


def add_scene(db, data: bytes, title: str, floor_id: str, date: str, x=50.0, y=50.0) -> dict:
    im = _open(data)
    sid = _uid()
    _save_jpg(im, f"scenes/{sid}.jpg", 8192, 85)
    _save_jpg(im, f"scenes/{sid}_lo.jpg", 4096, 82)   # untuk HP / GPU kecil
    _save_jpg(im, f"scenes/{sid}_t.jpg", 640, 78)
    scene = {
        "id": sid, "title": title, "floor_id": floor_id, "date": date,
        "file": f"scenes/{sid}.jpg", "file_lo": f"scenes/{sid}_lo.jpg",
        "thumb": f"scenes/{sid}_t.jpg", "x": x, "y": y, "north": 0, "hotspots": [],
        "ratio_ok": abs(im.width / im.height - 2) < 0.05,
    }
    db["scenes"].append(scene)
    return scene


def delete_scene(db, sid: str) -> None:
    for s in list(db["scenes"]):
        if s["id"] == sid:
            for k in ("file", "file_lo", "thumb"):
                _rm(s.get(k, ""))
            for h in s.get("hotspots", []):
                _rm(h.get("file", ""))
            db["scenes"].remove(s)


def add_photo(db, data: bytes, caption: str = "") -> dict:
    im = _open(data)
    pid = _uid()
    _save_jpg(im, f"photos/{pid}.jpg", 2400, 85)
    _save_jpg(im, f"photos/{pid}_t.jpg", 640, 78)
    p = {"id": pid, "file": f"photos/{pid}.jpg", "thumb": f"photos/{pid}_t.jpg",
         "caption": caption, "ts": now_jkt().isoformat(timespec="seconds")}
    db["photos"].append(p)
    return p


def delete_photo(db, pid: str) -> None:
    for p in list(db["photos"]):
        if p["id"] == pid:
            _rm(p["file"]); _rm(p["thumb"])
            db["photos"].remove(p)


def add_doc(db, name: str, data: bytes) -> dict:
    did = _uid()
    clean = safe_name(name)
    rel = f"docs/{did}_{clean}"
    path = STATIC_DIR / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    d = {"id": did, "name": Path(name).name, "file": rel, "size": len(data),
         "ts": now_jkt().isoformat(timespec="seconds")}
    db["docs"].append(d)
    return d


def delete_doc(db, did: str) -> None:
    for d in list(db["docs"]):
        if d["id"] == did:
            _rm(d["file"])
            db["docs"].remove(d)


def add_hotspot(scene: dict, kind: str, yaw: float, pitch: float, label: str,
                text: str = "", filename: str = "", data: bytes | None = None) -> dict:
    """kind: photo | doc | note. Lampiran (foto/dokumen) disimpan di static/."""
    hid = _uid()
    rel = ""
    if data and kind == "photo":
        rel = f"photos/hs_{hid}.jpg"
        _save_jpg(_open(data), rel, 2400, 85)
    elif data and kind == "doc":
        rel = f"docs/hs_{hid}_{safe_name(filename)}"
        (STATIC_DIR / rel).parent.mkdir(parents=True, exist_ok=True)
        (STATIC_DIR / rel).write_bytes(data)
    h = {"id": hid, "type": kind, "yaw": yaw, "pitch": pitch, "label": label,
         "text": text, "file": rel}
    scene.setdefault("hotspots", []).append(h)
    return h


def delete_hotspot(scene: dict, hid: str) -> None:
    for h in list(scene.get("hotspots", [])):
        if h["id"] == hid:
            _rm(h.get("file", ""))
            scene["hotspots"].remove(h)


def add_floor(db, name: str, plan: bytes | None, invert: bool = True) -> dict:
    fid = _uid()
    rel = ""
    if plan:
        rel = f"plans/{fid}.png"
        im = Image.open(io.BytesIO(plan)).convert("RGBA")
        if im.width > 1600:
            im = im.resize((1600, round(im.height * 1600 / im.width)), Image.LANCZOS)
        (STATIC_DIR / "plans").mkdir(parents=True, exist_ok=True)
        im.save(STATIC_DIR / rel, "PNG", optimize=True)
    f = {"id": fid, "name": name, "plan": rel, "invert": invert}
    db["floors"].append(f)
    return f


def delete_floor(db, fid: str) -> None:
    for f in list(db["floors"]):
        if f["id"] == fid:
            _rm(f.get("plan", ""))
            db["floors"].remove(f)
    for s in db["scenes"]:
        if s["floor_id"] == fid:
            s["floor_id"] = ""


def set_logo(db, data: bytes) -> None:
    _rm(db["project"].get("logo", ""))
    rel = f"brand/logo_{_uid()}.png"
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    im.thumbnail((512, 512))
    (STATIC_DIR / "brand").mkdir(parents=True, exist_ok=True)
    im.save(STATIC_DIR / rel, "PNG")
    db["project"]["logo"] = rel


# ───────────────────────────── backup ──────────────────────────────
def make_backup() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        if DB_FILE.exists():
            z.write(DB_FILE, "data/project.json")
        for p in STATIC_DIR.rglob("*"):
            if p.is_file() and p.name != ".gitkeep":
                z.write(p, f"static/{p.relative_to(STATIC_DIR).as_posix()}")
    return buf.getvalue()


def restore_backup(data: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        if "data/project.json" not in names:
            raise ValueError("File backup tidak valid (data/project.json tidak ada).")
        for n in names:
            if n.endswith("/") or not (n.startswith("static/") or n == "data/project.json"):
                continue
            target = (ROOT / n).resolve()
            if ROOT.resolve() not in target.parents:
                continue  # cegah path traversal
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(n) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)


# ─────────────── cadangan: file disisipkan langsung (data URI) ───────────────
_MIME = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp",
         "pdf": "application/pdf"}


@lru_cache(maxsize=512)
def _b64(path: str, mtime: float) -> str:
    p = Path(path)
    mime = _MIME.get(p.suffix.lstrip(".").lower(), "application/octet-stream")
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


class _Budget:
    def __init__(self, mb: float):
        self.left = int(mb * 1024 * 1024)

    def inline(self, rel: str) -> str:
        """Kembalikan data URI bila masih muat dalam anggaran, kalau tidak string kosong."""
        if not rel:
            return ""
        p = STATIC_DIR / rel
        try:
            size = p.stat().st_size
            if size * 1.37 > self.left:
                return ""
            self.left -= int(size * 1.37)
            return _b64(str(p), p.stat().st_mtime)
        except OSError:
            return ""


# ─────────────────────── payload untuk viewer ──────────────────────
def build_payload(db: dict) -> dict:
    thumbs, scn, pho, dcs = _Budget(15), _Budget(45), _Budget(25), _Budget(40)
    floors = [{"id": f["id"], "name": f["name"], "plan": url(f.get("plan", "")), "planI": thumbs.inline(f.get("plan", "")),
               "invert": f.get("invert", True)} for f in db["floors"]]
    scenes = []
    for s in db["scenes"]:
        scenes.append({
            "id": s["id"], "title": s["title"], "floor": s["floor_id"], "date": s["date"],
            "src": url(s["file"]), "srcLo": url(s["file_lo"]), "thumb": url(s["thumb"]),
            "srcI": scn.inline(s["file_lo"]), "thumbI": thumbs.inline(s["thumb"]),
            "x": s["x"], "y": s["y"], "north": s.get("north", 0),
            "hotspots": [{"id": h["id"], "fileI": (pho if h["type"] == "photo" else dcs).inline(h.get("file", "")), "type": h["type"], "yaw": h["yaw"], "pitch": h["pitch"],
                          "label": h.get("label", ""), "text": h.get("text", ""),
                          "file": url(h.get("file", ""))} for h in s.get("hotspots", [])],
        })
    photos = [{"id": p["id"], "src": url(p["file"]), "thumb": url(p["thumb"]),
               "caption": p.get("caption", ""), "label": fmt_ts(p["ts"]), "ts": p["ts"],
               "thumbI": thumbs.inline(p["thumb"]), "srcI": pho.inline(p["file"])}
              for p in sorted(db["photos"], key=lambda p: p["ts"], reverse=True)]
    docs = [{"id": d["id"], "name": d["name"], "href": url(d["file"]),
             "size": fmt_size(d["size"]), "label": fmt_ts(d["ts"]), "ts": d["ts"],
             "hrefI": dcs.inline(d["file"])}
            for d in sorted(db["docs"], key=lambda d: d["ts"], reverse=True)]
    p = db["project"]
    return {
        "project": {**p, "logo": url(p.get("logo", ""))},
        "floors": floors, "scenes": scenes, "photos": photos, "docs": docs,
    }
