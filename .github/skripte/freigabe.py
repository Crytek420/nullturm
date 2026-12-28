#!/usr/bin/env python3
"""Fragt Crytek420 nach dem Ja für eine neue Version und stellt sie danach live.
  freigabe.py frage                 legt die Frage als Issue an, wenn es auf dev Neues gibt
  freigabe.py stand                 merkt sich den Changelog der offenen Frage in $RUNNER_TEMP
  freigabe.py vorbereiten <sha>     führt den gefragten Stand mit main zusammen und erhöht die Version
  freigabe.py live                  schiebt main hoch und wartet, bis die neue Version online ist"""
import json, os, re, subprocess, sys, time, urllib.request
from datetime import date
from pathlib import Path

REPO, BESITZER, MARKE = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_REPOSITORY_OWNER"], "freigabe"
SPIEL = ["index.html", "manifest.webmanifest", "sw.js", "icon-180.png", "icon-192.png", "icon-512.png"]
MONATE = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()


def lauf(*a, ok=True):
    r = subprocess.run(a, capture_output=True, text=True)
    if ok and r.returncode:
        sys.exit(f"{' '.join(a[:3])} fehlgeschlagen: {r.stderr[-600:]}")
    return r.stdout.strip() if ok else r


def api(pfad, daten=None, art=None):
    a = ["gh", "api", f"repos/{REPO}/{pfad}"]
    if art:
        a += ["-X", art]
    if daten is None:
        return json.loads(lauf(*a) or "null")
    r = subprocess.run(a + ["--input", "-"], input=json.dumps(daten), capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"GitHub {pfad}: {r.stderr[-400:]}")
    return json.loads(r.stdout or "null")


def abschnitt(text, titel):
    """Holt einen Abschnitt aus einer PR-Beschreibung, ohne Kommentare und ohne @Erwähnungen."""
    text = re.sub(r"<!--.*?-->", "", (text or "").replace("\r", ""), flags=re.S)
    m = re.search(rf"^## {titel}[^\n]*\n(.*?)(?=^## |^Gebaut von|\Z)", text, re.S | re.M)
    zeilen = [re.sub(r"^[-*]\s+", "", z.strip()).replace("@", "@\u200b") for z in (m[1] if m else "").split("\n")]
    return [z[:300] for z in zeilen if z][:6]


def naechste():
    v = json.loads(lauf("git", "show", "origin/main:version.json"))
    a, b = map(int, v["v"].split("."))
    return v["c"] + 1, f"{a}.{b + 1}" if b < 9 else f"{a + 1}.0"


def zurueck(sha):
    """Nummern der Vorschläge, die nach einem Nein wieder aus dev genommen wurden."""
    return set(re.findall(r"^Zurückgenommen: #(\d+)$", lauf("git", "log", "--format=%s", f"origin/main..{sha}"), re.M))


def fremde(sha):
    """Vorschläge von außen, die seit der letzten Version dazugekommen sind: (Nummer, Name, Commit)."""
    weg, l = zurueck(sha), []
    for z in lauf("git", "log", "--first-parent", "--reverse", "--format=%H %s", f"origin/main..{sha}").split("\n"):
        m = re.match(r"([0-9a-f]{40}) .*\(#(\d+)\)$", z)
        if m and m[2] not in weg:
            p = api(f"pulls/{m[2]}")
            if p["user"]["login"] != BESITZER and (p["head"]["repo"] or {}).get("full_name") != REPO:
                l.append((int(m[2]), p["user"]["login"], m[1]))
    return l


# Stellen, die in einem Vorschlag von außen stutzig machen. Es zählt, was gegenüber vorher dazukommt
AUFFAELLIG = {"neue Internetadresse": r"(?:https?|wss?)://[^\s'\"`)<]+", "Code aus Text ausführen": r"\beval\s*\(|\bFunction\s*\(|import\s*\(|\batob\s*\(",
              "eigene Netzverbindung": r"\bfetch\s*\(|XMLHttpRequest|new WebSocket|sendBeacon|RTCPeerConnection", "Zugriff auf Konto oder Speicher": r"localStorage|sessionStorage|indexedDB|document\.cookie|\bKO\.|\bSBK?\b",
              "Zugriff auf die Android-App": r"\bNT\.", "fremdes Skript": r"<script|<iframe|createElement\(\s*['\"`](?:script|iframe)"}


def auffaellig(commit):
    vor, nach = (lauf("git", "show", f"{commit}{x}:index.html") for x in ("^", ""))
    return [n for n, q in AUFFAELLIG.items() if len(re.findall(q, nach)) > len(re.findall(q, vor)) or n == "neue Internetadresse" and set(re.findall(q, nach)) - set(re.findall(q, vor))]


def neues(sha):
    fuer, offen, still, weg = [], [], 0, zurueck(sha)
    for titel in lauf("git", "log", "--first-parent", "--reverse", "--format=%s", f"origin/main..{sha}").split("\n"):
        m = re.search(r"\(#(\d+)\)$", titel)
        if not m:
            if titel and not titel.startswith(("Merge", "Version ", "Zurückgenommen: ")):
                fuer.append(titel[:200])
            continue
        if m[1] in weg:
            continue
        p = api(f"pulls/{m[1]}")
        text, von = p["body"], "" if p["user"]["login"] == BESITZER else f" (von {p['user']['login']})"
        z = [q + von for q in abschnitt(text, "Für Spieler") if not re.match(r"nichts sichtbares", q, re.I)]
        still += not z
        fuer += z
        offen += [q for q in abschnitt(text, "Nicht getestet") if not re.match(r"(nichts|keine|-)\W*$", q, re.I)]
    return fuer, list(dict.fromkeys(offen)), still


def frage():
    lauf("git", "fetch", "-q", "origin", "main", "dev")
    sha = lauf("git", "rev-parse", "origin/dev")
    if subprocess.run(["git", "diff", "--quiet", "origin/main", sha, "--", *SPIEL]).returncode == 0:
        return print("Am Spiel hat sich nichts geändert, keine Frage nötig.")
    alte = [i for i in api(f"issues?labels={MARKE}&state=all&per_page=20") if i["user"]["login"] == "github-actions[bot]"]
    if any(i["state"] == "open" for i in alte):
        return print("Es ist schon eine Frage offen. Das Neue kommt in die nächste.")
    if alte and sha in (alte[0]["body"] or ""):
        return print("Zu diesem Stand wurde schon geantwortet.")
    _, version = naechste()
    fuer, offen, still = neues(sha)
    if still:
        fuer.append("Kleinere Verbesserungen unter der Haube.")
    liste = "\n".join("- " + z for z in fuer) or "- Kleinere Verbesserungen."
    text = f"@{BESITZER} Version {version} ist fertig und getestet.\n\n**Was ist neu?**\n\n{liste}\n"
    warnung = [f"- [#{nr}](https://github.com/{REPO}/pull/{nr}) von {wer}: {', '.join(a)}" for nr, wer, c in fremde(sha) if (a := auffaellig(c))]
    if warnung:
        text += "\n**Achtung, vor einem Ja ansehen lassen**\n\nIn Vorschlägen von außen steckt etwas, das hier nicht üblich ist:\n\n" + "\n".join(warnung) + "\n"
    if offen:
        text += "\n**Nicht getestet**\n\n" + "\n".join("- " + z for z in offen[:6]) + "\n"
    text += f"\n---\n\n**Soll das live gehen? Antworte mit `ja`, `nein` oder `vielleicht`.** Das geht auch direkt als Antwort auf die E-Mail. Schreib bei Nein oder Vielleicht gern dazu, warum. Vorschläge von anderen nimmt ein Nein wieder heraus, und sie bekommen deinen Grund zu lesen.\n\n<!-- stand:{sha} -->"
    i = api("issues", {"title": f"Nullturm {version}: ja oder nein?", "body": text, "labels": [MARKE], "assignees": [BESITZER]})
    print("Gefragt:", i["html_url"])


def stand():
    i = api(f"issues/{os.environ['FRAGE']}")
    m = re.search(r"<!-- stand:([0-9a-f]{40}) -->", i["body"] or "")
    if not m or i["state"] != "open":
        sys.exit("Diese Frage ist nicht mehr offen.")
    n = re.search(r"\*\*Was ist neu\?\*\*\n\n(.*?)(?=\n\n\*\*|\n\n---|\n---)", i["body"].replace("\r", ""), re.S)
    Path(os.environ["RUNNER_TEMP"], "neu.md").write_text(n[1].strip() if n else "- Kleinere Verbesserungen.", encoding="utf-8")
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        f.write(f"sha={m[1]}\n")


def vorbereiten(sha):
    nummer, version = naechste()
    neu = Path(os.environ["RUNNER_TEMP"], "neu.md").read_text(encoding="utf-8")
    lauf("git", "merge", "--no-ff", "-m", f"Stand für {version} aus dev", sha)
    p = Path("index.html")
    s, n = re.subn(r"const VNAME='[^']*';const VER=\d+;", f"const VNAME='{version}';const VER={nummer};", p.read_text(encoding="utf-8"))
    if n != 1:
        sys.exit("Versionszeile in index.html nicht gefunden")
    p.write_text(s, encoding="utf-8")
    kurz = " · ".join(re.sub(r"[*`_]", "", z[2:]) for z in neu.split("\n") if z.startswith("- "))
    Path("version.json").write_text(json.dumps({"c": nummer, "v": version, "neu": kurz[:157] + "…" if len(kurz) > 158 else kurz}, ensure_ascii=False), encoding="utf-8")
    h, c = date.today(), Path("CHANGELOG.md")
    t = c.read_text(encoding="utf-8")
    k = t.index("\n## ")
    c.write_text(t[:k] + f"\n## {version} · {h.day}. {MONATE[h.month - 1]} {h.year}\n\n{neu}\n" + t[k:], encoding="utf-8")
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        f.write(f"nummer={nummer}\nversion={version}\n")


def live():
    v = json.loads(Path("version.json").read_text(encoding="utf-8"))
    lauf("git", "add", "-A", "index.html", "version.json", "CHANGELOG.md", "Nullturm.apk", f"Nullturm-{v['v']}.apk")
    lauf("git", "commit", "-m", f"Version {v['v']}: {v['neu']}")
    lauf("git", "push", "origin", "HEAD:main")
    main = lauf("git", "rev-parse", "HEAD")
    # dev bekommt die neue Version zurück, damit alle darauf weiterbauen
    lauf("git", "fetch", "-q", "origin", "dev")
    lauf("git", "checkout", "-q", "-B", "dev", "origin/dev")
    if lauf("git", "merge", "-m", f"Version {v['v']} zurück nach dev", main, ok=False).returncode or lauf("git", "push", "origin", "dev", ok=False).returncode:
        lauf("git", "merge", "--abort", ok=False)
        print("::warning::main ließ sich nicht nach dev holen. Das muss eine KI von Hand machen.")
    lauf("gh", "api", "-X", "POST", f"repos/{REPO}/pages/builds", ok=False)
    name = REPO.split("/")[1]
    for i in range(60):
        try:
            with urllib.request.urlopen(f"https://{BESITZER.lower()}.github.io/{name}/version.json?{time.time()}", timeout=20) as r:
                if json.load(r)["c"] >= v["c"]:
                    return print("Live:", v["v"])
        except Exception as e:
            print("noch nicht da:", e)
        time.sleep(10)
    sys.exit("Hochgeladen, aber nach zehn Minuten zeigt die Seite noch die alte Version")


if __name__ == "__main__":
    {"frage": frage, "stand": stand, "vorbereiten": vorbereiten, "live": live}[sys.argv[1]](*sys.argv[2:])
