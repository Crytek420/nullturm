#!/usr/bin/env python3
"""Vorschläge von außen: nach dev übernehmen und bei einem Nein wieder herausnehmen.
  vorschlag.py uebernehmen   nach der Prüfung eines Pull Requests aus einer fremden Kopie
  vorschlag.py antwort       gibt Nein oder Vielleicht samt Begründung weiter, ein Nein nimmt die Vorschläge aus dev
Fremder Code wird hier nie ausgeführt, nur gelesen."""
import os, re, sys
from freigabe import REPO, abschnitt, api, fremde, lauf

# Nur das darf ohne Mensch nach dev. Alles andere (Automatik, App, Anleitung für KIs) sieht sich erst jemand an
ERLAUBT = {"index.html", "tests/pruefen.py", "README.md"}


def sag(nr, text):
    # Nicht jedes Mal dasselbe schreiben, wenn die Prüfung noch einmal läuft
    alt = api(f"issues/{nr}/comments?per_page=100")
    if not any(k["user"]["login"] == "github-actions[bot]" and k["body"] == text for k in alt):
        api(f"issues/{nr}/comments", {"body": text})
    print(f"#{nr}: {text}")


def uebernehmen():
    sha, kopie = os.environ["KOPF"], os.environ["KOPIE"]
    if kopie == REPO:
        return print("Kommt aus dem eigenen Repo, das macht pruefen.yml.")
    treffer = [p for p in api("pulls?state=open&per_page=100") if p["head"]["sha"] == sha and (p["head"]["repo"] or {}).get("full_name") == kopie]
    if not treffer:
        return print("Kein offener Pull Request zu diesem Stand.")
    p = treffer[0]
    nr = p["number"]
    if p["draft"]:
        return print("Noch ein Entwurf.")
    if os.environ["ERGEBNIS"] != "success":
        return sag(nr, "Danke für den Vorschlag! Die Prüfung ist noch rot, deshalb wird er noch nicht übernommen. Sobald sie grün ist, geht es von allein weiter.")
    if p["base"]["ref"] != "dev":
        return sag(nr, "Danke für den Vorschlag! Bitte stell das Ziel auf `dev` um, dann geht es von allein weiter.")
    dateien = {f for d in api(f"pulls/{nr}/files?per_page=100") for f in (d["filename"], d.get("previous_filename")) if f}
    if p.get("changed_files", 0) > 100 or not dateien <= ERLAUBT:
        return sag(nr, "Danke für den Vorschlag! Er ändert Dateien, die nicht von allein übernommen werden: " + ", ".join(f"`{f}`" for f in sorted(dateien - ERLAUBT)[:10]) + ". Ohne diese Änderungen geht es von allein weiter.")
    if not abschnitt(p["body"], "Für Spieler"):
        return sag(nr, "Danke für den Vorschlag! Es fehlt noch der Abschnitt „Für Spieler“ in der Beschreibung. Danach geht es von allein weiter.")
    titel = re.sub(r"\s*\(#\d+\)\s*$", "", p["title"])
    r = lauf("gh", "api", "-X", "PUT", f"repos/{REPO}/pulls/{nr}/merge", "-f", "merge_method=squash", "-f", f"sha={sha}", "-f", f"commit_title={titel} (#{nr})", ok=False)
    if r.returncode:
        print(r.stderr)
        return sag(nr, "Danke für den Vorschlag! Er lässt sich gerade nicht zusammenführen. Bitte hol den neuesten Stand von `dev` in deinen Zweig, dann geht es von allein weiter.")
    sag(nr, "Danke, ist übernommen! Ob es live geht, entscheidet jetzt der Besitzer.")
    lauf("gh", "workflow", "run", "frage.yml", "--ref", "main")


def antwort():
    wort, frage = os.environ["WORT"], os.environ["FRAGE"]
    m = re.search(r"<!-- stand:([0-9a-f]{40}) -->", api(f"issues/{frage}")["body"] or "")
    grund = re.sub(r"^\W*\w+[\s,.:;!–-]*", "", os.environ["TEXT"].replace("\r", "").strip())
    # Bei Antworten per E-Mail hängt die alte Nachricht darunter
    grund = re.split(r"\n(?:>|On .*wrote:|Am .*schrieb|-{2,}|_{5,})", grund)[0].strip().replace("@", "@\u200b")[:1500]
    lauf("git", "fetch", "-q", "origin", "main", "dev")
    liste = fremde(m[1]) if m else []
    zitat = "\n\n" + "\n".join("> " + z for z in grund.split("\n")) if grund else ""
    if wort == "vielleicht":
        for nr, wer, _ in liste:
            sag(nr, "Der Besitzer ist sich noch nicht sicher." + (zitat or " Einen Grund hat er nicht dazugeschrieben.") + "\n\nVerbesserungen gern als neuer Pull Request nach `dev`.")
        return
    lauf("git", "checkout", "-q", "-B", "dev", "origin/dev")
    weg = []
    for nr, wer, commit in reversed(liste):
        if lauf("git", "revert", "--no-commit", commit, ok=False).returncode:
            lauf("git", "revert", "--abort", ok=False)
            lauf("git", "reset", "-q", "--hard", "HEAD")
            api(f"issues/{frage}/comments", {"body": f"Den Vorschlag #{nr} konnte ich nicht von allein herausnehmen, weil danach an derselben Stelle weitergebaut wurde. Er bleibt vorerst auf `dev`. Das muss eine KI machen."})
            continue
        lauf("git", "commit", "-q", "--allow-empty", "-m", f"Zurückgenommen: #{nr}")
        weg.append(nr)
    if not weg:
        return
    lauf("git", "push", "origin", "dev")
    for nr in weg:
        sag(nr, "Der Besitzer möchte das so nicht im Spiel haben, es ist wieder draußen." + zitat + "\n\nEin neuer Anlauf ist willkommen, einfach als neuer Pull Request nach `dev`.")
    # Steckt noch anderes in dev, kommt dafür eine eigene Frage
    lauf("gh", "workflow", "run", "frage.yml", "--ref", "main")


if __name__ == "__main__":
    {"uebernehmen": uebernehmen, "antwort": antwort}[sys.argv[1]]()
