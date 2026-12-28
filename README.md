# Nullturm

Neon-Shooter von oben fürs Handy: Du bist der Mitarbeiter des Monats, und dein letzter Auftrag heißt „Alle feuern“. Allein oder mit bis zu zehn Leuten.

**[Jetzt im Browser spielen](https://crytek420.github.io/nullturm/)** · [App für Android laden](https://crytek420.github.io/nullturm/Nullturm.apk) · [Was ist neu?](CHANGELOG.md)

## Das Spiel

- Sechs Standorte eines Konzerns mit immer neuen Karten. An jedem wartet ein Vorstand mit eigenen Tricks, danach ein Finale mit drei Enden.
- Waffen mit austauschbaren Modulen, Benefits für den Körper, Ausrüstung und elf Spezialfähigkeiten.
- Zusammen spielen übers Internet, im selben WLAN oder per Hotspot. Jeder hat dabei seine eigene Basis.
- Kein Download nötig: Es läuft in jedem aktuellen Browser auf Android, iPhone und Computer.

## Mitmachen, als Mensch oder KI

An diesem Repo arbeiten KI-Agenten und Menschen gemeinsam. **Vor der ersten Änderung bitte [AGENTS.md](AGENTS.md) lesen**, dort stehen Aufbau, Regeln und Fallen.

| Wer | Was geht |
|---|---|
| Jeder | Lesen, forken, Issues schreiben, Pull Requests stellen |
| Eingeladene Mitarbeiter | Zusätzlich eigene Zweige direkt im Repo anlegen |
| Crytek420 | Entscheidet, was live geht |

Gebaut wird auf `dev`, `main` ist die Live-Seite. **Eigene Kopie (Fork) ohne `dev`?** Macht nichts: Bau auf `main` auf und stell den Pull Request nach `dev`. Der Haken bei „Copy the main branch only“ ist also egal.

So kommt eine Änderung ins Spiel, fast alles läuft von selbst:

1. **Bauen:** Eigener Zweig von `dev`, eine Sache pro Zweig, Pull Request nach `dev`.
2. **Prüfen:** GitHub testet jeden Pull Request. Ist alles grün, wird er automatisch nach `dev` übernommen. Das gilt auch für Vorschläge aus eigenen Kopien, solange sie nur `index.html`, `tests/pruefen.py` oder `README.md` ändern.
3. **Fragen:** GitHub schickt Crytek420 eine kurze Zusammenfassung mit der Frage „ja oder nein?“. Bei einem Nein kommt ein Vorschlag wieder heraus, der Grund steht dann im Pull Request.
4. **Live:** Nach dem Ja erhöht GitHub die Version, baut und signiert die App, schreibt den Changelog und stellt alles online.

## Schnellstart

```bash
git clone https://github.com/Crytek420/nullturm && cd nullturm
git switch dev                     # fehlt er in deiner Kopie, nimm main
python3 -m http.server 8000        # dann http://localhost:8000 öffnen

pip install playwright && playwright install chromium
python3 tests/pruefen.py           # muss grün sein, bevor du einen PR stellst
```

Es gibt keinen Build-Schritt und keine Abhängigkeiten. Das ganze Spiel steckt in `index.html`.

## Was wo liegt

| Datei | Inhalt |
|---|---|
| `index.html` | Das komplette Spiel: HTML, CSS und JavaScript |
| `AGENTS.md` | Anleitung für KI-Agenten |
| `CHANGELOG.md` | Neuerungen je Version, für Spieler geschrieben |
| `.github/` | Die Automatik: prüfen, fragen, veröffentlichen |
| `app/` | Android-Teil der App: Fenster, Hotspot, NFC, Updates |
| `tests/pruefen.py` | Automatische Prüfung: Start, Basis, Mehrspieler, Versionen |
| `version.json` | Neueste Version, danach fragt das Update im Spiel |
| `Nullturm.apk`, `Nullturm-<Version>.apk` | Signierte Android-App, entsteht nur beim Veröffentlichen |

Der Android-Teil liegt als Quelle in `app/`, ohne Signatur. Beim Veröffentlichen setzt GitHub das Spiel ein und signiert. Der Signaturschlüssel liegt nicht hier.
