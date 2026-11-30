#!/usr/bin/env python3
"""Hakee ottelut Tasosta ja kirjoittaa julkaistavan ottelut.json-tiedoston.

Tiedostoon tulee vain julkaistavat kentät. Jos haku epäonnistuu tai tulos näyttää
vajaalta, vanhaa tiedostoa EI korvata ja ohjelma päättyy virhekoodilla.

  python3 vie_json.py --joukkue 104631 --kilpailu splfs2627 --ulos ottelut.json
  --salli-muutos   hyväksyy otteluiden tai tulosten vähenemisen (kun muutos on tarkistettu käsin)
"""
import argparse, datetime as dt, json, os, pathlib, sys, tempfile

import hae_taso
import tee_lista

LOGO_ALKU = "https://cdn.torneopal.net/"


def rakenna(rivit, logot, kilpailu, nyt):
    ottelut = []
    for nro, rivi in enumerate(rivit, 1):
        o = tee_lista.jasenna(rivi, nro)  # sama jäsennys ja tarkistus kuin käsin päivityksessä
        logo = logot.get(o["vastustaja"], "")
        ottelut.append({
            "pvm": f'{o["pvm"]:%Y-%m-%d}',
            "klo": f'{o["pvm"]:%H:%M}' if o["kello"] else "",
            "koti": o["koti"],
            "vastustaja": o["vastustaja"],
            "paikka": o["paikka"],
            "tulos": o["tulos"],
            "lopputulos": o["lopputulos"] if o["tulos"] else "",
            "tapa": o["tapa"],
            "logo": logo if logo.startswith(LOGO_ALKU) else "",
        })
    ottelut.sort(key=lambda o: (o["pvm"], o["klo"]))
    return {"versio": 1, "kilpailu": kilpailu, "paivitetty": nyt.strftime("%Y-%m-%dT%H:%M:%SZ"), "ottelut": ottelut}


def taulukko(avain, a, vanha, nyt_leima):
    """Sarjataulukko tai edellinen taulukko, jos haku ei onnistu. Virhe ei estä otteluiden päivitystä."""
    try:
        rivit = hae_taso.hae_sarjataulukko(avain, a.joukkue, a.kilpailu, a.sarjaluokka)
        return {"tarkistettu": nyt_leima, "rivit": rivit}
    except (SystemExit, ValueError, KeyError, TypeError, AttributeError) as e:
        print(f"Varoitus: sarjataulukkoa ei päivitetty: {str(e).replace(avain, '***')}", file=sys.stderr)
        if vanha and vanha.get("kilpailu") == a.kilpailu:
            return vanha.get("sarjataulukko")
        return None


def tarkista(uusi, vanha, salli_muutos=False):
    """Palauttaa virheilmoituksen tai None."""
    if not uusi["ottelut"]:
        return "Haku ei palauttanut yhtään ottelua."
    if len(uusi["ottelut"]) > 80:
        return "Otteluita on epäilyttävän paljon. Tarkista kilpailun tunniste."
    if not vanha or salli_muutos:
        return None
    if vanha.get("kilpailu") != uusi["kilpailu"]:
        return "Kilpailu on eri kuin edellisessä tiedostossa."
    n_ennen, n_nyt = len(vanha["ottelut"]), len(uusi["ottelut"])
    if n_nyt < n_ennen - 1:
        return f"Otteluiden määrä putosi {n_ennen} -> {n_nyt}."
    t_ennen = sum(bool(o["tulos"]) for o in vanha["ottelut"])
    t_nyt = sum(bool(o["tulos"]) for o in uusi["ottelut"])
    if t_nyt < t_ennen:
        return f"Tulosten määrä putosi {t_ennen} -> {t_nyt}."
    return None


# Muuttumattomat ottelut julkaistaan silti kerran vuorokaudessa, jotta sivu näyttää tuoreen tarkistusajan.
TARKISTUSVALI = dt.timedelta(hours=20)


def pitaa_julkaista(uusi, vanha):
    if not vanha or any(vanha.get(k) != uusi[k] for k in ("versio", "kilpailu", "ottelut")):
        return True
    if (vanha.get("sarjataulukko") or {}).get("rivit") != (uusi.get("sarjataulukko") or {}).get("rivit"):
        return True
    try:
        ennen = dt.datetime.strptime(vanha["paivitetty"], "%Y-%m-%dT%H:%M:%SZ")
        nyt = dt.datetime.strptime(uusi["paivitetty"], "%Y-%m-%dT%H:%M:%SZ")
    except (KeyError, TypeError, ValueError):
        return True
    return nyt - ennen >= TARKISTUSVALI


def kirjoita(polku, tiedot):
    """Kirjoittaa tiedoston kokonaan tai ei lainkaan."""
    sisalto = json.dumps(tiedot, ensure_ascii=False, indent=1) + "\n"
    fd, tmp = tempfile.mkstemp(dir=polku.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(sisalto)
    os.chmod(tmp, 0o644)
    os.replace(tmp, polku)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--joukkue", required=True)
    ap.add_argument("--kilpailu", required=True)
    ap.add_argument("--ulos", default="ottelut.json")
    ap.add_argument("--salli-muutos", action="store_true")
    ap.add_argument("--sarjaluokka", help="esim. FNL; lisää tiedostoon runkosarjan sarjataulukon")
    ap.add_argument("--vain-jos-muuttunut", action="store_true",
                    help="älä kirjoita, jos ottelut ovat ennallaan ja edellinen tarkistusaika on tuore")
    a = ap.parse_args(argv)
    avain = hae_taso.lue_env().get("PALLOLIITTO_API_KEY")
    if not avain:
        sys.exit("PALLOLIITTO_API_KEY puuttuu.")
    polku = pathlib.Path(a.ulos).resolve()
    vanha = None
    if polku.exists():
        try:
            vanha = json.loads(polku.read_text(encoding="utf-8"))
        except ValueError:
            sys.exit("Vanha tiedosto on viallinen. Tarkista se käsin ennen korvaamista.")
    rivit, logot = hae_taso.ottelurivit(hae_taso.hae_ottelut(avain, a.joukkue, a.kilpailu), a.joukkue)
    uusi = rakenna(rivit, logot, a.kilpailu, dt.datetime.now(dt.timezone.utc))
    virhe = tarkista(uusi, vanha, a.salli_muutos)
    if virhe:
        sys.exit(f"Ei päivitetty: {virhe}")
    if a.sarjaluokka:
        t = taulukko(avain, a, vanha, uusi["paivitetty"])
        if t:
            uusi["sarjataulukko"] = t
    if a.vain_jos_muuttunut and not pitaa_julkaista(uusi, vanha):
        print("Ei muutoksia. Tiedostoa ei kirjoitettu.")
        return
    kirjoita(polku, uusi)
    muuttui = not vanha or vanha.get("ottelut") != uusi["ottelut"]
    print(f'{len(uusi["ottelut"])} ottelua, {sum(bool(o["tulos"]) for o in uusi["ottelut"])} tulosta. '
          f'{"Ottelutiedot muuttuivat." if muuttui else "Vain päivitysaika muuttui."}')


if __name__ == "__main__":
    main()
