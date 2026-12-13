#!/bin/bash
# KC3: yalnızca yeni oluşturulan, 2 MiB ile sınırlı tmpfs üzerinde.
set -eu
lab=$(mktemp -d)
sudo mount -t tmpfs -o "size=2M,uid=$(id -u),gid=$(id -g),mode=0700" tmpfs "$lab"
trap 'sudo umount "$lab" && rmdir "$lab"' EXIT
test "$(findmnt -n -o FSTYPE --target "$lab")" = tmpfs
mkdir "$lab/src" "$lab/data"
echo C5 > "$lab/src/test.tmp"
df -B1 "$lab"
dd if=/dev/zero of="$lab/fill" bs=4096 count=512 status=none || true
df -B1 "$lab"
if echo EVET | HOME="$lab" XDG_DATA_HOME="$lab/data" GIO_USE_VFS=local python3 temiz.py "$lab/src" --trash
then
    echo "Beklenmeyen taşıma"
    exit 1
fi
grep -qx C5 "$lab/src/test.tmp"
echo "OK KC3 kaynak korundu"
