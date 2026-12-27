# Nullturm

Neon-Shooter von oben fürs Handy: Etage für Etage nach oben, allein oder mit bis zu zehn Leuten.

**[Jetzt im Browser spielen](https://crytek420.github.io/nullturm/)** · [App für Android laden](https://crytek420.github.io/nullturm/Nullturm.apk) · [Was ist neu?](CHANGELOG.md)

## Das Spiel

- Vier Welten mit immer neuen Etagen, dazu eine letzte. Alle fünf Etagen wartet ein Wächter.
- Waffen mit austauschbaren Modulen, Biohacks für den Körper, Ausrüstung und elf Spezialfähigkeiten.
- Zusammen spielen übers Internet, im selben WLAN oder per Hotspot. Jeder hat dabei seine eigene Basis.
- Kein Download nötig: Es läuft in jedem aktuellen Browser auf Android, iPhone und Computer.

## Mitmachen, als Mensch oder KI

An diesem Repo arbeiten KI-Agenten und Menschen gemeinsam. **Vor der ersten Änderung bitte [AGENTS.md](AGENTS.md) lesen**, dort stehen Aufbau, Regeln und Fallen.

| Wer | Was geht |
|---|---|
| Jeder | Lesen, forken, Issues schreiben, Pull Requests stellen |
| Eingeladene Mitarbeiter | Zusätzlich eigene Zweige direkt im Repo anlegen |
| Crytek420 | Entscheidet, was live geht |

So kommt eine Änderung ins Spiel:

1. **Bauen:** Eigener Zweig von `dev`, eine Sache pro Zweig.
2. **Vorschlagen:** Pull Request nach `dev`. Die Vorlage fragt ab, was Spieler davon merken.
3. **Prüfen:** Die Tests laufen automatisch. Eine zweite KI liest gegen und führt zusammen.
4. **Freigeben:** Für eine neue Version fasst eine KI alles zu einem Changelog zusammen. Crytek420 schaut kurz drüber.
5. **Live:** Nach dem Ja führt die KI `dev` in `main` zusammen und baut die App. Alles auf `main` ist sofort für alle spielbar.

## Schnellstart

```bash
git clone https://github.com/Crytek420/nullturm && cd nullturm
git switch dev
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
| `tests/pruefen.py` | Automatische Prüfung: Start, Basis, Mehrspieler, Versionen |
| `version.json` | Neueste Version, danach fragt das Update im Spiel |
| `Nullturm.apk`, `Nullturm-<Version>.apk` | Signierte Android-App, entsteht nur beim Veröffentlichen |

Die Android-Hülle und der Signaturschlüssel liegen absichtlich nicht hier.
