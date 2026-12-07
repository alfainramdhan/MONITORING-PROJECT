"""Penyimpanan berbasis Cloudflare R2 (S3 Presigned URL, bebas blokir r2.dev)."""
from __future__ import annotations

import base64
import io
import json
import re
import uuid
import zipfile
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import boto3
import streamlit as st
from botocore.client import Config
from botocore.exceptions import ClientError
from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 600_000_000

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
STATIC_DIR = ROOT / "static"
DB_FILE = DATA_DIR / "project.json"
TZ = ZoneInfo("Asia/Jakarta")
URL_PREFIX = "/app/static"

DEFAULT_DB = {
    "project": {
        "company": "Hutama Karya",
        "company_sub": "Inovasi Untuk Solusi",
        "title": "RS ADHYAKSA BALI",
        "subtitle": "Bali  |  Central Medical Unit",
        "user_name": "ALFAIN RAMDHAN",
        "user_role": "OPS 1 DIV INFRA II",
        "logo": "",
    },
    "floors": [],
    "scenes": [],
    "photos": [],
    "docs": [],
}


# ───────────────────────────── R2 CONFIG ─────────────────────────────
def _r2_cfg() -> dict | None:
    try:
        if "R2_BUCKET" in st.secrets and st.secrets["R2_BUCKET"]:
            return {
                "endpoint": st.secrets["R2_ENDPOINT"].rstrip("/"),
                "key_id": st.secrets["R2_ACCESS_KEY_ID"],
                "secret": st.secrets["R2_SECRET_ACCESS_KEY"],
                "bucket": st.secrets["R2_BUCKET"],
            }
    except Exception:
        pass
    return None


@st.cache_resource
def _s3_client():
    cfg = _r2_cfg()
    if not cfg:
        return None
    return boto3.client(
        "s3",
        endpoint_url=cfg["endpoint"],
        aws_access_key_id=cfg["key_id"],
        aws_secret_access_key=cfg["secret"],
        config=Config(signature_version="s3v4"),
        region_name="auto",
    )


def _guess_mime(rel: str) -> str:
    ext = Path(rel).suffix.lstrip(".").lower()
    return {
        "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
        "webp": "image/webp", "pdf": "application/pdf", "json": "application/json",
    }.get(ext, "application/octet-stream")


def _put_bytes(rel: str, data: bytes, content_type: str | None = None) -> None:
    s3 = _s3_client()
    cfg = _r2_cfg()
    if s3 and cfg:
        s3.put_object(
            Bucket=cfg["bucket"],
            Key=rel,
            Body=data,
            ContentType=content_type or _guess_mime(rel),
        )
    else:
        path = STATIC_DIR / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _get_bytes(rel: str) -> bytes | None:
    s3 = _s3_client()
    cfg = _r2_cfg()
    if s3 and cfg:
        try:
            res = s3.get_object(Bucket=cfg["bucket"], Key=rel)
            return res["Body"].read()
        except ClientError:
            return None
    p = STATIC_DIR / rel
    return p.read_bytes() if p.exists() else None


def _rm(rel: str) -> None:
    if not rel:
        return
    s3 = _s3_client()
    cfg = _r2_cfg()
    if s3 and cfg:
        try:
            s3.delete_object(Bucket=cfg["bucket"], Key=rel)
        except Exception:
            pass
    else:
        try:
            (STATIC_DIR / rel).unlink(missing_ok=True)
        except Exception:
            pass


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
    if not rel:
        return ""
    s3 = _s3_client()
    cfg = _r2_cfg()
    if s3 and cfg:
        return s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": cfg["bucket"], "Key": rel},
            ExpiresIn=86400,
        )
    return f"{URL_PREFIX}/{rel}"


# ───────────────────────────── database ────────────────────────────
def load_db() -> dict:
    raw_text = ""
    s3 = _s3_client()
    cfg = _r2_cfg()
    if s3 and cfg:
        try:
            res = s3.get_object(Bucket=cfg["bucket"], Key="data/project.json")
            raw_text = res["Body"].read().decode("utf-8")
        except ClientError:
            raw_text = ""
    elif DB_FILE.exists():
        raw_text = DB_FILE.read_text(encoding="utf-8")

    try:
        db = json.loads(raw_text) if raw_text else {}
    except Exception:
        db = {}

    out = json.loads(json.dumps(DEFAULT_DB))
    old_defaults = {"Nama Kontraktor", "KSO", "Nama Proyek – Central Medical Unit",
                    "Kota / Lokasi  |  Nama Gedung", "Nama Anda", "Project Manager"}
    for k, v in db.items():
        if k == "project":
            out["project"].update({a: b for a, b in v.items() if b not in old_defaults})
        else:
            out[k] = v
    if not out["floors"]:
        out["floors"] = [
            {"id": f"f{i}", "name": f"Lantai {i}", "plan": "", "invert": True}
            for i in range(1, 6)
        ]
    return out


def save_db(db: dict) -> None:
    payload = json.dumps(db, indent=2, ensure_ascii=False).encode("utf-8")
    s3 = _s3_client()
    cfg = _r2_cfg()
    if s3 and cfg:
        s3.put_object(
            Bucket=cfg["bucket"],
            Key="data/project.json",
            Body=payload,
            ContentType="application/json",
        )
    else:
        DATA_DIR.mkdir(exist_ok=True)
        tmp = DB_FILE.with_suffix(".tmp")
        tmp.write_bytes(payload)
        tmp.replace(DB_FILE)


# ───────────────────────────── images ──────────────────────────────
def _open(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(data))
    im = ImageOps.exif_transpose(im)
    return im.convert("RGB")


def _save_jpg(im: Image.Image, rel: str, max_w: int, q: int = 85) -> None:
    im = im.copy()
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=q, optimize=True, progressive=True)
    _put_bytes(rel, buf.getvalue(), "image/jpeg")


def add_scene(db, data: bytes, title: str, floor_id: str, date: str, x=50.0, y=50.0) -> dict:
    north = 0
    for o in db["scenes"]:
        if o["title"] == title and o["floor_id"] == floor_id:
            x, y, north = o["x"], o["y"], o.get("north", 0)
            break
    im = _open(data)
    sid = _uid()
    _save_jpg(im, f"scenes/{sid}.jpg", 8192, 85)
    _save_jpg(im, f"scenes/{sid}_lo.jpg", 4096, 82)
    _save_jpg(im, f"scenes/{sid}_t.jpg", 640, 78)
    scene = {
        "id": sid, "title": title, "floor_id": floor_id, "date": date,
        "file": f"scenes/{sid}.jpg", "file_lo": f"scenes/{sid}_lo.jpg",
        "thumb": f"scenes/{sid}_t.jpg", "x": x, "y": y, "north": north, "hotspots": [],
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


SLOTS = {"pagi": "Pagi", "sore": "Sore"}


def photo_date_slot(p: dict) -> tuple[str, str]:
    if p.get("date") and p.get("slot") in SLOTS:
        return p["date"], p["slot"]
    try:
        d = datetime.fromisoformat(p["ts"]).astimezone(TZ)
        return d.date().isoformat(), "pagi" if d.hour < 12 else "sore"
    except Exception:
        return now_jkt().date().isoformat(), "pagi"


def add_photo(db, data: bytes, caption: str = "", date: str | None = None,
              slot: str | None = None, floor_id: str = "") -> dict:
    im = _open(data)
    n = now_jkt()
    date = date or n.date().isoformat()
    slot = slot if slot in SLOTS else ("pagi" if n.hour < 12 else "sore")
    pid = _uid()
    _save_jpg(im, f"photos/{pid}.jpg", 2400, 85)
    _save_jpg(im, f"photos/{pid}_t.jpg", 640, 78)
    p = {"id": pid, "file": f"photos/{pid}.jpg", "thumb": f"photos/{pid}_t.jpg",
         "caption": caption, "ts": n.isoformat(timespec="seconds"), "date": date,
         "slot": slot, "floor_id": floor_id}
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
    _put_bytes(rel, data)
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
    hid = _uid()
    rel = ""
    if data and kind == "photo":
        rel = f"photos/hs_{hid}.jpg"
        _save_jpg(_open(data), rel, 2400, 85)
    elif data and kind == "doc":
        rel = f"docs/hs_{hid}_{safe_name(filename)}"
        _put_bytes(rel, data)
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
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
        _put_bytes(rel, buf.getvalue(), "image/png")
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
    buf = io.BytesIO()
    im.save(buf, "PNG")
    _put_bytes(rel, buf.getvalue(), "image/png")
    db["project"]["logo"] = rel


# ───────────────────────────── backup ──────────────────────────────
def make_backup() -> bytes:
    buf = io.BytesIO()
    s3 = _s3_client()
    cfg = _r2_cfg()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        if s3 and cfg:
            paginator = s3.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=cfg["bucket"]):
                for obj in page.get("Contents", []):
                    key = obj["Key"]
                    raw = _get_bytes(key)
                    if raw is not None:
                        arcname = key if key == "data/project.json" else f"static/{key}"
                        z.writestr(arcname, raw)
        else:
            if DB_FILE.exists():
                z.write(DB_FILE, "data/project.json")
            for p in STATIC_DIR.rglob("*"):
                if p.is_file() and p.name != ".gitkeep":
                    z.write(p, f"static/{p.relative_to(STATIC_DIR).as_posix()}")
    return buf.getvalue()


def restore_backup(data: bytes) -> None:
    s3 = _s3_client()
    cfg = _r2_cfg()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        if "data/project.json" not in names:
            raise ValueError("File backup tidak valid (data/project.json tidak ada).")
        for n in names:
            if n.endswith("/") or not (n.startswith("static/") or n == "data/project.json"):
                continue
            raw = z.read(n)
            if s3 and cfg:
                if n == "data/project.json":
                    s3.put_object(Bucket=cfg["bucket"], Key="data/project.json", Body=raw, ContentType="application/json")
                else:
                    rel = n.removeprefix("static/")
                    _put_bytes(rel, raw)
            else:
                target = (ROOT / n).resolve()
                if ROOT.resolve() not in target.parents:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)


# ─────────────── cadangan lokal: file disisipkan (data URI) ───────────────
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
        if not rel or _r2_cfg():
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

    def _pkey(p):
        d, sl = photo_date_slot(p)
        return (d, sl == "sore", p["ts"])

    photos = []
    for p in sorted(db["photos"], key=_pkey, reverse=True):
        d, sl = photo_date_slot(p)
        photos.append({
            "id": p["id"], "src": url(p["file"]), "thumb": url(p["thumb"]),
            "caption": p.get("caption", ""), "date": d, "slot": sl,
            "floor": p.get("floor_id", ""),
            "label": f"{datetime.fromisoformat(d).strftime('%b %d, %Y')} · {SLOTS[sl]}", "ts": p["ts"],
            "thumbI": thumbs.inline(p["thumb"]), "srcI": pho.inline(p["file"])})
    docs = [{"id": d["id"], "name": d["name"], "href": url(d["file"]),
             "size": fmt_size(d["size"]), "label": fmt_ts(d["ts"]), "ts": d["ts"],
             "hrefI": dcs.inline(d["file"])}
            for d in sorted(db["docs"], key=lambda d: d["ts"], reverse=True)]
    p = db["project"]
    logo = url(p.get("logo", ""))
    logo_i = thumbs.inline(p["logo"]) if p.get("logo") else ""
    if not p.get("logo"):
        f = ROOT / "assets" / "logo_hk.png"
        if f.exists():
            logo = logo_i = _b64(str(f), f.stat().st_mtime)
    return {
        "project": {**p, "logo": logo, "logoI": logo_i},
        "floors": floors, "scenes": scenes, "photos": photos, "docs": docs,
    }
