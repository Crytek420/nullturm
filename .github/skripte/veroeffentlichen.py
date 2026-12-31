#!/usr/bin/env python3
"""Stellt einen fertigen Pull Request live.
  veroeffentlichen.py art <basis>   schreibt, was sich geändert hat: automatik, spiel oder rest
  veroeffentlichen.py vorbereiten   führt den Pull Request mit main zusammen und erhöht beim Spiel die Version
  veroeffentlichen.py live          schiebt main hoch und wartet, bis die neue Version online ist"""
import json, os, re, subprocess, sys, time, urllib.request
from datetime import date
from pathlib import Path

SPIEL = ("index.html", "manifest.webmanifest", "sw.js", "icon-180.png", "icon-192.png", "icon-512.png", "app/")
FEST = re.compile(r"^(version\.json|CHANGELOG\.md|Nullturm.*\.apk)$")
MONATE = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()


def lauf(*a, ok=True):
    r = subprocess.run(a, capture_output=True, text=True)
    if ok and r.returncode:
        sys.exit(f"{' '.join(a[:3])} fehlgeschlagen: {(r.stderr or r.stdout)[-600:]}")
    return r.stdout.strip() if ok else r


def melde(**werte):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.writelines(f"{k}={v}\n" for k, v in werte.items())


def fuer_spieler():
    """Die Zeilen unter „Für Spieler“, ohne Kommentare und ohne @Erwähnungen."""
    text = re.sub(r"<!--.*?-->", "", (os.environ.get("TEXT") or "").replace("\r", ""), flags=re.S)
    m = re.search(r"^## Für Spieler[^\n]*\n(.*?)(?=^## |^Gebaut von|\Z)", text, re.S | re.M)
    zeilen = [re.sub(r"^[-*]\s+", "", z.strip()).replace("@", "@\u200b") for z in (m[1] if m else "").split("\n")]
    return [z[:300] for z in zeilen if z][:8]


def art(basis):
    dateien = lauf("git", "diff", "--name-only", f"{basis}...HEAD").split("\n")
    fest = [d for d in dateien if FEST.match(d)]
    if fest:
        sys.exit("Diese Dateien ändert nur die Automatik: " + ", ".join(fest))
    a = "automatik" if any(d.startswith(".github/") for d in dateien) else "spiel" if any(d.startswith(SPIEL) for d in dateien) else "rest"
    if a == "spiel" and not fuer_spieler():
        sys.exit("Im Pull Request fehlt der Abschnitt „Für Spieler“. Daraus wird der Changelog.")
    print("Art:", a)
    melde(art=a)


def vorbereiten():
    lauf("git", "merge", "--no-ff", "-m", f"{os.environ['TITEL']} (#{os.environ['PR']})", os.environ["SHA"])
    if os.environ["ART"] != "spiel":
        return
    v = json.loads(Path("version.json").read_text(encoding="utf-8"))
    a, b = map(int, v["v"].split("."))
    nummer, version = v["c"] + 1, f"{a}.{b + 1}" if b < 9 else f"{a + 1}.0"
    p = Path("index.html")
    s, n = re.subn(r"const VNAME='[^']*';const VER=\d+;", f"const VNAME='{version}';const VER={nummer};", p.read_text(encoding="utf-8"))
    if n != 1:
        sys.exit("Versionszeile in index.html nicht gefunden")
    p.write_text(s, encoding="utf-8")
    neu = fuer_spieler()
    kurz = " · ".join(re.sub(r"[*`_]", "", z) for z in neu)
    Path("version.json").write_text(json.dumps({"c": nummer, "v": version, "neu": kurz[:157] + "…" if len(kurz) > 158 else kurz}, ensure_ascii=False), encoding="utf-8")
    h, c = date.today(), Path("CHANGELOG.md")
    t = c.read_text(encoding="utf-8")
    k = t.index("\n## ")
    liste = "\n".join("- " + z for z in neu)
    c.write_text(t[:k] + f"\n## {version} · {h.day}. {MONATE[h.month - 1]} {h.year}\n\n{liste}\n" + t[k:], encoding="utf-8")
    melde(nummer=nummer, version=version)


def live():
    spiel = os.environ["ART"] == "spiel"
    v = json.loads(Path("version.json").read_text(encoding="utf-8"))
    if spiel:
        lauf("git", "add", "-A", "index.html", "version.json", "CHANGELOG.md", "Nullturm.apk", f"Nullturm-{v['v']}.apk")
        lauf("git", "commit", "-m", f"Version {v['v']}: {v['neu']}")
    # Der Zweig steckt jetzt in main, GitHub schließt den Pull Request damit von selbst
    lauf("git", "push", "origin", "HEAD:main")
    lauf("git", "push", "origin", "--delete", os.environ["ZWEIG"], ok=False)
    if not spiel:
        return print("Übernommen, am Spiel hat sich nichts geändert.")
    repo = os.environ["GITHUB_REPOSITORY"]
    besitzer, name = repo.split("/")
    lauf("gh", "api", "-X", "POST", f"repos/{repo}/pages/builds", ok=False)
    for _ in range(60):
        try:
            with urllib.request.urlopen(f"https://{besitzer.lower()}.github.io/{name}/version.json?{time.time()}", timeout=20) as r:
                if json.load(r)["c"] >= v["c"]:
                    lauf("gh", "pr", "comment", os.environ["PR"], "--body", f"Version {v['v']} ist live.", ok=False)
                    return print("Live:", v["v"])
        except Exception as e:
            print("noch nicht da:", e)
        time.sleep(10)
    sys.exit("Hochgeladen, aber nach zehn Minuten zeigt die Seite noch die alte Version")


if __name__ == "__main__":
    {"art": art, "vorbereiten": vorbereiten, "live": live}[sys.argv[1]](*sys.argv[2:])
