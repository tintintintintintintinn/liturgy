#!/bin/sh
# Compile la feuille depuis le terminal : récupère d'abord les lectures du jour sur l'AELF.
cd "$(dirname "$0")" || exit 1
python3 aelf.py && latexmk -lualatex -interaction=nonstopmode "${1:-messe_vertical.tex}"
