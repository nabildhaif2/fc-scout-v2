"""
models.py
---------
Berisi konstanta proyek dan dua class:
- Player           : menyimpan data SATU pemain (satu baris fc_scout_players.csv).
- PlayerCollection : menyimpan LIST semua pemain.

Sumber data (musim 2025/26):
- Transfermarkt : liga, klub, kewarganegaraan, nilai pasar (euro)
- EA Sports FC 26 : posisi, usia, OVR, dan enam atribut kemampuan

Tiga nomor identitas yang BERBEDA:
- number           : nomor tampilan 1-2000 buatan aplikasi, untuk diketik pengguna
- transfermarkt_id : ID pemain di Transfermarkt (identitas sumber, untuk audit)
- ea_id            : ID kartu di EA FC 26 (identitas sumber, untuk audit)

File ini tidak meng-import file proyek lain.
"""

# ---------------------------------------------------------------
# Konstanta file dan nama kolom CSV
# ---------------------------------------------------------------
CSV_FILE = "fc_scout_players.csv"
SEASON_LABEL = "2025/26"

COL_TM_ID = "transfermarkt_id"
COL_EA_ID = "ea_id"
COL_NAME = "name"
COL_LEAGUE = "league"
COL_CLUB = "club"
COL_NATIONALITY = "nationality"
COL_AGE = "age"
COL_POSITION = "position"
COL_GROUP = "position_group"
COL_VALUE = "market_value_eur"
COL_OVR = "ovr"
STAT_COLUMNS = ["pac", "sho", "pas", "dri", "def", "phy"]
COL_STAT_LABELS = "stat_labels"

# Kolom yang wajib ada agar aplikasi bisa berjalan (18 kolom).
# Kolom audit lain di CSV (ea_name, match_type, dll.) boleh ada tetapi tidak wajib.
REQUIRED_COLUMNS = ([COL_TM_ID, COL_EA_ID, COL_NAME, COL_LEAGUE, COL_CLUB,
                     COL_NATIONALITY, COL_AGE, COL_POSITION, COL_GROUP,
                     COL_VALUE, COL_OVR]
                    + STAT_COLUMNS + [COL_STAT_LABELS])

# ---------------------------------------------------------------
# Liga dan posisi
# ---------------------------------------------------------------
LEAGUE_NAMES = ["Premier League", "La Liga", "Serie A", "Bundesliga", "Ligue 1"]

# Kode posisi EA FC dikelompokkan menjadi 4 grup.
POSITION_GROUPS = {
    "GK": "GK",
    "CB": "DEF", "LB": "DEF", "RB": "DEF", "LWB": "DEF", "RWB": "DEF",
    "CDM": "MID", "CM": "MID", "CAM": "MID", "LM": "MID", "RM": "MID",
    "ST": "FWD", "CF": "FWD", "LW": "FWD", "RW": "FWD",
}
GROUP_NAMES = ["GK", "DEF", "MID", "FWD"]
UNKNOWN_GROUP = "LAINNYA"

# ---------------------------------------------------------------
# Atribut kemampuan
# ---------------------------------------------------------------
# Urutan angka selalu sama dengan STAT_COLUMNS. Artinya berbeda untuk kiper:
# pada kartu kiper EA, kolom PAC berisi Diving, SHO berisi Handling, dst.
OUTFIELD_LABELS = ["PAC", "SHO", "PAS", "DRI", "DEF", "PHY"]
GK_LABELS = ["DIV", "HAN", "KIC", "REF", "SPD", "POS"]
STAT_COUNT = 6

# ---------------------------------------------------------------
# Batas nilai wajar (dipakai loader dan validasi input)
# ---------------------------------------------------------------
MIN_AGE = 14
MAX_AGE = 50
MIN_RATING = 1          # berlaku untuk OVR dan keenam atribut
MAX_RATING = 99
MIN_BUDGET = 0.01       # dalam JUTA euro (input pengguna)
MAX_BUDGET = 250.0      # dalam JUTA euro
EURO_PER_MILLION = 1_000_000

# ---------------------------------------------------------------
# Kategori usia dan rumus skor
# ---------------------------------------------------------------
YOUNG_MAX_AGE = 21      # usia <= 21 -> "Muda"
PRIME_MAX_AGE = 29      # usia 22-29 -> "Prima", usia >= 30 -> "Veteran"
OVR_WEIGHT = 0.6        # bobot OVR jika ada atribut prioritas
PRIORITY_WEIGHT = 0.4   # bobot atribut prioritas

# ---------------------------------------------------------------
# Batas tampilan
# ---------------------------------------------------------------
MAX_DISPLAY = 20        # kandidat maksimal saat memilih pemain
MAX_TOP_N = 50          # jumlah rekomendasi maksimal

# ---------------------------------------------------------------
# Catatan yang ditampilkan ke pengguna
# ---------------------------------------------------------------
VALUE_NOTE = ("Nilai pasar adalah estimasi Transfermarkt musim 2025/26, "
              "bukan harga transfer aktual.")
SCORE_NOTE = ("Skor = OVR (tanpa prioritas) atau 0.6 x OVR + 0.4 x atribut prioritas. "
              "Rumus buatan FC Scout, bukan rating resmi.")
ID_NOTE = ("No. adalah nomor tampilan FC Scout (1-2000), bukan ID Transfermarkt "
           "atau ID EA FC.")


def million_to_euro(millions):
    """Mengubah juta euro menjadi euro bulat. Contoh: 2.5 -> 2500000."""
    return int(round(millions * EURO_PER_MILLION))


class Player:
    """Menyimpan data satu pemain dan menghitung nilai turunannya."""

    def __init__(self, number, transfermarkt_id, ea_id, name, league, club,
                 nationality, age, position, value, ovr, stats):
        self.number = number                    # int, nomor tampilan 1-2000
        self.transfermarkt_id = transfermarkt_id  # int, ID sumber Transfermarkt
        self.ea_id = ea_id                      # int, ID sumber EA FC 26
        self.name = name                        # str
        self.league = league                    # str, contoh "Serie A"
        self.club = club                        # str
        self.nationality = nationality          # str
        self.age = age                          # int
        self.position = position                # str, kode EA, contoh "ST"
        self.value = value                      # int, nilai pasar dalam EURO
        self.ovr = ovr                          # int, rating keseluruhan EA
        self.stats = stats[:]                   # list 6 int, salinan agar aman

    def __str__(self):
        return (f"#{self.number} {self.name} ({self.position}, {self.age} th) - "
                f"{self.club} ({self.league}) - OVR {self.ovr}")

    # --- posisi dan jenis kartu ---
    def position_group(self):
        """Mengembalikan GK, DEF, MID, FWD, atau LAINNYA."""
        if self.position in POSITION_GROUPS:
            return POSITION_GROUPS[self.position]
        return UNKNOWN_GROUP

    def is_goalkeeper(self):
        return self.position_group() == "GK"

    def is_same_card_type(self, other):
        """True jika keduanya kiper, atau keduanya pemain lapangan."""
        return self.is_goalkeeper() == other.is_goalkeeper()

    def stat_labels(self):
        """Label keenam atribut: DIV..POS untuk kiper, PAC..PHY untuk lainnya."""
        if self.is_goalkeeper():
            return GK_LABELS[:]
        return OUTFIELD_LABELS[:]

    # --- atribut kemampuan ---
    def stat_by_index(self, index):
        """Atribut ke-index (0-5). Mengembalikan None jika index tidak valid."""
        if index < 0 or index >= len(self.stats):
            return None
        return self.stats[index]

    def stat_average(self):
        """Rata-rata keenam atribut. 0.0 jika list atribut kosong."""
        if len(self.stats) == 0:
            return 0.0
        total = 0
        for value in self.stats:
            total = total + value
        return total / len(self.stats)

    def recommendation_score(self, priority_index):
        """
        priority_index = None -> skor = OVR
        priority_index = 0-5  -> skor = 0.6 x OVR + 0.4 x atribut prioritas
        """
        if priority_index is None:
            return float(self.ovr)
        priority_value = self.stat_by_index(priority_index)
        if priority_value is None:
            raise ValueError("priority_index harus None atau 0 sampai 5")
        return OVR_WEIGHT * self.ovr + PRIORITY_WEIGHT * priority_value

    # --- nilai pasar ---
    def value_in_millions(self):
        """Nilai pasar dalam juta euro, untuk tampilan."""
        return self.value / EURO_PER_MILLION

    def value_per_ovr(self):
        """Euro per satu poin OVR. Aman dari pembagian nol."""
        if self.ovr <= 0:
            return 0.0
        return self.value / self.ovr

    def is_affordable(self, budget_eur):
        """True jika nilai pasar (euro) tidak melebihi budget (euro)."""
        return self.value <= budget_eur

    # --- usia ---
    def age_category(self):
        """Mengembalikan 'Muda', 'Prima', atau 'Veteran'."""
        if self.age <= YOUNG_MAX_AGE:
            return "Muda"
        elif self.age <= PRIME_MAX_AGE:
            return "Prima"
        else:
            return "Veteran"

    def is_within_age_limit(self, max_age):
        """True jika usia <= max_age. max_age = None berarti filter usia nonaktif."""
        if max_age is None:
            return True
        return self.age <= max_age


class PlayerCollection:
    """Menyimpan list semua objek Player."""

    def __init__(self, players):
        self.players = players  # list berisi objek Player

    def __str__(self):
        return f"Koleksi {self.count()} pemain"

    def count(self):
        return len(self.players)

    def is_empty(self):
        return self.count() == 0

    def add(self, player):
        self.players.append(player)

    def get_all(self):
        return self.players

    def find_by_number(self, number):
        """Mencari berdasarkan nomor tampilan. None jika tidak ada."""
        for player in self.players:
            if player.number == number:
                return player
        return None

    def find_by_transfermarkt_id(self, transfermarkt_id):
        """Mencari berdasarkan ID Transfermarkt (untuk audit). None jika tidak ada."""
        for player in self.players:
            if player.transfermarkt_id == transfermarkt_id:
                return player
        return None
