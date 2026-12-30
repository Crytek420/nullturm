#!/usr/bin/env python3
"""Sagt Android, dass es das Spiel nicht drosseln soll: keine Grenze für die Bilder je Sekunde, kein kleineres Bild.
Die alten Bauwerkzeuge kennen diese Angaben nicht (es gibt sie erst seit Android 12 und 13). Deshalb schreibt dieses
Skript die Datei res/xml/spielmodus.xml fertig übersetzt in die Hülle. Aufruf: spielmodus.py <app.apk>"""
import struct, sys, zipfile

# Amtliche Nummern aus public-final.xml von Android, aufsteigend sortiert
ANGABEN = [("supportsBatteryGameMode", 0x01010656, True), ("supportsPerformanceGameMode", 0x01010657, True),
           ("allowGameDownscaling", 0x01010659, False), ("allowGameFpsOverride", 0x0101065A, False)]
PFAD = "res/xml/spielmodus.xml"


def uebersetzt():
    texte = [a[0] for a in ANGABEN] + ["android", "http://schemas.android.com/apk/res/android", "game-mode-config"]
    n = len(ANGABEN)
    prefix, uri, knoten, leer = n, n + 1, n + 2, 0xFFFFFFFF
    daten, stellen = b"", []
    for t in texte:
        stellen.append(len(daten))
        daten += struct.pack("<H", len(t)) + t.encode("utf-16-le") + b"\0\0"
    daten += b"\0" * (-len(daten) % 4)
    start = 28 + 4 * len(texte)
    pool = struct.pack("<HHIIIIII", 1, 28, start + len(daten), len(texte), 0, 0, start, 0) + struct.pack(f"<{len(texte)}I", *stellen) + daten
    nummern = struct.pack("<HHI", 0x0180, 8, 8 + 4 * n) + struct.pack(f"<{n}I", *(a[1] for a in ANGABEN))

    def teil(art, inhalt):
        return struct.pack("<HHIII", art, 16, 16 + len(inhalt), 1, leer) + inhalt
    attr = b"".join(struct.pack("<IIIHBBI", uri, i, leer, 8, 0, 0x12, 0xFFFFFFFF if a[2] else 0) for i, a in enumerate(ANGABEN))
    innen = (teil(0x0100, struct.pack("<II", prefix, uri)) + teil(0x0102, struct.pack("<IIHHHHHH", leer, knoten, 20, 20, n, 0, 0, 0) + attr)
             + teil(0x0103, struct.pack("<II", leer, knoten)) + teil(0x0101, struct.pack("<II", prefix, uri)))
    alles = pool + nummern + innen
    return struct.pack("<HHI", 3, 8, 8 + len(alles)) + alles


def einsetzen(apk):
    with zipfile.ZipFile(apk) as z:
        teile = [(i, z.read(i)) for i in z.infolist()]
    assert any(i.filename == PFAD for i, _ in teile), PFAD + " fehlt in der App"
    with zipfile.ZipFile(apk, "w") as z:
        for i, d in teile:
            z.writestr(zipfile.ZipInfo(i.filename, (2020, 1, 1, 0, 0, 0)), uebersetzt() if i.filename == PFAD else d, i.compress_type)


if __name__ == "__main__":
    einsetzen(sys.argv[1])
