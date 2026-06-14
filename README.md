# Sistem Inventaris DSS — UD. Jaya Agung Makmur

Sistem informasi manajemen inventaris berbasis *Decision Support System* (DSS) yang membantu pengambilan keputusan pengadaan barang melalui analisis ABC, peramalan permintaan, perhitungan EOQ, Safety Stock, dan Reorder Point secara otomatis.

---

## Daftar Isi

1. [Tentang Sistem](#tentang-sistem)
2. [Kebutuhan Sistem](#kebutuhan-sistem)
3. [Panduan Instalasi (Pertama Kali)](#panduan-instalasi-pertama-kali)
4. [Cara Menjalankan Sistem Sehari-hari](#cara-menjalankan-sistem-sehari-hari)
5. [Cara Pakai Fitur Utama](#cara-pakai-fitur-utama)
6. [Backup & Restore Data](#backup--restore-data)
7. [Troubleshooting (Solusi Masalah Umum)](#troubleshooting-solusi-masalah-umum)
8. [Kontak & Dukungan](#kontak--dukungan)

---

## Tentang Sistem

Sistem ini terdiri atas dua bagian yang berjalan bersama:

- **Backend** (server logika & basis data) — Python dengan FastAPI dan PostgreSQL
- **Frontend** (tampilan web) — Next.js dengan TypeScript

Kedua bagian berjalan di komputer pemilik secara lokal dan diakses melalui *browser* (Chrome / Edge / Firefox) tanpa membutuhkan koneksi internet untuk operasi sehari-hari.

### Fitur Utama
- Dashboard ringkasan inventaris (KPI, peringatan stok kritis, grafik forecasting)
- Pencatatan transaksi penjualan dan pembelian (*purchase order*)
- Klasifikasi otomatis produk ke kelas A, B, atau C (Analisis ABC)
- Peramalan permintaan per produk (Holt-Winters / WMA / SMA tergantung kelas)
- Perhitungan otomatis EOQ, Safety Stock, dan Reorder Point
- Saran pemesanan ulang otomatis beserta rekomendasi pemasok
- Laporan inventaris dapat diunduh sebagai **Excel** atau **PDF** siap cetak
- Impor data massal dari file Excel

---

## Kebutuhan Sistem

### Spesifikasi Komputer Minimal
- Prosesor: Intel i3 generasi ke-8 ke atas (atau setara AMD Ryzen 3)
- RAM: 4 GB (disarankan 8 GB)
- Penyimpanan: 5 GB ruang kosong
- Sistem Operasi: Windows 10/11, macOS, atau Linux

### Software yang Harus Diinstal
Tiga aplikasi berikut harus diinstal **sebelum** menggunakan sistem:

| Aplikasi | Versi | Tautan Download |
|---|---|---|
| **Python** | 3.10 atau lebih baru | https://www.python.org/downloads/ |
| **Node.js** | 18 atau lebih baru | https://nodejs.org/en/download/ |
| **PostgreSQL** | 14 atau lebih baru | https://www.postgresql.org/download/ |

> **Catatan saat instalasi:**
> - Saat install Python, **centang "Add Python to PATH"** pada layar pertama installer
> - Saat install PostgreSQL, catat *password* yang dibuat untuk user `postgres` — akan dipakai di langkah konfigurasi

---

## Panduan Instalasi (Pertama Kali)

Lakukan langkah-langkah ini **satu kali saja** ketika sistem pertama kali dipasang di komputer.

### Langkah 1: Salin Folder Sistem
Salin folder `SKRIPSI` ke lokasi pilihan, misalnya `C:\Sistem-Jaya-Agung\`.

### Langkah 2: Buat Database PostgreSQL
Buka **Command Prompt** (Windows) atau **Terminal** (Mac/Linux), lalu jalankan:

```bash
psql -U postgres -c "CREATE DATABASE dss_jaya_agung;"
```

Anda akan diminta memasukkan *password* PostgreSQL yang dibuat saat instalasi.

### Langkah 3: Konfigurasi Backend
Masuk ke folder `backend`:

```bash
cd C:\Sistem-Jaya-Agung\backend
```

Buat file `.env` dengan isi berikut (sesuaikan `password` dengan PostgreSQL Anda):

```
DATABASE_URL=postgresql://postgres:PASSWORD_ANDA@localhost:5432/dss_jaya_agung
```

Install pustaka Python yang dibutuhkan:

```bash
pip install -r requirements.txt
```

### Langkah 4: Isi Data Awal Sistem
Jalankan *seed script* untuk mengisi data awal (kategori, produk, pemasok, contoh transaksi):

```bash
python -m scripts.seed
```

Tunggu beberapa menit hingga proses selesai. Setelah selesai akan muncul pesan:
```
[OK] Seeded: 5 suppliers, 19 categories, 317 products, ...
```

Jalankan kalkulasi DSS pertama kali:

```bash
python -m scripts.run_dss
```

### Langkah 5: Konfigurasi Frontend
Buka jendela Terminal **baru** (jangan tutup yang lama). Masuk ke folder `frontend`:

```bash
cd C:\Sistem-Jaya-Agung\frontend
```

Install pustaka JavaScript yang dibutuhkan (sekali saja):

```bash
npm install
```

Tunggu hingga selesai (dapat memakan waktu 3-5 menit untuk pertama kali).

### Langkah 6: Verifikasi Instalasi
Jalankan kedua server (lihat bagian berikutnya). Buka *browser* dan akses **http://localhost:3000**. Jika halaman *dashboard* muncul, instalasi berhasil.

---

## Cara Menjalankan Sistem Sehari-hari

Setiap kali sistem akan digunakan, **dua server** harus dijalankan terlebih dahulu.

### Cara A: Manual (2 Terminal)

**Terminal 1 — Backend:**
```bash
cd C:\Sistem-Jaya-Agung\backend
uvicorn app.main:app --port 8000
```

**Terminal 2 — Frontend:**
```bash
cd C:\Sistem-Jaya-Agung\frontend
npm run start
```

Setelah keduanya siap, buka *browser* dan akses **http://localhost:3000**.

### Cara B: Otomatis (Disarankan)

Buat *shortcut* di Desktop berisi 2 file `.bat` (Windows):

**`start-sistem.bat`** — letakkan di Desktop:
```batch
@echo off
start "Backend" cmd /k "cd /d C:\Sistem-Jaya-Agung\backend && uvicorn app.main:app --port 8000"
timeout /t 5
start "Frontend" cmd /k "cd /d C:\Sistem-Jaya-Agung\frontend && npm run start"
timeout /t 5
start http://localhost:3000
```

Cukup **klik dua kali** file ini untuk menjalankan sistem.

### Cara Menutup Sistem
Tutup kedua jendela terminal (klik tanda silang) atau tekan **Ctrl+C** di terminal lalu konfirmasi.

---

## Cara Pakai Fitur Utama

### 1. Mencatat Transaksi Penjualan Harian
- Buka menu **Sales** di sidebar
- Klik tombol biru **"+ Catat Penjualan"**
- Pilih pelanggan (default ke "Pelanggan Umum" untuk walk-in)
- Tambah produk yang dibeli + kuantitasnya
- Klik **Simpan** — stok produk akan otomatis berkurang dan kalkulasi DSS dijalankan ulang di belakang layar

### 2. Membuat *Purchase Order* (Pemesanan ke Pemasok)
- Buka menu **Purchases**
- Klik **"+ Buat PO"**
- Pilih pemasok dan tambah produk yang dipesan
- Klik **Simpan** — PO akan masuk dengan status `PENDING`
- Saat barang tiba: buka PO tersebut → klik **"Tandai Arrived"** → isi tanggal kedatangan aktual → **Simpan**. Stok produk otomatis bertambah.

### 3. Melihat Saran Pemesanan Ulang
- Buka menu **Reorder**
- Sistem menampilkan daftar produk yang stoknya sudah ≤ Reorder Point
- Klik produk untuk melihat detail rekomendasi (jumlah pemesanan optimal, pemasok utama)

### 4. Mengubah Parameter DSS
- Buka menu **Settings**
- Sesuaikan: *Z-score* (tingkat layanan), *Safety Stock multiplier*, *holding cost*, dll.
- Klik **"Simpan & Jalankan DSS"** untuk langsung apply ke seluruh produk

### 5. Mengunduh Laporan
- Buka menu **Reports**
- Pilih tab: **Rekap Omset**, **Saldo Stok**, **Over Stock**, atau **Per Pelanggan**
- Klik tombol **Export Excel** untuk data mentah, atau **Download PDF** untuk laporan siap cetak

### 6. Impor Data Massal dari Excel
- Buka menu **Import**
- Unduh **template Excel** sesuai jenis data (Produk / Pemasok / Penjualan)
- Isi template, simpan, lalu **upload kembali**
- Sistem akan memvalidasi dan melaporkan baris yang gagal

---

## Backup & Restore Data

### Backup Database (Lakukan Rutin — Disarankan Mingguan)
Buka Command Prompt, jalankan:

```bash
pg_dump -U postgres -d dss_jaya_agung -f "C:\backup\dss-backup-2026-06-06.sql"
```

Ganti tanggal sesuai hari backup. Simpan file `.sql` ini di lokasi aman (mis. *external hard drive* atau *cloud storage*).

### Restore Database (Jika Data Hilang/Rusak)
```bash
# 1. Hapus database lama
psql -U postgres -c "DROP DATABASE dss_jaya_agung;"

# 2. Buat database kosong
psql -U postgres -c "CREATE DATABASE dss_jaya_agung;"

# 3. Pulihkan dari backup
psql -U postgres -d dss_jaya_agung -f "C:\backup\dss-backup-2026-06-06.sql"
```

---

## Troubleshooting (Solusi Masalah Umum)

### "Tidak bisa terhubung ke server" / "Connection refused"
**Penyebab:** Backend server belum jalan.
**Solusi:** Cek apakah Terminal 1 (backend) masih aktif. Jika ditutup, jalankan ulang `uvicorn app.main:app --port 8000`.

### Halaman *blank* / Stuck di "Memuat data..."
**Penyebab:** Frontend tidak bisa connect ke backend.
**Solusi:**
1. Pastikan backend jalan di port 8000 (`http://localhost:8000/docs` harus bisa dibuka)
2. Pastikan frontend jalan di port 3000
3. *Refresh* halaman dengan tekan **Ctrl+F5**

### "Port 8000 already in use" / "Port 3000 already in use"
**Penyebab:** Sistem lain (atau sesi sebelumnya yang belum ditutup) memakai port tersebut.
**Solusi (Windows):**
```bash
# Cari proses yang pakai port 8000
netstat -ano | findstr :8000
# Catat PID di kolom terakhir, lalu:
taskkill /PID <nomor_PID> /F
```

### Database error: "password authentication failed"
**Penyebab:** Password PostgreSQL di file `.env` salah.
**Solusi:** Edit file `backend/.env`, sesuaikan `DATABASE_URL` dengan password PostgreSQL yang benar.

### "Saran pemesanan kosong"
**Penyebab:** Belum ada produk yang stoknya di bawah ROP, atau DSS belum dihitung ulang.
**Solusi:** Buka menu Settings → klik **"Jalankan Ulang DSS"**.

### Stok di sistem tidak sesuai stok fisik di gudang
**Penyebab:** Ada transaksi yang luput dicatat, atau ada barang rusak/hilang yang belum tercatat.
**Solusi:** Buka detail produk → klik **"Penyesuaian Stok"** → pilih jenis (rusak/hilang/opname) → isi selisih + alasan → Simpan. Sistem akan mencatat di riwayat mutasi.

---

## Kontak & Dukungan

Untuk pertanyaan teknis atau bantuan, hubungi pengembang sistem:

- **Nama**: Evan Arden Goenawan
- **NIM**: 23502210007
- **Universitas**: Prasetiya Mulya — Software Engineering
- **Email**: [isi email kontak]

Dokumentasi teknis (API documentation) tersedia di **http://localhost:8000/docs** saat backend berjalan.

---

## Lampiran: Untuk Pengembang Lanjutan

### Struktur Folder
```
SKRIPSI/
├── backend/          # FastAPI + SQLAlchemy + PostgreSQL
│   ├── app/
│   │   ├── models/   # Definisi tabel database
│   │   ├── routers/  # API endpoint (REST)
│   │   ├── services/ # Logika DSS (ABC, forecasting, EOQ, ROP, PDF)
│   │   └── schemas/  # Validasi input/output Pydantic
│   ├── scripts/      # seed.py, run_dss.py, backfill_movements.py
│   └── requirements.txt
├── frontend/         # Next.js (App Router) + Tailwind
│   ├── app/          # Halaman & komponen UI
│   └── lib/          # API client + helper
└── README.md         # Dokumen ini
```

### Tech Stack Detail
- **Backend**: FastAPI 0.118 + SQLAlchemy 2.0 + Pydantic 2 + ReportLab 4 + statsmodels (Holt-Winters) + openpyxl (Excel)
- **Frontend**: Next.js 14 (App Router) + React 18 + TypeScript 5 + Tailwind CSS + Recharts (visualisasi)
- **Database**: PostgreSQL 14+

### Environment Variables
| Variable | Default | Keterangan |
|---|---|---|
| `DATABASE_URL` | `postgresql://postgres:password@localhost:5432/dss_jaya_agung` | Koneksi database |
| `DEV_AUTO_CREATE` | unset | Set ke `1` untuk auto-create tabel saat startup (development only) |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | URL backend untuk frontend |

### Skrip CLI
```bash
# Generate ulang data sintetis (sales 5 tahun + customer + inbound + mutasi stok)
python -m scripts.seed

# Jalankan kalkulasi DSS untuk seluruh produk
python -m scripts.run_dss

# Backfill mutasi stok tanpa re-seed (jika diperlukan)
python -m scripts.backfill_movements
```

### Format Tanggal & Mata Uang
- Tanggal: ISO 8601 (`YYYY-MM-DD`)
- Mata uang: Rupiah tanpa simbol di JSON (`123000` = Rp 123.000)
- Timezone: WIB (UTC+7)
