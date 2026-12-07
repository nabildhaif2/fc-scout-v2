"""
prepare_integrated_dataset.py
-----------------------------
Membuat fc_scout_players.csv: tepat 2.000 pemain unik dari lima liga utama
Eropa musim 2025/26, hasil penggabungan dua sumber:

- players.csv     : Transfermarkt (Kaggle, CC0)  -> klub, liga, nilai pasar
- EAFC26-Men.csv  : EA Sports FC 26 (Kaggle, GPL 3) -> OVR, 6 atribut, posisi

transfers.csv TIDAK dipakai.

Alur:
1. Populasi Transfermarkt: klub kasta tertinggi Top 5 musim 2025/26.
2. Pencocokan ke EA FC 26 (nama + usia + status kiper + klub/negara).
   Hanya pasangan berkeyakinan tinggi yang dipakai.
3. Kolam pemain siap pakai: cocok tinggi + nilai pasar tersedia.
4. Seleksi deterministik 2.000 pemain:
   a. pemain terlindungi (OVR >= 80 atau nilai >= EUR 30 juta) selalu masuk
   b. sisa kursi dibagi proporsional per strata liga x grup posisi x
      kelompok nilai pasar (metode sisa terbesar)
   c. di dalam strata, kursi dibagi bergiliran antar klub
5. Menulis CSV, memeriksa ulang, dan mencetak laporan.

Hanya standard library. Tanpa pandas, numpy, sorted(), atau .sort().
Tidak ada angka acak: hasil selalu identik.

Cara menjalankan (folder berisi players.csv dan EAFC26-Men.csv):
    python prepare_integrated_dataset.py
"""

import csv
import datetime
import os
import unicodedata

# ---------------------------------------------------------------
# Konstanta
# ---------------------------------------------------------------
TM_FILE = "players.csv"
EA_FILE = "EAFC26-Men.csv"
OUTPUT_FILE = "fc_scout_players.csv"
TARGET_SIZE = 2000

SEASON_LABEL = "2025/26"
TM_LAST_SEASON = "2025"         # last_season 2025 = musim 2025/26
MIN_CLUB_PLAYERS = 20           # batas klub kasta tertinggi (lihat laporan audit)

# Usia di file EA paling konsisten dengan tanggal acuan ini (hasil audit).
AGE_REFERENCE_DATE = datetime.date(2026, 4, 2)

LEAGUES = {                     # kode kompetisi Transfermarkt -> nama liga
    "GB1": "Premier League",
    "ES1": "La Liga",
    "IT1": "Serie A",
    "L1": "Bundesliga",
    "FR1": "Ligue 1",
}
LEAGUE_ORDER = ["GB1", "ES1", "IT1", "L1", "FR1"]
EA_LEAGUES = ["Premier League", "LALIGA EA SPORTS", "Serie A Enilive",
              "Bundesliga", "Ligue 1 McDonald's"]

GROUP_ORDER = ["GK", "DEF", "MID", "FWD"]
DEF_POSITIONS = ["CB", "LB", "RB", "LWB", "RWB"]
MID_POSITIONS = ["CDM", "CM", "CAM", "LM", "RM"]

OUTFIELD_LABELS = "PAC|SHO|PAS|DRI|DEF|PHY"
GK_LABELS = "DIV|HAN|KIC|REF|SPD|POS"

# Kelompok nilai pasar (euro). Batas bawah termasuk, batas atas tidak.
VALUE_BANDS = [
    ("<1M", 0, 1_000_000),
    ("1M-5M", 1_000_000, 5_000_000),
    ("5M-20M", 5_000_000, 20_000_000),
    ("20M-50M", 20_000_000, 50_000_000),
    (">=50M", 50_000_000, 10 ** 12),
]

PROTECT_MIN_OVR = 80
PROTECT_MIN_VALUE = 30_000_000

# Nama negara yang ditulis berbeda di kedua sumber (dari audit)
NATION_ALIAS = {
    "Netherlands": "Holland",
    "Bosnia-Herzegovina": "Bosnia and Herzegovina",
    "Cote d'Ivoire": "Côte d'Ivoire",
    "Ireland": "Republic of Ireland",
    "Türkiye": "Turkey",
    "DR Congo": "Congo DR",
    "The Gambia": "Gambia",
    "Cape Verde": "Cape Verde Islands",
    "Korea, South": "Korea Republic",
}
SPECIAL_LETTERS = {"ø": "o", "æ": "ae", "ß": "ss", "ł": "l", "đ": "d",
                   "ð": "d", "ı": "i", "þ": "th"}
STOP_WORDS = ["de", "da", "do", "dos", "das", "van", "der", "den", "von",
              "el", "al", "ben", "la", "le", "di", "del", "mc"]
WORD_REPLACE = {"jr": "junior", "jnr": "junior"}

OUTPUT_COLUMNS = [
    "transfermarkt_id", "ea_id", "name", "ea_name", "match_type",
    "league_code", "league", "club", "nationality", "age",
    "position", "position_group", "alt_positions", "tm_position",
    "market_value_eur", "ovr", "pac", "sho", "pas", "dri", "def", "phy",
    "stat_labels", "season",
]


# ---------------------------------------------------------------
# Fungsi bantu umum
# ---------------------------------------------------------------
def load_csv(path):
    with open(path, "r", encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def add_count(counter, key, amount=1):
    counter[key] = counter.get(key, 0) + amount


def insertion_sort(items, key_function):
    """Mengurutkan naik berdasarkan key_function; list baru, tanpa sorted()."""
    result = items[:]
    for i in range(1, len(result)):
        current = result[i]
        current_key = key_function(current)
        j = i - 1
        while j >= 0 and current_key < key_function(result[j]):
            result[j + 1] = result[j]
            j = j - 1
        result[j + 1] = current
    return result


def normalize_name(text):
    """Huruf kecil, tanpa aksen, tanpa tanda baca, spasi rapi."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    result = ""
    for char in decomposed:
        if unicodedata.combining(char):
            continue
        char = SPECIAL_LETTERS.get(char, char)
        if char.isalnum() or char == " ":
            result = result + char
        else:
            result = result + " "
    return " ".join(result.split())


def name_tokens(text):
    tokens = set()
    for word in normalize_name(text).split():
        tokens.add(WORD_REPLACE.get(word, word))
    return tokens


def useful_token(word):
    return len(word) >= 3 and word not in STOP_WORDS


def age_on(date_text, reference):
    year = int(date_text[0:4])
    month = int(date_text[5:7])
    day = int(date_text[8:10])
    age = reference.year - year
    if (reference.month, reference.day) < (month, day):
        age = age - 1
    return age


def ea_position_group(position):
    if position == "GK":
        return "GK"
    elif position in DEF_POSITIONS:
        return "DEF"
    elif position in MID_POSITIONS:
        return "MID"
    else:
        return "FWD"


def value_band(value):
    for label, low, high in VALUE_BANDS:
        if low <= value < high:
            return label
    return VALUE_BANDS[-1][0]


def same_nation(tm_row, ea_row):
    nation = ea_row["Nation"]
    citizenship = NATION_ALIAS.get(tm_row["country_of_citizenship"],
                                   tm_row["country_of_citizenship"])
    birth = NATION_ALIAS.get(tm_row["country_of_birth"], tm_row["country_of_birth"])
    return nation == citizenship or nation == birth


# ---------------------------------------------------------------
# Langkah 1: populasi Transfermarkt
# ---------------------------------------------------------------
def select_population(tm_rows):
    """
    Pemain dengan kode liga Top 5, last_season 2025, dan klub yang
    benar-benar di kasta tertinggi 2025/26 (>= MIN_CLUB_PLAYERS pemain).
    Mengembalikan (populasi, laporan per liga).
    """
    report = {}
    for code in LEAGUE_ORDER:
        report[code] = {"code_only": 0, "last_season": 0, "top_club": 0}

    club_size = {}
    for row in tm_rows:
        code = row["current_club_domestic_competition_id"]
        if code in LEAGUES:
            report[code]["code_only"] += 1
            if row["last_season"] == TM_LAST_SEASON:
                report[code]["last_season"] += 1
                add_count(club_size, row["current_club_name"])

    population = []
    for row in tm_rows:
        code = row["current_club_domestic_competition_id"]
        if (code in LEAGUES and row["last_season"] == TM_LAST_SEASON
                and club_size[row["current_club_name"]] >= MIN_CLUB_PLAYERS
                and row["date_of_birth"] != ""):
            population.append(row)
            report[code]["top_club"] += 1

    clubs = set()
    for row in population:
        clubs.add(row["current_club_name"])
    return population, report, clubs


# ---------------------------------------------------------------
# Langkah 2: pencocokan dengan EA FC 26
# ---------------------------------------------------------------
def build_ea_index(ea_rows):
    index = {}
    for ea in ea_rows:
        ea["_tokens"] = name_tokens(ea["Name"])
        for word in ea["_tokens"]:
            if useful_token(word):
                index.setdefault(word, []).append(ea)
    return index


def build_club_map(population, ea_rows):
    """
    Peta klub Transfermarkt -> tim EA, dibangun dari pasangan yang sangat
    pasti: nama identik, unik di EA, dan usia sama persis. Tim EA terbanyak
    menjadi pasangan klub.
    """
    by_name = {}
    for ea in ea_rows:
        by_name.setdefault(normalize_name(ea["Name"]), []).append(ea)

    votes = {}
    for row in population:
        candidates = by_name.get(normalize_name(row["name"]), [])
        if len(candidates) != 1:
            continue
        ea = candidates[0]
        if ea["League"] not in EA_LEAGUES:
            continue
        if age_on(row["date_of_birth"], AGE_REFERENCE_DATE) != int(ea["Age"]):
            continue
        club_votes = votes.setdefault(row["current_club_name"], {})
        add_count(club_votes, ea["Team"])

    club_map = {}
    for club in votes:
        best_team = ""
        best_count = 0
        for team in votes[club]:
            if votes[club][team] > best_count:
                best_team = team
                best_count = votes[club][team]
        club_map[club] = best_team
    return club_map


def find_candidates(row, index, club_map):
    """Mengembalikan list kandidat (skor, level_nama, selisih_usia, klub_ok, negara_ok, ea)."""
    variants = [name_tokens(row["name"]),
                name_tokens((row["first_name"] + " " + row["last_name"]).strip())]
    all_words = variants[0] | variants[1]
    last_name = set()
    for word in name_tokens(row["last_name"]):
        if word not in STOP_WORDS:
            last_name.add(word)

    pool = {}
    for word in all_words:
        if useful_token(word):
            for ea in index.get(word, []):
                pool[ea["ID"]] = ea

    tm_age = age_on(row["date_of_birth"], AGE_REFERENCE_DATE)
    tm_is_gk = row["position"] == "Goalkeeper"
    candidates = []
    for ea in pool.values():
        tokens = ea["_tokens"]
        if tokens == variants[0] or tokens == variants[1]:
            level = 3                                   # nama identik
        elif (tokens <= variants[0] or variants[0] <= tokens
              or tokens <= variants[1] or variants[1] <= tokens):
            level = 2                                   # satu nama bagian dari lainnya
        elif len(last_name) > 0 and last_name <= tokens:
            level = 1                                   # hanya nama belakang sama
        else:
            continue
        age_gap = abs(tm_age - int(ea["Age"]))
        if age_gap > 1:
            continue
        if tm_is_gk != (ea["Position"] == "GK"):
            continue
        club_ok = club_map.get(row["current_club_name"]) == ea["Team"]
        nation_ok = same_nation(row, ea)
        score = level * 10
        if age_gap == 0:
            score = score + 3
        if club_ok:
            score = score + 4
        if nation_ok:
            score = score + 2
        candidates.append((score, level, age_gap, club_ok, nation_ok, ea))
    return candidates


def classify(candidates):
    """Mengembalikan (kategori, kandidat_terbaik)."""
    if len(candidates) == 0:
        return "TIDAK_COCOK", None
    best = None
    second = None
    for item in candidates:
        if best is None or item[0] > best[0]:
            second = best
            best = item
        elif second is None or item[0] > second[0]:
            second = item
    strong = 0
    for item in candidates:
        if item[1] >= 2:
            strong = strong + 1

    if second is not None and second[0] == best[0]:
        return "AMBIGU", best
    if best[1] >= 2 and (best[3] or best[4]):
        if strong == 1 or best[0] - second[0] >= 4:
            return "TINGGI", best
    if best[1] == 1 and best[3] and best[4] and best[2] == 0:
        if second is None or best[0] - second[0] >= 4:
            return "TINGGI_NAMA_ALTERNATIF", best
    return "PERLU_VERIFIKASI", best


def match_population(population, ea_rows, club_map):
    index = build_ea_index(ea_rows)
    results = {}
    for row in population:
        results[row["player_id"]] = classify(find_candidates(row, index, club_map))

    # Satu kartu EA hanya boleh dimiliki satu pemain Transfermarkt.
    owners = {}
    for tm_id in results:
        category, best = results[tm_id]
        if category in ("TINGGI", "TINGGI_NAMA_ALTERNATIF"):
            owners.setdefault(best[5]["ID"], []).append(tm_id)
    for ea_id in owners:
        tm_ids = owners[ea_id]
        if len(tm_ids) < 2:
            continue
        top = tm_ids[0]
        for tm_id in tm_ids:
            if results[tm_id][1][0] > results[top][1][0]:
                top = tm_id
        for tm_id in tm_ids:
            if tm_id == top:
                continue
            if results[top][1][0] - results[tm_id][1][0] >= 4:
                results[tm_id] = ("TIDAK_COCOK", None)
            else:
                results[tm_id] = ("AMBIGU", results[tm_id][1])
                results[top] = ("AMBIGU", results[top][1])
    return results


# ---------------------------------------------------------------
# Langkah 3: baris dataset final
# ---------------------------------------------------------------
def make_record(row, category, ea):
    """Menggabungkan satu pasangan menjadi baris output (tanpa data pribadi)."""
    position = ea["Position"]
    group = ea_position_group(position)
    if group == "GK":
        labels = GK_LABELS
        # Pada kartu kiper, kolom wajah kartu berisi atribut kiper (diverifikasi)
        if (ea["PAC"] != ea["GK Diving"] or ea["SHO"] != ea["GK Handling"]
                or ea["PAS"] != ea["GK Kicking"] or ea["DRI"] != ea["GK Reflexes"]
                or ea["PHY"] != ea["GK Positioning"]):
            raise ValueError("Atribut kiper tidak sesuai untuk EA ID " + ea["ID"])
    else:
        labels = OUTFIELD_LABELS

    alt = ea["Alternative positions"]
    for char in "[]'\" ":
        alt = alt.replace(char, "")
    alt = alt.replace(",", "|")
    if alt == "":
        alt = "-"                     # tidak punya posisi alternatif

    if category == "TINGGI":
        match_type = "nama"
    else:
        match_type = "nama_alternatif"

    return {
        "transfermarkt_id": row["player_id"],
        "ea_id": ea["ID"],
        "name": row["name"],
        "ea_name": ea["Name"],
        "match_type": match_type,
        "league_code": row["current_club_domestic_competition_id"],
        "league": LEAGUES[row["current_club_domestic_competition_id"]],
        "club": row["current_club_name"],
        "nationality": row["country_of_citizenship"],
        "age": ea["Age"],
        "position": position,
        "position_group": group,
        "alt_positions": alt,
        "tm_position": row["sub_position"] if row["sub_position"] else row["position"],
        "market_value_eur": str(int(row["market_value_in_eur"])),
        "ovr": ea["OVR"], "pac": ea["PAC"], "sho": ea["SHO"], "pas": ea["PAS"],
        "dri": ea["DRI"], "def": ea["DEF"], "phy": ea["PHY"],
        "stat_labels": labels,
        "season": SEASON_LABEL,
    }


def is_protected(record):
    return (int(record["ovr"]) >= PROTECT_MIN_OVR
            or int(record["market_value_eur"]) >= PROTECT_MIN_VALUE)


def stratum_of(record):
    return (record["league_code"] + "|" + record["position_group"] + "|"
            + value_band(int(record["market_value_eur"])))


# ---------------------------------------------------------------
# Langkah 4: seleksi deterministik 2.000 pemain
# ---------------------------------------------------------------
def quality_key(record):
    """Urutan prioritas di dalam klub: OVR tinggi, nilai tinggi, ID kecil."""
    return (-int(record["ovr"]), -int(record["market_value_eur"]),
            int(record["transfermarkt_id"]))


def allocate_seats(counts, seats):
    """Membagi 'seats' kursi proporsional terhadap counts (metode sisa terbesar)."""
    total = 0
    for key in counts:
        total = total + counts[key]
    quotas = {}
    remainders = {}
    given = 0
    for key in counts:
        exact = counts[key] * seats / total
        quotas[key] = int(exact)
        remainders[key] = exact - int(exact)
        given = given + int(exact)
    extra_given = []
    for _ in range(seats - given):
        best_key = None
        for key in counts:          # urutan dict tetap -> hasil deterministik
            if key in extra_given:
                continue
            if best_key is None or remainders[key] > remainders[best_key]:
                best_key = key
        quotas[best_key] = quotas[best_key] + 1
        extra_given.append(best_key)
    return quotas


def pick_round_robin(records, quota):
    """
    Memilih 'quota' pemain dari satu strata secara bergiliran antar klub:
    peringkat 1 tiap klub dulu, lalu peringkat 2, dan seterusnya.
    """
    by_club = {}
    for record in insertion_sort(records, quality_key):
        by_club.setdefault(record["club"], []).append(record)
    ranked = []
    for club in by_club:
        for rank in range(len(by_club[club])):
            ranked.append((rank, quality_key(by_club[club][rank]), by_club[club][rank]))
    ranked = insertion_sort(ranked, lambda item: (item[0], item[1]))
    chosen = []
    for item in ranked[:quota]:
        chosen.append(item[2])
    return chosen


def select_final(pool):
    protected = []
    others = []
    for record in pool:
        if is_protected(record):
            protected.append(record)
        else:
            others.append(record)

    seats_left = TARGET_SIZE - len(protected)
    if seats_left < 0:
        raise ValueError("Pemain terlindungi melebihi target.")

    strata = {}
    for code in LEAGUE_ORDER:                     # urutan strata tetap
        for group in GROUP_ORDER:
            for band in VALUE_BANDS:
                strata[code + "|" + group + "|" + band[0]] = []
    for record in others:
        strata[stratum_of(record)].append(record)

    counts = {}
    for key in strata:
        if len(strata[key]) > 0:
            counts[key] = len(strata[key])
    quotas = allocate_seats(counts, seats_left)

    selected = protected[:]
    for key in counts:
        selected = selected + pick_round_robin(strata[key], quotas[key])
    return selected, protected, quotas, counts


# ---------------------------------------------------------------
# Langkah 5: menulis, memeriksa, melaporkan
# ---------------------------------------------------------------
def output_key(record):
    return (LEAGUE_ORDER.index(record["league_code"]), record["club"],
            -int(record["ovr"]), int(record["transfermarkt_id"]))


def write_output(records):
    with open(OUTPUT_FILE, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for record in insertion_sort(records, output_key):
            writer.writerow(record)


def verify_output():
    problems = []
    rows = load_csv(OUTPUT_FILE)
    if len(rows) != TARGET_SIZE:
        problems.append(f"Jumlah baris {len(rows)}, seharusnya {TARGET_SIZE}")
    if len(rows) > 0 and list(rows[0].keys()) != OUTPUT_COLUMNS:
        problems.append("Nama/urutan kolom tidak sesuai")
    tm_ids = set()
    ea_ids = set()
    for number, row in enumerate(rows, start=2):
        for column in OUTPUT_COLUMNS:
            if row[column] is None or row[column].strip() == "":
                problems.append(f"Baris {number}: kolom {column} kosong")
        if row["transfermarkt_id"] in tm_ids:
            problems.append(f"Baris {number}: transfermarkt_id duplikat")
        if row["ea_id"] in ea_ids:
            problems.append(f"Baris {number}: ea_id duplikat")
        tm_ids.add(row["transfermarkt_id"])
        ea_ids.add(row["ea_id"])
        for column in ["ovr", "pac", "sho", "pas", "dri", "def", "phy"]:
            if not (1 <= int(row[column]) <= 99):
                problems.append(f"Baris {number}: {column} di luar 1-99")
        if int(row["market_value_eur"]) <= 0:
            problems.append(f"Baris {number}: nilai pasar tidak valid")
        if (row["position_group"] == "GK") != (row["stat_labels"] == GK_LABELS):
            problems.append(f"Baris {number}: label atribut tidak sesuai posisi")
    return rows, problems


def print_line():
    print("-" * 72)


def print_counter(title, counter, order):
    print(title)
    for key in order:
        print(f"  {key:<22}{counter.get(key, 0):>6}")


def main():
    for path in [TM_FILE, EA_FILE]:
        if not os.path.exists(path):
            print(f"File '{path}' tidak ditemukan di folder ini.")
            return

    tm_rows = load_csv(TM_FILE)
    ea_rows = load_csv(EA_FILE)
    population, league_report, clubs = select_population(tm_rows)
    club_map = build_club_map(population, ea_rows)
    if len(club_map) != len(clubs):
        print(f"Peta klub tidak lengkap: {len(club_map)} dari {len(clubs)} klub.")
        return
    results = match_population(population, ea_rows, club_map)

    category_count = {}
    pool = []
    not_used = {}
    for row in population:
        category, best = results[row["player_id"]]
        add_count(category_count, category)
        if category not in ("TINGGI", "TINGGI_NAMA_ALTERNATIF"):
            add_count(not_used, "kecocokan EA tidak berkeyakinan tinggi")
        elif row["market_value_in_eur"] == "":
            add_count(not_used, "nilai pasar tidak tersedia")
        else:
            pool.append(make_record(row, category, best[5]))

    selected, protected, quotas, counts = select_final(pool)
    selected_ids = set()
    for record in selected:
        selected_ids.add(record["transfermarkt_id"])
    add_count(not_used, "tidak terpilih saat seleksi 2.000", len(pool) - len(selected))

    write_output(selected)
    rows, problems = verify_output()

    # ---------------- laporan ----------------
    print_line()
    print(f"LAPORAN DATASET FC SCOUT - musim {SEASON_LABEL}")
    print_line()
    print(f"Transfermarkt dibaca : {len(tm_rows)} baris | EA FC 26 dibaca: {len(ea_rows)} baris")
    print(f"{'Liga':<16}{'Kode saja':>10}{'Musim 2025':>11}{'Klub top':>9}"
          f"{'Kolam':>7}{'Terpilih':>9}")
    pool_league = {}
    final_league = {}
    for record in pool:
        add_count(pool_league, record["league_code"])
    for record in selected:
        add_count(final_league, record["league_code"])
    for code in LEAGUE_ORDER:
        r = league_report[code]
        print(f"{LEAGUES[code]:<16}{r['code_only']:>10}{r['last_season']:>11}"
              f"{r['top_club']:>9}{pool_league.get(code, 0):>7}{final_league.get(code, 0):>9}")
    print(f"Klub kasta tertinggi: {len(clubs)} | terpetakan ke EA: {len(club_map)}")
    print_line()
    print("HASIL PENCOCOKAN (populasi)")
    for key in ["TINGGI", "TINGGI_NAMA_ALTERNATIF", "PERLU_VERIFIKASI", "AMBIGU", "TIDAK_COCOK"]:
        n = category_count.get(key, 0)
        print(f"  {key:<26}{n:>6}  ({n / len(population) * 100:5.1f}%)")
    print(f"Kolam siap pakai (cocok tinggi + nilai pasar): {len(pool)}")
    print(f"Pemain terlindungi (OVR >= {PROTECT_MIN_OVR} atau nilai >= EUR "
          f"{PROTECT_MIN_VALUE:,}): {len(protected)}")
    print_line()
    print("ALASAN TIDAK MASUK DATASET (dari populasi)")
    for key in not_used:
        print(f"  {key:<42}{not_used[key]:>6}")
    print_line()

    pos_pool = {}
    pos_final = {}
    band_pool = {}
    band_final = {}
    for record in pool:
        add_count(pos_pool, record["position_group"])
        add_count(band_pool, value_band(int(record["market_value_eur"])))
    for record in selected:
        add_count(pos_final, record["position_group"])
        add_count(band_final, value_band(int(record["market_value_eur"])))
    print(f"{'Grup posisi':<16}{'Kolam':>8}{'%':>7}{'Terpilih':>10}{'%':>7}")
    for key in GROUP_ORDER:
        print(f"{key:<16}{pos_pool.get(key, 0):>8}{pos_pool.get(key, 0) / len(pool) * 100:>6.1f}%"
              f"{pos_final.get(key, 0):>10}{pos_final.get(key, 0) / len(selected) * 100:>6.1f}%")
    print(f"{'Nilai pasar':<16}{'Kolam':>8}{'%':>7}{'Terpilih':>10}{'%':>7}")
    for band in VALUE_BANDS:
        key = band[0]
        print(f"{key:<16}{band_pool.get(key, 0):>8}{band_pool.get(key, 0) / len(pool) * 100:>6.1f}%"
              f"{band_final.get(key, 0):>10}{band_final.get(key, 0) / len(selected) * 100:>6.1f}%")

    club_count = {}
    for record in selected:
        add_count(club_count, record["club"])
    smallest = min(club_count.values())
    largest = max(club_count.values())
    print_line()
    print(f"Klub di dataset final: {len(club_count)} | pemain per klub: {smallest}-{largest}")

    print_line()
    if len(problems) == 0:
        print(f"PEMERIKSAAN '{OUTPUT_FILE}': LOLOS")
        print(f"  {len(rows)} baris, {len(OUTPUT_COLUMNS)} kolom, tanpa sel kosong,")
        print("  transfermarkt_id dan ea_id unik, atribut 1-99, nilai pasar > 0.")
    else:
        print(f"PEMERIKSAAN '{OUTPUT_FILE}': GAGAL")
        for message in problems[:10]:
            print("  -", message)
    print_line()


if __name__ == "__main__":
    main()
