"""
main.py
-------
Titik masuk aplikasi FC Scout v2 - Football Player Analysis & Transfer Advisor.
Jalankan dengan:  python main.py

Data: fc_scout_players.csv, musim 2025/26
      (klub dan nilai pasar dari Transfermarkt, OVR dan atribut dari EA SPORTS FC 26).

Tugas file ini:
- memuat dataset dan menangani error fatal
- menampilkan menu utama dalam loop while
- meminta dan memvalidasi semua input pengguna
- mencetak hasil dalam tabel yang rata

Semua perhitungan dikerjakan oleh analysis.py; file ini hanya
berbicara dengan pengguna (input dan output).

Nomor pemain yang diketik pengguna adalah player.number (1-2000),
BUKAN ID Transfermarkt atau ID EA.
"""

import os

from analysis import (compare_players, count_advantages, recommend_players,
                      search_players, summarize_by_group, summarize_by_league,
                      summarize_groups_in_league)
from data_loader import load_players
from models import (CSV_FILE, GK_LABELS, GROUP_NAMES, LEAGUE_NAMES,
                    MAX_AGE, MAX_BUDGET, MAX_DISPLAY, MAX_RATING, MAX_TOP_N,
                    MIN_AGE, MIN_BUDGET, MIN_RATING, OUTFIELD_LABELS,
                    POSITION_GROUPS, SEASON_LABEL, VALUE_NOTE,
                    PlayerCollection, million_to_euro)
from text_utils import (format_euro, normalize_position, shorten, to_float,
                        to_int)

APP_TITLE = "FC SCOUT v2 - Football Player Analysis & Transfer Advisor"
LINE_WIDTH = 110
SEARCH_RESULT_LIMIT = 10     # hasil pencarian yang ditampilkan
DEFAULT_TOP_N = 10           # jumlah rekomendasi jika input dikosongkan
SEARCH_OPTIONS = ["nama", "klub", "negara", "posisi", "liga"]
SEASON_NOTE = (f"Data musim {SEASON_LABEL}: klub adalah klub yang tercatat pada musim "
               f"{SEASON_LABEL}, bukan kondisi musim 2026/27.")
NOT_COMPARED_HINT = ("Kiper dan pemain lapangan: atribut tidak dibandingkan, "
                     "hanya OVR yang dihitung.")


# ---------------------------------------------------------------
# Tampilan umum
# ---------------------------------------------------------------
def print_line(char="-"):
    print(char * LINE_WIDTH)


def print_title(title):
    print()
    print_line("=")
    print(title)
    print_line("=")


def print_note(text):
    """
    Mencetak catatan. Jika lebih panjang dari LINE_WIDTH, dipecah per kalimat
    agar tidak terlipat di terminal.
    """
    if len(text) <= LINE_WIDTH:
        print(text)
        return
    sentences = text.split(". ")
    for index in range(len(sentences)):
        sentence = sentences[index].strip()
        if index < len(sentences) - 1:
            sentence = sentence + "."
        print(sentence)


def pause():
    input("\nTekan Enter untuk kembali ke menu utama...")


def show_menu():
    print_title(APP_TITLE)
    print("1. Cari Pemain")
    print("2. Bandingkan Dua Pemain")
    print("3. Rekomendasi Transfer")
    print("4. Ringkasan Statistik")
    print("0. Keluar")
    print_line()


def position_help():
    """Teks bantuan berisi semua kode dan grup posisi yang valid."""
    codes = []
    for code in POSITION_GROUPS:
        codes.append(code)
    return "Kode: " + ", ".join(codes) + "\nGrup: " + ", ".join(GROUP_NAMES)


# ---------------------------------------------------------------
# Fungsi input dengan validasi (selalu mengulang sampai benar)
# ---------------------------------------------------------------
def ask_text(prompt):
    """Meminta teks yang tidak kosong."""
    while True:
        text = input(prompt).strip()
        if text == "":
            print("  Input tidak boleh kosong. Silakan coba lagi.")
        else:
            return text


def ask_choice(prompt, valid_choices):
    """Meminta salah satu pilihan dari list valid_choices (berupa teks)."""
    while True:
        choice = input(prompt).strip()
        if choice in valid_choices:
            return choice
        print("  Pilihan tidak tersedia. Pilih salah satu dari: " + ", ".join(valid_choices))


def ask_int(prompt, minimum, maximum, allow_empty=False):
    """
    Meminta bilangan bulat antara minimum dan maximum.
    Jika allow_empty=True, input kosong mengembalikan None.
    """
    while True:
        text = input(prompt).strip()
        number = to_int(text)
        if text == "" and allow_empty:
            return None
        elif text == "":
            print("  Input tidak boleh kosong.")
        elif number is None:
            print("  Harap masukkan angka bulat, contoh: 25.")
        elif number < minimum or number > maximum:
            print(f"  Masukkan angka antara {minimum} dan {maximum}.")
        else:
            return number


def ask_float(prompt, minimum, maximum):
    """Meminta angka desimal antara minimum dan maximum (koma atau titik boleh)."""
    while True:
        text = input(prompt).strip()
        number = to_float(text)
        if text == "":
            print("  Input tidak boleh kosong.")
        elif number is None:
            print("  Harap masukkan angka, contoh: 15 atau 2,5.")
        elif number < minimum or number > maximum:
            print(f"  Masukkan angka antara {minimum:g} dan {maximum:g}.")
        else:
            return number


def ask_position(prompt):
    """Meminta kode posisi EA (ST, CB, ...) atau grup (FWD, DEF, ...)."""
    while True:
        code = normalize_position(input(prompt))
        if code is not None:
            return code
        print("  Posisi tidak dikenal.")
        print("  " + position_help().replace("\n", "\n  "))


def ask_budget_euro():
    """
    Meminta budget dalam JUTA euro, lalu mengubahnya menjadi EURO.
    Contoh: input 2,5 -> 2.500.000 euro.
    """
    millions = ask_float(f"Budget maksimal dalam juta euro ({MIN_BUDGET}-{MAX_BUDGET:.0f}, "
                         "contoh 15 atau 2,5): ", MIN_BUDGET, MAX_BUDGET)
    budget_eur = million_to_euro(millions)
    print(f"  Budget: {format_euro(budget_eur)}")
    return budget_eur


def ask_league():
    """Meminta liga dari daftar bernomor. Mengembalikan nama liga."""
    choices = []
    for index in range(len(LEAGUE_NAMES)):
        print(f"{index + 1}. {LEAGUE_NAMES[index]}")
        choices.append(str(index + 1))
    choice = ask_choice(f"Pilih liga (1-{len(LEAGUE_NAMES)}): ", choices)
    return LEAGUE_NAMES[int(choice) - 1]


def priority_labels_for(position):
    """Label atribut yang cocok dengan posisi: DIV..POS untuk GK, PAC..PHY lainnya."""
    if position == "GK":
        return GK_LABELS[:]
    return OUTFIELD_LABELS[:]


def ask_priority(labels):
    """
    Meminta atribut prioritas.
    Mengembalikan None (tanpa prioritas) atau indeks 0-5.
    """
    print("Atribut prioritas:")
    print("0. Tanpa prioritas (skor = OVR)")
    choices = ["0"]
    for index in range(len(labels)):
        print(f"{index + 1}. {labels[index]}")
        choices.append(str(index + 1))
    choice = ask_choice(f"Pilih prioritas (0-{len(labels)}): ", choices)
    if choice == "0":
        return None
    return int(choice) - 1


# ---------------------------------------------------------------
# Tabel hasil
# ---------------------------------------------------------------
def format_player_header():
    return (f"{'No.':>5}  {'Nama':<24} {'Pos':<4} {'Usia':>4}  {'Klub':<22} "
            f"{'Liga':<14} {'OVR':>3} {'Nilai Pasar':>16}")


def format_player_row(player):
    return (f"{player.number:>5}  {shorten(player.name, 24):<24} {player.position:<4} "
            f"{player.age:>4}  {shorten(player.club, 22):<22} "
            f"{shorten(player.league, 14):<14} {player.ovr:>3} "
            f"{format_euro(player.value):>16}")


def print_player_table(players, limit):
    """Mencetak maksimal 'limit' pemain pertama dalam tabel rata."""
    print(format_player_header())
    print_line()
    for player in players[:limit]:                 # slicing: N teratas
        print(format_player_row(player))


def format_recommendation_header(priority_label):
    return (f"{'Rk':>3} {'No.':>5}  {'Nama':<24} {'Pos':<4} {'Usia':>4}  {'Klub':<22} "
            f"{'OVR':>3} {priority_label:>4} {'Skor':>5} {'Nilai Pasar':>16}")


def format_recommendation_row(rank, player, priority_index):
    if priority_index is None:
        priority_text = "-"
    else:
        priority_text = str(player.stat_by_index(priority_index))
    return (f"{rank:>3} {player.number:>5}  {shorten(player.name, 24):<24} "
            f"{player.position:<4} {player.age:>4}  {shorten(player.club, 22):<22} "
            f"{player.ovr:>3} {priority_text:>4} "
            f"{player.recommendation_score(priority_index):>5.1f} "
            f"{format_euro(player.value):>16}")


def print_recommendation_table(players, priority_index, priority_label):
    print(format_recommendation_header(priority_label))
    print_line()
    for index in range(len(players)):
        print(format_recommendation_row(index + 1, players[index], priority_index))


def format_compare_row(label, text_a, text_b, note):
    return f"{label:<18} {shorten(text_a, 21):<21} {shorten(text_b, 21):<21} {note}"


def print_compare_table(rows):
    print(format_compare_row("Atribut", "Pemain A", "Pemain B", "Keterangan"))
    print_line()
    for row in rows:
        print(format_compare_row(row["label"], row["a"], row["b"], row["note"]))


def format_summary_header(key_title):
    return (f"{key_title:<15} {'Jumlah':>6} {'Usia':>5} {'OVR':>5} "
            f"{'Rata Nilai Pasar':>17}  Pemain Terbaik (OVR)")


def format_summary_row(row):
    best = row["best_player"]
    if best is None:
        best_text = "-"
    else:
        best_text = shorten(best.name, 30) + f" ({best.ovr})"
    return (f"{shorten(row['key'], 15):<15} {row['count']:>6} {row['avg_age']:>5.1f} "
            f"{row['avg_ovr']:>5.1f} {format_euro(row['avg_value']):>17}  {best_text}")


def format_stat_average_row(row):
    """Rata-rata atribut berlabel, contoh: 'GK    DIV 72.1  HAN 70.3 ...'."""
    if row["stat_averages"] is None:
        return f"{row['key']:<5} -"
    parts = []
    for index in range(len(row["stat_labels"])):
        parts.append(f"{row['stat_labels'][index]} {row['stat_averages'][index]:5.1f}")
    return f"{row['key']:<5} " + "  ".join(parts)


def print_summary_table(summary, key_title, show_stats):
    print(format_summary_header(key_title))
    print_line()
    total = 0
    for row in summary:
        print(format_summary_row(row))
        total = total + row["count"]
    print_line()
    print(f"{'Total':<15} {total:>6}")
    if show_stats:
        print()
        print("Rata-rata atribut per grup (label kiper berbeda):")
        for row in summary:
            print("  " + format_stat_average_row(row))


# ---------------------------------------------------------------
# Fitur 1: Cari Pemain
# ---------------------------------------------------------------
def handle_search(collection):
    print_title("CARI PEMAIN")
    print("Cari berdasarkan:")
    print("1. Nama")
    print("2. Klub")
    print("3. Negara")
    print("4. Posisi")
    print("5. Liga")
    choice = ask_choice("Pilihan (1-5): ", ["1", "2", "3", "4", "5"])
    field = SEARCH_OPTIONS[int(choice) - 1]

    if field == "posisi":
        print(position_help())
        keyword = ask_position("Masukkan posisi: ")
    elif field == "liga":
        keyword = ask_league()
    else:
        keyword = ask_text(f"Masukkan kata kunci {field}: ")

    results = search_players(collection.get_all(), field, keyword)
    print()
    if len(results) == 0:
        print(f"Tidak ditemukan pemain dengan {field} '{keyword}'.")
        print("Tips: coba kata kunci yang lebih pendek, misalnya sebagian nama saja.")
        return

    print(f"Ditemukan {len(results)} pemain (diurutkan dari OVR tertinggi).")
    print_player_table(results, SEARCH_RESULT_LIMIT)
    if len(results) > SEARCH_RESULT_LIMIT:
        print(f"... hanya {SEARCH_RESULT_LIMIT} teratas yang ditampilkan. "
              "Persempit kata kunci untuk melihat pemain lain.")
    print_line()
    print(VALUE_NOTE)


# ---------------------------------------------------------------
# Fitur 2: Bandingkan Dua Pemain
# ---------------------------------------------------------------
def pick_player(collection, label):
    """
    Meminta pengguna memilih satu pemain.
    - Angka : dianggap nomor tampilan (No.) 1-2000.
    - Teks  : dianggap nama; daftar kandidat beserta No. ditampilkan.
    - 0     : batal (mengembalikan None).
    """
    while True:
        text = input(f"Pemain {label} - masukkan No., atau ketik nama untuk mencari "
                     "(0 = batal): ").strip()
        number = to_int(text)
        if text == "":
            print("  Input tidak boleh kosong.")
        elif number == 0:
            return None
        elif number is not None:
            player = collection.find_by_number(number)
            if player is None:
                print(f"  No. {number} tidak ditemukan. No. yang valid: 1 sampai "
                      f"{collection.count()} (bukan ID Transfermarkt/EA).")
            else:
                print(f"  Dipilih: {player}")
                return player
        else:
            candidates = search_players(collection.get_all(), "nama", text)
            if len(candidates) == 0:
                print(f"  Tidak ada pemain dengan nama '{text}'.")
            else:
                print()
                print_player_table(candidates, MAX_DISPLAY)
                if len(candidates) > MAX_DISPLAY:
                    print(f"  ... {len(candidates)} pemain cocok. Ketik nama yang lebih spesifik.")
                print("  Lihat kolom No. di atas, lalu masukkan No. pemain yang dimaksud.")


def handle_compare(collection):
    print_title("BANDINGKAN DUA PEMAIN")
    player_a = pick_player(collection, "A")
    if player_a is None:
        print("Perbandingan dibatalkan.")
        return

    while True:
        player_b = pick_player(collection, "B")
        if player_b is None:
            print("Perbandingan dibatalkan.")
            return
        if player_b.number == player_a.number:
            print("  Pemain B sama dengan Pemain A. Pilih pemain yang berbeda.")
        else:
            break

    rows = compare_players(player_a, player_b)
    wins_a, wins_b = count_advantages(rows)

    print()
    print(f"Pemain A: {player_a}")
    print(f"Pemain B: {player_b}")
    print_line()
    print_compare_table(rows)
    print_line()
    print(f"Keunggulan -> Pemain A: {wins_a} aspek | Pemain B: {wins_b} aspek")
    if wins_a > wins_b:
        print(f"Kesimpulan: {player_a.name} unggul pada aspek yang dibandingkan.")
    elif wins_b > wins_a:
        print(f"Kesimpulan: {player_b.name} unggul pada aspek yang dibandingkan.")
    else:
        print("Kesimpulan: kedua pemain seimbang pada aspek yang dibandingkan.")
    if not player_a.is_same_card_type(player_b):
        print(NOT_COMPARED_HINT)
    print("Usia, rata-rata atribut, dan nilai pasar hanya informasi, tidak dihitung.")
    print(VALUE_NOTE)


# ---------------------------------------------------------------
# Fitur 3: Rekomendasi Transfer
# ---------------------------------------------------------------
def handle_recommendation(collection):
    print_title("REKOMENDASI TRANSFER")
    print(position_help())
    position = ask_position("Posisi yang dicari: ")
    budget_eur = ask_budget_euro()
    min_ovr = ask_int(f"OVR minimum ({MIN_RATING}-{MAX_RATING}): ", MIN_RATING, MAX_RATING)
    max_age = ask_int(f"Usia maksimal ({MIN_AGE}-{MAX_AGE}, kosongkan = tanpa batas usia): ",
                      MIN_AGE, MAX_AGE, allow_empty=True)
    labels = priority_labels_for(position)
    priority_index = ask_priority(labels)
    top_n = ask_int(f"Jumlah rekomendasi (1-{MAX_TOP_N}, kosongkan = {DEFAULT_TOP_N}): ",
                    1, MAX_TOP_N, allow_empty=True)
    if top_n is None:
        top_n = DEFAULT_TOP_N

    if max_age is None:
        age_text = "tanpa batas"
    else:
        age_text = f"<= {max_age}"
    if priority_index is None:
        priority_text = "tidak ada"
        priority_label = "Prio"
    else:
        priority_text = labels[priority_index]
        priority_label = labels[priority_index]

    results = recommend_players(collection.get_all(), position, budget_eur, min_ovr,
                                max_age, priority_index, top_n)
    print()
    print(f"Filter: posisi {position} | budget <= {format_euro(budget_eur)} | "
          f"OVR >= {min_ovr} | usia {age_text} | prioritas: {priority_text}")
    print_line()
    if len(results) == 0:
        print("Tidak ada pemain yang memenuhi semua syarat.")
        print("Tips: naikkan budget, turunkan OVR minimum, atau kosongkan batas usia.")
        return

    print(f"{len(results)} rekomendasi teratas:")
    print_recommendation_table(results, priority_index, priority_label)
    print_line()
    print_note(VALUE_NOTE)


# ---------------------------------------------------------------
# Fitur 4: Ringkasan Statistik
# ---------------------------------------------------------------
def handle_summary(collection):
    print_title("RINGKASAN STATISTIK")
    print("1. Per liga")
    print("2. Per grup posisi")
    print("3. Grup posisi dalam satu liga")
    choice = ask_choice("Pilihan (1-3): ", ["1", "2", "3"])
    players = collection.get_all()

    print()
    if choice == "1":
        print_summary_table(summarize_by_league(players), "Liga", False)
        print("Rata-rata atribut tidak ditampilkan per liga karena satu liga")
        print("berisi kiper dan pemain lapangan yang atributnya berbeda arti.")
    elif choice == "2":
        print_summary_table(summarize_by_group(players), "Grup", True)
    else:
        league = ask_league()
        print()
        print(f"Liga: {league}")
        print_summary_table(summarize_groups_in_league(players, league), "Grup", True)
    print_line()
    print("Usia, OVR, dan nilai pasar adalah rata-rata. "
          "GK = kiper, DEF = bek, MID = gelandang, FWD = penyerang.")
    print(VALUE_NOTE)


# ---------------------------------------------------------------
# Program utama
# ---------------------------------------------------------------
def load_data():
    """
    Memuat dataset dari folder yang sama dengan main.py.
    Mengembalikan PlayerCollection, atau None jika terjadi error fatal.
    """
    folder = os.path.dirname(os.path.abspath(__file__))
    file_path = os.path.join(folder, CSV_FILE)
    try:
        players, skipped = load_players(file_path)
    except FileNotFoundError:
        print(f"ERROR: File '{CSV_FILE}' tidak ditemukan.")
        print("Pastikan file tersebut berada di folder yang sama dengan main.py.")
        return None
    except ValueError as error:
        print(f"ERROR: Dataset tidak bisa dibaca. {error}")
        return None
    except OSError as error:
        print(f"ERROR: Gagal membuka file dataset ({error.strerror}).")
        return None

    print(f"Dataset '{CSV_FILE}' dimuat: {len(players)} pemain, {skipped} baris dilewati.")
    if len(players) == 0:
        print("ERROR: Tidak ada data pemain yang valid. Program dihentikan.")
        return None
    print("Sumber: Transfermarkt (klub, nilai pasar) + EA SPORTS FC 26 (OVR, atribut).")
    print(SEASON_NOTE)
    return PlayerCollection(players)


def run_menu(collection):
    """Menampilkan menu berulang sampai pengguna memilih 0."""
    while True:
        show_menu()
        choice = ask_choice("Pilih menu (0-4): ", ["0", "1", "2", "3", "4"])
        if choice == "0":
            print("Terima kasih telah menggunakan FC Scout. Sampai jumpa!")
            break
        elif choice == "1":
            handle_search(collection)
        elif choice == "2":
            handle_compare(collection)
        elif choice == "3":
            handle_recommendation(collection)
        else:
            handle_summary(collection)
        pause()


def main():
    print_title(APP_TITLE)
    collection = load_data()
    if collection is None:
        return
    try:
        run_menu(collection)
    except (KeyboardInterrupt, EOFError):
        print("\nProgram dihentikan. Sampai jumpa!")


if __name__ == "__main__":
    main()
