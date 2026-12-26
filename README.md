# ✂️ ClipForge

### Video panjang → klip vertikal siap posting. Gratis, lokal, tanpa kredit.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=flat-square&logo=windows&logoColor=white)](#kebutuhan)
[![Local](https://img.shields.io/badge/100%25-Local-2ea44f?style=flat-square)](#keamanan-dan-privasi)
[![Status](https://img.shields.io/badge/status-beta-orange?style=flat-square)](#roadmap)
[![Last commit](https://img.shields.io/github/last-commit/airdrop-888/Clipper-Tool?style=flat-square)](https://github.com/airdrop-888/Clipper-Tool/commits/main)
[![Stars](https://img.shields.io/github/stars/airdrop-888/Clipper-Tool?style=flat-square)](https://github.com/airdrop-888/Clipper-Tool/stargazers)

<p align="center">
  <img src="docs/screenshot-home.png" width="900" alt="Halaman utama ClipForge">
</p>

**ClipForge** adalah auto-clipper yang berjalan **100% di komputer kamu**. Tempel link
YouTube/TikTok/Instagram/Facebook atau upload file video, lalu ClipForge akan:

1. mengunduh audio dan mentranskripnya dengan Whisper lokal;
2. mencari momen paling berpotensi viral;
3. memotongnya jadi video vertikal 9:16 dengan subtitle karaoke, hook, dan watermark;
4. mengekspor MP4, SRT/VTT, atau ZIP — siap diunggah ke Shorts/Reels/TikTok.

Tanpa langganan, tanpa kredit, tanpa upload video ke server orang lain.

> **Repo:** `Clipper-Tool` · **Aplikasi:** ClipForge · **Lisensi:** MIT

---

## Daftar Isi

- [Kenapa ClipForge?](#kenapa-clipforge)
- [Fitur](#fitur)
- [Tangkapan Layar](#tangkapan-layar)
- [Kebutuhan](#kebutuhan)
- [Instalasi](#instalasi)
- [Cara Pakai](#cara-pakai)
- [Pengaturan](#pengaturan)
- [Struktur Proyek](#struktur-proyek)
- [Pengembangan](#pengembangan)
- [Keamanan dan Privasi](#keamanan-dan-privasi)
- [Troubleshooting](#troubleshooting)
- [Lisensi](#lisensi)
- [Kontribusi](#kontribusi)
- [Roadmap](#roadmap)

---

## Kenapa ClipForge?

| | ClipForge | Tool cloud pada umumnya |
|---|---|---|
| Biaya | Gratis & open source | Langganan / kredit |
| Video kamu | Tetap di komputer sendiri | Diunggah ke server mereka |
| Batas menit | Tanpa batas | Dibatasi paket |
| Koneksi | Hanya saat download sumber | Wajib online terus |
| Bisa diedit | Ya — kode + UI | Terbatas |

Cocok untuk podcaster, kreator Shorts/Reels/TikTok, social media manager, dan
siapa pun yang ingin memotong video panjang tanpa biaya bulanan.

---

## Fitur

### Input & transkripsi

- **YouTube, TikTok, Instagram, Facebook** via `yt-dlp`, atau upload file lokal
  (MP4, MOV, MKV, WEBM, AVI, MP3, M4A, WAV).
- **Audio-first**: hanya audio kecil yang diunduh untuk transkripsi
  (±50 MB per jam video). Video diunduh **per bagian klip** saat render,
  jadi tidak perlu menunggu file 1–2 GB.
- **faster-whisper** lokal dengan timestamp per kata, dukungan Bahasa Indonesia.
- Guard halusinasi: `beam_size=5`, `compression_ratio_threshold`,
  `log_prob_threshold`, `condition_on_previous_text=False`.
- Pembersih teks otomatis: pengulangan n-gram dipadatkan, segmen sampah dibuang,
  timestamp dijamin maju.
- Progress download menampilkan kecepatan (MB/s) + ETA, dan bisa dibatalkan.

### Deteksi momen viral

- **Heuristik lokal** (gratis, tanpa API): kata pemicu, pertanyaan, angka/data,
  energi audio, kepadatan bicara, dan kelengkapan kalimat.
- **LLM opsional** (OpenAI-compatible: OpenAI, Groq, DeepSeek, OpenRouter,
  Ollama) untuk pemilihan momen yang lebih kontekstual.

### Editing & render

- Render vertikal **1080×1920**, 3 layout: crop penuh, blur background,
  fit + letterbox.
- **Fokus pembicara**: crop 9:16 otomatis mengikuti wajah yang sedang berbicara
  (YuNet + gerak mulut antar wajah).
- **Subtitle karaoke** per kata, 4 gaya: Hormozi, TikTok, Neon, Minimal.
- **Hook overlay** di awal klip.
- **Render otomatis**: begitu analisis selesai (termasuk setelah transkrip ulang,
  analisis ulang, dan potong otomatis), semua klip langsung dirender jadi MP4
  dengan poster hook — tidak perlu klik Render satu per satu. Bisa dimatikan di
  **Pengaturan → Tampilan & unduhan → Render otomatis**.
- **Judul SEO otomatis**: judul diambil dari kalimat utuh di transkrip klip
  (bukan potongan kalimat), Title Case, unik antar klip, dan panjangnya
  menyesuaikan skor viral — skor tinggi boleh lebih deskriptif, skor rendah
  dibuat padat.
- **Watermark**: teks (6 posisi + opacity) dan logo PNG/JPG/WEBP.
- **Loudness normalization** −14 LUFS agar volume konsisten.
- **Pilih cara proses sebelum upload**: saat video di-*drag & drop* (atau dipilih),
  aplikasi menanyakan dulu — **cari momen viral** (tentukan jumlah klip yang
  diinginkan) atau **potong semua jadi bagian** (dibagi rata tanpa menunggu
  transkripsi, langsung siap render).
- **Potong otomatis**: bagi video jadi beberapa bagian tanpa menunggu analisis —
  pilih **per durasi** (mis. 15 detik/bagian) atau **jumlah bagian**, untuk
  seluruh video atau dari klip tertentu. Preview langsung menampilkan perkiraan
  jumlah & panjang bagian.
- **Edit Studio** — klik **Edit Studio** pada klip untuk membuka editor penuh
  satu layar: rail semua klip di kiri, panggung preview 9:16 di tengah, timeline
  berlapis (teks, caption per kata, audio) di bawah, dan inspector bertab
  (**Teks / Caption / Audio / Skill / Klip**) di kanan. Semua perubahan
  tersimpan otomatis (±800 ms) tanpa menghapus hasil render lama.
- **Layer teks** (banyak sekaligus): teks sendiri, bukan caption — posisi
  bebas, ukuran, warna, tebal/miring, outline, bayangan, kotak latar, rotasi,
  dan animasi masuk (pop, slide-up, slide-left, fade). Bisa digeser langsung
  di preview.
- **Gaya caption per klip**: 4 preset (Hormozi, TikTok, Neon, Minimal) plus
  override font, ukuran, warna, kapital, tebal/miring, outline, bayangan,
  kotak, posisi vertikal, jumlah kata per baris, mode sorotan
  (warna / besar+warna / kotak), warna sorotan, dan animasi (tanpa / fade /
  pop).
- **Timeline**: ruler dengan zoom, blok teks & blok caption bisa diklik untuk
  melompat ke waktunya, playhead merah, dan tombol geser awal/akhir klip.
- **Skill Packs lokal**: Auto Reframe, Smart Hook, Smart Cover, Smart Caption —
  semuanya berjalan di komputer ini, tanpa panggilan cloud.
- **Smart Cover**: pilih frame poster klip (Pakai playhead atau otomatis) —
  thumbnail 9:16 dibuat dari waktu itu, bukan thumbnail acak.
- **Musik latar** per klip: loop otomatis, atur volume, atau ganti suara asli;
  upload/pilih/hapus file audio langsung dari tab Audio.
- **Deep link editor**: `#studio/<job>/<clip>?t=12.5` membuka klip di detik
  tertentu, dan `?tab=caption` (atau `teks/audio/skill/klip`) langsung membuka
  tab inspector yang diinginkan.
- **Edit per klip**: ubah rentang, judul, hook, atau koreksi caption tanpa
  transkrip ulang. Timing kata dibagi otomatis.
- **Hapus klip** per item (hasil render ikut dibersihkan).
- **Transkrip ulang** memakai audio tersimpan, tanpa download ulang video.
- **Poster hook-only**: thumbnail pemutar dibuat tanpa caption, jadi tidak ada
  dua blok teks bertumpuk sebelum video diputar.

### Export & manajemen

- Download **MP4** per klip.
- **SRT** per klip + endpoint **VTT**.
- **ZIP semua** berisi MP4 + SRT.
- **Salin caption**: satu kalimat pendek + 2 tag dari judul video +
  `#shorts #fyp` — bukan transkrip panjang.
- **Manajemen penyimpanan**: ukuran `data/`, rincian per proyek, sisa disk,
  dan tombol **Hapus cache** (audio/section sementara) tanpa menghapus klip jadi.

---

## Tangkapan Layar

<p align="center">
  <img src="docs/screenshot-clips.png" width="900" alt="Grid klip dengan poster hook-only, subtitle, dan kontrol render">
</p>

<p align="center"><em>Kandidat klip, poster hook-only, dan kontrol render dalam satu layar.</em></p>

**Edit Studio** — satu klip, satu layar, semua kontrol:

<p align="center">
  <img src="docs/studio-teks.png" width="900" alt="Edit Studio: rail klip, panggung 9:16, timeline, inspector layer teks">
</p>

<p align="center"><em>Rail klip di kiri, panggung 9:16 di tengah, timeline berlapis di bawah, inspector di kanan.</em></p>

| Caption | Skill Packs |
|---|---|
| ![Tab caption](docs/studio-caption.png) | ![Tab skill](docs/studio-skill.png) |

<p align="center">
  <img src="docs/studio-klip.png" width="900" alt="Tab klip: rentang, judul, hook, caption, dan hasil render">
</p>

<p align="center"><em>Tab Klip: rentang, judul, hook, caption, dan status render.</em></p>

---

## Kebutuhan

| Komponen | Keterangan |
|---|---|
| OS | **Windows 10/11 64-bit** (versi resmi saat ini) |
| Python | **3.12** |
| FFmpeg | Wajib ada di `PATH` → `winget install Gyan.FFmpeg` |
| RAM | 8 GB minimum, 16 GB disarankan |
| Disk | ±2 GB untuk venv + model `small`; klip menyesuaikan durasi |
| GPU | Opsional (NVIDIA + CUDA/cuDNN). CPU sudah cukup untuk `small` |

> Transkripsi CPU `small` kira-kira **0,4× durasi audio** — video 80 menit
> sekitar 35 menit. Model `tiny`/`base` lebih cepat, `medium` lebih akurat.

---

## Instalasi

### Cara cepat (Windows)

```bat
git clone https://github.com/airdrop-888/Clipper-Tool.git
cd Clipper-Tool
run.bat
```

`run.bat` akan:

1. membuat `.venv` dengan Python 3.12;
2. memasang dependency dari `requirements.lock.txt` (versi yang sudah diuji);
3. memeriksa `ffmpeg`;
4. membuka `http://127.0.0.1:7860`.

Tanpa Git? Klik **Code → Download ZIP**, ekstrak, lalu jalankan `run.bat`.

### Instalasi manual

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.lock.txt
winget install Gyan.FFmpeg
python main.py
```

Buka `http://127.0.0.1:7860`.

> Model Whisper diunduh otomatis saat pertama kali dipakai ke
> `%USERPROFILE%\.cache\huggingface` (±460 MB untuk `small`).

---

## Cara Pakai

1. **Tempel link** YouTube/TikTok/Instagram/Facebook, atau **drag & drop**
   file video ke halaman utama. Untuk file, muncul dialog dulu: pilih **cari
   momen viral** (atur jumlah klip) atau **potong semua jadi bagian** — lalu
   **Mulai proses**.
2. Tunggu sampai status proyek **Siap** (transkripsi + analisis selesai).
3. Buka proyek → pilih klip → **Render terpilih**.
4. Setelah selesai, klik **MP4** untuk download, **SRT** untuk subtitle,
   atau **ZIP semua** untuk mengambil semuanya.
5. Klik **Salin** untuk mendapatkan caption singkat + hashtag siap tempel.

**Edit Studio & potong cepat**

- Ingin bagian rapi sendiri? Klik **Potong otomatis** (di header proyek), pilih
  **per durasi** (mis. 15 detik) atau **jumlah bagian**, lalu **Potong**.
- Klik **Edit Studio** pada klip untuk membuka editor penuh. Semua perubahan
  tersimpan otomatis — tidak perlu klik Simpan sebelum pindah klip.
  - **Teks**: tambah layer, ketik teksnya, geser di preview, atur gaya dan
    animasi masuk.
  - **Caption**: pilih preset, lalu sesuaikan tipografi, sorotan kata, posisi
    vertikal, dan jumlah kata per baris.
  - **Audio**: pilih musik latar, atur volume, atau ganti suara asli.
  - **Skill**: Auto Reframe, Smart Hook, Smart Cover, Smart Caption.
  - **Klip**: rentang, judul, hook, koreksi caption, dan tombol render.
- Klik **Render klip** di kanan atas studio untuk menerapkan semua perubahan ke
  MP4. Hasil render lama tetap ada sampai render baru selesai.
- Klik **Hapus** pada klip untuk membuang klip yang tidak dipakai.

**Tips**

- Video podcast/interview panjang paling cocok; hindari video dengan musik
  dominan karena Whisper akan lebih sering salah dengar.
- Kalau hasil transkrip kurang akurat, naikkan model ke `medium` atau
  gunakan **Edit → koreksi caption** untuk kata tertentu.
- Untuk screen recording, pilih layout **Fit + letterbox** agar tidak terpotong.

---

## Pengaturan

Klik **⚙ Pengaturan**.

| Bagian | Fungsi |
|---|---|
| Model Whisper | `tiny/base/small/medium/large-v3` + device & compute type |
| Bahasa audio | `auto` atau pilih bahasa (Indonesia, Inggris, dll.) |
| LLM | Base URL, model, API key (OpenAI-compatible, opsional) |
| Analisis | Jumlah klip target, durasi minimum/maksimum |
| Render | Gaya caption, layout, hook overlay, fokus pembicara, render otomatis |
| Kualitas unduhan | `360/480/720/1080p` (default 720p) |
| Watermark | Teks, posisi, opacity, dan upload logo |
| Penyimpanan | Ukuran data, rincian per proyek, sisa disk, hapus cache |

**Environment variable**

| Variabel | Default | Fungsi |
|---|---|---|
| `CLIPFORGE_MAX_UPLOAD_MB` | `4096` | Batas ukuran upload video (MB) |
| `CLIPFORGE_MAX_AUDIO_MB` | `64` | Batas ukuran upload musik latar (MB) |

Contoh: `set CLIPFORGE_MAX_UPLOAD_MB=8192` sebelum `run.bat` untuk batas 8 GB.

---

## Struktur Proyek

```text
main.py                 API FastAPI + static server + security middleware
core/
  config.py             default setting, preset caption, validasi
  store.py              penyimpanan job (data/jobs.json)
  pipeline.py           orkestrasi download → transkrip → analisis → render
  media.py              helper ffmpeg/ffprobe/rms + yt-dlp
  transcribe.py         faster-whisper + sanitasi transkrip
  textfix.py            pembersih pengulangan/halusinasi + hook
  analyze.py            skoring heuristik + LLM opsional
  subtitles.py          generator ASS karaoke + watermark + SRT/VTT
  render.py             render ffmpeg 9:16 + poster hook-only
  split.py              pembagi video jadi beberapa bagian (potong otomatis)
  framing.py            deteksi pembicara + crop dinamis
  errors.py             pesan error ramah + log teknis
models/                 model deteksi wajah YuNet (232 KB)
static/                 UI (HTML/CSS/JS, tanpa build step)
  studio.css            layout Edit Studio (rail, stage, timeline, inspector)
  studio.js             logika studio: timeline, caption, overlay, autosave
tests/                  smoke test + test studio (unittest)
tools/
  screenshot_studio.py  screenshot Edit Studio via Chrome DevTools (docs/)
docs/                   screenshot untuk dokumentasi
data/                   job, audio, klip, preview (gitignored)
```

---

## Pengembangan

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tes mencakup validasi setting, pemetaan error, output SRT/VTT, mode poster
(hook saja tanpa caption), serta gaya caption per klip dan overlay v2
(animasi, kotak, id stabil, posisi `MarginV`/`\pos`). Tidak butuh ffmpeg, GPU,
atau jaringan.

CI berjalan otomatis di GitHub Actions (Windows + Python 3.12) untuk setiap
push dan pull request.

Screenshot dokumentasi dibuat otomatis, bukan hasil potong-tempel manual:

```bat
.venv\Scripts\python.exe tools\screenshot_studio.py --job job_xxxx --seek 2.4 --all --out docs
```

Skrip itu membuka Chrome headless lewat CDP, menunggu frame video benar-benar
siap, lalu menyimpan `docs/studio-teks.png` dan kawan-kawan pada 1440×1000.

---

## Keamanan dan Privasi

- Server hanya mendengarkan **`127.0.0.1`** — tidak bisa diakses dari LAN/HP.
- Request dengan `Host` asing atau `Origin` lintas situs ditolak.
- `/media` hanya melayani `jobs/` dan `assets/`; `settings.json` (berisi API key)
  dan `jobs.json` tidak bisa diunduh.
- API key LLM disimpan lokal di `data/settings.json` dan tidak pernah dikirim
  ke mana pun selain provider yang kamu isi sendiri.
- **Tanpa telemetry.** Tidak ada analytics, tracking, atau panggilan ke server
  ClipForge.
- Kalau fitur LLM diaktifkan, potongan transkrip dikirim ke provider LLM
  pilihanmu. Kalau tidak, semuanya tetap lokal.
- Semua error teknis ditulis ke `data/logs/error.log`; UI hanya menampilkan
  pesan yang bisa dibaca.

---

## Troubleshooting

<details>
<summary><b>ffmpeg tidak ditemukan</b></summary>

Install lalu buka terminal baru:

```bat
winget install Gyan.FFmpeg
ffmpeg -version
```
</details>

<details>
<summary><b>YouTube minta login / "confirm you're not a bot"</b></summary>

Ekspor cookies browser (format Netscape) ke `data/cookies.txt`, lalu ulangi.
Pastikan akun yang dipakai memang bisa membuka video tersebut.
</details>

<details>
<summary><b>Download model Whisper lambat / gagal</b></summary>

Ganti model ke `base` di Pengaturan, atau pasang `HF_TOKEN` (opsional) untuk
limit Hugging Face yang lebih longgar.
</details>

<details>
<summary><b>GPU tidak terpakai</b></summary>

Pakai `cpu` + `int8` (paling stabil). Untuk CUDA dibutuhkan driver NVIDIA,
CUDA, dan cuDNN 9 yang cocok.
</details>

<details>
<summary><b>Caption salah dengar / ada kata berulang</b></summary>

Transkrip lama mungkin terkena halusinasi Whisper. Buka proyek →
**Transkrip ulang**, lalu render lagi. Untuk satu-dua kata saja, pakai
**Edit** dan betulkan caption klip tersebut.
</details>

<details>
<summary><b>Video musik / tanpa ucapan → tidak ada klip</b></summary>

Kalau video tidak punya narasi (musik, montage, rekaman layar), transkripsi tidak
menemukan ucapan. Proyek tetap **Siap** — klik **Potong otomatis** untuk membagi
video jadi beberapa bagian, lalu render seperti biasa. ClipForge juga otomatis
menolak "halusinasi" Whisper (teks karangan) pada audio tanpa ucapan, jadi kamu
tidak akan mendapat caption asal-asalan.
</details>

<details>
<summary><b>Klip terasa salah potong</b></summary>

Ubah durasi min/maks lalu **Analisis ulang**, atau aktifkan LLM. Kamu juga bisa
**Edit** dan menggeser titik mulai/selesai klip.
</details>

<details>
<summary><b>Disk penuh / <code>data/</code> membengkak</b></summary>

**Pengaturan → Penyimpanan → Hapus cache**. Klip MP4 tetap aman; audio dan
section video sementara akan dibuat ulang saat render berikutnya.
</details>

<details>
<summary><b>yt-dlp tiba-tiba gagal mengunduh</b></summary>

Platform sering berubah. Perbarui:

```bat
.venv\Scripts\python.exe -m pip install -U yt-dlp
```
</details>

---

## Lisensi

Kode ClipForge dilisensikan di bawah **[MIT License](LICENSE)** — bebas
digunakan, dimodifikasi, dan didistribusikan, termasuk untuk keperluan komersial,
dengan tetap mencantumkan copyright notice.

Komponen pihak ketiga memiliki lisensinya masing-masing:

- **Font** Inter & Plus Jakarta Sans — SIL Open Font License 1.1
- **Model YuNet** — MIT (Shiqi Yu / OpenCV Zoo)
- **Dependensi Python** — MIT/BSD/Apache-2.0 (lihat `THIRD-PARTY-NOTICES.md`)
- **FFmpeg** tidak dibundel. Jika kamu mendistribusikan ulang ClipForge bersama
  build FFmpeg GPL, kewajiban GPLv3 berlaku.

Detail lengkap: [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md).

### Disclaimer konten

ClipForge hanya alat. Pengguna bertanggung jawab mematuhi Terms of Service
platform dan hak cipta atas video yang diproses. Jangan gunakan untuk
mengunduh/mendistribusikan konten yang bukan hakmu.

---

## Kontribusi

Kontribusi terbuka untuk siapa saja.

1. Fork repo ini.
2. Buat branch: `git checkout -b feat/nama-fitur`.
3. Commit perubahan yang jelas dan terfokus.
4. Jalankan tes: `python -m unittest discover -s tests -v`.
5. Buka Pull Request dengan deskripsi masalah + solusi.

Untuk perubahan besar, buka **Issue** dulu agar tidak terjadi duplikasi kerja.
Laporkan bug dengan menyertakan versi Python, OS, dan potongan
`data/logs/error.log` (hapus data sensitif).

---

## Roadmap

- [ ] Installer Windows (EXE/MSI) tanpa perlu Python manual
- [ ] Dukungan macOS & Linux
- [ ] Batch beberapa URL sekaligus
- [ ] Export preset CapCut / Premiere (XML/EDL)
- [ ] Template hook & caption tambahan
- [ ] Deteksi scene/emoji/B-roll otomatis
- [ ] Antrean render paralel + dukungan GPU yang lebih baik

---

## Kredit

Dibangun dengan:

- [OpenAI Whisper](https://github.com/openai/whisper) & [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp)
- [FFmpeg](https://ffmpeg.org/)
- [FastAPI](https://fastapi.tiangolo.com/) & [Uvicorn](https://www.uvicorn.org/)
- [YuNet / OpenCV Zoo](https://github.com/opencv/opencv_zoo)
- [Inter](https://github.com/rsms/inter) & [Plus Jakarta Sans](https://github.com/tokotype/PlusJakartaSans)

<p align="center"><sub>Dibuat untuk kreator Indonesia. Kalau tool ini berguna, bintang ⭐ di repo sangat membantu.</sub></p>
