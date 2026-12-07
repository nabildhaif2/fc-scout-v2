# FC Scout v2 — Football Player Analysis & Transfer Advisor

**Proyek UAS Introduction to Computer Programming, Cakrawala University**  
**Bahasa:** Python 3 | **Antarmuka:** Command Line Interface (CLI) | **Dataset:** Musim 2025/26

> **English summary:** A menu-based Python CLI app for exploring 2,000 players from Europe's top five leagues (2025/26 season), built on a merged Transfermarkt + EA SPORTS FC 26 dataset. Features: player search, head-to-head comparison, transfer recommendations with budget/age/attribute filters, and league/position summaries. Standard library only, hand-written insertion sort, 178 unit tests.
>
> **Video demo:** https://youtu.be/NB1tRZWQ-DE

## 1. Deskripsi proyek

FC Scout v2 adalah program berbasis menu terminal untuk mengeksplorasi informasi pemain sepak bola dari dataset gabungan **Transfermarkt** dan **EA SPORTS FC 26**. Program membantu pengguna mencari pemain, membandingkan atribut, menyaring kandidat berdasarkan anggaran, dan melihat statistik ringkas. Program ini merupakan **alat analisis edukatif**, bukan perangkat penilaian atau penentuan harga transfer resmi.

Proyek dipilih karena data sepak bola memiliki banyak contoh nyata untuk menerapkan konsep dasar pemrograman: pemrosesan CSV, pencarian teks, validasi input, pengelompokan data, perhitungan rata-rata dan skor, serta pengurutan menggunakan algoritma yang ditulis sendiri.

## 2. Sumber dan karakteristik dataset

Dataset final aplikasi adalah **`fc_scout_players.csv`**, satu file CSV dengan **2.000 baris pemain dan 24 kolom**. Setiap baris merepresentasikan satu pemain. Data disusun dari dua dataset yang tersedia di Kaggle:

| Sumber | Kaggle | Informasi yang digunakan | Lisensi tercantum di halaman dataset saat disusun |
|---|---|---|---|
| Transfermarkt Player Scores, oleh davidcariboo | https://www.kaggle.com/datasets/davidcariboo/player-scores | Identitas pemain, klub/liga yang tercatat, negara, dan estimasi nilai pasar | CC0: Public Domain |
| EA FC 26 Player Database, oleh flynn28 | https://www.kaggle.com/datasets/flynn28/eafc26-player-database | ID EA, usia, posisi utama, overall rating (OVR), serta enam atribut kemampuan | GPL-3.0 |

**Proses persiapan:** data dari kedua sumber dicocokkan secara konservatif berdasarkan identitas pemain, lalu dipilih menjadi 2.000 rekaman dengan informasi yang diperlukan lengkap. Dataset final **bukan ekspor mentah satu sumber**; ia adalah hasil penggabungan dan seleksi dua sumber. Kedua tautan dicantumkan untuk transparansi dan dapat ditelusuri kembali.

**Catatan lisensi:** lisensi di atas adalah label yang tercantum di halaman unggahan Kaggle, bukan jaminan bahwa pengunggah memegang seluruh hak atas konten pihak ketiga. Penggunaan dan distribusi ulang perlu mengikuti ketentuan sumber masing-masing. Data yang digunakan adalah profil pemain sepak bola profesional yang tersedia secara publik, bukan informasi pribadi individu nonpublik.

**Cakupan waktu:** informasi dimaksudkan untuk musim **2025/26**. Klub dan nilai pasar adalah informasi historis/snapshot dari sumber; jangan menafsirkannya sebagai kondisi klub atau harga terkini musim 2026/27. Nilai pasar merupakan **estimasi Transfermarkt**, bukan biaya transfer aktual. Posisi dan rating mengikuti data EA FC 26 yang dipakai dalam proyek.

### Distribusi dataset final

| Liga | Jumlah pemain |
|---|---:|
| Premier League | 450 |
| La Liga | 392 |
| Serie A | 421 |
| Bundesliga | 390 |
| Ligue 1 | 347 |
| **Total** | **2.000** |

Dalam dataset final terdapat **223 kiper**. Semua **24 kolom** pada 2.000 baris final terisi. Saat dijalankan pada dataset final, program memuat **2.000 pemain dan melewati 0 baris**.

## 3. Kolom yang digunakan dan diabaikan

Program memvalidasi **18 kolom wajib** melalui `REQUIRED_COLUMNS` pada `models.py` dan `check_columns()` pada `data_loader.py`.

| Kolom yang digunakan (18) | Kegunaan |
|---|---|
| `transfermarkt_id`, `ea_id` | Identitas sumber dan pengecekan duplikasi; **bukan** nomor yang diketik pengguna |
| `name` | Nama pemain dan pencarian |
| `league`, `club`, `nationality` | Informasi profil, filter, dan ringkasan |
| `age` | Umur serta filter umur maksimum |
| `position`, `position_group` | Posisi utama dan pengelompokan GK/DEF/MID/FWD |
| `market_value_eur` | Estimasi nilai pasar dalam **euro penuh**, filter anggaran |
| `ovr` | Overall rating, pengurutan, dan komponen skor rekomendasi |
| `pac`, `sho`, `pas`, `dri`, `def`, `phy` | Enam angka kemampuan dalam urutan tetap |
| `stat_labels` | Penanda arti enam angka: pemain lapangan berbeda dari kiper |

Enam kolom **tidak dipakai oleh fitur aplikasi**: `ea_name`, `match_type`, `league_code`, `alt_positions`, `tm_position`, dan `season`. Kolom-kolom ini tetap disimpan dalam CSV sebagai informasi asal, pencocokan, atau audit. Musim ditampilkan menggunakan konstanta `SEASON_LABEL` di kode.

**Penanganan sel kosong atau rusak:** pada tahap penyiapan, rekaman dipilih agar seluruh kolom final terisi. Saat program berjalan, `load_players()` tetap memeriksa kolom wajib, data numerik, rentang nilai, konsistensi posisi, serta keunikan kedua ID. Baris yang kosong/tidak valid/duplikat **dilewati dan dihitung**, tanpa menghentikan seluruh pembacaan file. File tidak ditemukan, header wajib hilang, file kosong, atau berkas bukan UTF-8 menimbulkan pesan kesalahan. CSV UTF-8 dengan BOM juga didukung.

**Perbedaan atribut kiper:** enam kolom angka yang sama dipakai dalam format CSV, tetapi saat `position = GK`, label yang ditampilkan adalah **DIV, HAN, KIC, REF, SPD, POS**. Untuk pemain lapangan, labelnya **PAC, SHO, PAS, DRI, DEF, PHY**. Karena arti atributnya berbeda, atribut kiper dan pemain lapangan tidak dinilai saling unggul secara langsung.

## 4. Kebutuhan sistem dan cara menjalankan

- Python **3** terpasang dan tersedia melalui perintah `python`.
- Tidak membutuhkan `pip install`, pandas, numpy, internet, maupun database.
- Jalankan perintah dari folder proyek yang memuat file `.py` dan `fc_scout_players.csv`.

**Clone repositori:**

```bash
git clone https://github.com/<username>/fc-scout-v2.git
cd fc-scout-v2
```

**Di Windows PowerShell:**

```powershell
python main.py
```

**Di terminal macOS/Linux**, masuk ke folder proyek lalu jalankan:

```bash
python3 main.py
```

Menu yang muncul:

```text
1. Cari Pemain
2. Bandingkan Dua Pemain
3. Rekomendasi Transfer
4. Ringkasan Statistik
0. Keluar
```

Pilih angka menu dan ikuti instruksi terminal. Input yang tidak valid akan diminta ulang. Program terus kembali ke menu sampai pengguna memilih `0`.

**Menjalankan unit test** (dari folder proyek yang sama):

```powershell
python -m unittest
```

Untuk hasil yang lebih rinci:

```powershell
python -m unittest -v
```

Pengujian versi yang didokumentasikan di sini: **178 test lulus, 0 gagal dan 0 error**. Pengujian mencakup input normal, batas nilai, input tidak valid, proses pemuatan CSV, aturan rekomendasi, dan simulasi menu. Jumlah pengujian dapat berubah bila file test diedit kemudian.

## 5. Fitur aplikasi

### 5.1 Cari pemain

Cari berdasarkan **nama, klub, negara, posisi utama, atau liga**. Pencarian teks mengabaikan perbedaan huruf besar/kecil, aksen, tanda hubung, dan spasi berlebih. Hasil diurutkan berdasarkan OVR tertinggi; jika OVR sama, nilai pasar tertinggi ditampilkan lebih dahulu. Maksimal 10 hasil pertama ditampilkan untuk menjaga tabel tetap mudah dibaca.

### 5.2 Bandingkan dua pemain

Pilih dua pemain melalui nomor tampilan (`No.`) atau cari namanya terlebih dahulu. Program menampilkan profil, OVR, enam atribut kemampuan, rata-rata atribut, nilai pasar, dan indikator nilai pasar per poin OVR. Penghitungan keunggulan menggunakan **OVR dan enam atribut** (maksimal 7 aspek) bila jenis kartu sama. Saat membandingkan kiper dengan pemain lapangan, **hanya OVR** yang dihitung sebagai keunggulan; atribut lainnya ditampilkan sebagai informasi dengan keterangan tidak dibandingkan.

### 5.3 Rekomendasi transfer

Masukkan **posisi**, **budget maksimal dalam juta euro**, **OVR minimum**, **batas usia opsional**, **atribut prioritas opsional**, dan jumlah rekomendasi (1–50). Program mengonversi budget menjadi euro penuh sebelum memfilter pemain.

Aturan skor internal yang dipakai aplikasi:

- Tanpa prioritas: **skor = OVR**.
- Dengan satu atribut prioritas: **skor = 0,6 × OVR + 0,4 × nilai atribut prioritas**.

Hasil diurutkan berdasarkan skor tertinggi menggunakan **insertion sort** yang ditulis manual pada `analysis.py`. Bila skor sama, nilai pasar **lebih murah** diprioritaskan. Skor tersebut adalah formula proyek untuk latihan pemrograman, **bukan rating resmi EA atau penilaian transfer profesional**.

Contoh: mencari `ST` dengan budget `100` berarti maksimal **EUR 100.000.000**, bukan EUR 100.

### 5.4 Ringkasan statistik

Program merangkum data menurut **liga**, **grup posisi**, atau **grup posisi dalam liga tertentu**. Statistik meliputi jumlah pemain, rata-rata usia, rata-rata OVR, rata-rata nilai pasar, dan pemain terbaik berdasarkan OVR. Rata-rata enam atribut hanya dihitung untuk kelompok posisi dengan jenis kartu kompatibel; ringkasan satu liga tidak mencampur rata-rata atribut kiper dengan pemain lapangan.

## 6. Struktur dan tanggung jawab file

```text
fc-scout-v2/
├── main.py                  # Menu, input, output, dan penanganan error
├── models.py                # Konstanta, class Player, class PlayerCollection
├── text_utils.py            # Normalisasi teks, angka, dan format nilai pasar
├── data_loader.py           # Pembacaan dan validasi CSV
├── analysis.py              # Pencarian, perbandingan, rekomendasi, statistik
├── test_project.py          # Unit test
├── fc_scout_players.csv     # Dataset final 2.000 pemain
├── scripts/
│   └── prepare_integrated_dataset.py  # Skrip penyusun dataset (opsional)
├── .gitignore
└── README.md                # Dokumentasi ini
```

**Catatan:** `scripts/prepare_integrated_dataset.py` merupakan skrip persiapan data yang terpisah dari program utama. Program dan unit test **tidak memerlukan** skrip itu maupun CSV sumber besar untuk dijalankan. Untuk menjalankannya ulang, unduh `players.csv` dan `EAFC26-Men.csv` dari kedua tautan Kaggle di atas, letakkan di satu folder bersama skrip, lalu jalankan `python prepare_integrated_dataset.py` dari folder tersebut. Kedua file sumber itu sengaja tidak disertakan di repositori (lihat `.gitignore`).

## 7. Penerapan konsep Introduction to Computer Programming

| Konsep | File | Fungsi / bagian kode | Penerapan nyata |
|---|---|---|---|
| Variables & data types | `models.py` | `Player.__init__()`, `CSV_FILE`, `SEASON_LABEL` | Menyimpan nama (`str`), umur (`int`), nilai pasar (`int`), daftar atribut (`list`), dan konstanta |
| Input & output | `main.py` | `ask_int()`, `ask_budget_euro()`, `format_player_row()` | `input()`, validasi berulang, `print()`, dan f-string untuk tabel rata |
| Operators | `models.py` | `Player.recommendation_score()`, `Player.value_per_ovr()` | Perhitungan dua nilai turunan (skor dan nilai per OVR), perbandingan, serta kombinasi kondisi |
| Conditional statements | `main.py` | `run_menu()`, `ask_int()` | `if`, `elif`, `else` mengatur pilihan menu dan validasi |
| Loop statements | `main.py`, `data_loader.py` | `run_menu()`, `load_players()` | `while` menjaga menu berulang; `for` memproses baris CSV |
| Functions | `analysis.py` | `search_players()`, `recommend_players()` | Fungsi dengan parameter dan nilai balik |
| Lists | `analysis.py` | `sort_players()`, `search_players()` | Menampung hasil, membuat list baru, melakukan insertion sort dan slicing |
| String manipulation | `text_utils.py` | `clean_text()`, `remove_accents()` | `lower()`, `split()`, `replace()`, normalisasi aksen dan spasi |
| OOP (bonus) | `models.py` | `Player`, `PlayerCollection` | Class dengan `__init__()` dan `__str__()`, serta koleksi yang menyimpan banyak Player |
| Unit tests | `test_project.py` | `TestPlayer`, `TestDataLoader`, `TestAnalysis`, `TestMainHelpers`, dll. | Pengujian unit memakai `unittest`, termasuk kasus normal, batas, dan salah input |

### Algoritma pengurutan

Fungsi `sort_players()` dalam `analysis.py` mengimplementasikan **insertion sort** melalui perulangan dan pergeseran elemen list, tanpa memanggil `sorted()` maupun `.sort()`. Fungsi `is_better()` menentukan apakah seorang pemain perlu ditempatkan lebih depan menurut OVR atau skor rekomendasi. Keduanya layak diperlihatkan dalam video penjelasan algoritma.

## 8. Batasan yang diketahui

1. Dataset adalah **snapshot historis 2025/26**, bukan informasi transfer, klub, atau nilai pasar yang selalu diperbarui.
2. Nilai pasar tidak sama dengan biaya transfer yang akhirnya disepakati klub. Prediksi transfer dan riwayat transfer **tidak** dihitung.
3. Posisi pemain mengikuti **posisi utama EA**; posisi alternatif dari CSV tidak digunakan. Posisi `LM` dan `RM` dikelompokkan dalam **MID**, sehingga pemain sayap tertentu tidak muncul ketika pengguna mencari grup `FWD`. Pengguna dapat mencari kode `LM` atau `RM` secara langsung.
4. Tidak semua pemain terkenal berada dalam pilihan 2.000 data. Sebagai contoh, **Vinícius Júnior tidak termasuk** dalam CSV final akibat kebijakan pencocokan identitas yang konservatif.
5. Rekomendasi hanya memakai OVR, atribut prioritas, batas usia, posisi utama, dan estimasi nilai pasar. Program tidak memperhitungkan taktik tim, gaji, kontrak, cedera, atau kebutuhan aktual klub.
6. Hasil pencarian biasa hanya menampilkan **10 pemain pertama**; nama atau filter lebih spesifik diperlukan untuk melihat kandidat lainnya.
7. Aplikasi berbasis **terminal**, bukan GUI/web. Format tabel dirancang untuk terminal yang cukup lebar.
8. Baris yang tidak valid dilewati; program tidak melakukan perbaikan otomatis terhadap data sumber.

## 9. Video penjelasan

**Tautan video:** https://youtu.be/NB1tRZWQ-DE

Video memperlihatkan empat fitur, contoh validasi input salah, serta penjelasan penerapan delapan konsep Python dan OOP dengan merujuk file/fungsi yang tercantum pada tabel di atas.

