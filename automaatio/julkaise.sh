#!/bin/sh
# Hakee ottelut ja tallentaa ottelut.json-tiedoston origin-repon data-haaraan.
# Ajetaan main-haaran juuressa. Ei koskaan pakota työntöä. Virheessä data-haara ei muutu.
#   SALLI_MUUTOS=true  hyväksyy otteluiden tai tulosten vähenemisen
set -eu
JUURI=$(pwd)
TMP=$(mktemp -d)
D="$TMP/data"
siivoa() { cd "$JUURI"; git worktree remove --force "$D" >/dev/null 2>&1 || true; rm -rf "$TMP"; }
trap siivoa EXIT

# Paluukoodi 2 = haaraa ei ole. Muu virhe (esim. verkko) keskeyttää, ettei haaraa luoda vahingossa uudelleen.
TILA=0
git ls-remote --exit-code --heads origin data >/dev/null 2>&1 || TILA=$?
if [ "$TILA" -eq 0 ]; then
  git fetch -q --depth=1 origin data
  git worktree add -q --detach "$D" FETCH_HEAD
elif [ "$TILA" -eq 2 ]; then
  git worktree add -q --detach "$D" HEAD
  git -C "$D" checkout -q --orphan rf-uusi-data
  git -C "$D" rm -rqf .
else
  echo "data-haaraa ei voitu tarkistaa (git $TILA)." >&2
  exit 1
fi

set -- --joukkue 104631 --kilpailu splfs2627 --sarjaluokka FNL --ulos "$D/ottelut.json" --vain-jos-muuttunut
if [ "${SALLI_MUUTOS:-false}" = "true" ]; then set -- "$@" --salli-muutos; fi
${RF_HAKU:-python3 -B sivut/otteluohjelma/vie_json.py} "$@"

git -C "$D" add ottelut.json
if git -C "$D" diff --cached --quiet; then
  echo "Ei julkaistavaa."
  exit 0
fi
git -C "$D" -c user.name="RaiFu Futsal" -c user.email="automaatio@raifu-futsal.invalid" commit -q -m "Ottelutiedot"
git -C "$D" push -q origin HEAD:refs/heads/data
echo "Julkaistu data-haaraan."
