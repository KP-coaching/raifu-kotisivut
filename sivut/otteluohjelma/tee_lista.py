#!/usr/bin/env python3
"""Tekee ottelut.txt-tiedostosta HTML-lohkon, joka liitetään futsalin Otteluohjelma-sivulle.

Rivin muoto:  päivä aika; vastustaja; koti|vieras; pelipaikka; tulos; ratkaisu
  - ratkaisu voi puuttua, jolloin voitto/tappio/tasapeli päätellään tuloksesta
  - jatkoaika: voitto|JA   voittomaalikilpailu: tappio|VMK 2-3
  - kellonaika, pelipaikka ja tulos voi jättää pois
  - tulos kirjoitetaan kuten tulospalvelussa: kotijoukkue-vierasjoukkue
  - #-alkuiset rivit ohitetaan

Logot: samaan kansioon logot.txt, yksi rivi per joukkue:  vastustaja; kuvan https-osoite
Nimi kirjoitetaan samalla tavalla kuin ottelurivillä. Jos logoa ei ole, näytetään alkukirjaimet.

Käyttö:  python3 tee_lista.py [ottelut.txt] [--otsikko "Runkosarja 2026–2027"]
Tuloste: lohko.html (sivulle liitettävä) ja esikatselu.html (vain paikalliseen katseluun)
"""
import argparse, datetime as dt, html, pathlib, re, sys

HERE = pathlib.Path(__file__).parent
# Seuran oma logo sivuston mediakirjastosta.
OMA_LOGO = "https://www.raifu.fi/wp-content/uploads/2022/11/raifu-logo-380x380-1.png"
LOPPUTULOKSET = {"voitto": "Voitto", "tasapeli": "Tasapeli", "tappio": "Tappio"}
VIIKONPAIVAT = ["ma", "ti", "ke", "to", "pe", "la", "su"]
KUUKAUDET = ["Tammikuu", "Helmikuu", "Maaliskuu", "Huhtikuu", "Toukokuu", "Kesäkuu",
             "Heinäkuu", "Elokuu", "Syyskuu", "Lokakuu", "Marraskuu", "Joulukuu"]

# Kaikki tyylit rajataan .rf-ol-luokan alle, jotta mikään muu sivuston osa ei muutu.
CSS = """.rf-ol{max-width:760px;margin:0 auto;color:#fff;font-size:16px;line-height:1.4;text-align:left}
.rf-ol h3{color:#fff;font-size:14px;letter-spacing:.12em;text-transform:uppercase;margin:28px 0 10px;opacity:.75}
.rf-ol ul{list-style:none;margin:0;padding:0}
.rf-ol li{display:grid;grid-template-columns:64px 104px 1fr auto;gap:14px;align-items:center;margin:0 0 8px;padding:12px 14px;border:1px solid rgba(255,255,255,.25);background:rgba(0,0,0,.45)}
.rf-ol li.rf-koti{border-color:rgba(0,164,129,.55);border-left:5px solid #00a481;background:linear-gradient(100deg,rgba(0,164,129,.55) 0%,rgba(0,164,129,.22) 42%,rgba(0,0,0,.55) 100%)}
.rf-ol li.rf-vieras{border-color:rgba(255,255,255,.4);border-left:5px solid #fff;background:linear-gradient(100deg,rgba(255,255,255,.34) 0%,rgba(255,255,255,.12) 42%,rgba(0,0,0,.55) 100%)}
.rf-ol .rf-pvm{text-align:center;font-weight:700}
.rf-ol .rf-pvm small{display:block;font-weight:400;opacity:.85}
.rf-ol .rf-logot{display:flex;gap:8px}
.rf-ol .rf-logo{flex:none;width:48px;height:48px;border-radius:50%;background:#fff;display:flex;align-items:center;justify-content:center;overflow:hidden;color:#0b0f0c;font-weight:800;font-size:15px}
.rf-ol .rf-logo img{width:38px;height:38px;max-width:38px;object-fit:contain;margin:0;border:0;box-shadow:none}
.rf-ol .rf-peli{font-weight:700;overflow-wrap:anywhere}
.rf-ol .rf-peli small{display:block;font-weight:400;opacity:.88}
.rf-ol .rf-tila{text-align:right;font-weight:700;white-space:nowrap}
.rf-ol .rf-tulos{display:inline-block;min-width:58px;padding:5px 10px;border-radius:4px;border:1px solid rgba(255,255,255,.7);font-size:18px;line-height:1.2;text-align:center;color:#fff}
.rf-ol .rf-tulos.rf-voitto{background:#368656}
.rf-ol .rf-tulos.rf-tasapeli{background:#eab92a;color:#0b0f0c}
.rf-ol .rf-tulos.rf-tappio{background:#cc1e1e}
.rf-ol .rf-selite{display:block;margin-top:3px;font-size:11px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;text-align:center;opacity:.92}
.rf-ol .rf-tag{display:inline-block;padding:2px 8px;border:1px solid rgba(255,255,255,.5);font-size:11px;letter-spacing:.08em;text-transform:uppercase}
.rf-ol .rf-koti .rf-tag{background:#00a481;border-color:#00a481;color:#fff}
.rf-ol .rf-vieras .rf-tag{background:#fff;border-color:#fff;color:#0b0f0c}
.rf-ol .rf-paivitetty{margin:18px 0 0;font-size:12px;opacity:.65;text-align:center}
@media(max-width:480px){.rf-ol li{grid-template-columns:44px 68px 1fr;gap:8px;padding:12px 8px}.rf-ol .rf-logot{gap:4px}.rf-ol .rf-logo{width:32px;height:32px;font-size:11px}.rf-ol .rf-logo img{width:26px;height:26px;max-width:26px}.rf-ol .rf-tila{grid-column:3;text-align:left;display:flex;align-items:center;gap:8px}.rf-ol .rf-selite{margin:0}}"""


def jasenna(rivi, nro):
    osat = [o.strip() for o in rivi.split(";")] + [""] * 6
    aika, vastustaja, kv, paikka, tulos, loppu = osat[:6]
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})(?:\s+(?:klo\s+)?(\d{1,2})[.:](\d{2}))?", aika)
    if not m or not vastustaja or kv.lower() not in ("koti", "vieras"):
        sys.exit(f"Rivi {nro} on virheellinen: {rivi}")
    p, k, v, h, mi = m.groups()
    try:
        pvm = dt.datetime(int(v), int(k), int(p), int(h or 0), int(mi or 0))
    except ValueError:
        sys.exit(f"Rivi {nro}: päivämäärää tai kellonaikaa ei ole: {aika}")
    if tulos and not re.fullmatch(r"\d+\s*[-–]\s*\d+", tulos):
        sys.exit(f"Rivi {nro}: tulos kirjoitetaan muodossa 3-2: {tulos}")
    tulos = "–".join(re.findall(r"\d+", tulos))
    koti = kv.lower() == "koti"
    lopputulos, _, tapa = loppu.partition("|")
    if not tulos:
        if loppu:
            sys.exit(f"Rivi {nro}: ratkaisu ilman tulosta: {rivi}")
    elif not lopputulos:
        a, b = (int(x) for x in tulos.split("–"))
        lopputulos = "tasapeli" if a == b else ("voitto" if (a > b) == koti else "tappio")
    if tulos and (lopputulos not in LOPPUTULOKSET or not re.fullmatch(r"(JA|VMK \d{1,2}[-–]\d{1,2})?", tapa)):
        sys.exit(f"Rivi {nro}: tuntematon ratkaisu: {loppu}")
    return dict(pvm=pvm, kello=h is not None, vastustaja=vastustaja, koti=koti,
                paikka=paikka, tulos=tulos, lopputulos=lopputulos, tapa=tapa.replace("-", "–"))


def tulosmerkki(o):
    sana = LOPPUTULOKSET[o["lopputulos"]] + (f' · {o["tapa"]}' if o["tapa"] else "")
    return (f'<span class="rf-tulos rf-{o["lopputulos"]}">{o["tulos"]}</span>'
            f'<small class="rf-selite">{sana}</small>')


def lue_logot(tiedosto):
    logot = {}
    if not tiedosto.exists():
        return logot
    for nro, rivi in enumerate(tiedosto.read_text(encoding="utf-8").splitlines(), 1):
        if not rivi.strip() or rivi.lstrip().startswith("#"):
            continue
        nimi, _, osoite = (o.strip() for o in rivi.partition(";"))
        if not nimi or not osoite.startswith("https://"):
            sys.exit(f"{tiedosto.name}, rivi {nro}: muoto on 'vastustaja; https://...': {rivi}")
        logot[nimi.casefold()] = osoite
    return logot


def logomerkki(nimi, logot):
    osoite = logot.get(nimi.casefold())
    if osoite:
        # alt on tyhjä, koska joukkueen nimi lukee heti logon vieressä.
        return f'<div class="rf-logo"><img src="{html.escape(osoite)}" alt="" loading="lazy"></div>'
    sanat = nimi.split()
    kirjaimet = "".join(s[0] for s in sanat[:2]) if len(sanat) > 1 else nimi[:3]
    return f'<div class="rf-logo" aria-hidden="true">{html.escape(kirjaimet.upper())}</div>'


def lohko(ottelut, otsikko, logot):
    e = html.escape
    out = [f"<style>\n{CSS}\n</style>", '<div class="rf-ol">']
    if otsikko:
        out.append(f"<h3>{e(otsikko)}</h3>")
    kuukausi = None
    for o in sorted(ottelut, key=lambda o: o["pvm"]):
        d = o["pvm"]
        if (d.year, d.month) != kuukausi:
            if kuukausi:
                out.append("</ul>")
            kuukausi = (d.year, d.month)
            out.append(f"<h3>{KUUKAUDET[d.month - 1]} {d.year}</h3>\n<ul>")
        joukkueet = ("RaiFu", o["vastustaja"]) if o["koti"] else (o["vastustaja"], "RaiFu")
        tiedot = " · ".join(x for x in (f"klo {d:%H.%M}" if o["kello"] else "", o["paikka"]) if x)
        tila = tulosmerkki(o) if o["tulos"] else f'<span class="rf-tag">{"Koti" if o["koti"] else "Vieras"}</span>'
        out.append(
            f'<li class="{"rf-koti" if o["koti"] else "rf-vieras"}">'
            f'<div class="rf-pvm">{d.day}.{d.month}.<small>{VIIKONPAIVAT[d.weekday()]}</small></div>'
            f'<div class="rf-logot">{"".join(logomerkki(j, logot) for j in joukkueet)}</div>'
            f'<div class="rf-peli">{e(joukkueet[0])} – {e(joukkueet[1])}<small>{e(tiedot)}</small></div>'
            f'<div class="rf-tila">{tila}</div></li>'
        )
    if kuukausi:
        out.append("</ul>")
    out.append("</div>")
    return "\n".join(out) + "\n"


def lisaa_paivitys(lohkon_html, osoite, kilpailu, luotu=None):
    """Palauttaa (varalista data-attribuuteilla, <script>-lohko)."""
    if not (osoite.startswith("https://") or osoite.startswith("http://127.0.0.1:")):
        sys.exit("Päivitysosoitteen pitää alkaa https://")
    luotu = luotu or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    attribuutit = (f' data-rf-osoite="{html.escape(osoite)}" data-rf-kilpailu="{html.escape(kilpailu)}"'
                   f' data-rf-luotu="{luotu}"')
    merkki = '<div class="rf-ol"'
    assert lohkon_html.count(merkki) == 1
    # Tyhjät rivit pois, ettei WordPress lisää niiden kohdalle kappaletageja skriptin sisään.
    js = "".join(r + "\n" for r in (HERE / "paivitys.js").read_text(encoding="ascii").splitlines() if r.strip())
    return lohkon_html.replace(merkki, merkki + attribuutit), f"<script>\n{js}</script>\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tiedosto", nargs="?", default=HERE / "ottelut.txt")
    ap.add_argument("--otsikko", default="")
    ap.add_argument("--logot", default=HERE / "logot.txt")
    ap.add_argument("--paivitys-url", help="ottelut.json-tiedoston https-osoite; lisää automaattisen päivityksen")
    ap.add_argument("--kilpailu", help="kilpailutunniste, jota päivityksen tiedoilta vaaditaan")
    ap.add_argument("--luotu", help="varalistan tietojen aika (UTC, esim. 2026-11-30T13:33:48Z); oletus on nyt")
    a = ap.parse_args()
    rivit = pathlib.Path(a.tiedosto).read_text(encoding="utf-8").splitlines()
    ottelut = [jasenna(r, i) for i, r in enumerate(rivit, 1) if r.strip() and not r.lstrip().startswith("#")]
    if not ottelut:
        sys.exit("Tiedostossa ei ole yhtään ottelua.")
    logot = {"raifu": OMA_LOGO, **lue_logot(pathlib.Path(a.logot))}
    b = lohko(ottelut, a.otsikko, logot)
    puuttuu = sorted({o["vastustaja"] for o in ottelut if o["vastustaja"].casefold() not in logot})
    if puuttuu:
        print("Logo puuttuu:", ", ".join(puuttuu))
    skripti = ""
    if a.paivitys_url:
        if not a.kilpailu:
            sys.exit("--paivitys-url vaatii myös --kilpailu-tunnisteen.")
        b, skripti = lisaa_paivitys(b, a.paivitys_url, a.kilpailu, a.luotu)
    # Ääkköset ja viivat HTML-koodeina, jotta ne eivät rikkoudu kopioitaessa ja liitettäessä.
    # Skriptiin niitä ei saa tehdä, joten paivitys.js pidetään valmiiksi ASCII-merkkeinä.
    b = b.encode("ascii", "xmlcharrefreplace").decode("ascii") + skripti
    (HERE / "lohko.html").write_text(b, encoding="ascii")
    (HERE / "esikatselu.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Esikatselu</title><body style="margin:0;padding:16px;background:#0b0f0c;font-family:system-ui,sans-serif">\n' + b,
        encoding="utf-8")
    print(f"{len(ottelut)} ottelua → lohko.html ja esikatselu.html")


if __name__ == "__main__":
    main()
