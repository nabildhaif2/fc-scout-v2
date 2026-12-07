"""
analysis.py
-----------
Logika empat fitur FC Scout (dataset Transfermarkt + EA FC 26, musim 2025/26).
Semua fungsi menerima parameter dan mengembalikan hasil;
TIDAK ada input() atau print() di file ini.

Fitur:
1. search_players()               : cari berdasarkan nama/liga/klub/negara/posisi
2. compare_players()              : bandingkan dua pemain
3. recommend_players()            : rekomendasi transfer dengan filter dan prioritas
4. summarize_by_league()          : ringkasan per liga
   summarize_by_group()           : ringkasan per grup posisi
   summarize_groups_in_league()   : ringkasan grup posisi di dalam satu liga

Fungsi pendukung:
- average()           : rata-rata yang aman dari pembagian nol
- matches_position()  : cek posisi (kode EA atau grup)
- filter_by_league()  : ambil pemain satu liga
- is_better()         : aturan urutan dua pemain
- sort_players()      : insertion sort buatan sendiri (tanpa sorted/.sort)
- count_advantages()  : hitung aspek yang dimenangkan tiap pemain

Satuan: nilai pasar dan budget SELALU dalam euro (bukan juta euro).
"""

from models import GK_LABELS, GROUP_NAMES, LEAGUE_NAMES, OUTFIELD_LABELS, STAT_COUNT
from text_utils import clean_text, format_euro, normalize_position

SEARCH_FIELDS = ["nama", "liga", "klub", "negara", "posisi"]
NOT_COMPARED_NOTE = "Tidak dibandingkan (kiper vs pemain lapangan)"


# ---------------------------------------------------------------
# Fungsi pendukung
# ---------------------------------------------------------------
def average(numbers):
    """Rata-rata sebuah list angka. List kosong menghasilkan 0.0 (tidak membagi nol)."""
    if len(numbers) == 0:
        return 0.0
    total = 0
    for number in numbers:
        total = total + number
    return total / len(numbers)


def matches_position(player, position_query):
    """
    True jika posisi UTAMA pemain cocok dengan query.
    Query bisa kode EA (ST, CB) atau grup (FWD, DEF).
    """
    return player.position == position_query or player.position_group() == position_query


def filter_by_league(players, league):
    """Pemain dari satu liga (tidak peduli huruf besar dan spasi). List baru."""
    target = clean_text(league)
    result = []
    if target == "":
        return result
    for player in players:
        if clean_text(player.league) == target:
            result.append(player)
    return result


def is_better(player_a, player_b, sort_by, priority_index=None):
    """
    True jika player_a harus berada DI ATAS player_b.
    sort_by = "ovr"  : OVR tinggi dulu; jika sama, nilai pasar tinggi dulu.
    sort_by = "skor" : skor tinggi dulu; jika sama, nilai pasar MURAH dulu.
                       Skor dihitung dengan priority_index (None = tanpa prioritas).
    """
    if sort_by == "ovr":
        if player_a.ovr != player_b.ovr:
            return player_a.ovr > player_b.ovr
        return player_a.value > player_b.value
    elif sort_by == "skor":
        score_a = player_a.recommendation_score(priority_index)
        score_b = player_b.recommendation_score(priority_index)
        if score_a != score_b:
            return score_a > score_b
        return player_a.value < player_b.value
    else:
        return False        # aturan tidak dikenal: urutan tidak diubah


def sort_players(players, sort_by, priority_index=None):
    """
    Mengurutkan pemain dengan INSERTION SORT dan mengembalikan list BARU.
    List asli tidak diubah.

    Cara kerja: ambil pemain satu per satu (current), lalu geser pemain
    di sebelah kirinya ke kanan selama current lebih baik dari mereka,
    kemudian sisipkan current di tempat yang kosong.
    """
    result = players[:]                   # salinan list (slicing)
    for i in range(1, len(result)):
        current = result[i]
        j = i - 1
        while j >= 0 and is_better(current, result[j], sort_by, priority_index):
            result[j + 1] = result[j]     # geser ke kanan
            j = j - 1
        result[j + 1] = current           # sisipkan
    return result


# ---------------------------------------------------------------
# Fitur 1: Cari pemain
# ---------------------------------------------------------------
def search_players(players, field, keyword):
    """
    Mencari pemain dan mengembalikan list hasil, diurutkan OVR tertinggi
    lalu nilai pasar tertinggi.
    field:
    - "nama", "klub", "negara" : cocok sebagian (tidak peduli huruf besar,
                                 aksen, tanda hubung, spasi berlebih)
    - "liga"                   : nama liga harus sama persis (setelah dibersihkan)
    - "posisi"                 : kode EA atau grup, hanya posisi utama
    """
    results = []

    if field == "posisi":
        position_query = normalize_position(keyword)
        if position_query is None:
            return results
        for player in players:
            if matches_position(player, position_query):
                results.append(player)
        return sort_players(results, "ovr")

    if field == "liga":
        return sort_players(filter_by_league(players, keyword), "ovr")

    if field not in SEARCH_FIELDS:
        return results

    query = clean_text(keyword)
    if query == "":
        return results

    for player in players:
        if field == "nama":
            target = player.name
        elif field == "klub":
            target = player.club
        else:
            target = player.nationality
        if query in clean_text(target):
            results.append(player)

    return sort_players(results, "ovr")


# ---------------------------------------------------------------
# Fitur 2: Bandingkan dua pemain
# ---------------------------------------------------------------
def pick_winner(value_a, value_b, higher_is_better):
    """Mengembalikan "A", "B", atau "SAMA"."""
    if value_a == value_b:
        return "SAMA"
    if higher_is_better:
        if value_a > value_b:
            return "A"
        return "B"
    else:
        if value_a < value_b:
            return "A"
        return "B"


def make_note(winner, phrase):
    """Membuat keterangan, contoh: 'Pemain A lebih tinggi'."""
    if winner == "SAMA":
        return "Sama"
    return "Pemain " + winner + " " + phrase


def make_row(label, text_a, text_b, note, counted_winner):
    """
    Satu baris tabel perbandingan.
    counted_winner: "A"/"B"/"SAMA" jika aspek ini dihitung sebagai keunggulan,
                    "" jika hanya informasi atau tidak dibandingkan.
    """
    return {"label": label, "a": text_a, "b": text_b,
            "note": note, "winner": counted_winner}


def compare_players(player_a, player_b):
    """
    Mengembalikan list baris (dict) perbandingan dua pemain.
    Dihitung sebagai keunggulan: OVR dan enam atribut (hanya jika jenis kartu sama).
    Informasi saja: liga, klub, negara, posisi, usia, rata-rata atribut,
    nilai pasar, dan euro per poin OVR.
    """
    rows = []

    # --- informasi umum ---
    rows.append(make_row("Liga", player_a.league, player_b.league, "-", ""))
    rows.append(make_row("Klub", player_a.club, player_b.club, "-", ""))
    rows.append(make_row("Negara", player_a.nationality, player_b.nationality, "-", ""))
    rows.append(make_row("Posisi",
                         f"{player_a.position} ({player_a.position_group()})",
                         f"{player_b.position} ({player_b.position_group()})", "-", ""))

    winner = pick_winner(player_a.age, player_b.age, False)
    rows.append(make_row("Usia",
                         f"{player_a.age} ({player_a.age_category()})",
                         f"{player_b.age} ({player_b.age_category()})",
                         make_note(winner, "lebih muda"), ""))

    # --- OVR: selalu boleh dibandingkan ---
    winner = pick_winner(player_a.ovr, player_b.ovr, True)
    rows.append(make_row("OVR", str(player_a.ovr), str(player_b.ovr),
                         make_note(winner, "lebih tinggi"), winner))

    # --- enam atribut ---
    labels_a = player_a.stat_labels()
    labels_b = player_b.stat_labels()
    same_type = player_a.is_same_card_type(player_b)
    for index in range(STAT_COUNT):
        value_a = player_a.stat_by_index(index)
        value_b = player_b.stat_by_index(index)
        if same_type:
            winner = pick_winner(value_a, value_b, True)
            rows.append(make_row(labels_a[index], str(value_a), str(value_b),
                                 make_note(winner, "lebih tinggi"), winner))
        else:
            rows.append(make_row(labels_a[index] + "/" + labels_b[index],
                                 f"{labels_a[index]} {value_a}",
                                 f"{labels_b[index]} {value_b}",
                                 NOT_COMPARED_NOTE, ""))

    # --- rata-rata atribut: informasi, hanya jika jenis kartu sama ---
    if same_type:
        winner = pick_winner(player_a.stat_average(), player_b.stat_average(), True)
        note = make_note(winner, "lebih tinggi")
    else:
        note = NOT_COMPARED_NOTE
    rows.append(make_row("Rata-rata Atribut",
                         f"{player_a.stat_average():.1f}",
                         f"{player_b.stat_average():.1f}", note, ""))

    # --- nilai pasar: informasi (lebih murah belum tentu lebih baik) ---
    winner = pick_winner(player_a.value, player_b.value, False)
    rows.append(make_row("Nilai Pasar", format_euro(player_a.value),
                         format_euro(player_b.value),
                         make_note(winner, "lebih murah"), ""))

    winner = pick_winner(player_a.value_per_ovr(), player_b.value_per_ovr(), False)
    rows.append(make_row("EUR per Poin OVR", format_euro(player_a.value_per_ovr()),
                         format_euro(player_b.value_per_ovr()),
                         make_note(winner, "lebih hemat"), ""))
    return rows


def count_advantages(rows):
    """Mengembalikan (jumlah keunggulan A, jumlah keunggulan B)."""
    wins_a = 0
    wins_b = 0
    for row in rows:
        if row["winner"] == "A":
            wins_a = wins_a + 1
        elif row["winner"] == "B":
            wins_b = wins_b + 1
    return wins_a, wins_b


# ---------------------------------------------------------------
# Fitur 3: Rekomendasi transfer
# ---------------------------------------------------------------
def recommend_players(players, position_query, budget_eur, min_ovr,
                      max_age=None, priority_index=None, top_n=10):
    """
    Mengembalikan maksimal top_n pemain yang lolos SEMUA filter,
    diurutkan skor tertinggi (skor sama -> nilai pasar lebih murah dulu).

    position_query : kode EA (ST) atau grup (FWD), sudah dinormalisasi
    budget_eur     : budget maksimum dalam EURO (konversi dari juta di main.py)
    max_age        : None berarti filter usia dinonaktifkan
    priority_index : None (skor = OVR) atau 0-5 (skor = 0.6 x OVR + 0.4 x atribut)
    """
    if priority_index is not None and (priority_index < 0 or priority_index >= STAT_COUNT):
        raise ValueError("priority_index harus None atau 0 sampai 5")
    if top_n <= 0:
        return []

    candidates = []
    for player in players:
        if (matches_position(player, position_query)
                and player.is_affordable(budget_eur)
                and player.ovr >= min_ovr
                and player.is_within_age_limit(max_age)):
            candidates.append(player)

    ranked = sort_players(candidates, "skor", priority_index)
    return ranked[:top_n]


# ---------------------------------------------------------------
# Fitur 4: Ringkasan statistik
# ---------------------------------------------------------------
def build_summary_row(key, players, stat_labels):
    """
    Satu baris ringkasan untuk sekelompok pemain.
    stat_labels = None berarti rata-rata atribut TIDAK dihitung
    (kelompok campuran kiper dan pemain lapangan, misalnya satu liga).
    """
    ages = []
    ovrs = []
    values = []
    best = None
    for player in players:
        ages.append(player.age)
        ovrs.append(player.ovr)
        values.append(player.value)
        if best is None or is_better(player, best, "ovr"):
            best = player

    stat_averages = None
    if stat_labels is not None and len(players) > 0:
        stat_averages = []
        for index in range(STAT_COUNT):
            column = []
            for player in players:
                column.append(player.stat_by_index(index))
            stat_averages.append(average(column))

    return {
        "key": key,
        "count": len(players),
        "avg_age": average(ages),
        "avg_ovr": average(ovrs),
        "avg_value": average(values),
        "best_player": best,
        "stat_labels": stat_labels,
        "stat_averages": stat_averages,
    }


def summarize_by_league(players):
    """Ringkasan untuk 5 liga (urutan LEAGUE_NAMES). Tanpa rata-rata atribut."""
    summary = []
    for league in LEAGUE_NAMES:
        summary.append(build_summary_row(league, filter_by_league(players, league), None))
    return summary


def summarize_by_group(players):
    """
    Ringkasan untuk GK, DEF, MID, FWD. Rata-rata atribut dihitung
    dengan label grupnya: DIV..POS untuk GK, PAC..PHY untuk lainnya.
    """
    summary = []
    for group in GROUP_NAMES:
        members = []
        for player in players:
            if player.position_group() == group:
                members.append(player)
        if group == "GK":
            labels = GK_LABELS[:]
        else:
            labels = OUTFIELD_LABELS[:]
        summary.append(build_summary_row(group, members, labels))
    return summary


def summarize_groups_in_league(players, league):
    """Ringkasan grup posisi khusus untuk pemain di satu liga."""
    return summarize_by_group(filter_by_league(players, league))
