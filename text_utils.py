"""
text_utils.py
-------------
Fungsi bantu untuk teks dan angka:
- remove_accents     : "Mbappé" -> "Mbappe"
- clean_text         : menyiapkan teks agar pencarian tidak peduli
                       huruf besar, aksen, tanda hubung, dan spasi berlebih
- normalize_position : " st " -> "ST", "fwd" -> "FWD", "xyz" -> None
                       (kode posisi EA FC 26 dan grup dari models.py)
- is_position_group  : True jika kode adalah grup (GK/DEF/MID/FWD)
- to_int / to_float  : mengubah input menjadi angka, None jika tidak valid
- shorten            : memotong teks panjang agar kolom tabel tetap rata
- format_euro        : 15000000 -> "EUR 15.000.000"
"""

import unicodedata

from models import GROUP_NAMES, POSITION_GROUPS

# Huruf khusus yang tidak bisa dipecah otomatis oleh unicodedata.
# Daftar ini mencakup semua huruf seperti itu yang muncul di dataset.
SPECIAL_LETTERS = {
    "ø": "o", "Ø": "O",
    "æ": "ae", "Æ": "AE",
    "ß": "ss",
    "ł": "l", "Ł": "L",
    "đ": "d", "Đ": "D",
    "ð": "d",
    "ı": "i",
}

INVALID_EURO_TEXT = "EUR -"    # ditampilkan jika nilai tidak bisa diformat


def remove_accents(text):
    """Menghapus tanda aksen. Contoh: 'Álvarez' -> 'Alvarez', 'Ødegaard' -> 'Odegaard'."""
    # NFKD memecah 'é' menjadi 'e' + tanda aksen terpisah
    decomposed = unicodedata.normalize("NFKD", text)
    result = ""
    for char in decomposed:
        if unicodedata.combining(char):
            continue                      # lewati tanda aksennya saja
        if char in SPECIAL_LETTERS:
            result = result + SPECIAL_LETTERS[char]
        else:
            result = result + char
    return result


def clean_text(text):
    """
    Membersihkan teks untuk perbandingan.
    Contoh: '  Kylian MBAPPÉ ' -> 'kylian mbappe'
            'Jean-Philippe'    -> 'jean philippe'
    """
    if text is None:
        return ""
    text = remove_accents(text)
    text = text.lower()
    text = text.replace("-", " ")
    words = text.split()          # split() tanpa argumen membuang semua spasi berlebih
    return " ".join(words)


def normalize_position(text):
    """
    Mengubah input posisi menjadi kode baku.
    Menerima kode EA FC 26 (ST, CB, GK, ...) dan grup (FWD, DEF, MID, GK).
    Mengembalikan None jika tidak dikenal.
    """
    if text is None:
        return None
    code = text.strip().upper()
    if code in POSITION_GROUPS or code in GROUP_NAMES:
        return code
    return None


def is_position_group(code):
    """True jika code adalah nama grup (GK, DEF, MID, FWD)."""
    return code in GROUP_NAMES


def prepare_number_text(value):
    """
    Menyiapkan input untuk diubah menjadi angka.
    Mengembalikan teks yang sudah di-strip, atau None jika jelas tidak valid.
    """
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()     # angka (25, 2.5) juga diterima
    if text == "" or "_" in text:  # Python menerima '1_000'; kita tolak agar konsisten
        return None
    if not text.isascii():         # tolak digit non-ASCII seperti '٣' atau '２５'
        return None
    return text


def to_int(value):
    """Mengubah input menjadi int. Mengembalikan None jika bukan bilangan bulat."""
    text = prepare_number_text(value)
    if text is None:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def to_float(value):
    """
    Mengubah input menjadi float. Koma diterima sebagai tanda desimal ('1,5' -> 1.5).
    Mengembalikan None jika gagal, termasuk untuk 'nan' dan 'inf'.
    """
    text = prepare_number_text(value)
    if text is None:
        return None
    text = text.replace(",", ".")
    try:
        number = float(text)
    except ValueError:
        return None
    # 'nan' tidak sama dengan dirinya sendiri; 'inf' bukan angka yang masuk akal
    if number != number or number == float("inf") or number == float("-inf"):
        return None
    return number


def shorten(text, width):
    """
    Memotong teks agar panjangnya paling banyak 'width' karakter.
    Contoh: shorten('Roberto Firmino Barbosa', 15) -> 'Roberto Firm...'
    """
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width <= 3:
        return text[:width]
    return text[:width - 3] + "..."


def format_euro(value):
    """
    Menampilkan nilai euro dengan titik sebagai pemisah ribuan.
    Contoh: 15000000 -> 'EUR 15.000.000', 50000 -> 'EUR 50.000'.
    Desimal dibulatkan ke euro terdekat. Input tidak valid -> 'EUR -'.
    """
    if value is None or isinstance(value, bool):
        return INVALID_EURO_TEXT
    if not isinstance(value, (int, float)):
        return INVALID_EURO_TEXT
    if value != value or value == float("inf") or value == float("-inf"):
        return INVALID_EURO_TEXT
    whole = int(round(value))
    text = f"{abs(whole):,}".replace(",", ".")   # 15,000,000 -> 15.000.000
    if whole < 0:
        return "EUR -" + text
    return "EUR " + text
