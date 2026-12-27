#!/usr/bin/env python3
"""Setzt das aktuelle Spiel in die App ein, setzt die Version und signiert.
Der Android-Teil kommt aus app/huelle.apk. Fehlt sie, aus der alten App.
Aufruf: app_bauen.py <alte.apk> <index.html> <neue.apk> <Nummer> <Version>
Braucht NT_SCHLUESSEL (Schlüsseldatei als Base64) und NT_PASS, dazu zipalign und apksigner."""
import base64, os, re, struct, subprocess, sys, tempfile, zipfile
from pathlib import Path

ZERTIFIKAT = "718ad97f76d7acfc482cab326b981241c8b5984f0413afdfdc25711fc3dcc1ca"
VERSIONCODE, VERSIONNAME = 0x0101021B, 0x0101021C


def werkzeug(name):
    from shutil import which
    if which(name):
        return which(name)
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or "/usr/local/lib/android/sdk"
    funde = sorted(Path(sdk, "build-tools").glob("*/" + name), key=lambda p: [int(z) for z in re.findall(r"\d+", p.parent.name)])
    if not funde:
        sys.exit(name + " fehlt")
    return str(funde[-1])


def manifest(b, nummer, version):
    """Ändert versionCode und versionName im binären Manifest. Der Name muss gleich lang bleiben."""
    b = bytearray(b)
    pool = 8
    assert struct.unpack_from("<H", b, pool)[0] == 1, "Kein Textspeicher"
    kopf, groesse, anzahl = struct.unpack_from("<HII", b, pool + 2)
    flags, texte = struct.unpack_from("<II", b, pool + 16)
    utf8 = bool(flags & 0x100)

    def textstelle(i):
        p = pool + texte + struct.unpack_from("<I", b, pool + kopf + 4 * i)[0]
        return (p + 2, b[p + 1], "utf-8") if utf8 else (p + 2, 2 * struct.unpack_from("<H", b, p)[0], "utf-16-le")

    p, ids, code, name = pool + groesse, [], 0, 0
    while p < len(b):
        art, kl, gr = struct.unpack_from("<HHI", b, p)
        if art == 0x0180:
            ids = struct.unpack_from(f"<{(gr - 8) // 4}I", b, p + 8)
        elif art == 0x0102:
            start, schritt, n = struct.unpack_from("<HHH", b, p + 24)
            for k in range(n):
                a = p + 16 + start + k * schritt
                ns, nm, roh, _, _, typ, wert = struct.unpack_from("<IIIHBBI", b, a)
                rid = ids[nm] if nm < len(ids) else 0
                if rid == VERSIONCODE:
                    struct.pack_into("<I", b, a + 16, nummer)
                    code += 1
                elif rid == VERSIONNAME:
                    s, l, kod = textstelle(wert)
                    neu = version.encode(kod)
                    assert len(neu) == l, "Versionsname muss so lang sein wie der alte, zum Beispiel 3.6"
                    b[s:s + l] = neu
                    name += 1
        p += gr
    assert code == name == 1, "Version im Manifest nicht gefunden"
    return bytes(b)


def bauen(alt, seite, ziel, nummer, version):
    huelle = Path("app/huelle.apk")
    alt = huelle if huelle.exists() else alt
    html = "".join(z for z in Path(seite).read_text(encoding="utf-8").splitlines(True)
                   if not re.match(r'<link rel="(manifest|icon|apple-touch-icon)"', z))
    assert f"const VER={nummer};" in html and f"const VNAME='{version}'" in html, "Version in index.html passt nicht"
    with tempfile.TemporaryDirectory() as t:
        roh, gerade, ks = Path(t, "roh.apk"), Path(t, "gerade.apk"), Path(t, "nt.jks")
        with zipfile.ZipFile(alt) as a, zipfile.ZipFile(roh, "w") as n:
            for e in a.infolist():
                if e.filename.startswith("META-INF/"):
                    continue
                d = a.read(e)
                if e.filename == "assets/index.html":
                    d = html.encode("utf-8")
                elif e.filename == "AndroidManifest.xml":
                    d = manifest(d, nummer, version)
                n.writestr(zipfile.ZipInfo(e.filename, (2020, 1, 1, 0, 0, 0)), d, e.compress_type)
        subprocess.run([werkzeug("zipalign"), "-f", "-p", "4", roh, gerade], check=True)
        ks.write_bytes(base64.b64decode(os.environ["NT_SCHLUESSEL"]))
        ks.chmod(0o600)
        signierer = werkzeug("apksigner")
        subprocess.run([signierer, "sign", "--ks", ks, "--ks-key-alias", "nt", "--ks-pass", "env:NT_PASS",
                        "--v4-signing-enabled", "false", "--min-sdk-version", "24", "--out", ziel, gerade], check=True)
        r = subprocess.run([signierer, "verify", "--min-sdk-version", "24", "--print-certs", ziel],
                           check=True, capture_output=True, text=True).stdout
        if ZERTIFIKAT not in r:
            Path(ziel).unlink()
            sys.exit("Falscher Signaturschlüssel. Damit nähme Android kein Update an.")


if __name__ == "__main__":
    a = sys.argv[1:]
    bauen(a[0], a[1], a[2], int(a[3]), a[4])
    print(f"App {a[4]} ({a[3]}) gebaut und richtig signiert.")
