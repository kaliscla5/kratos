#!/usr/bin/env bash
# Publie des fichiers produits par le labo : commit, rebase sur la branche distante, push.
#
# Plusieurs workflows écrivent dans labo/sorties. Si un autre a poussé entre-temps et que le rebase
# bute sur un conflit, on repart de la branche distante, on relance la commande qui régénère ces
# fichiers, et on réessaie. Ces fichiers sont produits, jamais édités à la main : les régénérer sur
# l'état distant est sûr. Sans commande de régénération (fichiers qu'un seul workflow écrit), un
# conflit arrête le script.
#
# Usage : publier.sh "message" "commande de régénération (ou vide)" chemin...
set -euo pipefail

message=$1
regenerer=$2
shift 2
branche=${GITHUB_REF_NAME:-$(git rev-parse --abbrev-ref HEAD)}

for essai in 1 2 3 4 5; do
  chemins=()
  for c in "$@"; do
    if [ -e "$c" ] || git ls-files --error-unmatch -- "$c" >/dev/null 2>&1; then
      chemins+=("$c")
    fi
  done
  if [ ${#chemins[@]} -gt 0 ]; then
    git add -A -- "${chemins[@]}"
  fi
  if ! git diff --cached --quiet; then
    git commit -q -m "$message"
  fi
  git fetch -q origin "$branche"
  if [ -z "$(git rev-list FETCH_HEAD..HEAD)" ]; then
    echo "rien de neuf à publier"
    exit 0
  fi
  if git pull -q --rebase --autostash origin "$branche" && git push -q origin "HEAD:$branche"; then
    echo "publié : $message"
    exit 0
  fi
  echo "conflit ou refus au push (essai $essai)"
  git rebase --abort 2>/dev/null || true
  if [ -n "$regenerer" ]; then
    git fetch -q origin "$branche"
    git reset -q --hard FETCH_HEAD
    bash -c "$regenerer"
  fi
  sleep $((essai * 5))
done
echo "publication impossible après 5 essais"
exit 1
