#!/bin/bash
# Baut app/huelle.apk: den Android-Teil ohne Spiel und ohne Signatur. Nur nötig, wenn sich hier etwas ändert.
# Das Spiel, die Version und die Signatur setzt .github/skripte/app_bauen.py beim Veröffentlichen ein.
# Debian/Ubuntu: apt install aapt dalvik-exchange libandroid-23-java default-jdk-headless
set -euo pipefail
cd "$(dirname "$0")"
J="${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}"; B="$(mktemp -d)"; trap 'rm -rf "$B"' EXIT
mkdir -p "$B"/{stub,cls,gen,assets}
echo "Hier kommt das Spiel hinein" > "$B/assets/index.html"
# Prüfsumme der Quellen, damit tests/pruefen.py merkt, wenn Quelle und Hülle nicht zusammenpassen
find src stub res AndroidManifest.xml -type f | LC_ALL=C sort | xargs sha256sum | sha256sum | cut -d' ' -f1 > "$B/assets/quelle.txt"
aapt package -f -m -J "$B/gen" -M AndroidManifest.xml -S res -A "$B/assets" -I "$J" -0 arsc -F "$B/u.apk"
javac -nowarn -source 8 -target 8 -bootclasspath "$J" -d "$B/stub" stub/android/net/wifi/WifiManager.java 2>/dev/null
javac -Xlint:-options -source 8 -target 8 -bootclasspath "$B/stub:$J" -d "$B/cls" $(find src "$B/gen" -name '*.java')
dalvik-exchange --dex --min-sdk-version=24 --output="$B/classes.dex" "$B/cls"
(cd "$B" && aapt add -f u.apk classes.dex >/dev/null)
python3 spielmodus.py "$B/u.apk"
mv "$B/u.apk" huelle.apk
echo "Fertig: app/huelle.apk"
