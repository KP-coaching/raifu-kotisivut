#!/usr/bin/env python3
"""Hakee joukkueen ottelut Palloliiton Taso-rajapinnasta ottelulistaa varten.

Avain luetaan projektin .env-tiedostosta. Sitä ei tulosteta eikä tallenneta muualle.

  python3 hae_taso.py joukkueet           näyttää seuran joukkueet ja niiden tunnisteet
  python3 hae_taso.py ottelut             tekee taso-ottelut.txt ja taso-logot.txt
      --joukkue ID    (oletus: PALLOLIITTO_TEAM_ID)
      --kilpailu ID   rajaa yhteen kilpailuun (oletus: PALLOLIITTO_COMPETITION_ID)
"""
import argparse, datetime as dt, json, os, pathlib, re, sys, urllib.error, urllib.parse, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ENV = HERE.parent.parent / ".env"
OSOITE = "https://spl.torneopal.fi/taso/rest/"


def lue_env():
    arvot = {}
    if ENV.exists():
        for rivi in ENV.read_text(encoding="utf-8-sig").splitlines():
            if "=" in rivi and not rivi.lstrip().startswith("#"):
                k, v = rivi.split("=", 1)
                arvot[k.strip()] = v.strip().strip("\"'")
    # Ympäristömuuttujat ohittavat .env-tiedoston (ajastettu haku saa avaimen näin).
    arvot.update({k: v for k, v in os.environ.items() if k.startswith("PALLOLIITTO_") and v})
    return arvot


def kutsu(metodi, avain, **parametrit):
    q = {"api_key": avain, **{k: v for k, v in parametrit.items() if v}}
    pyynto = urllib.request.Request(OSOITE + metodi + "?" + urllib.parse.urlencode(q),
                                    headers={"Accept": "application/json", "User-Agent": "raifu-futsal"})
    # Virheilmoituksiin ei saa koskaan päätyä osoitetta, koska siinä on avain.
    try:
        with urllib.request.urlopen(pyynto, timeout=30) as vastaus:
            data = json.load(vastaus)
    except urllib.error.HTTPError as e:
        sys.exit(f"Taso {metodi}: palvelin vastasi HTTP {e.code}.")
    except urllib.error.URLError as e:
        sys.exit(f"Taso {metodi}: yhteys ei onnistunut ({type(e.reason).__name__}).")
    except (ValueError, OSError) as e:
        sys.exit(f"Taso {metodi}: vastausta ei voitu lukea ({type(e).__name__}).")
    virhe = (data.get("call") or {}).get("error") or data.get("error")
    if virhe:
        sys.exit(f"Taso {metodi}: {str(virhe).replace(avain, '***')}")
    return data


def lista(arvo, nimi):
    if isinstance(arvo, list):
        return arvo
    if isinstance(arvo, dict):
        if isinstance(arvo.get(nimi), list):
            return arvo[nimi]
        if "data" in arvo:
            return lista(arvo["data"], nimi)
    return []


def siisti(arvo):
    return re.sub(r"[;\r\n]+", " ", str(arvo or "")).strip()


def hae_ottelut(avain, joukkue, kilpailu):
    kaikki = {}
    for sivu in range(1, 11):
        era = lista(kutsu("getMatches", avain, team_id=joukkue, competition_id=kilpailu,
                          page_size=100, page_number=sivu), "matches")
        ennen = len(kaikki)
        kaikki.update({str(o["match_id"]): o for o in era if o.get("match_id")})
        if len(era) < 100 or len(kaikki) == ennen:
            break
    else:
        sys.exit("Ottelulista jäi kesken: sivutusraja täyttyi.")
    return list(kaikki.values())


def ratkaisu(o, koti):
    """'voitto' | 'tappio' | 'tasapeli', tarvittaessa '|JA' tai '|VMK 2-3' (koti-vieras)."""
    def pari(a, b):
        a, b = str(o.get(a) if o.get(a) is not None else "").strip(), str(o.get(b) if o.get(b) is not None else "").strip()
        return (int(a), int(b)) if a.isdigit() and b.isdigit() else None
    voittaja = str(o.get("winner") or "").lower()
    lopullinen = pari("fs_A", "fs_B")
    if voittaja in ("home", "away"):
        tulos = "voitto" if (voittaja == "home") == koti else "tappio"
    elif lopullinen[0] == lopullinen[1]:
        tulos = "tasapeli"
    else:
        tulos = "voitto" if (lopullinen[0] > lopullinen[1]) == koti else "tappio"
    vmk = pari("ps_A", "ps_B")
    if vmk and vmk != (0, 0):
        return f"{tulos}|VMK {vmk[0]}-{vmk[1]}"
    # Rajapinta täyttää es-kentät, kun ottelu on mennyt jatkoajalle.
    return f"{tulos}|JA" if pari("es_A", "es_B") else tulos


def ottelurivit(ottelut, joukkue):
    rivit, logot = [], {}
    for o in sorted(ottelut, key=lambda o: (o.get("date") or "", o.get("time") or "")):
        koti = str(o.get("team_A_id")) == joukkue
        if not koti and str(o.get("team_B_id")) != joukkue:
            continue
        pvm = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", str(o.get("date") or ""))
        vastus = siisti(o.get("team_B_name" if koti else "team_A_name"))
        if not pvm or not vastus:
            continue
        v, k, p = pvm.groups()
        aika = f"{int(p)}.{int(k)}.{v}"
        kello = str(o.get("time") or "")[:5]
        if re.fullmatch(r"\d\d:\d\d", kello) and kello != "00:00":
            aika += " " + kello
        tulos = ""
        a, b = str(o.get("fs_A") or "").strip(), str(o.get("fs_B") or "").strip()
        # Tulosta ei näytetä tulevalle ottelulle, vaikka kentissä olisi nollat.
        if a.isdigit() and b.isdigit() and str(o.get("status") or "").lower() not in ("fixture", "planned"):
            tulos = f"{a}-{b}"
        loppu = ratkaisu(o, koti) if tulos else ""
        rivit.append("; ".join([aika, vastus, "koti" if koti else "vieras", siisti(o.get("venue_name")), tulos, loppu]))
        logo = str(o.get("club_B_crest" if koti else "club_A_crest") or "")
        if logo.startswith("https://") and "?" not in logo and "@" not in logo:
            logot[vastus] = logo
    return rivit, logot


def muoto_ja_seuraava(ottelut, tunnus, tanaan):
    """Tulospalvelun "5 viim" (vanhin ensin, V/T/H), "Seuraava" ja jatkomerkit lohkon otteluista.

    Kolmas arvo on 0/1 per ottelu: 1 = ratkesi jatkoajalla tai voittomaalikilpailussa."""
    omat = sorted((o for o in ottelut if tunnus in (str(o.get("team_A_id")), str(o.get("team_B_id")))),
                  key=lambda o: (str(o.get("date") or ""), str(o.get("time") or "")))
    muoto, seuraava, jatko = "", "", ""
    for o in omat:
        tila = str(o.get("status") or "").lower()
        koti = str(o.get("team_A_id")) == tunnus
        if tila == "played" and str(o.get("fs_A") or "").isdigit() and str(o.get("fs_B") or "").isdigit():
            osat = ratkaisu(o, koti).split("|")
            muoto += {"voitto": "V", "tasapeli": "T", "tappio": "H"}[osat[0]]
            jatko += "1" if len(osat) > 1 and osat[0] != "tasapeli" else "0"
        elif not seuraava and tila in ("fixture", "planned") and str(o.get("date") or "") >= tanaan:
            seuraava = siisti(o.get("team_B_name" if koti else "team_A_name"))[:60]
    return muoto[-5:], seuraava, jatko[-5:]


def jatkotasot(lohko, joukkueita):
    """Palloliiton viralliset jatkomerkinnät: sija -> (taso 1..n, nimi). Esim. 8,2,1,1 + tekstit."""
    maarat = [x.strip() for x in str((lohko or {}).get("next_stage_levels") or "").split(",")]
    maarat = [int(x) if x.isdigit() else 0 for x in maarat]
    nimet = (lohko or {}).get("next_stage_level_texts")
    nimet = nimet if isinstance(nimet, list) else []
    tulos, sija = {}, 1
    if sum(maarat) > joukkueita:
        return tulos  # ristiriitaista tietoa ei näytetä
    for i, maara in enumerate(maarat):
        for _ in range(maara):
            tulos[sija] = (i + 1, siisti(nimet[i])[:40] if i < len(nimet) else "")
            sija += 1
    return tulos


def sarjataulukko_riveiksi(taulu, joukkue, ottelut=(), logot=None, tanaan=None, lohko=None):
    """Vain julkaistavat kentät sijoitusjärjestyksessä. ValueError, jos taulukko näyttää vialliselta."""
    tanaan = tanaan or dt.date.today().isoformat()
    logot = logot or {}
    def luku(r, k):
        v = str(r.get(k) if r.get(k) is not None else "").strip()
        if not re.fullmatch(r"\d{1,4}", v):
            raise ValueError(f"kenttä {k} ei ole luku")
        return int(v)
    rivit = []
    for r in taulu:
        nimi = siisti(r.get("team_name"))
        if not nimi or len(nimi) > 60:
            raise ValueError("joukkueen nimi puuttuu tai on liian pitkä")
        tunnus = str(r.get("team_id"))
        muoto, seuraava, jatko5 = muoto_ja_seuraava(ottelut, tunnus, tanaan)
        logo = str(logot.get(tunnus) or "")
        # v3, v2, v1, v0 = Tulospalvelun sarakkeet 3, 2, 1 ja 0 (ottelut, joista joukkue sai kyseisen pistemäärän).
        rivit.append({"sija": luku(r, "current_standing"), "joukkue": nimi, "oma": tunnus == joukkue,
                      "pelit": luku(r, "matches_played"), "v3": luku(r, "matches_won"), "v2": luku(r, "matches_tiedwon"),
                      "v1": luku(r, "matches_tied"), "v0": luku(r, "matches_lost"), "tehdyt": luku(r, "goals_for"),
                      "paastetyt": luku(r, "goals_against"), "pisteet": luku(r, "points"), "muoto": muoto,
                      "seuraava": seuraava, "jatko5": jatko5,
                      "logo": logo if logo.startswith("https://cdn.torneopal.net/") and "?" not in logo else ""})
    if not 2 <= len(rivit) <= 30 or sum(r["oma"] for r in rivit) != 1:
        raise ValueError("rivien määrä on väärä tai oma joukkue puuttuu")
    tasot = jatkotasot(lohko, len(rivit))
    for r in rivit:
        r["jatko"], r["jatko_nimi"] = tasot.get(r["sija"], (0, ""))
    return sorted(rivit, key=lambda r: r["sija"])


def hae_sarjataulukko(avain, joukkue, kilpailu, luokka):
    p = dict(competition_id=kilpailu, category_id=luokka)
    lohkot = lista(kutsu("getGroups", avain, **p), "groups")
    runko = next((g for g in lohkot if "runko" in str(g.get("group_name", "")).lower()), None)
    if not runko:
        raise ValueError("runkosarjan lohkoa ei löytynyt")
    g = kutsu("getGroup", avain, group_id=runko["group_id"], **p)
    g = g.get("group", g)
    taulu = lista(g.get("live_standings"), "live_standings") or lista(g.get("teams"), "teams")
    ottelut = {}
    for sivu in range(1, 6):
        era = lista(kutsu("getMatches", avain, group_id=runko["group_id"], page_size=200, page_number=sivu, **p), "matches")
        ennen = len(ottelut)
        ottelut.update({str(o["match_id"]): o for o in era if o.get("match_id")})
        if len(era) < 200 or len(ottelut) == ennen:
            break
    else:
        raise ValueError("lohkon ottelulista jäi kesken")
    if not ottelut:
        raise ValueError("lohkon otteluita ei saatu")
    logot = {str(t.get("team_id")): t.get("crest") for t in lista(g.get("teams"), "teams")}
    return sarjataulukko_riveiksi(taulu, joukkue, list(ottelut.values()), logot, lohko=g)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("toiminto", choices=["joukkueet", "ottelut"])
    ap.add_argument("--joukkue")
    ap.add_argument("--kilpailu")
    a = ap.parse_args()
    env = lue_env()
    avain = env.get("PALLOLIITTO_API_KEY")
    if not avain:
        sys.exit(f"Lisää avain tiedostoon {ENV} riville PALLOLIITTO_API_KEY=")

    if a.toiminto == "joukkueet":
        data = kutsu("getClub", avain)
        joukkueet = lista((data.get("club") or {}).get("teams") or data.get("teams"), "teams")
        for j in joukkueet:
            sarjat = list(lista(j.get("categories"), "categories"))
            if j.get("primary_category"):
                sarjat.append(j["primary_category"])
            for s in {(s.get("competition_id"), s.get("category_name")) for s in sarjat}:
                print(f"{j.get('team_id')}  {j.get('team_name')}  |  {s[0]}  |  {s[1]}")
        print(f"{len(joukkueet)} joukkuetta.")
        return

    joukkue = a.joukkue or env.get("PALLOLIITTO_TEAM_ID")
    if not joukkue or not joukkue.isdigit():
        sys.exit("Anna joukkueen numerotunniste: --joukkue 12345 tai PALLOLIITTO_TEAM_ID .env-tiedostoon.")
    kilpailu = a.kilpailu or env.get("PALLOLIITTO_COMPETITION_ID")
    rivit, logot = ottelurivit(hae_ottelut(avain, joukkue, kilpailu), joukkue)
    if not rivit:
        sys.exit("Otteluita ei löytynyt. Tarkista joukkueen ja kilpailun tunniste.")
    (HERE / "taso-ottelut.txt").write_text("\n".join(rivit) + "\n", encoding="utf-8")
    (HERE / "taso-logot.txt").write_text("".join(f"{n}; {u}\n" for n, u in sorted(logot.items())), encoding="utf-8")
    print(f"{len(rivit)} ottelua, {len(logot)} vastustajan logoa.")
    print("Seuraavaksi: python3 tee_lista.py taso-ottelut.txt --logot taso-logot.txt")


if __name__ == "__main__":
    main()
