"""Otteluviennin testit. Ei verkkoyhteyttä eikä avainta.  python3 -B tests/test_vienti.py"""
import contextlib, io, json, os, pathlib, sys, tempfile, unittest, urllib.error, urllib.request
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "sivut" / "otteluohjelma"))
import hae_taso, vie_json  # noqa: E402

AVAIN = "TESTIAVAIN123SALAINEN"


def ottelu(n, **muut):
    o = dict(match_id=n, date=f"2026-10-{n:02d}", time="13:00:00", team_A_id="5", team_A_name="RaiFu",
             team_B_id="9", team_B_name=f"Vastus {n}", fs_A="2", fs_B="1", status="Played", venue_name="Halli",
             club_B_crest="https://cdn.torneopal.net/logo/x.png", player_name="EI SAA NÄKYÄ")
    o.update(muut)
    return o


class Vastaus(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Vienti(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.polku = pathlib.Path(self.dir.name) / "ottelut.json"
        self.env = mock.patch.dict(os.environ, {"PALLOLIITTO_API_KEY": AVAIN})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.dir.cleanup()

    def aja(self, vastaus, *lisat):
        """Palauttaa (virheilmoitus tai None, tuloste)."""
        def urlopen(pyynto, timeout):
            if isinstance(vastaus, int):
                raise urllib.error.HTTPError(pyynto.full_url, vastaus, "x", {}, None)
            if isinstance(vastaus, Exception):
                raise vastaus
            sisalto = vastaus if isinstance(vastaus, bytes) else json.dumps(vastaus).encode()
            return Vastaus(sisalto)
        ulos = io.StringIO()
        with mock.patch.object(urllib.request, "urlopen", urlopen), contextlib.redirect_stdout(ulos):
            try:
                vie_json.main(["--joukkue", "5", "--kilpailu", "testi", "--ulos", str(self.polku), *lisat])
            except SystemExit as e:
                return str(e), ulos.getvalue()
        return None, ulos.getvalue()

    def pohja(self, n=10):
        virhe, _ = self.aja({"matches": [ottelu(i) for i in range(1, n + 1)]})
        self.assertIsNone(virhe)
        return self.polku.read_bytes()

    def sailyy(self, vastaus, odotettu):
        ennen = self.pohja()
        virhe, tuloste = self.aja(vastaus)
        self.assertIsNotNone(virhe)
        self.assertIn(odotettu, virhe)
        self.assertEqual(self.polku.read_bytes(), ennen, "vanha tiedosto muuttui")
        self.assertNotIn(AVAIN, virhe + tuloste)
        self.assertEqual(list(self.polku.parent.glob("*.tmp")), [])

    def test_vain_julkaistavat_kentat(self):
        self.pohja()
        teksti = self.polku.read_text()
        self.assertNotIn("EI SAA", teksti)
        self.assertNotIn(AVAIN, teksti)
        d = json.loads(teksti)
        self.assertEqual(set(d), {"versio", "kilpailu", "paivitetty", "ottelut"})
        self.assertEqual(set(d["ottelut"][0]), {"pvm", "klo", "koti", "vastustaja", "paikka", "tulos", "lopputulos", "tapa", "logo"})
        self.assertEqual(d["ottelut"][0]["tulos"], "2–1")

    def test_lopputulokset(self):
        tapaukset = [
            # (kentät, joukkue koti?, lopputulos, tapa) – muodot kuten rajapinnan vanhoissa otteluissa
            (dict(fs_A="3", fs_B="2", winner="Home"), True, "voitto", ""),
            (dict(fs_A="1", fs_B="5", winner="Away"), True, "tappio", ""),
            (dict(fs_A="1", fs_B="5", winner="Away"), False, "voitto", ""),
            (dict(fs_A="5", fs_B="3", es_A="3", es_B="3", winner="Home"), True, "voitto", "JA"),
            (dict(fs_A="3", fs_B="4", es_A="3", es_B="3", winner="Away"), True, "tappio", "JA"),
            (dict(fs_A="6", fs_B="5", es_A="5", es_B="5", ps_A="2", ps_B="1", winner="Home"), True, "voitto", "VMK 2–1"),
            (dict(fs_A="1", fs_B="1", es_A="1", es_B="1", ps_A="2", ps_B="3", winner="Away"), True, "tappio", "VMK 2–3"),
            (dict(fs_A="2", fs_B="2", winner=""), True, "tasapeli", ""),
            (dict(fs_A="4", fs_B="1", es_A="", es_B="", ps_A="0", ps_B="0", winner=""), True, "voitto", ""),
        ]
        for kentat, koti, odotettu, tapa in tapaukset:
            with self.subTest(kentat=kentat, koti=koti):
                self.polku.unlink(missing_ok=True)
                if not koti:
                    kentat = dict(kentat, team_A_id="9", team_A_name="Muu", team_B_id="5", team_B_name="RaiFu")
                virhe, _ = self.aja({"matches": [ottelu(1, **kentat)]})
                self.assertIsNone(virhe)
                o = json.loads(self.polku.read_text())["ottelut"][0]
                self.assertEqual((o["lopputulos"], o["tapa"]), (odotettu, tapa))

    def test_vieras_logo_hylataan(self):
        virhe, _ = self.aja({"matches": [ottelu(1, club_B_crest="https://paha.example/x.png")]})
        self.assertIsNone(virhe)
        self.assertEqual(json.loads(self.polku.read_text())["ottelut"][0]["logo"], "")

    def test_tuleva_ottelu_ilman_tulosta(self):
        self.aja({"matches": [ottelu(1, status="Fixture", fs_A="0", fs_B="0")]})
        self.assertEqual(json.loads(self.polku.read_text())["ottelut"][0]["tulos"], "")

    def test_http_virheet(self):
        for koodi in (401, 429, 500):
            with self.subTest(koodi):
                self.sailyy(koodi, f"HTTP {koodi}")

    def test_yhteys_poikki(self):
        self.sailyy(urllib.error.URLError(OSError("x")), "yhteys")

    def test_aikakatkaisu(self):
        self.sailyy(TimeoutError(), "vastausta ei voitu lukea")

    def test_viallinen_vastaus(self):
        self.sailyy(b"<html>huolto</html>", "vastausta ei voitu lukea")

    def test_rajapinnan_virhe_ei_vuoda_avainta(self):
        self.sailyy({"call": {"error": f"invalid key {AVAIN}"}}, "***")

    def test_tyhja_lista(self):
        self.sailyy({"matches": []}, "yhtään ottelua")

    def test_vajaa_lista(self):
        self.sailyy({"matches": [ottelu(i) for i in range(1, 6)]}, "määrä putosi")

    def test_tulokset_katoavat(self):
        self.sailyy({"matches": [ottelu(i, fs_A="", fs_B="") for i in range(1, 11)]}, "Tulosten määrä putosi")

    def test_yksi_peruttu_ottelu_sallitaan(self):
        self.pohja()
        virhe, _ = self.aja({"matches": [ottelu(i) for i in range(1, 10)]})
        # Yhden ottelun poistuminen vie myös yhden tuloksen, joten se vaatii käsin hyväksynnän.
        self.assertIn("Tulosten", virhe)
        virhe, _ = self.aja({"matches": [ottelu(i) for i in range(1, 10)]}, "--salli-muutos")
        self.assertIsNone(virhe)

    def taulu(self, pisteet=24, **muut):
        pisteytys = dict(matches_won="6", matches_tiedwon="1", matches_tied="0", matches_lost="1")
        r = [dict(pisteytys, current_standing="1", team_id="5", team_name="RaiFu", matches_played="8", goals_for="58",
                  goals_against="11", points=str(pisteet), player_name="EI SAA NÄKYÄ"),
             dict(pisteytys, current_standing="2", team_id="9", team_name="Muu", matches_played="8", goals_for="34",
                  goals_against="9", points="23")]
        r[1].update(muut)
        return {"matches": [ottelu(i) for i in range(1, 11)], "groups": [{"group_id": "1", "group_name": "Runkosarja"}],
                "group": {"live_standings": r}}

    def aja_taulu(self, vastaus):
        virhe, _ = self.aja(vastaus, "--sarjaluokka", "FNL", "--vain-jos-muuttunut")
        self.assertIsNone(virhe)
        return json.loads(self.polku.read_text())

    def test_sarjataulukko(self):
        d = self.aja_taulu(self.taulu())
        self.assertEqual(d["sarjataulukko"]["tarkistettu"], d["paivitetty"])
        rivi = d["sarjataulukko"]["rivit"][0]
        self.assertEqual({k: rivi[k] for k in ("sija", "joukkue", "oma", "pelit", "v3", "v2", "v1", "v0", "tehdyt", "paastetyt", "pisteet")},
                         dict(sija=1, joukkue="RaiFu", oma=True, pelit=8, v3=6, v2=1, v1=0, v0=1, tehdyt=58, paastetyt=11, pisteet=24))
        self.assertEqual(set(rivi) - {"sija", "joukkue", "oma", "pelit", "v3", "v2", "v1", "v0", "tehdyt", "paastetyt", "pisteet"},
                         {"muoto", "seuraava", "logo", "jatko", "jatko_nimi", "jatko5"})
        self.assertNotIn("EI SAA", self.polku.read_text())

    def test_jatkomerkinnat(self):
        lohko = {"next_stage_levels": "8,2,1,1,0,0", "next_stage_level_texts": ["Puolivälieriin", "", "Liigakarsintaan", "Futsal-Ykköseen"]}
        t = hae_taso.jatkotasot(lohko, 12)
        self.assertEqual({s for s, (_, n) in t.items() if n == "Puolivälieriin"}, set(range(1, 9)))
        self.assertEqual((t[9], t[10], t[11], t[12]), ((2, ""), (2, ""), (3, "Liigakarsintaan"), (4, "Futsal-Ykköseen")))
        self.assertEqual(hae_taso.jatkotasot(lohko, 10), {})
        self.assertEqual(hae_taso.jatkotasot({}, 12), {})

    def test_viisi_viimeisinta_ja_seuraava(self):
        def m(nro, pvm, a, b, tulos=("3", "1"), tila="Played", **muut):
            return dict(match_id=nro, date=pvm, time="12:00", team_A_id=a, team_B_id=b, team_A_name=f"J{a}", team_B_name=f"J{b}",
                        fs_A=tulos[0], fs_B=tulos[1], status=tila, **muut)
        ottelut = [m(i, f"2026-10-{i:02d}", "5", "9") for i in range(1, 7)]
        ottelut += [m(7, "2026-10-20", "9", "5"), m(8, "2026-10-21", "5", "9", ("2", "2")),
                    m(9, "2026-10-22", "5", "9", ("1", "0"), "Live"),
                    m(11, "2026-12-20", "5", "7", ("", ""), "Fixture"), m(10, "2026-12-05", "8", "5", ("", ""), "Fixture")]
        self.assertEqual(hae_taso.muoto_ja_seuraava(ottelut, "5", "2026-12-01"), ("VVVHT", "J8", "00000"))
        self.assertEqual(hae_taso.muoto_ja_seuraava([], "5", "2026-12-01"), ("", "", ""))
        # Jatkoaika (es-kentät) ja voittomaalikilpailu (ps-kentät) merkitään sekä voittajalle että häviäjälle
        jatkot = [m(1, "2026-10-01", "5", "9", ("3", "2"), es_A="1", es_B="0"),
                  m(2, "2026-10-02", "9", "5", ("4", "3"), ps_A="3", ps_B="2"),
                  m(3, "2026-10-03", "5", "9", ("5", "1"))]
        self.assertEqual(hae_taso.muoto_ja_seuraava(jatkot, "5", "2026-12-01"), ("VHV", "", "110"))
        self.assertEqual(hae_taso.muoto_ja_seuraava(jatkot, "9", "2026-12-01"), ("HVH", "", "110"))

    def test_pelkka_taulukon_muutos_julkaistaan(self):
        self.aja_taulu(self.taulu())
        self.assertEqual(self.aja_taulu(self.taulu(pisteet=27))["sarjataulukko"]["rivit"][0]["pisteet"], 27)

    def test_viallinen_taulukko_ei_esta_otteluita(self):
        vanha = self.aja_taulu(self.taulu())["sarjataulukko"]
        for nimi, v in (("ei-lohkoa", dict(self.taulu(), groups=[])), ("ei-lukua", self.taulu(points="x")),
                        ("kaksi-omaa", self.taulu(team_id="5"))):
            with self.subTest(nimi):
                v["matches"][0]["venue_name"] = f"Halli {nimi}"
                d = self.aja_taulu(v)
                self.assertEqual(d["ottelut"][0]["paikka"], f"Halli {nimi}")
                self.assertEqual(d["sarjataulukko"], vanha)

    def test_viallinen_vanha_tiedosto(self):
        self.polku.write_text("{rikki")
        virhe, _ = self.aja({"matches": [ottelu(1)]})
        self.assertIn("viallinen", virhe)
        self.assertEqual(self.polku.read_text(), "{rikki")

    def test_avain_puuttuu(self):
        with mock.patch.object(hae_taso, "lue_env", lambda: {}):
            virhe, _ = self.aja({"matches": [ottelu(1)]})
        self.assertIn("puuttuu", virhe)
        self.assertFalse(self.polku.exists())


if __name__ == "__main__":
    unittest.main(verbosity=1)
