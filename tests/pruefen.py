#!/usr/bin/env python3
"""Prüft Nullturm: Dateien, Syntax, Start, Basis, Stationen und Mehrspieler zu zweit.
Aufruf: python3 tests/pruefen.py [--ohne-browser]      Ende mit 0 = alles gut."""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ORDNER = Path(__file__).resolve().parent.parent
SEITE = (ORDNER / "index.html").read_text(encoding="utf-8")
fehler = []


def pruefe(name, ok, info=""):
    print(("ok      " if ok else "FEHLER  ") + name + (f"  ({info})" if info and not ok else ""))
    if not ok:
        fehler.append(name)


def dateien():
    v = json.loads((ORDNER / "version.json").read_text(encoding="utf-8"))
    ver, vname = re.search(r"const VER=(\d+)", SEITE), re.search(r"const VNAME='([^']+)'", SEITE)
    pruefe("Versionsnummer passt zu version.json", bool(ver) and int(ver[1]) == v["c"], v)
    pruefe("Versionsname passt zu version.json", bool(vname) and vname[1] == v["v"], v)
    pruefe("App zur Version liegt bereit", (ORDNER / f"Nullturm-{v['v']}.apk").exists())
    geheim = [str(p.relative_to(ORDNER)) for p in ORDNER.rglob("*") if ".git" not in p.parts
              and (p.suffix in (".jks", ".keystore", ".p12", ".pem") or p.name.startswith(".env"))]
    pruefe("Keine Schlüsseldateien im Repo", not geheim, geheim)
    pruefe("Keine Reste von Zusammenführungen", not re.search(r"^(<{7}|>{7}) ", SEITE, re.M))
    if shutil.which("node"):
        code = max(re.findall(r"<script>(.*?)</script>", SEITE, re.S), key=len)
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
            f.write(code)
        r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
        os.unlink(f.name)
        pruefe("JavaScript ohne Syntaxfehler", r.returncode == 0, r.stderr[-400:])


HELD = """n=>{save.snd=false;TIP.length=0;resCap=.4;g4s=.4;resize();
  save.hero=cleanHero({name:n,look:{a:0,b:1},role:'soldner',w1:mkW('rifle',8,1),w2:mkW('shotgun',5)});
  save.st={i:1,w:{turm:1},s:[]};once('filmturm');once('briefturm')}"""


def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        chrome = os.environ.get("CHROME") or next((c for c in map(shutil.which, ("google-chrome", "chromium")) if c), None)
        b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox", "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--disable-features=WebRtcHideLocalIpsWithMdns"])
        pannen = []

        def seite(name, breit=390, hoch=844):
            s = b.new_context(viewport={"width": breit, "height": hoch}, has_touch=True).new_page()
            s.on("pageerror", lambda e: pannen.append(f"{name}: {(e.stack or str(e))[:400]}"))
            s.goto((ORDNER / "index.html").as_uri(), wait_until="domcontentloaded")
            s.wait_for_timeout(400)
            s.evaluate(HELD, name)
            return s

        def warte(s, js, ms=15000):
            try:
                s.wait_for_function(js, timeout=ms)
                return True
            except Exception:
                return False

        for lage, breit, hoch in (("hoch", 390, 844), ("quer", 844, 390)):
            s = seite("Allein " + lage, breit, hoch)
            s.evaluate("hub()")
            pruefe(f"Basis startet, {lage}", warte(s, "G.mode==='play'&&run.floor===0"))
            for k in s.evaluate("L.mach.map(m=>m.k)"):
                s.evaluate("k=>{const m=L.mach.find(m=>m.k===k);use(me);openMach(me,m)}", k)
                s.wait_for_timeout(250)
                gut = s.evaluate("!panel.hidden&&panel.scrollWidth<=panel.clientWidth+1")
                pruefe(f"Station {k} öffnet und passt, {lage}", gut)
                s.evaluate("()=>{Cr=null;if(me.busy)machDo(me,'close')}")
            s.evaluate("()=>{run.floor=2;next()}")
            pruefe(f"Etage 3 läuft, {lage}", warte(s, "G.mode==='play'&&run.floor===3&&ens.length>0"))
            s.wait_for_timeout(1500)
            s.context.close()

        s = seite("Alter Stand")
        alt = s.evaluate("()=>{const a=cleanSave({cr:500,up:{},hero:{name:'Alt',role:'soldner',w1:{k:'rifle',l:9,r:1,m:['fire']},bh:{vamp:1,twin:2},on:['vamp','twin'],xp:900}});return[a.cr,a.hero.w1.k,a.hero.w1.l,a.hero.xp,!!a.hero.bh.twin]}")
        pruefe("Alter Spielstand lädt", alt == [500, "rifle", 9, 900, False], alt)
        s.context.close()

        h, g = seite("Gastgeber"), seite("Gast")
        h.evaluate("hostRoom()")
        pruefe("Raum öffnen führt in die eigene Basis", warte(h, "G.mode==='play'&&!!N.heim&&N.host"))
        angebot = h.evaluate("async()=>{const[c,o]=await mkOffer(false);N.offer=c;return o}")
        antwort = g.evaluate("async o=>{N.guest=true;N.host=false;N.code='';N.view='join';const[c,a]=await mkAnswer(o,false);N.conns=[c];c.fail=()=>{};return a}", angebot)
        h.evaluate("a=>{N.ans=1;scanned(a)}", antwort)
        pruefe("Gast kommt in seine eigene Basis", warte(g, "G.mode==='play'&&!!N.heim&&N.guest"))
        h.evaluate("()=>{raumAuf();NET.go()}")
        pruefe("Runde startet beim Gastgeber", warte(h, "G.mode==='play'&&run.floor===1&&ps.length===2"))
        pruefe("Runde startet beim Gast", warte(g, "G.mode==='play'&&run&&run.floor===1&&ps.length===2&&!N.heim"))
        h.evaluate("()=>{const p=ps[1];pick_.push({k:'wep',w:mkW('tesla',9,3),x:p.x+20,y:p.y})}")
        warte(g, "!!me.near")
        g.evaluate("schickAb('boden')")
        pruefe("Rohrpost bringt die Waffe zum Gast", warte(g, "save.stash.some(w=>w.k==='tesla')"))
        g.evaluate("menu()")
        pruefe("Gastgeber merkt, wenn jemand geht", warte(h, "ps.length===1&&!N.conns.length"))
        pruefe("Keine Fehler in der Konsole", not pannen, pannen[:3])
        b.close()


dateien()
if "--ohne-browser" not in sys.argv:
    browser()
print("\n" + (f"{len(fehler)} Fehler: " + ", ".join(fehler) if fehler else "Alles gut."))
sys.exit(bool(fehler))
