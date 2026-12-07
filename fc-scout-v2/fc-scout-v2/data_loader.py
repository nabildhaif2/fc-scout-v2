"""
data_loader.py
--------------
Membaca fc_scout_players.csv dan mengubah setiap baris menjadi objek Player.

- check_columns() : mencari kolom wajib yang tidak ada di header
- parse_row()     : mengubah satu baris menjadi Player, atau None jika rusak
- load_players()  : membaca seluruh file, melewati dan menghitung baris rusak
                    serta baris dengan ID sumber ganda

Kolom audit tambahan di CSV (ea_name, match_type, alt_positions, dll.)
diabaikan; file CSV tidak pernah diubah.

Kesalahan fatal (file tidak ada, file kosong, kolom wajib hilang,
file bukan UTF-8) dilempar sebagai error dengan pesan yang jelas,
lalu ditangani oleh main.py.
"""

import csv
import os

from models import (COL_AGE, COL_CLUB, COL_EA_ID, COL_GROUP, COL_LEAGUE,
                    COL_NAME, COL_NATIONALITY, COL_OVR, COL_POSITION,
                    COL_STAT_LABELS, COL_TM_ID, COL_VALUE, GK_LABELS,
                    LEAGUE_NAMES, MAX_AGE, MAX_RATING, MIN_AGE, MIN_RATING,
                    OUTFIELD_LABELS, POSITION_GROUPS, REQUIRED_COLUMNS,
                    STAT_COLUMNS, Player)
from text_utils import to_int

OUTFIELD_LABEL_TEXT = "|".join(OUTFIELD_LABELS)   # "PAC|SHO|PAS|DRI|DEF|PHY"
GK_LABEL_TEXT = "|".join(GK_LABELS)               # "DIV|HAN|KIC|REF|SPD|POS"


def check_columns(header):
    """
    Mengembalikan list nama kolom wajib yang TIDAK ada di header.
    List kosong berarti semua kolom wajib lengkap.
    """
    missing = []
    for column in REQUIRED_COLUMNS:
        if header is None or column not in header:
            missing.append(column)
    return missing


def is_in_range(number, minimum, maximum):
    """True jika number berada di antara minimum dan maximum (termasuk batasnya)."""
    return number >= minimum and number <= maximum


def parse_row(row, number):
    """
    Mengubah satu baris CSV (dict) menjadi objek Player dengan nomor tampilan 'number'.
    Mengembalikan None jika baris tidak valid, yaitu jika:
    - jumlah kolom tidak sesuai atau ada sel wajib yang kosong
    - ID sumber, usia, OVR, atribut, atau nilai pasar bukan bilangan bulat
    - ID sumber <= 0 atau nilai pasar <= 0
    - usia, OVR, atau atribut di luar batas wajar
    - liga atau posisi tidak dikenal
    - grup posisi atau label atribut tidak sesuai dengan posisi
    """
    # csv.DictReader menaruh kolom berlebih pada key None
    if None in row:
        return None

    # Ambil dan bersihkan semua sel wajib; tolak jika ada yang kosong
    values = {}
    for column in REQUIRED_COLUMNS:
        cell = row.get(column)
        if cell is None:          # baris terlalu pendek
            return None
        cell = cell.strip()
        if cell == "":
            return None
        values[column] = cell

    # --- angka ---
    transfermarkt_id = to_int(values[COL_TM_ID])
    ea_id = to_int(values[COL_EA_ID])
    age = to_int(values[COL_AGE])
    value = to_int(values[COL_VALUE])        # euro, harus bilangan bulat
    ovr = to_int(values[COL_OVR])
    if transfermarkt_id is None or ea_id is None or age is None:
        return None
    if value is None or ovr is None:
        return None
    if transfermarkt_id <= 0 or ea_id <= 0 or value <= 0:
        return None
    if not is_in_range(age, MIN_AGE, MAX_AGE):
        return None
    if not is_in_range(ovr, MIN_RATING, MAX_RATING):
        return None

    stats = []
    for column in STAT_COLUMNS:
        stat = to_int(values[column])
        if stat is None or not is_in_range(stat, MIN_RATING, MAX_RATING):
            return None
        stats.append(stat)

    # --- liga dan posisi ---
    if values[COL_LEAGUE] not in LEAGUE_NAMES:
        return None
    position = values[COL_POSITION].upper()
    if position not in POSITION_GROUPS:
        return None
    group = POSITION_GROUPS[position]
    if values[COL_GROUP].upper() != group:
        return None

    # --- label atribut harus sesuai jenis kartu ---
    if group == "GK":
        expected_labels = GK_LABEL_TEXT
    else:
        expected_labels = OUTFIELD_LABEL_TEXT
    if values[COL_STAT_LABELS].upper() != expected_labels:
        return None

    return Player(number, transfermarkt_id, ea_id, values[COL_NAME],
                  values[COL_LEAGUE], values[COL_CLUB], values[COL_NATIONALITY],
                  age, position, value, ovr, stats)


def load_players(file_path):
    """
    Membaca file CSV dan mengembalikan (list Player, jumlah baris dilewati).
    Nomor tampilan 1, 2, 3, ... diberikan berurutan hanya kepada pemain valid.
    Baris dengan transfermarkt_id atau ea_id yang sudah muncul ikut dilewati.

    Melempar:
    - FileNotFoundError jika file tidak ada
    - ValueError jika file kosong, kolom wajib hilang, atau bukan UTF-8
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(
            f"File '{file_path}' tidak ditemukan. "
            "Pastikan file CSV berada di folder yang sama dengan main.py.")

    players = []
    skipped = 0
    next_number = 1
    seen_tm_ids = set()
    seen_ea_ids = set()

    # 'utf-8-sig' membaca UTF-8 biasa maupun UTF-8 dengan BOM
    # (BOM sering ditambahkan Excel saat menyimpan CSV di Windows)
    with open(file_path, "r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        try:
            header = reader.fieldnames
            if header is None:
                raise ValueError(f"File '{file_path}' kosong (tidak ada header).")

            missing = check_columns(header)
            if len(missing) > 0:
                raise ValueError("Kolom wajib tidak ditemukan: " + ", ".join(missing))

            for row in reader:
                player = parse_row(row, next_number)
                if player is None:
                    skipped = skipped + 1
                elif player.transfermarkt_id in seen_tm_ids or player.ea_id in seen_ea_ids:
                    skipped = skipped + 1          # ID sumber ganda: baris pertama dipakai
                else:
                    seen_tm_ids.add(player.transfermarkt_id)
                    seen_ea_ids.add(player.ea_id)
                    players.append(player)
                    next_number = next_number + 1
        except UnicodeDecodeError:
            raise ValueError(f"File '{file_path}' tidak bisa dibaca sebagai teks UTF-8.")

    return players, skipped
