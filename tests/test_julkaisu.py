"""Julkaisuskriptin testit paikallista "origin"-repoa vasten. Ei verkkoyhteyttä eikä avainta."""
import datetime as dt, json, os, pathlib, shutil, subprocess, sys, tempfile, unittest

JUURI = pathlib.Path(__file__).resolve().parent.parent
OHJELMA = JUURI / "sivut" / "otteluohjelma"
SKRIPTI = JUURI / "automaatio" / "julkaise.sh"

# Korvaa oikean haun: sama vie_json, mutta rajapinnan vastaus tulee tiedostosta.
VALE = '''import io, json, os, sys, urllib.error, urllib.request
sys.path.insert(0, os.environ["RF_OHJELMA"])
import vie_json
class V(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False
def urlopen(p, timeout):
    d = json.load(open(os.environ["RF_VASTAUS"]))
    if isinstance(d, int): raise urllib.error.HTTPError(p.full_url, d, "x", {}, None)
    return V(json.dumps(d).encode())
urllib.request.urlopen = urlopen
vie_json.main(sys.argv[1:])
'''


def ottelu(n, **muut):
    o = dict(match_id=n, date=f"2026-10-{n:02d}", time="13:00:00", team_A_id="104631", team_A_name="RaiFu",
             team_B_id="9", team_B_name=f"Vastus {n}", fs_A="2", fs_B="1", winner="Home", status="Played")
    o.update(muut)
    return o


class Julkaisu(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = pathlib.Path(self.tmp.name)
        self.origin, self.tyo = t / "origin.git", t / "tyo"
        self.vastaus, vale = t / "vastaus.json", t / "vale.py"
        vale.write_text(VALE)
        self.git(t, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.git(t, "clone", "-q", str(self.origin), str(self.tyo))
        (self.tyo / "koodi.txt").write_text("koodi")
        self.git(self.tyo, "add", "-A")
        self.git(self.tyo, "-c", "user.name=t", "-c", "user.email=t@t.invalid", "commit", "-q", "-m", "alku")
        self.git(self.tyo, "push", "-q", "origin", "HEAD:main")
        self.env = dict(os.environ, RF_HAKU=f"{sys.executable} -B {vale}", RF_OHJELMA=str(OHJELMA),
                        RF_VASTAUS=str(self.vastaus), PALLOLIITTO_API_KEY="TESTIAVAIN")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, kansio, *args):
        return subprocess.run(["git", *args], cwd=kansio, check=True, capture_output=True, text=True).stdout.strip()

    def aja(self, vastaus, **env):
        self.vastaus.write_text(json.dumps(vastaus))
        return subprocess.run(["sh", str(SKRIPTI)], cwd=self.tyo, env=dict(self.env, **env), capture_output=True, text=True)

    def ok(self, ottelut, **env):
        r = self.aja({"matches": ottelut}, **env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def commitit(self):
        return int(self.git(self.origin, "rev-list", "--count", "data"))

    def data(self):
        return json.loads(self.git(self.origin, "show", "data:ottelut.json"))

    def kymmenen(self, **muut):
        return [ottelu(i, **muut) for i in range(1, 11)]

    def test_ensimmainen_ajo_luo_haaran_vain_datalla(self):
        main = self.git(self.origin, "rev-parse", "main")
        self.assertIn("Julkaistu", self.ok(self.kymmenen()))
        self.assertEqual(self.git(self.origin, "ls-tree", "--name-only", "data"), "ottelut.json")
        self.assertEqual(self.commitit(), 1)
        self.assertEqual(self.git(self.origin, "rev-parse", "main"), main)
        self.assertEqual(self.git(self.origin, "log", "-1", "--format=%an <%ae>", "data"),
                         "RaiFu Futsal <automaatio@raifu-futsal.invalid>")
        self.assertEqual(len(self.git(self.tyo, "worktree", "list").splitlines()), 1)

    def test_muuttumaton_ei_tee_committia(self):
        self.ok(self.kymmenen())
        self.assertIn("Ei julkaistavaa", self.ok(self.kymmenen()))
        self.assertEqual(self.commitit(), 1)

    def test_muutos_julkaistaan(self):
        self.ok(self.kymmenen())
        o = self.kymmenen()
        o[9]["venue_name"] = "Uusi halli"
        self.assertIn("Julkaistu", self.ok(o))
        self.assertEqual(self.commitit(), 2)
        self.assertEqual(self.data()["ottelut"][9]["paikka"], "Uusi halli")

    def test_vanha_tarkistusaika_uusitaan(self):
        sys.path.insert(0, str(OHJELMA))
        import vie_json
        u = {"versio": 1, "kilpailu": "k", "ottelut": [1], "paivitetty": "2026-12-02T12:00:00Z"}
        for tunnit, odotettu in ((1, False), (19, False), (20, True), (48, True)):
            ennen = dt.datetime(2026, 12, 2, 12) - dt.timedelta(hours=tunnit)
            with self.subTest(tunnit=tunnit):
                self.assertEqual(vie_json.pitaa_julkaista(u, dict(u, paivitetty=ennen.strftime("%Y-%m-%dT%H:%M:%SZ"))), odotettu)

    def test_virheet_eivat_muuta_dataa(self):
        self.ok(self.kymmenen())
        ennen = self.git(self.origin, "rev-parse", "data")
        for nimi, v in (("http", 500), ("tyhja", {"matches": []}), ("tulokset", {"matches": self.kymmenen(fs_A="", fs_B="")})):
            with self.subTest(nimi):
                r = self.aja(v)
                self.assertNotEqual(r.returncode, 0)
                self.assertNotIn("TESTIAVAIN", r.stdout + r.stderr)
                self.assertEqual(self.git(self.origin, "rev-parse", "data"), ennen)
                self.assertEqual(len(self.git(self.tyo, "worktree", "list").splitlines()), 1)

    def test_salli_muutos(self):
        self.ok(self.kymmenen())
        self.ok(self.kymmenen(fs_A="", fs_B=""), SALLI_MUUTOS="true")
        self.assertEqual(self.commitit(), 2)

    def test_yhteysvirhe_ei_luo_haaraa_uudelleen(self):
        self.ok(self.kymmenen())
        siirretty = self.origin.with_name("poissa.git")
        shutil.move(self.origin, siirretty)
        r = self.aja({"matches": self.kymmenen()})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ei voitu tarkistaa", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
