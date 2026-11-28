# Project Dashboard – 360° Spatial (Glass UI)

Dashboard dokumentasi proyek konstruksi dengan tampilan *glass* ala Apple:

- **360° Spatial** – viewer foto panorama (drag / pinch / **gyro di HP**), hotspot, denah lantai dengan kerucut arah pandang, **timeline** per tanggal, mode **Compare** (before/after).
- **Gallery** – dokumentasi foto harian, dikelompokkan per tanggal + lightbox.
- **Documents** – daftar dokumen (PDF, DWG, XLSX, dst.) dengan pencarian dan tombol unduh.
- Semua konten diunggah **langsung dari web** lewat sidebar **Admin** (tidak perlu edit kode).

## Jalankan lokal
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy ke Streamlit Community Cloud
1. Push folder ini ke GitHub.
2. Buka <https://share.streamlit.io> → **New app** → pilih repo, branch, file utama `app.py`.
3. (Disarankan) **Advanced settings → Secrets**, isi:
   ```toml
   ADMIN_PASSWORD = "password-kuat-anda"
   ```
   Tanpa secret ini panel Admin terbuka untuk semua pengunjung.
4. Deploy. Buka URL (HTTPS) dari HP untuk memakai gyro.

## Cara pakai
1. Buka sidebar (tombol bulat di pojok kanan bawah; di HP di kiri, bawah tab) → login admin.
2. **Proyek** – isi nama perusahaan, judul proyek, nama pengguna, logo.
3. **Denah** – tambah lantai (mis. `Lt.3`) + gambar denah (opsional).
4. **360°** – upload foto panorama equirectangular (rasio 2:1) dari kamera 360 / mode *Photo Sphere* HP.
   - **Nama titik yang sama + tanggal berbeda** ⇒ otomatis menjadi timeline & bisa di-*Compare*.
   - Atur posisi titik di denah dengan slider X/Y (ada pratinjau) dan putar kerucut arah dengan slider "Arah tengah foto".
5. **Hotspot** – di viewer klik lencana **360°** untuk menampilkan `Yaw/Pitch` arah pandang saat ini, lalu isi di form hotspot (foto, dokumen, atau catatan K3).
6. **Foto Harian** & **Dokumen** – upload langsung; waktu tercatat otomatis (WIB).

### Gyro di HP
Tekan tombol ikon HP di bawah tab. iPhone akan meminta izin sensor (wajib HTTPS – otomatis di Streamlit Cloud). Gerakkan HP untuk melihat sekeliling; drag tetap bisa menggeser arah.

## Penting: penyimpanan di Streamlit Cloud
Disk Streamlit Community Cloud bersifat **sementara** – file upload hilang saat app restart/redeploy. Gunakan tab **Backup** (unduh `.zip` secara berkala, restore bila perlu). Untuk penyimpanan permanen, ganti `storage.py` ke S3/Supabase/Cloudinary (data sudah dipisah dari UI).

## Struktur
```
app.py            UI Streamlit + panel admin
storage.py        simpan/baca data, resize foto 360 (8K + 4K untuk HP + thumbnail), backup
viewer.html       viewer glass UI (Three.js) – dirender di iframe
static/           file upload (disajikan di /app/static/…)
static/vendor/    three.js r159 (lokal, tanpa CDN)
.streamlit/config.toml   enableStaticServing = true
```

## Catatan
- Logo/nama perusahaan di tampilan awal hanya placeholder generik – isi sendiri di tab **Proyek**.
- Foto 360 otomatis diperkecil (maks 8192 px; HP memakai versi 4096 px) agar ringan.
