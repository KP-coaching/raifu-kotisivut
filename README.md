# RaiFu-otteluohjelman haku

Hakee RaiFun naisten Futsal-Liigan ottelut Palloliiton Taso-rajapinnasta tiedostoon `ottelut.json`.
Tiedostossa on vain ottelut: päivä, aika, joukkueet, pelipaikka, tulos ja logon osoite.

API-avain on tallennettu vain repon Actions secrets -asetukseen (`PALLOLIITTO_API_KEY`). Sitä ei saa lisätä tiedostoihin.
Tiedostot kopioidaan projektista skriptillä `automaatio/kokoa.sh`, joten muokkaukset tehdään projektiin.
