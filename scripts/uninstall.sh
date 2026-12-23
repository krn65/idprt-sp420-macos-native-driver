#!/bin/sh
# Delete only this driver's fixed paths; never follow a redirected directory.
set -eu
export LC_ALL=C
if [ "$(/usr/bin/id -u)" -ne 0 ]; then
  echo "Run: sudo /bin/sh /Library/Printers/SP420Native/uninstall.sh" >&2
  exit 1
fi
for path in /Library /Library/Printers /Library/Printers/SP420Native; do
  [ ! -L "$path" ] && [ -d "$path" ] || exit 1
  [ "$(/usr/bin/stat -f %u "$path")" -eq 0 ] || exit 1
  mode=$(/usr/bin/stat -f %Lp "$path")
  [ "$((0$mode & 0022))" -eq 0 ] || exit 1
done
# Query all active jobs even if the native queue was already removed.
jobs=$(/usr/bin/lpstat -o 2>/dev/null) || {
  echo "Cannot check print jobs. Restore the printing service and retry." >&2
  exit 1
}
printf '%s\n' "$jobs" | /usr/bin/awk '
  tolower($1) ~ /^idprt_sp420_native-[0-9]+$/ { exit 1 }
' || { echo "Finish or cancel native SP420 jobs before continuing." >&2; exit 1; }
# CUPS reports IPP_NOT_FOUND when the printer list is empty.
devices=$(/usr/bin/lpstat -v 2>&1) || {
  [ "$devices" = "lpstat: No destinations added." ] || {
    echo "Cannot verify installed printers. Check the printing service and retry." >&2
    exit 1
  }
  devices=
}
uri=$(printf '%s\n' "$devices" | /usr/bin/awk 'tolower($3) == "idprt_sp420_native:" { if (NF != 4) exit 1; print $4 }')
case "$uri" in
  "") ;;
  usb://iDPRT/SP420|usb://iDPRT/SP420\?*) /usr/sbin/lpadmin -x iDPRT_SP420_Native ;;
  *) echo "Native queue points to another device. No files removed." >&2; exit 1 ;;
esac
/bin/rm -f /Library/Printers/SP420Native/rastertosp420 \
  /Library/Printers/SP420Native/idprt-sp420-native.ppd \
  /Library/Printers/SP420Native/SP420-Native.ppd \
  /Library/Printers/SP420Native/LICENSE \
  /Library/Printers/SP420Native/uninstall.sh
/bin/rmdir /Library/Printers/SP420Native 2>/dev/null || true
# Match by suffix because 0.3.0 used a different identifier prefix.
/usr/sbin/pkgutil --pkgs 2>/dev/null | /usr/bin/grep -E '^[a-z0-9.]+\.idprt-sp420-macos-native-driver$' | \
  while read -r receipt; do
    /usr/sbin/pkgutil --forget "$receipt" >/dev/null 2>&1 || true
  done || true
/usr/sbin/pkgutil --forget org.local.sp420.native >/dev/null 2>&1 || true
