"""
test_project.py
---------------
Unit test FC Scout. Jalankan dari folder proyek:
    python -m unittest -v

Cakupan:
- models.py dan text_utils.py
- data_loader.py (memakai file CSV sementara)
- analysis.py (data contoh dan dataset asli)
- main.py: format tabel, validasi input, dan alur empat menu
  (input() disimulasikan memakai unittest.mock)
"""

import csv
import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from analysis import (average, compare_players, count_advantages,
                      filter_by_league, is_better, matches_position,
                      recommend_players, search_players, sort_players,
                      summarize_by_group, summarize_by_league,
                      summarize_groups_in_league)
from data_loader import check_columns, load_players, parse_row
from main import (ask_budget_euro, ask_choice, ask_float, ask_int, ask_league,
                  ask_position, ask_priority, format_compare_row,
                  format_player_header, format_player_row,
                  format_recommendation_header, format_recommendation_row,
                  format_stat_average_row, format_summary_row, handle_compare,
                  handle_recommendation, handle_search, handle_summary,
                  load_data, pick_player, print_note, priority_labels_for,
                  run_menu)
from main import LINE_WIDTH
from main import main as main_function
from models import (CSV_FILE, GK_LABELS, LEAGUE_NAMES, OUTFIELD_LABELS,
                    POSITION_GROUPS, REQUIRED_COLUMNS, STAT_COLUMNS, STAT_COUNT,
                    Player, PlayerCollection, million_to_euro)
from text_utils import (clean_text, format_euro, is_position_group,
                        normalize_position, remove_accents, shorten, to_float,
                        to_int)


def make_player(number=1, name="Tes Pemain", position="ST", age=25, ovr=75,
                value=15_000_000, stats=None, league="Serie A", club="FC Contoh",
                transfermarkt_id=1001, ea_id=2001):
    """Membuat Player contoh (format dataset 2025/26) agar test lebih singkat."""
    if stats is None:
        stats = [80, 70, 60, 75, 40, 65]
    return Player(number, transfermarkt_id, ea_id, name, league, club,
                  "Indonesia", age, position, value, ovr, stats)


class TestPlayer(unittest.TestCase):
    """
    Test model Player untuk dataset Transfermarkt + EA FC 26.
    Pengganti test lama yang sudah tidak relevan:
      test_growth_room_normal / _zero         -> test_score_without_priority_is_ovr
      test_recommendation_score (POT)         -> test_score_with_priority
      test_recommendation_score_equals_rating -> test_score_priority_can_change_order
      test_price_per_rating_*                 -> test_value_per_ovr_*
      (total_stats pada test_attributes_stored) -> stats list + stat_labels
    """

    # --- atribut dasar ---
    def test_attributes_stored(self):
        player = make_player(number=7, transfermarkt_id=418560, ea_id=239085)
        self.assertEqual(player.number, 7)
        self.assertEqual(player.transfermarkt_id, 418560)
        self.assertEqual(player.ea_id, 239085)
        self.assertEqual(player.league, "Serie A")
        self.assertEqual(player.value, 15_000_000)
        self.assertEqual(player.stats, [80, 70, 60, 75, 40, 65])

    def test_number_is_not_source_id(self):
        player = make_player(number=3, transfermarkt_id=999999)
        self.assertNotEqual(player.number, player.transfermarkt_id)

    def test_stats_list_is_copied(self):
        original = [80, 70, 60, 75, 40, 65]
        player = make_player(stats=original)
        original[0] = 1                       # mengubah list asli...
        self.assertEqual(player.stats[0], 80)  # ...tidak mengubah pemain

    def test_str_contains_number_name_club_league(self):
        text = str(make_player(number=12, name="Kylian Mbappé", club="Real Madrid",
                               league="La Liga"))
        self.assertIn("#12", text)
        self.assertIn("Kylian Mbappé", text)
        self.assertIn("Real Madrid", text)
        self.assertIn("La Liga", text)

    # --- posisi dan jenis kartu ---
    def test_position_group(self):
        self.assertEqual(make_player(position="ST").position_group(), "FWD")
        self.assertEqual(make_player(position="LW").position_group(), "FWD")
        self.assertEqual(make_player(position="RM").position_group(), "MID")
        self.assertEqual(make_player(position="CB").position_group(), "DEF")
        self.assertEqual(make_player(position="GK").position_group(), "GK")

    def test_position_group_unknown_code(self):
        self.assertEqual(make_player(position="XX").position_group(), "LAINNYA")

    def test_is_goalkeeper(self):
        self.assertTrue(make_player(position="GK").is_goalkeeper())
        self.assertFalse(make_player(position="CB").is_goalkeeper())

    def test_stat_labels_outfield_and_goalkeeper(self):
        self.assertEqual(make_player(position="ST").stat_labels(),
                         ["PAC", "SHO", "PAS", "DRI", "DEF", "PHY"])
        self.assertEqual(make_player(position="GK").stat_labels(),
                         ["DIV", "HAN", "KIC", "REF", "SPD", "POS"])

    def test_stat_labels_returns_copy(self):
        labels = make_player(position="GK").stat_labels()
        labels[0] = "XXX"
        self.assertEqual(GK_LABELS[0], "DIV")     # konstanta tidak berubah

    def test_is_same_card_type(self):
        keeper_a = make_player(position="GK")
        keeper_b = make_player(position="GK")
        striker = make_player(position="ST")
        defender = make_player(position="CB")
        self.assertTrue(keeper_a.is_same_card_type(keeper_b))
        self.assertTrue(striker.is_same_card_type(defender))
        self.assertFalse(keeper_a.is_same_card_type(striker))

    # --- atribut kemampuan ---
    def test_stat_by_index_normal(self):
        player = make_player(stats=[81, 72, 63, 74, 45, 66])
        self.assertEqual(player.stat_by_index(0), 81)
        self.assertEqual(player.stat_by_index(5), 66)

    def test_stat_by_index_invalid(self):
        player = make_player()
        self.assertIsNone(player.stat_by_index(-1))
        self.assertIsNone(player.stat_by_index(6))

    def test_stat_average(self):
        # (80 + 70 + 60 + 75 + 40 + 65) / 6 = 65.0
        self.assertAlmostEqual(make_player().stat_average(), 65.0)

    def test_stat_average_empty_no_division_by_zero(self):
        self.assertEqual(make_player(stats=[]).stat_average(), 0.0)

    # --- skor rekomendasi ---
    def test_score_without_priority_is_ovr(self):
        self.assertEqual(make_player(ovr=82).recommendation_score(None), 82.0)

    def test_score_with_priority(self):
        # 0.6 x 80 + 0.4 x 90 (PAC) = 84.0
        player = make_player(ovr=80, stats=[90, 70, 60, 75, 40, 65])
        self.assertAlmostEqual(player.recommendation_score(0), 84.0)

    def test_score_priority_can_change_order(self):
        fast = make_player(ovr=80, stats=[90, 70, 60, 75, 40, 65])
        slow = make_player(ovr=82, stats=[70, 70, 60, 75, 40, 65])
        self.assertGreater(slow.recommendation_score(None), fast.recommendation_score(None))
        self.assertAlmostEqual(slow.recommendation_score(0), 77.2)
        self.assertGreater(fast.recommendation_score(0), slow.recommendation_score(0))

    def test_score_goalkeeper_uses_goalkeeper_attribute(self):
        # Pada kiper, index 0 adalah DIV (Diving)
        keeper = make_player(position="GK", ovr=85, stats=[88, 82, 70, 87, 50, 80])
        self.assertAlmostEqual(keeper.recommendation_score(0), 0.6 * 85 + 0.4 * 88)

    def test_score_invalid_priority_raises(self):
        with self.assertRaises(ValueError):
            make_player().recommendation_score(6)

    # --- nilai pasar ---
    def test_value_in_millions(self):
        self.assertAlmostEqual(make_player(value=2_500_000).value_in_millions(), 2.5)

    def test_value_per_ovr_normal(self):
        # 15.000.000 / 75 = 200.000 euro per poin OVR
        self.assertAlmostEqual(make_player(value=15_000_000, ovr=75).value_per_ovr(), 200_000.0)

    def test_value_per_ovr_zero_ovr_no_crash(self):
        self.assertEqual(make_player(ovr=0).value_per_ovr(), 0.0)

    def test_is_affordable_boundary(self):
        player = make_player(value=10_000_000)
        self.assertTrue(player.is_affordable(10_000_000))    # sama dengan budget: boleh
        self.assertFalse(player.is_affordable(9_999_999))

    def test_million_to_euro(self):
        self.assertEqual(million_to_euro(15), 15_000_000)
        self.assertEqual(million_to_euro(2.5), 2_500_000)
        self.assertEqual(million_to_euro(0.1), 100_000)     # bukan 100000.00000000001
        self.assertIsInstance(million_to_euro(0.1), int)

    # --- usia ---
    def test_age_category_boundaries(self):
        self.assertEqual(make_player(age=21).age_category(), "Muda")
        self.assertEqual(make_player(age=22).age_category(), "Prima")
        self.assertEqual(make_player(age=29).age_category(), "Prima")
        self.assertEqual(make_player(age=30).age_category(), "Veteran")

    def test_age_limit_can_be_disabled(self):
        player = make_player(age=35)
        self.assertTrue(player.is_within_age_limit(None))   # filter nonaktif
        self.assertTrue(player.is_within_age_limit(35))     # batas tepat
        self.assertFalse(player.is_within_age_limit(34))


class TestPlayerCollection(unittest.TestCase):

    def setUp(self):
        self.collection = PlayerCollection([
            make_player(number=1, transfermarkt_id=5001),
            make_player(number=2, name="Pemain Dua", transfermarkt_id=5002),
        ])

    def test_count_and_str(self):
        self.assertEqual(self.collection.count(), 2)
        self.assertEqual(str(self.collection), "Koleksi 2 pemain")

    def test_find_by_number_found(self):
        self.assertEqual(self.collection.find_by_number(2).name, "Pemain Dua")

    def test_find_by_number_missing_returns_none(self):
        self.assertIsNone(self.collection.find_by_number(999))

    def test_find_by_transfermarkt_id(self):
        self.assertEqual(self.collection.find_by_transfermarkt_id(5002).number, 2)
        self.assertIsNone(self.collection.find_by_transfermarkt_id(2))  # 2 adalah nomor, bukan ID

    def test_empty_collection(self):
        empty = PlayerCollection([])
        self.assertTrue(empty.is_empty())
        self.assertEqual(empty.count(), 0)
        self.assertIsNone(empty.find_by_number(1))

    def test_add_player(self):
        self.collection.add(make_player(number=3))
        self.assertEqual(self.collection.count(), 3)


class TestModelsMatchDataset(unittest.TestCase):
    """Konstanta models.py harus cocok dengan isi fc_scout_players.csv (dibaca dengan csv)."""

    @classmethod
    def setUpClass(cls):
        folder = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(folder, CSV_FILE), encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            cls.header = reader.fieldnames
            cls.rows = list(reader)

    def test_required_columns_exist(self):
        self.assertEqual(len(REQUIRED_COLUMNS), 18)
        for column in REQUIRED_COLUMNS:
            self.assertIn(column, self.header)

    def test_league_names_match(self):
        leagues = set()
        for row in self.rows:
            leagues.add(row["league"])
        self.assertEqual(leagues, set(LEAGUE_NAMES))

    def test_positions_and_groups_match(self):
        for row in self.rows:
            self.assertIn(row["position"], POSITION_GROUPS)
            self.assertEqual(POSITION_GROUPS[row["position"]], row["position_group"])

    def test_stat_labels_match_card_type(self):
        for row in self.rows:
            if row["position_group"] == "GK":
                self.assertEqual(row["stat_labels"], "|".join(GK_LABELS))
            else:
                self.assertEqual(row["stat_labels"], "|".join(OUTFIELD_LABELS))

    def test_stat_columns_order(self):
        self.assertEqual(len(STAT_COLUMNS), STAT_COUNT)
        self.assertEqual(len(OUTFIELD_LABELS), STAT_COUNT)
        self.assertEqual(len(GK_LABELS), STAT_COUNT)
        for index in range(STAT_COUNT):
            self.assertEqual(STAT_COLUMNS[index].upper(), OUTFIELD_LABELS[index])


class TestTextUtils(unittest.TestCase):

    def test_remove_accents(self):
        self.assertEqual(remove_accents("Álvarez"), "Alvarez")
        self.assertEqual(remove_accents("Mbappé"), "Mbappe")

    def test_remove_accents_special_letters(self):
        self.assertEqual(remove_accents("Ødegaard"), "Odegaard")
        self.assertEqual(remove_accents("Łukasz"), "Lukasz")

    def test_clean_text_case_accent_spaces(self):
        self.assertEqual(clean_text("  Kylian   MBAPPÉ "), "kylian mbappe")

    def test_clean_text_hyphen(self):
        self.assertEqual(clean_text("Jean-Philippe"), "jean philippe")

    def test_clean_text_empty_and_none(self):
        self.assertEqual(clean_text(""), "")
        self.assertEqual(clean_text("    "), "")
        self.assertEqual(clean_text(None), "")

    def test_normalize_position_code_and_group(self):
        self.assertEqual(normalize_position(" st "), "ST")
        self.assertEqual(normalize_position("fwd"), "FWD")
        self.assertEqual(normalize_position("GK"), "GK")

    def test_normalize_position_invalid(self):
        self.assertIsNone(normalize_position("xyz"))
        self.assertIsNone(normalize_position(""))
        self.assertIsNone(normalize_position(None))

    def test_is_position_group(self):
        self.assertTrue(is_position_group("DEF"))
        self.assertFalse(is_position_group("CB"))

    def test_to_int_normal(self):
        self.assertEqual(to_int(" 25 "), 25)
        self.assertEqual(to_int("-3"), -3)
        self.assertEqual(to_int("0"), 0)

    def test_to_int_invalid(self):
        self.assertIsNone(to_int("abc"))
        self.assertIsNone(to_int("12.5"))
        self.assertIsNone(to_int(""))
        self.assertIsNone(to_int(None))

    def test_to_float_normal_and_comma(self):
        self.assertAlmostEqual(to_float("2.5"), 2.5)
        self.assertAlmostEqual(to_float("1,5"), 1.5)
        self.assertAlmostEqual(to_float("10"), 10.0)

    def test_to_float_invalid(self):
        self.assertIsNone(to_float("dua"))
        self.assertIsNone(to_float("   "))
        self.assertIsNone(to_float("nan"))
        self.assertIsNone(to_float("inf"))

    def test_shorten(self):
        self.assertEqual(shorten("Messi", 10), "Messi")              # lebih pendek
        self.assertEqual(shorten("Lewandowski", 11), "Lewandowski")  # tepat sama
        self.assertEqual(shorten("Roberto Firmino Barbosa", 15), "Roberto Firm...")

    def test_shorten_small_width(self):
        self.assertEqual(shorten("Benzema", 3), "Ben")
        self.assertEqual(shorten("Benzema", 0), "")

    # --- Migrasi langkah 3: dataset 2025/26 ---
    def test_format_euro_examples(self):
        self.assertEqual(format_euro(15000000), "EUR 15.000.000")
        self.assertEqual(format_euro(2500000), "EUR 2.500.000")
        self.assertEqual(format_euro(50000), "EUR 50.000")

    def test_format_euro_thousand_boundary(self):
        self.assertEqual(format_euro(0), "EUR 0")
        self.assertEqual(format_euro(999), "EUR 999")
        self.assertEqual(format_euro(1000), "EUR 1.000")
        self.assertEqual(format_euro(200000000), "EUR 200.000.000")  # nilai tertinggi di dataset

    def test_format_euro_float_and_negative(self):
        self.assertEqual(format_euro(2500000.4), "EUR 2.500.000")   # dibulatkan
        self.assertEqual(format_euro(-1500), "EUR -1.500")

    def test_format_euro_invalid_input(self):
        self.assertEqual(format_euro(None), "EUR -")
        self.assertEqual(format_euro("15000000"), "EUR -")   # teks bukan angka
        self.assertEqual(format_euro(True), "EUR -")
        self.assertEqual(format_euro(float("nan")), "EUR -")
        self.assertEqual(format_euro(float("inf")), "EUR -")

    def test_normalize_position_all_ea_codes(self):
        # Semua kode posisi EA FC 26 di models.py diterima, juga dalam huruf kecil
        for code in POSITION_GROUPS:
            self.assertEqual(normalize_position(" " + code.lower() + " "), code)
        for group in ["GK", "DEF", "MID", "FWD"]:
            self.assertEqual(normalize_position(group.lower()), group)

    def test_normalize_position_removed_and_malformed_codes(self):
        self.assertIsNone(normalize_position("SW"))    # kode FIFA lama, tidak ada di EA FC 26
        self.assertIsNone(normalize_position("RF"))
        self.assertIsNone(normalize_position("c b"))   # spasi di tengah
        self.assertIsNone(normalize_position("striker"))

    def test_to_int_and_to_float_accept_numbers(self):
        self.assertEqual(to_int(25), 25)
        self.assertAlmostEqual(to_float(2.5), 2.5)
        self.assertIsNone(to_int(2.5))                 # bukan bilangan bulat

    def test_number_conversion_rejects_tricky_input(self):
        self.assertIsNone(to_int(True))
        self.assertIsNone(to_float(False))
        self.assertIsNone(to_int("1_000"))
        self.assertIsNone(to_float("2_5"))
        self.assertIsNone(to_int("٣"))                 # digit Arab
        self.assertIsNone(to_float("２５"))            # digit lebar penuh
        self.assertIsNone(to_float("1.000,5"))         # pemisah ribuan tidak didukung

    def test_to_float_budget_boundaries(self):
        # Batas budget di models.py: 0,01 sampai 250 juta euro
        self.assertAlmostEqual(to_float("0,01"), 0.01)
        self.assertAlmostEqual(to_float("250"), 250.0)
        self.assertAlmostEqual(to_float(",5"), 0.5)


# ---------------------------------------------------------------
# Tahap 5: data_loader.py  (dimigrasi ke dataset 2025/26 pada langkah 4)
# ---------------------------------------------------------------
# Header lengkap 24 kolom seperti fc_scout_players.csv (termasuk kolom audit).
FULL_HEADER = [
    "transfermarkt_id", "ea_id", "name", "ea_name", "match_type",
    "league_code", "league", "club", "nationality", "age",
    "position", "position_group", "alt_positions", "tm_position",
    "market_value_eur", "ovr", "pac", "sho", "pas", "dri", "def", "phy",
    "stat_labels", "season",
]


def make_row(tm_id="1001", ea_id="2001", name="Tes Pemain", league="Serie A",
             club="FC Contoh", nationality="Indonesia", age="25", position="ST",
             group="FWD", value="15000000", ovr="75",
             stats=("80", "70", "60", "75", "40", "65"),
             labels="PAC|SHO|PAS|DRI|DEF|PHY"):
    """Membuat dict satu baris CSV (format 24 kolom) untuk menguji parse_row()."""
    return {
        "transfermarkt_id": tm_id, "ea_id": ea_id, "name": name,
        "ea_name": name, "match_type": "nama", "league_code": "IT1",
        "league": league, "club": club, "nationality": nationality, "age": age,
        "position": position, "position_group": group, "alt_positions": "-",
        "tm_position": "Centre-Forward", "market_value_eur": value, "ovr": ovr,
        "pac": stats[0], "sho": stats[1], "pas": stats[2], "dri": stats[3],
        "def": stats[4], "phy": stats[5], "stat_labels": labels,
        "season": "2025/26",
    }


def make_keeper_row(tm_id="3001", ea_id="4001", name="Kiper Tes"):
    return make_row(tm_id=tm_id, ea_id=ea_id, name=name, position="GK",
                    group="GK", stats=("85", "80", "70", "86", "45", "82"),
                    labels="DIV|HAN|KIC|REF|SPD|POS")


class TestDataLoader(unittest.TestCase):
    """
    Test loader untuk fc_scout_players.csv (24 kolom, 18 wajib).
    Pengganti test lama yang sudah tidak relevan:
      test_parse_row_range_boundaries (potensi, Total Stats) -> test_parse_row_rating_boundaries
      test_parse_row_zero_or_negative_value (juta, desimal)   -> test_parse_row_invalid_market_value
      test_load_real_dataset (ID berurutan)                    -> test_load_real_dataset (nomor + 2 ID unik)
    """

    def setUp(self):
        # Folder sementara; dihapus lagi di tearDown()
        self.folder = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.folder)

    def write_rows(self, file_name, rows, header=None, extra_lines=None, encoding="utf-8"):
        """Menulis list dict ke CSV sementara; extra_lines = baris teks mentah (rusak)."""
        if header is None:
            header = FULL_HEADER
        path = os.path.join(self.folder, file_name)
        with open(path, "w", encoding=encoding, newline="") as file:
            writer = csv.DictWriter(file, fieldnames=header, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
            if extra_lines is not None:
                for line in extra_lines:
                    file.write(line + "\r\n")
        return path

    # --- check_columns ---
    def test_check_columns_complete(self):
        self.assertEqual(check_columns(REQUIRED_COLUMNS), [])
        self.assertEqual(check_columns(FULL_HEADER), [])     # kolom audit boleh ada

    def test_check_columns_missing(self):
        header = ["transfermarkt_id", "ea_id", "name", "league", "club"]
        missing = check_columns(header)
        self.assertIn("market_value_eur", missing)
        self.assertIn("stat_labels", missing)
        self.assertEqual(len(missing), 13)

    def test_check_columns_none_header(self):
        self.assertEqual(len(check_columns(None)), 18)

    # --- parse_row: baris valid ---
    def test_parse_row_valid(self):
        player = parse_row(make_row(tm_id="418560", ea_id="239085",
                                    name="  Kylian Mbappé ", position=" st "), 5)
        self.assertEqual(player.number, 5)                   # nomor tampilan
        self.assertEqual(player.transfermarkt_id, 418560)    # ID sumber tetap
        self.assertEqual(player.ea_id, 239085)
        self.assertEqual(player.name, "Kylian Mbappé")       # spasi dibuang
        self.assertEqual(player.position, "ST")
        self.assertEqual(player.value, 15000000)
        self.assertIsInstance(player.value, int)             # euro bulat
        self.assertEqual(player.stats, [80, 70, 60, 75, 40, 65])

    def test_parse_row_valid_goalkeeper(self):
        player = parse_row(make_keeper_row(), 1)
        self.assertTrue(player.is_goalkeeper())
        self.assertEqual(player.stat_labels()[0], "DIV")
        self.assertEqual(player.stats[0], 85)

    # --- parse_row: baris tidak valid ---
    def test_parse_row_empty_cell(self):
        self.assertIsNone(parse_row(make_row(name="   "), 1))
        self.assertIsNone(parse_row(make_row(club=""), 1))
        self.assertIsNone(parse_row(make_row(stats=("80", "", "60", "75", "40", "65")), 1))

    def test_parse_row_invalid_source_ids(self):
        self.assertIsNone(parse_row(make_row(tm_id="0"), 1))
        self.assertIsNone(parse_row(make_row(tm_id="-5"), 1))
        self.assertIsNone(parse_row(make_row(tm_id="abc"), 1))
        self.assertIsNone(parse_row(make_row(ea_id="12.5"), 1))

    def test_parse_row_invalid_market_value(self):
        self.assertIsNone(parse_row(make_row(value="0"), 1))
        self.assertIsNone(parse_row(make_row(value="-100"), 1))
        self.assertIsNone(parse_row(make_row(value="15.5"), 1))       # juta desimal ditolak
        self.assertIsNone(parse_row(make_row(value="15000000.0"), 1))
        self.assertIsNone(parse_row(make_row(value="15jt"), 1))

    def test_parse_row_rating_boundaries(self):
        low = ("1", "1", "1", "1", "1", "1")
        high = ("99", "99", "99", "99", "99", "99")
        self.assertIsNotNone(parse_row(make_row(ovr="1", stats=low), 1))
        self.assertIsNotNone(parse_row(make_row(ovr="99", stats=high), 1))
        self.assertIsNone(parse_row(make_row(ovr="0"), 1))
        self.assertIsNone(parse_row(make_row(ovr="100"), 1))
        self.assertIsNone(parse_row(make_row(stats=("80", "70", "60", "75", "40", "100")), 1))
        self.assertIsNone(parse_row(make_row(stats=("0", "70", "60", "75", "40", "65")), 1))

    def test_parse_row_age_boundaries(self):
        self.assertIsNotNone(parse_row(make_row(age="14"), 1))
        self.assertIsNotNone(parse_row(make_row(age="50"), 1))
        self.assertIsNone(parse_row(make_row(age="13"), 1))
        self.assertIsNone(parse_row(make_row(age="51"), 1))
        self.assertIsNone(parse_row(make_row(age="dua puluh"), 1))

    def test_parse_row_unknown_position(self):
        self.assertIsNone(parse_row(make_row(position="XX"), 1))
        self.assertIsNone(parse_row(make_row(position="SW", group="DEF"), 1))   # kode FIFA lama

    def test_parse_row_wrong_position_group(self):
        self.assertIsNone(parse_row(make_row(position="ST", group="DEF"), 1))
        self.assertIsNone(parse_row(make_row(position="CB", group="FWD"), 1))

    def test_parse_row_wrong_stat_labels(self):
        keeper = make_keeper_row()
        keeper["stat_labels"] = "PAC|SHO|PAS|DRI|DEF|PHY"     # kiper dengan label pemain lapangan
        self.assertIsNone(parse_row(keeper, 1))
        self.assertIsNone(parse_row(make_row(labels="DIV|HAN|KIC|REF|SPD|POS"), 1))
        self.assertIsNone(parse_row(make_row(labels="PAC|SHO"), 1))

    def test_parse_row_unknown_league(self):
        self.assertIsNone(parse_row(make_row(league="Eredivisie"), 1))

    def test_parse_row_wrong_column_count(self):
        too_long = make_row()
        too_long[None] = ["kolom berlebih"]
        self.assertIsNone(parse_row(too_long, 1))
        too_short = make_row()
        too_short["stat_labels"] = None
        self.assertIsNone(parse_row(too_short, 1))

    # --- load_players ---
    def test_load_skips_and_counts_bad_rows(self):
        rows = [
            make_row(tm_id="1", ea_id="11", name="Valid Satu"),
            make_row(tm_id="2", ea_id="12", name="Sel Kosong", club=""),
            make_row(tm_id="3", ea_id="13", name="Nilai Nol", value="0"),
            make_row(tm_id="4", ea_id="14", name="Posisi Aneh", position="XX"),
            make_row(tm_id="5", ea_id="15", name="Grup Salah", group="MID"),
            make_row(tm_id="6", ea_id="16", name="OVR Salah", ovr="120"),
            make_keeper_row(tm_id="7", ea_id="17", name="Kiper Valid"),
            make_row(tm_id="8", ea_id="18", name="Valid Tiga"),
        ]
        path = self.write_rows("campuran.csv", rows, extra_lines=["99,98,Baris Pendek,Serie A"])
        players, skipped = load_players(path)
        self.assertEqual(len(players), 3)
        self.assertEqual(skipped, 6)
        names = []
        for player in players:
            names.append(player.name)
        self.assertEqual(names, ["Valid Satu", "Kiper Valid", "Valid Tiga"])

    def test_numbers_stay_sequential_after_skipped_rows(self):
        rows = [
            make_row(tm_id="500", ea_id="600", name="A"),
            make_row(tm_id="501", ea_id="601", name="Rusak", ovr="abc"),
            make_row(tm_id="502", ea_id="602", name="B"),
            make_row(tm_id="503", ea_id="603", name="Rusak", value=""),
            make_row(tm_id="504", ea_id="604", name="C"),
        ]
        players, skipped = load_players(self.write_rows("nomor.csv", rows))
        numbers = []
        tm_ids = []
        for player in players:
            numbers.append(player.number)
            tm_ids.append(player.transfermarkt_id)
        self.assertEqual(numbers, [1, 2, 3])               # tetap berurutan
        self.assertEqual(tm_ids, [500, 502, 504])           # ID sumber tidak berubah
        self.assertEqual(skipped, 2)

    def test_load_duplicate_transfermarkt_id(self):
        rows = [
            make_row(tm_id="777", ea_id="1", name="Pertama"),
            make_row(tm_id="777", ea_id="2", name="Ganda TM"),
            make_row(tm_id="778", ea_id="3", name="Lain"),
        ]
        players, skipped = load_players(self.write_rows("ganda_tm.csv", rows))
        self.assertEqual(len(players), 2)
        self.assertEqual(skipped, 1)
        self.assertEqual(players[0].name, "Pertama")       # baris pertama yang dipakai
        self.assertEqual(players[1].number, 2)

    def test_load_duplicate_ea_id(self):
        rows = [
            make_row(tm_id="1", ea_id="888", name="Pertama"),
            make_row(tm_id="2", ea_id="888", name="Ganda EA"),
        ]
        players, skipped = load_players(self.write_rows("ganda_ea.csv", rows))
        self.assertEqual(len(players), 1)
        self.assertEqual(skipped, 1)

    def test_load_only_required_columns(self):
        # File tanpa kolom audit tetap bisa dibaca (hanya 18 kolom wajib)
        path = self.write_rows("wajib_saja.csv", [make_row()], header=REQUIRED_COLUMNS)
        players, skipped = load_players(path)
        self.assertEqual(len(players), 1)
        self.assertEqual(skipped, 0)

    def test_load_header_only_returns_empty_list(self):
        players, skipped = load_players(self.write_rows("kosong_data.csv", []))
        self.assertEqual(players, [])
        self.assertEqual(skipped, 0)

    def test_load_with_bom_from_excel(self):
        path = self.write_rows("bom.csv", [make_row()], encoding="utf-8-sig")
        players, skipped = load_players(path)
        self.assertEqual(len(players), 1)
        self.assertEqual(players[0].transfermarkt_id, 1001)

    def test_load_missing_file_raises(self):
        with self.assertRaises(FileNotFoundError):
            load_players(os.path.join(self.folder, "tidak_ada.csv"))

    def test_load_missing_column_raises(self):
        header = []
        for column in FULL_HEADER:
            if column != "market_value_eur":
                header.append(column)
        path = self.write_rows("kolom_kurang.csv", [make_row()], header=header)
        with self.assertRaises(ValueError) as context:
            load_players(path)
        self.assertIn("market_value_eur", str(context.exception))

    def test_load_empty_file_raises(self):
        path = os.path.join(self.folder, "benar_benar_kosong.csv")
        open(path, "w").close()
        with self.assertRaises(ValueError):
            load_players(path)

    def test_load_non_utf8_file_raises(self):
        path = self.write_rows("latin1.csv", [make_row(name="Mbappé")], encoding="latin-1")
        with self.assertRaises(ValueError) as context:
            load_players(path)
        self.assertIn("UTF-8", str(context.exception))

    def test_load_real_dataset(self):
        folder = os.path.dirname(os.path.abspath(__file__))
        players, skipped = load_players(os.path.join(folder, CSV_FILE))
        self.assertEqual(len(players), 2000)
        self.assertEqual(skipped, 0)
        tm_ids = set()
        ea_ids = set()
        keepers = 0
        for index in range(len(players)):
            player = players[index]
            self.assertEqual(player.number, index + 1)       # nomor tampilan 1..2000
            tm_ids.add(player.transfermarkt_id)
            ea_ids.add(player.ea_id)
            if player.is_goalkeeper():
                keepers = keepers + 1
        self.assertEqual(len(tm_ids), 2000)                  # ID Transfermarkt unik
        self.assertEqual(len(ea_ids), 2000)                  # ID EA unik
        self.assertEqual(keepers, 223)

    def test_load_real_dataset_values_match_csv(self):
        folder = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(folder, CSV_FILE)
        players, skipped = load_players(path)
        with open(path, encoding="utf-8", newline="") as file:
            first_row = next(csv.DictReader(file))
        first = players[0]
        self.assertEqual(first.transfermarkt_id, int(first_row["transfermarkt_id"]))
        self.assertEqual(first.value, int(first_row["market_value_eur"]))
        self.assertEqual(first.ovr, int(first_row["ovr"]))
        self.assertEqual(first.stats[5], int(first_row["phy"]))


# ---------------------------------------------------------------
# Tahap 6: analysis.py  (dimigrasi ke dataset 2025/26 pada langkah 5)
# ---------------------------------------------------------------
def scout_player(number, name, position="ST", age=25, ovr=75, value=10_000_000,
                 stats=None, league="Serie A", club="Klub Uji", nationality="Brazil"):
    """Player contoh untuk test analysis (ID sumber dibuat dari nomor)."""
    if stats is None:
        stats = [70, 70, 70, 70, 70, 70]
    return Player(number, 100000 + number, 200000 + number, name, league, club,
                  nationality, age, position, value, ovr, stats)


def get_numbers(players):
    """Mengambil list nomor tampilan dari list pemain, agar hasil mudah dicek."""
    numbers = []
    for player in players:
        numbers.append(player.number)
    return numbers


class TestAnalysis(unittest.TestCase):
    """
    Test analysis.py untuk dataset 2025/26.
    Pengganti test lama yang sudah tidak relevan:
      test_is_better_rating_then_potential   -> test_is_better_ovr_then_value
      test_recommend_min_rating_and_potential -> test_recommend_min_ovr_boundary
      test_compare_rating_and_value (growth)   -> test_compare_outfield_players
      test_compare_total_stats_same_group      -> test_compare_two_goalkeepers
      test_compare_total_stats_different_group -> test_compare_goalkeeper_vs_outfield
      test_summarize_by_group (FWD 3 pemain)   -> test_summarize_by_group_* dan *_league_*
    """

    def setUp(self):
        self.players = [
            scout_player(1, "Kylian Mbappé", "ST", 27, 91, 180_000_000,
                         [97, 90, 80, 92, 36, 77], "La Liga", "Real Madrid", "France"),
            scout_player(2, "Jean-Philippe Mateta", "ST", 28, 78, 25_000_000,
                         [80, 78, 60, 72, 35, 85], "Premier League", "Crystal Palace", "France"),
            scout_player(3, "Muda Berbakat", "ST", 19, 70, 3_000_000,
                         [95, 68, 60, 72, 30, 60], "Serie A", "Klub Kecil", "Indonesia"),
            scout_player(4, "Virgil van Dijk", "CB", 34, 90, 15_000_000,
                         [72, 60, 71, 72, 91, 86], "Premier League", "Liverpool FC", "Netherlands"),
            scout_player(5, "Thibaut Courtois", "GK", 33, 89, 20_000_000,
                         [85, 89, 76, 90, 46, 88], "La Liga", "Real Madrid", "Belgium"),
            scout_player(6, "Kiper Murah", "GK", 24, 72, 1_000_000,
                         [74, 70, 65, 75, 40, 70], "Serie A", "Klub Kecil", "Spain"),
            scout_player(7, "Martin Ødegaard", "CAM", 27, 87, 80_000_000,
                         [70, 78, 89, 87, 60, 65], "Premier League", "Arsenal FC", "Norway"),
        ]

    # --- average, matches_position, filter_by_league ---
    def test_average_normal(self):
        self.assertAlmostEqual(average([70, 80, 90]), 80.0)

    def test_average_empty_list_no_division_by_zero(self):
        self.assertEqual(average([]), 0.0)

    def test_matches_position_code_and_group(self):
        striker = self.players[1]
        self.assertTrue(matches_position(striker, "ST"))
        self.assertTrue(matches_position(striker, "FWD"))
        self.assertFalse(matches_position(striker, "CB"))
        self.assertFalse(matches_position(striker, "DEF"))

    def test_filter_by_league(self):
        self.assertEqual(get_numbers(filter_by_league(self.players, "  la   LIGA ")), [1, 5])
        self.assertEqual(filter_by_league(self.players, "Eredivisie"), [])
        self.assertEqual(filter_by_league(self.players, "   "), [])

    # --- search_players ---
    def test_search_name_ignores_case_accent_spaces(self):
        self.assertEqual(get_numbers(search_players(self.players, "nama", "  ODEGAARD ")), [7])
        self.assertEqual(get_numbers(search_players(self.players, "nama", "mbappe")), [1])

    def test_search_name_ignores_hyphen(self):
        self.assertEqual(get_numbers(search_players(self.players, "nama", "jean philippe")), [2])

    def test_search_club_partial_sorted_by_ovr(self):
        # Real Madrid: Mbappé (91) di atas Courtois (89)
        self.assertEqual(get_numbers(search_players(self.players, "klub", "real")), [1, 5])

    def test_search_country(self):
        self.assertEqual(get_numbers(search_players(self.players, "negara", "france")), [1, 2])

    def test_search_league(self):
        # Premier League: Van Dijk 90, Ødegaard 87, Mateta 78
        self.assertEqual(get_numbers(search_players(self.players, "liga", "premier league")),
                         [4, 7, 2])
        self.assertEqual(get_numbers(search_players(self.players, "liga", " LA LIGA ")), [1, 5])

    def test_search_league_requires_full_name(self):
        self.assertEqual(search_players(self.players, "liga", "liga"), [])

    def test_search_position_code_and_group(self):
        self.assertEqual(get_numbers(search_players(self.players, "posisi", "st")), [1, 2, 3])
        self.assertEqual(get_numbers(search_players(self.players, "posisi", "FWD")), [1, 2, 3])
        self.assertEqual(get_numbers(search_players(self.players, "posisi", "gk")), [5, 6])
        self.assertEqual(get_numbers(search_players(self.players, "posisi", "MID")), [7])

    def test_search_same_ovr_higher_value_first(self):
        players = [scout_player(1, "Murah", ovr=80, value=5_000_000),
                   scout_player(2, "Mahal", ovr=80, value=9_000_000)]
        self.assertEqual(get_numbers(search_players(players, "posisi", "ST")), [2, 1])

    def test_search_no_result(self):
        self.assertEqual(search_players(self.players, "nama", "ronaldinho"), [])

    def test_search_bad_input_returns_empty(self):
        self.assertEqual(search_players(self.players, "nama", "   "), [])
        self.assertEqual(search_players(self.players, "posisi", "SW"), [])
        self.assertEqual(search_players(self.players, "warna", "merah"), [])
        self.assertEqual(search_players([], "nama", "messi"), [])

    # --- is_better & sort_players ---
    def test_is_better_ovr_then_value(self):
        a = scout_player(1, "A", ovr=80, value=9_000_000)
        b = scout_player(2, "B", ovr=80, value=5_000_000)
        self.assertTrue(is_better(a, b, "ovr"))
        self.assertFalse(is_better(b, a, "ovr"))

    def test_is_better_score_tie_cheaper_first(self):
        cheap = scout_player(1, "Murah", ovr=80, value=2_000_000)
        pricey = scout_player(2, "Mahal", ovr=80, value=9_000_000)
        self.assertTrue(is_better(cheap, pricey, "skor"))
        self.assertFalse(is_better(pricey, cheap, "skor"))

    def test_is_better_unknown_rule(self):
        self.assertFalse(is_better(self.players[0], self.players[1], "warna"))

    def test_sort_players_by_score_without_priority(self):
        players = [
            scout_player(1, "OVR 70", ovr=70, value=1_000_000),
            scout_player(2, "OVR 75 mahal", ovr=75, value=9_000_000),
            scout_player(3, "OVR 80", ovr=80, value=5_000_000),
            scout_player(4, "OVR 75 murah", ovr=75, value=2_000_000),
        ]
        self.assertEqual(get_numbers(sort_players(players, "skor")), [3, 4, 2, 1])

    def test_sort_players_priority_changes_order(self):
        strikers = [self.players[0], self.players[1], self.players[2]]
        # Tanpa prioritas: OVR 91, 78, 70
        self.assertEqual(get_numbers(sort_players(strikers, "skor")), [1, 2, 3])
        # Prioritas PAC: Mbappé 93.4, Muda 80.0, Mateta 78.8
        self.assertEqual(get_numbers(sort_players(strikers, "skor", 0)), [1, 3, 2])

    def test_sort_players_does_not_change_original(self):
        players = [scout_player(1, "A", ovr=60), scout_player(2, "B", ovr=90)]
        result = sort_players(players, "ovr")
        self.assertEqual(get_numbers(result), [2, 1])
        self.assertEqual(get_numbers(players), [1, 2])

    def test_sort_players_empty_and_single(self):
        self.assertEqual(sort_players([], "skor"), [])
        self.assertEqual(get_numbers(sort_players([scout_player(7, "Solo")], "skor")), [7])

    # --- recommend_players ---
    def test_recommend_normal_order(self):
        result = recommend_players(self.players, "FWD", 200_000_000, 60)
        self.assertEqual(get_numbers(result), [1, 2, 3])

    def test_recommend_position_filter(self):
        self.assertEqual(get_numbers(recommend_players(self.players, "CB", 200_000_000, 1)), [4])
        self.assertEqual(get_numbers(recommend_players(self.players, "MID", 200_000_000, 1)), [7])

    def test_recommend_budget_exact_limit_included(self):
        result = recommend_players(self.players, "ST", 25_000_000, 60)
        self.assertEqual(get_numbers(result), [2, 3])    # Mateta bernilai tepat 25 juta
        result = recommend_players(self.players, "ST", 24_999_999, 60)
        self.assertEqual(get_numbers(result), [3])

    def test_recommend_budget_is_in_euro_not_million(self):
        # Budget 25 (euro) bukan 25 juta: tidak ada pemain semurah itu
        self.assertEqual(recommend_players(self.players, "ST", 25, 1), [])

    def test_recommend_age_filter_optional(self):
        self.assertEqual(get_numbers(recommend_players(self.players, "FWD", 200_000_000, 60,
                                                       max_age=None)), [1, 2, 3])
        self.assertEqual(get_numbers(recommend_players(self.players, "FWD", 200_000_000, 60,
                                                       max_age=27)), [1, 3])   # batas tepat 27
        self.assertEqual(get_numbers(recommend_players(self.players, "FWD", 200_000_000, 60,
                                                       max_age=19)), [3])

    def test_recommend_min_ovr_boundary(self):
        self.assertEqual(get_numbers(recommend_players(self.players, "FWD", 200_000_000, 78)), [1, 2])
        self.assertEqual(get_numbers(recommend_players(self.players, "FWD", 200_000_000, 79)), [1])

    def test_recommend_with_priority_attribute(self):
        result = recommend_players(self.players, "FWD", 200_000_000, 60, priority_index=0)
        self.assertEqual(get_numbers(result), [1, 3, 2])    # prioritas PAC

    def test_recommend_goalkeeper_priority_uses_div(self):
        result = recommend_players(self.players, "GK", 200_000_000, 60, priority_index=0)
        self.assertEqual(get_numbers(result), [5, 6])
        self.assertAlmostEqual(result[0].recommendation_score(0), 0.6 * 89 + 0.4 * 85)

    def test_recommend_score_tie_cheaper_first(self):
        players = [scout_player(1, "Mahal", ovr=80, value=9_000_000),
                   scout_player(2, "Murah", ovr=80, value=2_000_000)]
        self.assertEqual(get_numbers(recommend_players(players, "ST", 10_000_000, 1)), [2, 1])

    def test_recommend_never_mixes_goalkeepers(self):
        for player in recommend_players(self.players, "GK", 200_000_000, 1):
            self.assertTrue(player.is_goalkeeper())
        for group in ["DEF", "MID", "FWD"]:
            for player in recommend_players(self.players, group, 200_000_000, 1):
                self.assertFalse(player.is_goalkeeper())

    def test_recommend_no_result(self):
        self.assertEqual(recommend_players(self.players, "GK", 500_000, 60), [])
        self.assertEqual(recommend_players(self.players, "FWD", 200_000_000, 95), [])
        self.assertEqual(recommend_players([], "FWD", 200_000_000, 1), [])

    def test_recommend_top_n_slicing(self):
        self.assertEqual(get_numbers(recommend_players(self.players, "FWD", 200_000_000, 1,
                                                       top_n=2)), [1, 2])
        self.assertEqual(recommend_players(self.players, "FWD", 200_000_000, 1, top_n=0), [])

    def test_recommend_invalid_priority_raises(self):
        with self.assertRaises(ValueError):
            recommend_players(self.players, "FWD", 200_000_000, 1, priority_index=6)

    # --- compare_players ---
    def find_row(self, rows, label):
        for row in rows:
            if row["label"] == label:
                return row
        return None

    def test_compare_outfield_players(self):
        rows = compare_players(self.players[0], self.players[1])   # Mbappé vs Mateta
        self.assertEqual(self.find_row(rows, "OVR")["winner"], "A")
        self.assertEqual(self.find_row(rows, "PAC")["winner"], "A")
        self.assertEqual(self.find_row(rows, "PHY")["winner"], "B")
        self.assertEqual(self.find_row(rows, "Usia")["note"], "Pemain A lebih muda")
        self.assertEqual(self.find_row(rows, "Nilai Pasar")["note"], "Pemain B lebih murah")
        self.assertEqual(self.find_row(rows, "Nilai Pasar")["a"], "EUR 180.000.000")
        self.assertEqual(count_advantages(rows), (6, 1))    # OVR + 5 atribut vs PHY

    def test_compare_two_goalkeepers(self):
        rows = compare_players(self.players[4], self.players[5])   # Courtois vs Kiper Murah
        self.assertIsNone(self.find_row(rows, "PAC"))              # tidak ada label lapangan
        self.assertEqual(self.find_row(rows, "DIV")["winner"], "A")
        self.assertEqual(self.find_row(rows, "POS")["a"], "88")
        self.assertEqual(count_advantages(rows), (7, 0))

    def test_compare_goalkeeper_vs_outfield(self):
        rows = compare_players(self.players[0], self.players[4])   # Mbappé vs Courtois
        row = self.find_row(rows, "PAC/DIV")
        self.assertEqual(row["winner"], "")
        self.assertEqual(row["a"], "PAC 97")
        self.assertEqual(row["b"], "DIV 85")
        self.assertIn("Tidak dibandingkan", row["note"])
        self.assertIn("Tidak dibandingkan", self.find_row(rows, "Rata-rata Atribut")["note"])
        self.assertEqual(self.find_row(rows, "OVR")["winner"], "A")  # OVR tetap dibandingkan
        self.assertEqual(count_advantages(rows), (1, 0))

    def test_compare_stat_average_is_info_only(self):
        rows = compare_players(self.players[0], self.players[1])
        row = self.find_row(rows, "Rata-rata Atribut")
        self.assertEqual(row["winner"], "")
        self.assertEqual(row["note"], "Pemain A lebih tinggi")

    def test_compare_identical_values_are_equal(self):
        rows = compare_players(scout_player(1, "Kembar A"), scout_player(2, "Kembar B"))
        self.assertEqual(self.find_row(rows, "OVR")["note"], "Sama")
        self.assertEqual(self.find_row(rows, "SHO")["note"], "Sama")
        self.assertEqual(count_advantages(rows), (0, 0))

    # --- ringkasan ---
    def test_summarize_by_league(self):
        summary = summarize_by_league(self.players)
        keys = []
        for row in summary:
            keys.append(row["key"])
        self.assertEqual(keys, ["Premier League", "La Liga", "Serie A", "Bundesliga", "Ligue 1"])
        la_liga = summary[1]
        self.assertEqual(la_liga["count"], 2)
        self.assertAlmostEqual(la_liga["avg_ovr"], 90.0)
        self.assertAlmostEqual(la_liga["avg_value"], 100_000_000.0)
        self.assertEqual(la_liga["best_player"].number, 1)
        self.assertIsNone(la_liga["stat_averages"])      # liga mencampur kiper + lapangan

    def test_summarize_league_without_players(self):
        bundesliga = summarize_by_league(self.players)[3]
        self.assertEqual(bundesliga["count"], 0)
        self.assertEqual(bundesliga["avg_value"], 0.0)
        self.assertIsNone(bundesliga["best_player"])

    def test_summarize_by_group_goalkeeper_labels(self):
        gk = summarize_by_group(self.players)[0]
        self.assertEqual(gk["key"], "GK")
        self.assertEqual(gk["count"], 2)
        self.assertEqual(gk["stat_labels"], ["DIV", "HAN", "KIC", "REF", "SPD", "POS"])
        self.assertAlmostEqual(gk["stat_averages"][0], (85 + 74) / 2)   # rata-rata DIV
        self.assertEqual(gk["best_player"].number, 5)

    def test_summarize_by_group_outfield_labels(self):
        fwd = summarize_by_group(self.players)[3]
        self.assertEqual(fwd["key"], "FWD")
        self.assertEqual(fwd["count"], 3)
        self.assertEqual(fwd["stat_labels"][0], "PAC")
        self.assertAlmostEqual(fwd["avg_age"], (27 + 28 + 19) / 3)
        self.assertAlmostEqual(fwd["stat_averages"][0], (97 + 80 + 95) / 3)

    def test_summarize_groups_in_league(self):
        summary = summarize_groups_in_league(self.players, "Premier League")
        counts = []
        for row in summary:
            counts.append(row["count"])
        self.assertEqual(counts, [0, 1, 1, 1])           # GK, DEF, MID, FWD
        self.assertIsNone(summary[0]["stat_averages"])   # grup kosong
        self.assertIsNone(summary[0]["best_player"])
        self.assertEqual(summary[1]["best_player"].number, 4)

    def test_summarize_best_player_tie_higher_value(self):
        players = [scout_player(1, "Murah", ovr=85, value=5_000_000),
                   scout_player(2, "Mahal", ovr=85, value=50_000_000)]
        self.assertEqual(summarize_by_group(players)[3]["best_player"].number, 2)

    def test_summarize_empty_list(self):
        for row in summarize_by_league([]) + summarize_by_group([]):
            self.assertEqual(row["count"], 0)
            self.assertEqual(row["avg_ovr"], 0.0)
            self.assertIsNone(row["stat_averages"])


class TestAnalysisOnRealDataset(unittest.TestCase):
    """
    Menjalankan keempat fitur pada fc_scout_players.csv.
    Setiap test memastikan hasilnya TIDAK kosong sebelum memeriksa isinya,
    supaya tidak ada test yang lulus hanya karena daftar hasil kosong.
    """

    @classmethod
    def setUpClass(cls):
        folder = os.path.dirname(os.path.abspath(__file__))
        cls.players, skipped = load_players(os.path.join(folder, CSV_FILE))

    def find_player(self, name):
        for player in self.players:
            if player.name == name:
                return player
        self.fail("Pemain tidak ditemukan di dataset: " + name)

    def assert_sorted_by_ovr(self, results):
        for i in range(1, len(results)):
            before = results[i - 1]
            after = results[i]
            self.assertTrue(before.ovr > after.ovr or
                            (before.ovr == after.ovr and before.value >= after.value))

    def test_search_goalkeepers_on_real_data(self):
        results = search_players(self.players, "posisi", "GK")
        self.assertEqual(len(results), 223)
        self.assert_sorted_by_ovr(results)

    def test_search_leagues_on_real_data(self):
        expected = {"Premier League": 450, "La Liga": 392, "Serie A": 421,
                    "Bundesliga": 390, "Ligue 1": 347}
        total = 0
        for league in LEAGUE_NAMES:
            results = search_players(self.players, "liga", league)
            self.assertEqual(len(results), expected[league])
            self.assert_sorted_by_ovr(results)
            total = total + len(results)
        self.assertEqual(total, 2000)

    def test_search_name_on_real_data(self):
        results = search_players(self.players, "nama", "mbappe")
        self.assertGreater(len(results), 0)
        self.assertEqual(results[0].name, "Kylian Mbappé")

    def check_recommendation(self, position, budget_eur, min_ovr, max_age, priority_index):
        """Memeriksa filter, urutan, dan bahwa tidak ada kandidat lebih baik yang terlewat."""
        result = recommend_players(self.players, position, budget_eur, min_ovr,
                                   max_age, priority_index, 10)
        self.assertGreater(len(result), 0)                  # wajib ada kandidat
        for player in result:
            self.assertTrue(matches_position(player, position))
            self.assertLessEqual(player.value, budget_eur)
            self.assertGreaterEqual(player.ovr, min_ovr)
            self.assertTrue(player.is_within_age_limit(max_age))
        for i in range(1, len(result)):
            before = result[i - 1].recommendation_score(priority_index)
            after = result[i].recommendation_score(priority_index)
            self.assertGreaterEqual(before, after)
            if before == after:
                self.assertLessEqual(result[i - 1].value, result[i].value)
        # Tidak boleh ada pemain lolos filter yang skornya melebihi pemain terakhir
        chosen = set(get_numbers(result))
        lowest = result[-1].recommendation_score(priority_index)
        for player in self.players:
            if (player.number not in chosen and matches_position(player, position)
                    and player.value <= budget_eur and player.ovr >= min_ovr
                    and player.is_within_age_limit(max_age)):
                self.assertLessEqual(player.recommendation_score(priority_index), lowest)
        return result

    def test_recommend_forwards_with_priority_on_real_data(self):
        result = self.check_recommendation("FWD", 30_000_000, 75, 25, 0)   # prioritas PAC
        self.assertEqual(len(result), 10)

    def test_recommend_without_priority_or_age_limit_on_real_data(self):
        result = self.check_recommendation("CB", 10_000_000, 70, None, None)
        for player in result:
            self.assertEqual(player.recommendation_score(None), float(player.ovr))

    def test_recommend_goalkeepers_on_real_data(self):
        result = self.check_recommendation("GK", 5_000_000, 70, None, 3)    # prioritas REF
        for player in result:
            self.assertTrue(player.is_goalkeeper())

    def test_compare_on_real_data(self):
        mbappe = self.find_player("Kylian Mbappé")
        haaland = self.find_player("Erling Haaland")
        courtois = self.find_player("Thibaut Courtois")
        rows = compare_players(mbappe, haaland)
        wins_a, wins_b = count_advantages(rows)
        self.assertGreater(wins_a + wins_b, 0)
        rows = compare_players(mbappe, courtois)
        self.assertEqual(count_advantages(rows), (1, 0))     # hanya OVR yang dibandingkan

    def test_summary_on_real_data(self):
        league_total = 0
        for row in summarize_by_league(self.players):
            league_total = league_total + row["count"]
            group_total = 0
            for group_row in summarize_groups_in_league(self.players, row["key"]):
                group_total = group_total + group_row["count"]
            self.assertEqual(group_total, row["count"])       # grup dalam liga = total liga
        self.assertEqual(league_total, 2000)
        groups = summarize_by_group(self.players)
        self.assertEqual(groups[0]["count"], 223)
        self.assertEqual(groups[0]["stat_labels"][0], "DIV")
        self.assertEqual(len(groups[0]["stat_averages"]), 6)


# ---------------------------------------------------------------
# Tahap 7: main.py  (dimigrasi ke dataset 2025/26 pada langkah 6)
# ---------------------------------------------------------------
def run_with_inputs(function, inputs, *args):
    """
    Menjalankan function dengan input() palsu (daftar jawaban berurutan)
    dan menangkap semua print() sebagai teks. Mengembalikan (hasil, teks_output).
    """
    output = io.StringIO()
    with patch("builtins.input", side_effect=inputs):
        with redirect_stdout(output):
            result = function(*args)
    return result, output.getvalue()


def sample_collection():
    """Koleksi kecil untuk menguji alur menu (nomor 1-5)."""
    return PlayerCollection([
        scout_player(1, "Kylian Mbappé", "ST", 27, 91, 180_000_000,
                     [97, 90, 80, 92, 36, 77], "La Liga", "Real Madrid", "France"),
        scout_player(2, "Jean-Philippe Mateta", "ST", 28, 78, 25_000_000,
                     [80, 78, 60, 72, 35, 85], "Premier League", "Crystal Palace", "France"),
        scout_player(3, "Muda Berbakat", "ST", 19, 70, 3_000_000,
                     [95, 68, 60, 72, 30, 60], "Serie A", "Klub Kecil", "Indonesia"),
        scout_player(4, "Thibaut Courtois", "GK", 33, 89, 15_000_000,
                     [85, 89, 76, 90, 46, 88], "La Liga", "Real Madrid", "Belgium"),
        scout_player(5, "Kiper Murah", "GK", 24, 72, 1_000_000,
                     [74, 70, 65, 75, 40, 70], "Serie A", "Klub Kecil", "Spain"),
    ])


class TestMainHelpers(unittest.TestCase):
    """
    Fungsi input di main.py memanggil input(). Di sini input() diganti
    sementara dengan patch(): side_effect berisi daftar jawaban yang
    "diketik" berurutan. Output print() ditangkap untuk diperiksa,
    atau diganti agar layar test tetap bersih.
    Test lama yang disesuaikan:
      test_player_row_aligned_with_header        -> format baru (No., Liga, EUR)
      test_recommendation_row_aligned_with_header -> kolom prioritas + skor
      test_summary_row_empty_group               -> kunci ringkasan baru
    """

    def setUp(self):
        self.long_player = scout_player(
            1234, "Roberto Firmino Barbosa de Oliveira Junior", "ST", 30, 83, 200_000_000,
            [80, 81, 79, 84, 50, 77], "Premier League",
            "Wolverhampton Wanderers Football Club", "Korea Republic Selatan")

    # --- tabel rata ---
    def test_player_row_aligned_with_header(self):
        header = format_player_header()
        row = format_player_row(self.long_player)
        self.assertEqual(len(row), len(header))
        self.assertIn("...", row)                       # nama dan klub panjang dipotong
        self.assertIn("EUR 200.000.000", row)
        self.assertIn("Premier League", row)
        self.assertTrue(row.startswith(" 1234"))         # nomor tampilan, bukan ID sumber

    def test_recommendation_row_aligned_with_header(self):
        for priority_index, label in [(None, "Prio"), (0, "PAC")]:
            header = format_recommendation_header(label)
            row = format_recommendation_row(10, self.long_player, priority_index)
            self.assertEqual(len(row), len(header))

    def test_recommendation_row_shows_score(self):
        row = format_recommendation_row(1, self.long_player, 0)
        # 0.6 x 83 + 0.4 x 80 = 81.8
        self.assertIn(" 80 ", row)
        self.assertIn("81.8", row)
        row = format_recommendation_row(1, self.long_player, None)
        self.assertIn("83.0", row)                       # tanpa prioritas: skor = OVR

    def test_summary_row_empty_group(self):
        row = {"key": "MID", "count": 0, "avg_age": 0.0, "avg_ovr": 0.0,
               "avg_value": 0.0, "best_player": None, "stat_labels": OUTFIELD_LABELS,
               "stat_averages": None}
        self.assertTrue(format_summary_row(row).endswith("-"))
        self.assertEqual(format_stat_average_row(row), "MID   -")

    def test_summary_row_shows_euro_and_best_player(self):
        row = summarize_by_group(sample_collection().get_all())[0]    # GK
        text = format_summary_row(row)
        self.assertIn("EUR 8.000.000", text)             # (15 juta + 1 juta) / 2
        self.assertIn("Thibaut Courtois (89)", text)

    def test_stat_average_row_goalkeeper_labels(self):
        row = summarize_by_group(sample_collection().get_all())[0]
        text = format_stat_average_row(row)
        self.assertIn("DIV  79.5", text)                 # (85 + 74) / 2
        self.assertNotIn("PAC", text)

    def test_print_note_splits_long_text(self):
        result, output = run_with_inputs(print_note, [], "Kalimat satu. " + "x" * 120)
        self.assertEqual(output.splitlines()[0], "Kalimat satu.")
        result, output = run_with_inputs(print_note, [], "Pendek. Tetap satu baris.")
        self.assertEqual(len(output.splitlines()), 1)

    def test_compare_row_goalkeeper_vs_outfield(self):
        players = sample_collection()
        rows = compare_players(players.find_by_number(1), players.find_by_number(4))
        texts = []
        for row in rows:
            texts.append(format_compare_row(row["label"], row["a"], row["b"], row["note"]))
        joined = "\n".join(texts)
        for text in texts:
            self.assertLessEqual(len(text), LINE_WIDTH)   # muat di lebar tabel
        self.assertIn("PAC/DIV", joined)
        self.assertIn("Tidak dibandingkan", joined)

    # --- validasi input (test lama, tetap berlaku) ---
    @patch("builtins.print")
    @patch("builtins.input", side_effect=["", "abc", "150", "25"])
    def test_ask_int_retries_until_valid(self, mock_input, mock_print):
        self.assertEqual(ask_int("Usia: ", 14, 50), 25)
        self.assertEqual(mock_input.call_count, 4)      # 3 input salah + 1 benar

    @patch("builtins.print")
    @patch("builtins.input", side_effect=[""])
    def test_ask_int_optional_empty_returns_none(self, mock_input, mock_print):
        self.assertIsNone(ask_int("Usia maksimal: ", 14, 50, allow_empty=True))

    @patch("builtins.print")
    @patch("builtins.input", side_effect=["mahal", "-1", "2,5"])
    def test_ask_float_accepts_comma(self, mock_input, mock_print):
        self.assertAlmostEqual(ask_float("Budget: ", 0.01, 200.0), 2.5)

    @patch("builtins.print")
    @patch("builtins.input", side_effect=["winger", " fwd "])
    def test_ask_position_retries(self, mock_input, mock_print):
        self.assertEqual(ask_position("Posisi: "), "FWD")

    @patch("builtins.print")
    @patch("builtins.input", side_effect=["9", "satu", " 2 "])
    def test_ask_choice_retries(self, mock_input, mock_print):
        self.assertEqual(ask_choice("Pilih: ", ["0", "1", "2"]), "2")

    # --- input baru ---
    def test_ask_budget_converts_million_to_euro(self):
        budget, output = run_with_inputs(ask_budget_euro, ["", "abc", "0", "2,5"])
        self.assertEqual(budget, 2_500_000)
        self.assertIsInstance(budget, int)
        self.assertIn("Budget: EUR 2.500.000", output)

    def test_ask_budget_upper_boundary(self):
        budget, output = run_with_inputs(ask_budget_euro, ["250,01", "250"])
        self.assertEqual(budget, 250_000_000)
        self.assertIn("antara 0.01 dan 250.", output)    # 250,01 ditolak dulu

    def test_ask_priority_outfield(self):
        index, output = run_with_inputs(ask_priority, ["7", "x", "1"],
                                        priority_labels_for("FWD"))
        self.assertEqual(index, 0)
        self.assertIn("1. PAC", output)
        self.assertNotIn("DIV", output)

    def test_ask_priority_goalkeeper_and_none(self):
        index, output = run_with_inputs(ask_priority, ["4"], priority_labels_for("GK"))
        self.assertEqual(index, 3)                       # 4 = REF
        self.assertIn("4. REF", output)
        index, output = run_with_inputs(ask_priority, ["0"], priority_labels_for("GK"))
        self.assertIsNone(index)

    def test_ask_league(self):
        league, output = run_with_inputs(ask_league, ["6", "", "2"])
        self.assertEqual(league, "La Liga")
        self.assertIn("Pilihan tidak tersedia", output)

    # --- memilih pemain dengan nomor tampilan ---
    def test_pick_player_by_number(self):
        player, output = run_with_inputs(pick_player, ["2"], sample_collection(), "A")
        self.assertEqual(player.name, "Jean-Philippe Mateta")
        self.assertIn("Dipilih: #2", output)

    def test_pick_player_rejects_unknown_number_and_source_id(self):
        player, output = run_with_inputs(pick_player, ["", "9999", "100001", "3"],
                                         sample_collection(), "A")
        self.assertEqual(player.number, 3)
        self.assertIn("No. 9999 tidak ditemukan", output)
        self.assertIn("No. 100001 tidak ditemukan", output)   # ID Transfermarkt pemain 1
        self.assertIn("bukan ID Transfermarkt", output)

    def test_pick_player_by_name_then_number(self):
        player, output = run_with_inputs(pick_player, ["zzz", "mbappe", "1"],
                                         sample_collection(), "B")
        self.assertEqual(player.number, 1)
        self.assertIn("Tidak ada pemain dengan nama 'zzz'", output)
        self.assertIn("No.", output)
        self.assertIn("Kylian Mbappé", output)

    def test_pick_player_cancel(self):
        player, output = run_with_inputs(pick_player, ["0"], sample_collection(), "A")
        self.assertIsNone(player)

    # --- alur empat fitur (simulasi input) ---
    def test_flow_search_by_name(self):
        result, output = run_with_inputs(handle_search, ["9", "1", "  MBAPPE "],
                                         sample_collection())
        self.assertIn("Ditemukan 1 pemain", output)
        self.assertIn("EUR 180.000.000", output)
        self.assertIn("estimasi", output)

    def test_flow_search_by_league_and_position(self):
        result, output = run_with_inputs(handle_search, ["5", "2"], sample_collection())
        self.assertIn("Ditemukan 2 pemain", output)       # Mbappé + Courtois
        result, output = run_with_inputs(handle_search, ["4", "striker", "gk"],
                                         sample_collection())
        self.assertIn("Posisi tidak dikenal", output)
        self.assertIn("Ditemukan 2 pemain", output)

    def test_flow_search_no_result(self):
        result, output = run_with_inputs(handle_search, ["1", "ronaldinho"],
                                         sample_collection())
        self.assertIn("Tidak ditemukan pemain", output)

    def test_flow_compare_goalkeeper_vs_outfield(self):
        result, output = run_with_inputs(handle_compare, ["1", "1", "4"],
                                         sample_collection())
        self.assertIn("Pemain B sama dengan Pemain A", output)
        self.assertIn("PAC/DIV", output)
        self.assertIn("Keunggulan -> Pemain A: 1 aspek | Pemain B: 0 aspek", output)
        self.assertIn("hanya OVR yang dihitung", output)

    def test_flow_compare_two_outfield_players(self):
        result, output = run_with_inputs(handle_compare, ["1", "2"], sample_collection())
        self.assertIn("Keunggulan -> Pemain A: 6 aspek | Pemain B: 1 aspek", output)
        self.assertNotIn("PAC/DIV", output)

    def test_flow_compare_cancel(self):
        result, output = run_with_inputs(handle_compare, ["0"], sample_collection())
        self.assertIn("Perbandingan dibatalkan", output)

    def test_flow_recommendation_with_priority(self):
        # posisi, budget (juta), OVR min, usia maks (kosong), prioritas PAC, jumlah (kosong)
        inputs = ["fwd", "200", "abc", "60", "", "1", ""]
        result, output = run_with_inputs(handle_recommendation, inputs, sample_collection())
        self.assertIn("budget <= EUR 200.000.000", output)
        self.assertIn("prioritas: PAC", output)
        self.assertIn("3 rekomendasi teratas", output)
        self.assertNotIn("Rumus buatan FC Scout", output)
        self.assertNotIn("Skor = OVR (tanpa prioritas) atau", output)
        self.assertNotIn("No. adalah nomor tampilan FC Scout", output)
        self.assertNotIn("skor sama -> nilai pasar lebih murah didahulukan", output)
        self.assertIn("bukan harga transfer aktual", output)
        # Urutan prioritas PAC: Mbappé (93.4), Muda Berbakat (80.0), Mateta (78.8)
        self.assertLess(output.index("Muda Berbakat"), output.index("Jean-Philippe"))

    def test_flow_recommendation_goalkeeper_labels(self):
        inputs = ["gk", "20", "60", "30", "1", "5"]
        result, output = run_with_inputs(handle_recommendation, inputs, sample_collection())
        self.assertIn("1. DIV", output)
        self.assertIn("prioritas: DIV", output)
        self.assertIn("usia <= 30", output)
        self.assertIn("Kiper Murah", output)
        self.assertNotIn("Thibaut Courtois", output.split("rekomendasi teratas")[1])  # usia 33

    def test_flow_recommendation_no_result(self):
        inputs = ["st", "0,5", "60", "", "0", ""]
        result, output = run_with_inputs(handle_recommendation, inputs, sample_collection())
        self.assertIn("prioritas: tidak ada", output)
        self.assertIn("Tidak ada pemain yang memenuhi semua syarat", output)

    def test_flow_summary_all_modes(self):
        result, output = run_with_inputs(handle_summary, ["1"], sample_collection())
        self.assertIn("La Liga", output)
        self.assertIn("Rata-rata atribut tidak ditampilkan per liga", output)
        result, output = run_with_inputs(handle_summary, ["2"], sample_collection())
        self.assertIn("DIV", output)
        self.assertIn("PAC", output)
        result, output = run_with_inputs(handle_summary, ["4", "3", "3"], sample_collection())
        self.assertIn("Liga: Serie A", output)
        self.assertIn("Total                2", output)

    def test_flow_run_menu_until_exit(self):
        inputs = ["9", "", "1", "1", "mateta", "", "4", "2", "", "0"]
        result, output = run_with_inputs(run_menu, inputs, sample_collection())
        self.assertIn("Pilihan tidak tersedia", output)
        self.assertIn("Jean-Philippe Mateta", output)
        self.assertIn("RINGKASAN STATISTIK", output)
        self.assertIn("Terima kasih", output)

    # --- memuat data dan penghentian aman ---
    def test_load_data_real_dataset(self):
        collection, output = run_with_inputs(load_data, [])
        self.assertEqual(collection.count(), 2000)
        self.assertIn("2000 pemain, 0 baris dilewati", output)
        self.assertIn("2025/26", output)
        self.assertIn("bukan kondisi musim 2026/27", output)

    def test_load_data_missing_file(self):
        with patch("main.CSV_FILE", "tidak_ada.csv"):
            collection, output = run_with_inputs(load_data, [])
        self.assertIsNone(collection)
        self.assertIn("ERROR: File 'tidak_ada.csv' tidak ditemukan", output)

    def test_main_stops_safely_on_ctrl_c(self):
        output = io.StringIO()
        with patch("builtins.input", side_effect=KeyboardInterrupt):
            with redirect_stdout(output):
                main_function()
        self.assertIn("Program dihentikan", output.getvalue())


if __name__ == "__main__":
    unittest.main()
