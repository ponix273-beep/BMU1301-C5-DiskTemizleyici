#!/bin/bash
set -eu
make
lab=$(mktemp -d "$HOME/c5.XXXXXXXX")
mkdir "$lab/cache"
echo veri > "$lab/cache/örnek"
echo log > "$lab/oturum.log"
echo tmp > "$lab/geçici.tmp"
echo kalıcı > "$lab/belge.txt"
echo "Deney dizini $lab"
python3 temiz.py "$lab" --method getdents --trash
ls -la "$lab"
if [ -t 0 ]; then
    read -r -p '64 MiB deneyine geçmek için Enter tuşuna basın. '
fi
python3 demo.py
echo 'Önceki beş koşunun ortalaması ve örnek standart sapması'
cat evidence/summary.txt
