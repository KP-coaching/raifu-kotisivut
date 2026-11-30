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
        self.assertEqual(set(d["ottelut"][0]), {"pvm", "klo", "koti", "vastustaja", "paikka", "tulos", "logo"})
        self.assertEqual(d["ottelut"][0]["tulos"], "2–1")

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
