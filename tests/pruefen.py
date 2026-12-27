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
  save.st=null;stS().he={start:1}}"""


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
            for i in range(1, 21):
                s.evaluate("i=>{run.floor=i-1;run.rb=undefined;next();me.inv=1e9}", i)
                gut = warte(s, f"G.mode==='play'&&run.floor==={i}&&(!!L.boss===istBoss({i}))")
                s.wait_for_timeout(500)
                if not gut:
                    pruefe(f"Abschnitt {i} läuft, {lage}", False)
            pruefe(f"Alle Standorte laufen, {lage}", s.evaluate("run.floor") == 20)
            s.context.close()

        s = seite("Alter Stand")
        alt = s.evaluate("()=>{const a=cleanSave({cr:500,up:{},hero:{name:'Alt',role:'soldner',w1:{k:'rifle',l:9,r:1,m:['fire']},bh:{vamp:1,twin:2},on:['vamp','twin'],xp:900}});return[a.cr,a.hero.w1.k,a.hero.w1.l,a.hero.xp,!!a.hero.bh.twin]}")
        pruefe("Alter Spielstand lädt", alt == [500, "rifle", 9, 900, False], alt)
        alt = s.evaluate("()=>{const a=cleanSave({cr:500,up:{},w:'garten',st:{d:4,w:{turm:1},s:[],x:[],e:1},hero:{name:'Alt',role:'soldner',w1:{k:'rifle',l:9}},run:{floor:12,w:'garten',role:'soldner',earn:70,wep:{k:'rifle',l:9}}});return[a.cr,a.w,a.run,a.st.nr,a.st.so]}")
        pruefe("Lauf aus Version 3 wird gutgeschrieben", alt == [570, "nord", None, 5, 0], alt)
        s.context.close()

        # Zähler, Vorstände, Finale und die drei Enden
        s = seite("Geschichte")
        texte = s.evaluate("()=>[SO.length,SO.map(o=>o.rest).join(),Object.keys(TXT.herta).length,SO.every(o=>o.name&&o.plakat&&o.boss.name&&o.boss.amt)]")
        pruefe("Texte der Geschichte vollständig", texte == [6, "1650,1300,800,400,120,1", 5, True], texte)
        s.evaluate("()=>{run=newRun();me=mkMe();ps=[me];use(me)}")
        staende = s.evaluate("""()=>SO.map((o,i)=>{run.floor=i*3+2;run.rb=undefined;next();const e={k:'guard',za:0},a=run.rb;zaehl(e);const b=run.rb;e.za=1;zaehl(e);const c=run.rb;run.rb=o.rest+1;e.za=0;zaehl(e);const d=run.rb===o.rest+1;
          for(const q of ens)if(['rack','barren','holo'].includes(q.k))q.dead=true;L.boss.sch=0;hurtE(L.boss,1e9,0,0,true);return[a-b,b-c,d,run.rb===o.rest,stS().so===i+1].join()})""")
        pruefe("Restbelegschaft zählt richtig", all(x == "1,0,true,true,true" for x in staende), staende)
        for k, rest in ((1, 0), (3, 1), (2, 2000)):
            s.evaluate("()=>{run={...newRun(),floor:KELLER-1};me=mkMe();ps=[me];next();me.inv=1e9;for(const q of ens)if(q.k==='rack')hurtE(q,1e9,0,0,true)}")
            warte(s, "L.boss&&!L.boss.sch")
            s.evaluate("()=>{L.boss.p2=L.boss.p3=1;hurtE(L.boss,1e9,0,0,true)}")
            pruefe(f"Drei Wege stehen offen, Ende {k}", warte(s, "!!L.wege", 30000))
            s.evaluate("k=>{me.inv=1e9;if(k===1)hurtE(ens.find(e=>e.k==='anlage'),1e9,0,0,true);else{const w=WEG[k===2?'sessel':'tuer'];me.x=w[0]*T;me.y=w[1]*T}}", k)
            pruefe(f"Ende {k}: Zähler stimmt", warte(s, f"L.ende&&L.ende.k==={k}&&run.rb==={rest}", 30000))
            weiter = "run.floor===1&&run.loop===1&&run.rb===2000" if k == 2 else "run.floor===0"
            pruefe(f"Ende {k}: danach geht es weiter", warte(s, f"G.mode==='play'&&!L.ende&&{weiter}", 40000))
        s.evaluate("()=>{stS().lp=0;run={...newRun(),floor:7};me=mkMe();ps=[me];next();me.sh=me.inv=0;hurtP(1e9)}")
        pruefe("Tod: neuer Klon, neue Nummer, gleicher Standort", warte(s, "run.floor===0&&stS().nr===2&&startF()===7", 30000))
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
        for i in (3, 6, 12, 15, 18, 19, 20):
            h.evaluate("i=>{run.floor=i-1;run.rb=undefined;next();for(const p of ps)p.inv=1e9}", i)
            gut = warte(g, f"run&&run.floor==={i}&&run.rb===rbStart({i})&&(!istBoss({i})||!!L.boss)")
            g.wait_for_timeout(900)
            if not gut:
                pruefe(f"Gast sieht Abschnitt {i}", False)
        pruefe("Gast kommt bis in den Keller", g.evaluate("run.floor===20&&ens.some(e=>e.k==='rack')&&L.obj.some(o=>o.k==='klontank')"))
        h.evaluate("()=>{for(const q of ens)if(q.k==='rack')hurtE(q,1e9,0,0,true)}")
        warte(h, "L.boss&&!L.boss.sch")
        h.evaluate("()=>{L.boss.p2=L.boss.p3=1;hurtE(L.boss,1e9,0,0,true)}")
        pruefe("Gast sieht die drei Wege", warte(g, "!!L.wege&&L.obj.some(o=>o.k==='sessel')", 30000))
        h.evaluate("ende(3)")
        pruefe("Ende führt beide zurück in die Basis", warte(g, "!!N.heim&&run.floor===0", 40000) and warte(h, "!!N.heim&&run.floor===0"))
        g.evaluate("menu()")
        pruefe("Gastgeber merkt, wenn jemand geht", warte(h, "!N.conns.length"))
        pruefe("Keine Fehler in der Konsole", not pannen, pannen[:3])
        b.close()


dateien()
if "--ohne-browser" not in sys.argv:
    browser()
print("\n" + (f"{len(fehler)} Fehler: " + ", ".join(fehler) if fehler else "Alles gut."))
sys.exit(bool(fehler))
