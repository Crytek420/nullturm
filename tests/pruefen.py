#!/usr/bin/env python3
"""Prüft Nullturm: Dateien, Syntax, Start, Basis, Stationen und Mehrspieler zu zweit.
Aufruf: python3 tests/pruefen.py [--ohne-browser]      Ende mit 0 = alles gut."""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, zipfile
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
    quellen = sorted(p for q in ("src", "stub", "res") for p in (ORDNER / "app" / q).rglob("*") if p.is_file()) + [ORDNER / "app/AndroidManifest.xml"]
    liste = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ORDNER / 'app').as_posix()}\n" for p in sorted(quellen, key=lambda p: p.relative_to(ORDNER / "app").as_posix().encode()))
    with zipfile.ZipFile(ORDNER / "app/huelle.apk") as z:
        pruefe("App-Hülle passt zu ihren Quellen", z.read("assets/quelle.txt").decode().strip() == hashlib.sha256(liste.encode()).hexdigest(), "bash app/bauen.sh")
        sm = z.read("res/xml/spielmodus.xml")
        pruefe("App widerspricht der Spiele-Drossel", (0x0101065A).to_bytes(4, "little") in sm and "allowGameFpsOverride".encode("utf-16-le") in sm, "app/spielmodus.py")
    pruefe("Keine Reste von Zusammenführungen", not re.search(r"^(<{7}|>{7}) ", SEITE, re.M))
    if shutil.which("node"):
        code = max(re.findall(r"<script>(.*?)</script>", SEITE, re.S), key=len)
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
            f.write(code)
        r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
        os.unlink(f.name)
        pruefe("JavaScript ohne Syntaxfehler", r.returncode == 0, r.stderr[-400:])


HELD = """n=>{const FILME=['gintro',...[1,2,3,4,5,6].flatMap(i=>['fs'+i,'gs'+(i-1)]),'fh1'];save.snd=false;TIP.length=0;resCap=.4;g4s=.4;SB='http://127.0.0.1:9';resize();
  save.hero=cleanHero({name:n,look:{a:0,b:1},role:'soldner',w1:mkW('rifle',8,1)});
  save.st=null;stS().he={start:1};stS().s=FILME}"""


def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        chrome = os.environ.get("CHROME") or next((c for c in map(shutil.which, ("google-chrome", "chromium")) if c), None)
        def starte():
            return p.chromium.launch(executable_path=chrome, args=["--no-sandbox", "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--disable-features=WebRtcHideLocalIpsWithMdns"])
        b = starte()
        pannen = []

        def seite(name, breit=390, hoch=844):
            s = b.new_context(viewport={"width": breit, "height": hoch}, has_touch=True).new_page()
            s.on("pageerror", lambda e: pannen.append(f"{name}: {(e.stack or str(e))[:400]}"))
            s.goto((ORDNER / "index.html").as_uri(), wait_until="domcontentloaded")
            s.wait_for_timeout(400)
            s.evaluate(HELD, name)
            return s

        def warte(s, js, ms=45000):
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
            for i in range(1, 33):
                s.evaluate("i=>{run.floor=i-1;next();me.inv=1e9}", i)
                gut = warte(s, f"G.mode==='play'&&run.floor==={i}&&(!!L.boss===istBoss({i}))")
                s.wait_for_timeout(250)
                if not gut:
                    pruefe(f"Abschnitt {i} läuft, {lage}", False)
            pruefe(f"Alle Standorte laufen, {lage}", s.evaluate("run.floor") == 32)
            # Sprengläufer trifft einen Verbündeten und den Kartenträger: Die Karte muss trotzdem fallen
            s.evaluate("()=>{let n=0;do{run.floor=0;next()}while(!L.elite&&n++<9);G.mode='pause'}")
            karte = s.evaluate("""()=>{G.mode='play';const el=L.elite;ens=[el];/* Platz frei räumen, sonst steht manchmal eine Kiste dazwischen */L.obj=[];L.mach=[];bar=[];for(let y=-2;y<3;y++)for(let x=-2;x<4;x++)clr(Math.floor(el.x/T)+x,Math.floor(el.y/T)+y);me.inv=1e9;me.x=el.x+400;const e={id:++uid,k:'guard',d:EN.guard,x:el.x+30,y:el.y,r:15,a:0,hp:110,max:110,wk:0,ph:1,side:1};mkMate(me,e,50);el.hp=5;el.stun=99;
              const q=addE('bomb',el.x+55,el.y);q.alert=true;let f='';for(let i=0;i<400;i++){try{step(1/60)}catch(x){f=f||x.message}}return f||(L.key||pick_.some(p=>p.k==='key')?'':'keine Karte, '+[!!el.dead,q.dead,Math.round(dist(q,el)),mates.length,run.floor,G.mode].join())}""")
            pruefe(f"Karte fällt auch, wenn ein Verbündeter beteiligt ist, {lage}", not karte, karte)
            for va in ("tresor", "ruf", "flucht"):
                gut = s.evaluate("""va=>{let n=0;do{run.lv='x';run.floor=6;next()}while(L.va?.k!==va&&n++<200);if(L.va?.k!==va)return'kommt nicht';me.inv=1e9;const v=L.va;for(let i=0;i<60*120&&!v.done;i++){ens=[];me.inv=1e9;me.x=v.x+50;me.y=v.y;if(va==='flucht')me.x=v.x+400;G.mode='play';step(1/60)}
                  return v.done&&(L.key||pick_.some(p=>p.k==='key'))?'':'Aufzug bleibt zu'}""", va)
                pruefe(f"Weg zum Aufzug: {va}, {lage}", not gut, gut)
            s.evaluate("()=>{run.floor=4;next();me.inv=1e9;hurtE(L.boss,1e9,0,0,true);L.key=true;floorDone()}")
            pruefe(f"Seite nach dem Vorstand passt, {lage}", s.evaluate("!panel.hidden&&!!$('rkE')&&!pin.querySelector('[data-a=weiter]')&&panel.scrollWidth<=panel.clientWidth+1"))
            s.evaluate("()=>{window.V0=[save.cr,run.earn,save.run.earn]}")
            s.click("#rkE")
            pruefe(f"Reisekosten: eingereicht, Geld ist genau einmal zu Hause, {lage}", warte(s, "!!pin.querySelector('[data-a=weiter]')") and s.evaluate("save.cr>=V0[0]+V0[1]&&save.cr<V0[0]+V0[1]+90&&run.earn===0&&save.run.earn===0&&save.run.floor===6&&panel.scrollWidth<=panel.clientWidth+1"))
            s.evaluate("ACT.weiter()")
            pruefe(f"Danach geht es weiter, {lage}", warte(s, "G.mode==='play'&&run.floor===6"))
            s.evaluate("()=>{WER='Wachmann';gameOver()}")
            pruefe(f"Bilanz nach dem Tod passt, {lage}", s.evaluate("!panel.hidden&&!!pin.querySelector('[data-a=hub]')&&panel.scrollWidth<=panel.clientWidth+1"))
            s.evaluate("ACT.hub()")
            pruefe(f"Und zurück in die Basis, {lage}", warte(s, "G.mode==='play'&&run.floor===0&&panel.hidden"))
            s.context.close()

        s = seite("Alter Stand")
        alt = s.evaluate("()=>{const a=cleanSave({cr:500,up:{},hero:{name:'Alt',role:'soldner',w1:{k:'rifle',l:9,r:1,m:['fire']},bh:{vamp:1,twin:2},on:['vamp','twin'],xp:900}});return[a.cr,a.hero.w1.k,a.hero.w1.l,a.hero.xp,!!a.hero.bh.twin]}")
        pruefe("Alter Spielstand lädt", alt == [500, "rifle", 9, 900, False], alt)
        alt = s.evaluate("()=>{const a=cleanSave({cr:500,up:{},w:'garten',st:{d:4,w:{turm:1},s:[],x:[],e:1},hero:{name:'Alt',role:'soldner',w1:{k:'rifle',l:9}},run:{floor:12,w:'garten',role:'soldner',earn:70,wep:{k:'rifle',l:9}}});return[a.cr,a.w,a.run,a.st.nr,a.st.so]}")
        pruefe("Lauf aus Version 3 wird gutgeschrieben", alt == [570, "nord", None, 5, 0], alt)
        s.context.close()

        # Filme: Anfang, jeder Vorstand, danach geht es an derselben Stelle weiter
        s = seite("Filme")
        durch = "()=>{for(let i=0;i<4000&&KF;i++){filmStep(1/30);if(i%50===0&&KF)filmBild()}return G.mode==='play'&&!$('hud').hidden}"
        pruefe("Film am Anfang läuft durch", s.evaluate("()=>{stS().s=[];hub();return G.mode==='film'}") and s.evaluate(durch))
        pruefe("Film am Anfang kommt nur einmal", s.evaluate("()=>{hub();return G.mode==='play'}"))
        pruefe("Filmbilder: jede Szene hat ihr Bild, keine Leiche im Block, Sätze kurz, Vorspann um eine Minute", s.evaluate("""()=>{const B=new Set,F=film;let d=0,lang='';film=P=>{for(const s of P){for(const n of[s.B,s.B2])if(n)B.add(n);if(s.satz?.length>150)lang=s.satz}d||=P.reduce((a,s)=>a+(s.f||0)+(s.d||0),0)};
          introFilm(()=>{});for(let k=1;k<4;k++)endFilm(k,()=>{});for(const k of['s1','s2','s3','s4','s5','s6','h1'])film(rueckB(k));film=F;G.mk=null;kiB('laden');const da=Object.keys(KID);if(lang)return lang;if(d<45||d>85)return'Dauer '+d;const f=[...B].filter(n=>!da.includes(n)||!KID[n][0]),z=da.filter(n=>!B.has(n));return f.length||z.length?'fehlt '+f+' übrig '+z:true}""") is True)
        s.evaluate("()=>{window.mtVor=JSON.stringify({...save,at:0});menu();messen(.25)}")
        warte(s, "!MTA&&!!$('mtU')", 150000)
        pruefe("Tempo messen: läuft durch, nennt Ergebnisse und lässt den Spielstand in Ruhe", s.evaluate("""()=>{const t=$('mtT')?.value||'';if(/abgebrochen/.test(t)||!/volle Schönheit: \\d+/.test(t)||!/Licht und Nebel/.test(t))return t.slice(0,300)||'leer';const a=JSON.parse(mtVor),b={...save,at:0};if(JSON.stringify(a.st)!==JSON.stringify(b.st)||a.cr!==b.cr||a.best!==b.best)return'Stand geändert';$('mtF').click();$('eZ').click();stS().s=['gintro'];hub();const ok=G.mode==='play'&&!spar&&g4s<=1;resCap=g4s=.4;resize();return ok}""") is True)
        pruefe("Vorspann: Tippen zeigt erst den Satz, dann das nächste Bild", s.evaluate("""()=>{introFilm(()=>{});filmStep(.1);filmWeiter();const a=KF.P[0].ganz;for(let i=0;i<8;i++)filmStep(.1);filmWeiter();const b=KF.P[0].ganz&&KF.i===0;filmStep(.02);filmWeiter();for(let i=0;i<6;i++)filmStep(.1);const c=KF.i===1;filmAus();return!a&&b&&c&&!KF&&!KIG&&!Object.keys(KI).length}"""))
        pruefe("Alte Stände sehen die neuen Filme einmal", s.evaluate("""()=>{const f=(best,fv)=>cleanSave({cr:1,up:{},best,je:JE,fv,st:{s:['gintro','fs1','fh1','gs0'],x:[],w:{}}}).st.s.length;return f(7)===1&&f(7,2)===4&&f(0)===4}"""))
        for i in (5, 10, 15, 20, 25, 30, 32):
            pruefe(f"Auftritt in Abschnitt {i}", s.evaluate("i=>{if(run.floor===0)start();run.floor=i;let x,y;const B=bossFilm;bossFilm=h=>{x=L.boss.x;y=L.boss.y;B(h)};enter();bossFilm=B;const a=G.mode==='film',b=("
                   + durch + ")(),d=Math.hypot(L.boss.x-x,L.boss.y-y)<5;enter();return a&&b&&d&&G.mode==='play'}", i))
        pruefe("Figuren: alle Haltungen passen zum Überblenden zusammen", s.evaluate("""()=>{if(!usable3())return true;const w=run.w;for(const k in HUM)for(const g_ of HUM[k].tier?'BRWLAH':'BRSWLAH'){const f=i=>K3[k].m(i/ABL[g_]*TAU,g_==='A'?'raise':g_==='H'?'hau':'',0,g_),a=bake(K3[k].m(0,'',0,'B'),1);for(let i=0;i<ABL[g_];i++){const b=bake(f(i),1);if(a.n!==b.n||a.nv!==b.nv)return k+g_+i}}return true}""") is True)
        pruefe("Förderstraße in 3D: alle Haltungen der Roboterarme passen zusammen, jede Kachel hat ihr Teil", s.evaluate("""()=>{if(!usable3())return true;for(const w in BDA){const A=BDA[w];for(const art of[0,1]){const a=bake(bdArm(A,art,art?-1:1,0),1,0,1);for(let i=1;i<ABL.Z;i++){const b=bake(bdArm(A,art,art?-1:1,i/ABL.Z),1,0,1);if(a.n!==b.n||a.nv!==b.nv)return w+art+' '+i}}for(let q=0;q<4;q++)if(!bdWare(w,q,1).every(p=>p.p.every(isFinite)&&p.c))return'Ware '+w+q}
          for(const f of[11,16,21]){let ok=0;for(let n=0;n<15&&!ok;n++){run.floor=f;next();for(const b of L.bd||[]){ok=1;for(const n of b.k.keys())if(!b.kt.some(k=>Math.floor(k[1]/T)*L.w+Math.floor(k[0]/T)===n))return'Lücke '+f}}if(!ok)return'kein Band '+f;const s=L.bd[0].st[0];cam.x=s.x;cam.y=s.y;G.mode='play';render();if(G4.q.getError())return'Grafikfehler '+f}return true}""") is True)
        pruefe("Looks: jeder Boden, jeder Fleck, jedes Möbel und jeder Kleinkram ist da", s.evaluate("""()=>{const F=[];for(const w in LOOK)for(const l of LOOK[w]){if(l.f&&!TX[l.f])F.push(l.f);if(l.w&&!TX[l.w])F.push(l.w);for(const z of(l.z||'').split(' '))if(z&&!TX['d_'+z])F.push(z);for(const q of l.q||[])if(!KST[q])F.push(q);for(const r of l.r||[])if(!RTH[r])F.push(r)}
          for(const r in RTH)for(const k of RTH[r].p||[])if(!DKO[k])F.push(r+':'+k);for(const r in KLT)for(const k of KLT[r])if(!KL_[k])F.push(r+':'+k);for(const r in ARK)for(const k of ARK[r])if(!DKO[k])F.push(k);return F.join()}""") == "")
        pruefe("Außerhalb der Karte und über den Mauern liegt Decke, nie Boden", s.evaluate("""()=>{const F=[],f0=run.floor,w0=run.w;for(const w in ZDN)if(!TX[ZDN[w]]?.da)F.push('Bild '+ZDN[w]);for(const l of Object.values(LOOK).flat())if(!WDF[l.w])F.push('Wandfarbe '+l.w);
          for(const f of[2,7,12,17,22,27]){run.floor=f;run.w=wOf(f);enter();const mitte=[cam.x,cam.y],vw=W/SC/2,vh=H/SC/2;for(const[x,y]of[[0,0],[L.w*T,0],[0,L.h*T],[L.w*T,L.h*T],[L.w*T/2,L.h*T/2]]){cam.x=x;cam.y=y;const m=mauern(vw,vh);g.save();g.setTransform(1,0,0,1,0,0);
            for(let i=0;i<60;i++){const X=x+((i*.618)%1-.5)*2*vw,Y=y+((i*.271+.1)%1-.5)*2*vh,a=Math.floor((x+(X-x)/WH)/T),b=Math.floor((y+(Y-y)/WH)/T),v=at(a,b);if(v>3&&v<8)continue;const zu=v===1||v===2;if(g.isPointInPath(m.U,X,Y)!==zu&&Math.abs((x+(X-x)/WH)/T-Math.round((x+(X-x)/WH)/T))>.05&&Math.abs((y+(Y-y)/WH)/T-Math.round((y+(Y-y)/WH)/T))>.05)F.push(f+':'+a+','+b+'='+v)}g.restore()}
            const q=dachTief();if(q.width!==L.w+2*ZR||q!==dachTief())F.push('Tiefe '+f);cam.x=mitte[0];cam.y=mitte[1]}run.floor=f0;run.w=w0;return F.slice(0,6)}""") == [])
        pruefe("Möbel stehen frei, aber bei allen gleich", s.evaluate("""()=>{run.floor=2;next();const D=L.dk.filter(Boolean),A=D.map(o=>[o.x,o.y,o.a]),B=D.map(o=>{const q=dkMitte({k:o.k,i:o.i,j:o.j,r:o.r});return[q.x,q.y,q.a]});return D.length>3&&JSON.stringify(A)===JSON.stringify(B)&&new Set(A.map(q=>q[2].toFixed(3))).size>D.length*.7}"""))
        pruefe("Tempo-Automatik: spart, wenn es hilft, und nimmt es zurück, wenn nicht", s.evaluate("""()=>{const g0=ein('gr');einSet('gr',0);grAn();qM=.016;const lauf=(f,n)=>{for(let i=0;i<n;i++)tempo(f(qs))};lauf(()=>.0167,600);const a=qs;lauf(q=>.034-.006*q,1500);const b=qs;grAn();qM=.016;lauf(()=>.0333,900);const c=qs,d=qFest;grAn();qM=.016;tempo(.9);lauf(()=>.0167,300);const e=qs;/* Anzeige springt erst mit der vierten Stufe von 30 auf 60 */grAn();qM=.016;lauf(q=>q<4?.0333:.0167,1500);const f=qs;einSet('gr',g0);grAn();resCap=g4s=.4;resize();return a===0&&b>=2&&b<5&&c===0&&d&&e===0&&f===4?true:[a,b,c,d,e,f].join()}""") is True)
        pruefe("Tempo: je Bild wenig 3D-Arbeit", s.evaluate("""()=>{if(!usable3())return true;const Q=G4.q,o=Q.drawElements;let n=0;Q.drawElements=function(a,b,...c){n+=b/3;return o.call(this,a,b,...c)};let r=true;const st=ens,sp=spar;/* Üblich sind 26.000 Dreiecke, volle Schmelzhallen kommen auf 100.000. Beim Sparen bleibt es bei höchstens 60.000 */
          for(const f of[2,7,12,17,22,27]){run.floor=f;next();G.mode='play';ens=ens.slice(0,3);for(const s of[false,true]){spar=s;for(let i=0;i<8;i++)render();n=0;for(let i=0;i<10;i++){cam.x+=3;G.time+=.016;render()}if(n/10>(s?60000:150000))r=f+(s?' sparsam: ':': ')+Math.round(n/10);if(Q.getError())r='Grafikfehler '+f}if(r!==true)break}spar=sp;delete Q.drawElements;return r}""") is True)
        pruefe("Möbel springen nicht, wenn die Kamera wandert", s.evaluate("""()=>{if(!usable3())return true;/* in voller Schärfe: gemerkte Kisten weichen hier um 178 bis 2.200 Punkte ab, frisch gemalte höchstens um 43 (Schattenränder) */resCap=g4s=1;resize();const lt=leicht;leicht=()=>false;run.floor=2;next();G.mode='play';ens=[];mates=[];par=[];G.shake=0;const x=document.createElement('canvas');x.width=cv.width;x.height=cv.height;const X=x.getContext('2d',{willReadFrequently:true}),hol=()=>{X.drawImage(cv,0,0);return X.getImageData(0,0,x.width,x.height).data},R=Math.random,k=L.dk.filter(Boolean)[0];cam.x=k.x-60;cam.y=k.y;for(let i=0;i<20;i++){cam.x+=1.5;render()}Math.random=()=>.5;render();const a=hol();RU.clear();bdM=null;render();render();const b=hol();Math.random=R;leicht=lt;let n=0;for(let i=0;i<a.length;i+=4)if(Math.abs(a[i]-b[i])+Math.abs(a[i+1]-b[i+1])+Math.abs(a[i+2]-b[i+2])>40)n++;resCap=g4s=.4;resize();return n<100||n}""") is True)
        arena = s.evaluate("""()=>{for(const f of[5,10,15,20,25,30])for(let n=0;n<12;n++){run.floor=f;run.w=wOf(f);build();const v=new Uint8Array(L.t.length),q=[Math.floor(me.y/T)*L.w+Math.floor(me.x/T)];v[q[0]]=1;while(q.length){const c=q.pop();for(const d of[1,-1,L.w,-L.w])if(!v[c+d]&&(L.t[c+d]===0||L.t[c+d]===2||L.t[c+d]===3&&!L.dz[c+d])){v[c+d]=1;q.push(c+d)}}
          if(L.dk.filter(Boolean).length<4)return'leer '+f;for(const o of[...ens,...pick_,...L.mach])if(!v[Math.floor(o.y/T)*L.w+Math.floor(o.x/T)])return f+' '+o.k}return''}""")
        pruefe("Arenen: Dinge am Rand, Vorstand, Heilung und Rand bleiben erreichbar", arena == "", arena)
        pruefe("Stationen: gedreht, Platz davor frei und Rückseite fest", s.evaluate("""()=>{const D=new Set;for(let n=0;n<14;n++){run.floor=[1,6,11,16,21][n%5];next();for(const m of L.mach){D.add(m.d);if(at(Math.floor(m.x/T),Math.floor(m.y/T))!==0)return'zu '+m.k;if(!SX[m.k])continue;const[u,v]=rueck(m),p={x:m.x+u*50,y:m.y+v*50};pushM(p,11);if(Math.hypot(p.x-m.x-u*50,p.y-m.y-v*50)<5)return'offen '+m.k+m.d;const q={x:m.x,y:m.y};pushM(q,11);if(Math.hypot(q.x-m.x,q.y-m.y)>1)return'schiebt '+m.k+m.d}}return D.size===4}""") is True)
        pruefe("Hundehaufen: Schwung bleibt nach dem Loslassen", s.evaluate("""()=>{run.floor=6;enter();G.faT=0;ens=[];me.x=(L.w>>1)*T;me.y=(L.h>>1)*T;const X=me.x,Y=me.y;for(let j=-7;j<8;j++)for(let i=-7;i<8;i++){const x=Math.floor(X/T)+i,y=Math.floor(Y/T)+j;if(x>0&&y>0&&x<L.w-1&&y<L.h-1)L.t[y*L.w+x]=0}L.mach=[];L.br=null;const w=h=>{me.x=X;me.y=Y;me.sl=0;me.slo=null;
          L.obj=h?[{k:'haufen',x:X,y:Y+40,a:0,u:0}]:[];me.mx=0;me.my=1;for(let i=0;i<15;i++)moveP(me,1/60);const y=me.y;me.my=0;for(let i=0;i<60;i++)moveP(me,1/60);return me.y-y};return w(0)<1&&w(1)>25}"""))
        pruefe("Tierbändiger: ein Tier je Art, bleibt bis der Balken leer ist", s.evaluate("""()=>{run.floor=6;me.role='tier';calc(me);use(me);enter();G.faT=0;ens=[];me.ac=0;me.inv=999;me.x=(L.w>>1)*T;me.y=(L.h>>1)*T;for(let j=-7;j<8;j++)for(let i=-7;i<8;i++){const x=(L.w>>1)+i,y=(L.h>>1)+j;if(x>0&&y>0&&x<L.w-1&&y<L.h-1)L.t[y*L.w+x]=0}L.mach=[];L.br=null;
          L.obj=[{k:'katze',x:me.x-60,y:me.y,a:0,u:0}];L.pr=[{k:'schwein',x:me.x+70,y:me.y,vx:0,vy:0,a:0,t:0,h:0,w:0}];addE('hund',me.x,me.y-50);addE('hund',me.x+20,me.y-80);addE('brute',me.x,me.y-110);const e=ens[2];e.hp=e.max=9e4;e.stun=999;
          const druck=()=>{me.ac=0;ability();return mates.map(m=>m.k).join()};const a=druck()==='hund'&&ens.length===2,b=druck()==='hund,miez'&&L.obj[0].u===2,c=druck()==='hund,miez,sau'&&!L.pr.length;mates[0].hp=10;const d=druck()==='hund,miez,sau'&&ens.length===2&&mates[0].hp>40;
          for(let i=0;i<60*40;i++)stepMates(1/60);const f=mates.length===3&&e.hp<9e4;run.floor=7;enter();G.faT=0;const g=mates.filter(m=>m.zahm).length===3;for(const m of mates)m.hp=0;stepMates(1/60);return a&&b&&c&&d&&f&&g&&!mates.length}"""))
        pruefe("Hunde: jeder hat einen eigenen Namen und behält ihn gezähmt", s.evaluate("""()=>{run.floor=6;me.role='tier';calc(me);use(me);enter();G.faT=0;ens=[];mates=[];const H=TXT.hunde,n=()=>[...ens,...mates].filter(e=>e.k==='hund').map(hundN);
          if(new Set(H).size!==H.length)return'Liste doppelt';addE('hund',me.x,me.y-50);uid+=H.length-1;for(let i=0;i<40;i++){addE('hund',me.x,me.y-60);if(i%3===0)uid+=H.length-1}if(new Set(n()).size!==41)return'doppelt';
          const w=ens[0],a=hundN(w);if(werN(w)!=='Wachhund '+a)return'Bilanz';ens=ens.slice(0,3);me.ac=0;ability();const m=mates[0];if(m?.k!=='hund'||hundN(m)!==a)return'gezähmt';
          ens=[];mates=[];me.ac=0;ability();if(!H.includes(hundN(mates[0])))return'Streuner';mates=[];return true}""") is True)
        pruefe("Fähigkeiten: jede Stufe verbessert Werte, Stufe 1 hat die festen Startwerte", s.evaluate("""()=>{const alt={granate:[130,1],schock:[165,1],zeit:[4.5],turm:[12,360,1],wirbel:[2.6,1],tarn:[5],hack:[1,360,1],zauber:[1,1],bass:[4,400],katzen:[13,4],rudel:[1,440],wurf:[1,0]};for(const k in ABI){if(!ABU[k]||ABU[k].some((w,i)=>abWert(k,i,1)!==alt[k][i]||!(abWert(k,i,5)>abWert(k,i,1))))return k}
          run.floor=6;enter();G.faT=0;ens=[];for(const r in ROLE){me.role=r;me.abl={[ROLE[r].ab]:5};calc(me);me.ac=0;ability();if(!(me.ac>0))return'tot '+r}
          me.role='tueftler' in ROLE?'tueftler':Object.keys(ROLE).find(r=>ROLE[r].ab==='turm');const lang=l=>{me.abl=l>1?{turm:l}:{};me.ac=0;sents=[];ability();return sents[0].l};const a=lang(1),b=lang(4);me.abl={};sents=[];mates=[];nades=[];G.slow=0;G.mode='play';return a===12&&b===19.5}""") is True)
        pruefe("Streiken: erst einer, höchstens drei, ohne Zeitlimit, jagt allein und platzt, statt umzufallen", s.evaluate("""()=>{const alt=me.role;me.role=Object.keys(ROLE).find(r=>ROLE[r].ab==='hack');const lauf=l=>{run.floor=6;enter();G.mode='play';G.faT=0;G.rauch=0;L.va=null;L.elite=null;ens=[];mates=[];bul=[];haz=[];L.obj=[];L.mach=[];L.br=null;me.inv=1e9;
          for(let y=1;y<L.h-1;y++)for(let x=1;x<L.w-1;x++)L.t[y*L.w+x]=0;me.x=5*T;me.y=5*T;me.abl={hack:l};calc(me);use(me);for(let i=0;i<5;i++){const e=addE('guard',me.x+90+i*30,me.y+40);e.alert=true}hack(me);const n=mates.length;hack(me);mates=mates.filter(m=>m.left>0);return[n,mates.length]};
          const a=lauf(1),b=lauf(5);if(a.join()!=='1,1'||b.join()!=='3,3')return'Zahl '+a+' '+b;lauf(1);const m=mates[0];ens=[];const z=addE('turret',(L.w-4)*T,(L.h-4)*T);z.hp=z.max=9e6;const d0=dist(m,z),h0=z.hp;let nah=d0;for(let i=0;i<60*8;i++){m.hp=m.max;stepMates(1/60);nah=Math.min(nah,dist(m,z))}if(d0-nah<400)return'folgt nicht '+[d0|0,nah|0];
          for(let i=0;i<60*60;i++){m.hp=m.max;stepMates(1/60)}const lebt=mates.includes(m);corp=[];par=[];m.hp=0;stepMates(1/60);const weg=lebt&&!mates.length&&!corp.length&&par.length>9;me.role=alt;me.abl={};calc(me);use(me);ens=[];mates=[];return weg||'Ende falsch '+lebt}""") is True)
        pruefe("Bewegte Möbel: jede Haltung hat gleich viele Teile derselben Form, neue Möbel stehen hinten", s.evaluate("""()=>{for(const k in BEW){if(!DKO[k])return k;BEW[k].forEach((B,i)=>{if(!B.art)bewM(k,B.f)(0)});for(let i=0;i<BEW[k].length;i++){const B=BEW[k][i];if(!B.art)continue;const l=bewT(k,i,B),q=P=>P.map(p=>p.m+(p.mini?1:0)).join();if(l.length<ABL[B.art]||l.some(P=>q(P)!==q(l[0])||P.some(p=>[...p.p,...p.s].some(z=>!isFinite(z)))))return k+i}}
          for(const k in RTH)if(RTH[k].p.some(q=>!DKO[q]))return'fehlt '+k;return DKK.indexOf('ventilator')===DKK.indexOf('kommode')+1||'Reihenfolge'}""") is True)
        pruefe("Fähigkeitsschrank: verbessern kostet, bleibt gespeichert und kommt beim Gastgeber an", s.evaluate("""()=>{const w=save.role;hub();me.abl={};save.cr=200;supPanel();$('abUp').click();const k=ROLE[me.role].ab,a=save.cr===60&&me.abl[k]===2&&$('abUp').disabled&&/Stufe 2 von 5/.test(pin.innerText),b=cleanSave(JSON.parse(JSON.stringify(save))).hero.abl[k]===2,c=mkP(3,me.role,save.up,{},cleanHero(holdMsg().h)).abl[k]===2,d=!Object.keys(cleanHero({abl:{x:9,turm:'<b>'}}).abl).length;$('pin').querySelector('[data-m=close]').click();return a&&b&&c&&d}"""))
        pruefe("Drohne: jede Stufe macht die eine Drohne besser, ab Stufe 2 mit Raketen", s.evaluate("""()=>{const lauf=n=>{run.floor=6;enter();G.faT=0;G.rauch=0;ens=[];mates=[];bul=[];haz=[];L.pr=[];L.obj=[];L.mach=[];L.br=null;me.x=(L.w>>1)*T;me.y=(L.h>>1)*T;for(let j=-7;j<8;j++)for(let i=-7;i<8;i++){const x=(L.w>>1)+i,y=(L.h>>1)+j;if(x>0&&y>0&&x<L.w-1&&y<L.h-1)L.t[y*L.w+x]=0}
          me.perks={drone:n};calc(me);use(me);me.dr={};me.od=me.or=undefined;const e=addE('brute',me.x+150,me.y);e.hp=e.max=9e6;let s=0,r=0;for(let i=0;i<720;i++){bul=[];e.hp=9e6;stepDr(1/60);stepExtra(1/60,1/60);for(const b of bul)b.boom?r++:s++}return[Object.keys(me.dr).length,s,r]};
          const a=[1,2,3,4].map(lauf);me.hp=50;me.sh=0;me.inv=0;explode(me.x,me.y,70,30,2);const heil=me.hp===50;me.perks={};calc(me);use(me);return heil&&a.every(q=>q[0]===1)&&a[0][2]===0&&a[1][2]>0&&a[3][2]>a[1][2]&&a[1][1]>a[0][1]&&a[2][1]>a[1][1]&&a[3][1]>a[2][1]||JSON.stringify(a)+heil}""") is True)
        pruefe("Raucherpause: keiner schießt, danach geht es weiter", s.evaluate("""()=>{run.floor=6;enter();G.faT=G.ro=0;ens=[];mates=[];me.x=(L.w>>1)*T;me.y=(L.h>>1)*T;for(let j=-7;j<8;j++)for(let i=-7;i<8;i++){const x=(L.w>>1)+i,y=(L.h>>1)+j;if(x>0&&y>0&&x<L.w-1&&y<L.h-1)L.t[y*L.w+x]=0}L.mach=[];L.br=null;haz=[];L.pr=[];
          L.obj=[{k:'kippen',x:me.x+30,y:me.y,a:0,u:0}];addE('guard',me.x,me.y-130);addE('brute',me.x+40,me.y-90);for(const e of ens)e.alert=true;run.earn=9;me.inv=0;me.hp=me.st.hp;me.sh=0;bul.push({x:me.x,y:me.y-20,vx:0,vy:200,r:4,d:9,l:2,en:1,h:[]});
          useObj();const hp=me.hp,eh=ens.map(e=>e.hp).join(),x=ens.map(e=>[e.x,e.y].map(Math.round)).join();const a=G.rauch>8&&run.earn===5&&L.obj[0].u===1;let gut=true;
          for(let i=0;i<60*8;i++){me.fire=true;stepP(me,1/60);step(1/60);if(bul.some(b=>b.l>0))gut=false}gut=gut&&me.hp===hp&&ens.map(e=>e.hp).join()===eh&&ens.map(e=>[e.x,e.y].map(Math.round)).join()===x;
          let da=false;me.inv=99;for(let i=0;i<60*6;i++){step(1/60);da=da||bul.length>0||ens.some(e=>e.wd>0)}return a&&gut&&da&&!(G.rauch>0)}"""))
        pruefe("Getränke wirken: Tempo, Leben, Schwanken", s.evaluate("""()=>{ens=[];bul=[];me.wep=mkW('rifle',5);calc(me);use(me);me.am=20;me.sl=0;L.obj=[];me.x=(L.w>>1)*T;me.y=(L.h>>1)*T;const o={x:me.x,y:me.y},X=me.x,Y=me.y;for(let j=-7;j<8;j++)for(let i=-7;i<8;i++){const x=Math.floor(X/T)+i,y=Math.floor(Y/T)+j;if(x>0&&y>0&&x<L.w-1&&y<L.h-1)L.t[y*L.w+x]=0}L.mach=[];L.br=null;const weg=()=>{me.x=X;me.y=Y;me.mx=0;me.my=1;for(let i=0;i<9;i++)moveP(me,1/60);const d=me.y-Y;me.x=X;me.y=Y;me.my=0;return d};
          const a=weg();trink(me,'cola',o);const b=weg();trink(me,'kaffee',o);const c=weg();me.tp=0;me.hp=10;trink(me,'saft',o);const h=me.hp>40;me.ac=9;trink(me,'energy',o);
          const w=()=>{let m=0;for(let i=0;i<40;i++){G.time+=.2;bul=[];me.a=0;volley(WEP.rifle);for(const q of bul)m=Math.max(m,Math.abs(Math.atan2(q.vy,q.vx)))}return m};const n=w();trink(me,'bier',o);const v=w();me.bi=0;
          return b>a*1.15&&c>b*1.05&&h&&me.ac===0&&v>n+.12&&v<n+.45&&me.a===0}"""))
        s.context.close()
        s = seite("Nummer")
        pruefe("Konto löschen: fragt nach, löscht einmal, meldet nur bei Erfolg ab", s.evaluate("""async()=>{const alt=api,K=KO,F=[],ok=(n,b)=>b||F.push(n),w=()=>new Promise(r=>setTimeout(r,30));let z=[],kaputt=1;api=async(p,o)=>{if(p==='rpc/konto_loeschen'){z.push(o.m);if(kaputt)throw Error('x')}return p==='rpc/meine_nummer'?3:null};KO={r:'x',u:'u1',a:'a',p:3,n:'Kai',x:Date.now()+9e9};
          await konto();$('koD').click();await w();ok('Erst nachfragen',!z.length&&koIn());$('koD').click();await w();ok('Fehler lässt angemeldet',z.length===1&&koIn()&&/nichts gelöscht/.test($('koM').textContent));kaputt=0;$('koD').click();$('koD').click();$('koD').click();await w();ok('Genau einmal '+z.length,z.length===2);ok('Abgemeldet',!koIn()&&!KO.p);api=alt;KO=K;koS();menu();return F}""") == [])
        pruefe("Datenschutz: von Einstellungen und Konto erreichbar und wieder zurück", s.evaluate("""async()=>{const F=[],ok=(n,b)=>b||F.push(n),T_=()=>pin.textContent;menu();einstell();$('eDs').click();ok('Seite',DSG.every(([h,t])=>T_().includes(t))&&panel.scrollWidth<=panel.clientWidth);$('dsZ').click();ok('Einstellungen',!!$('eZ'));await konto();$('koDs').click();ok('Aus dem Konto',!!$('dsZ'));$('dsZ').click();await new Promise(r=>setTimeout(r,30));ok('Zurück im Konto',!!$('koDs'));menu();return F}""") == [])
        pruefe("Personalnummer kommt vom Konto, Tode zählen als Klon", s.evaluate("""async()=>{const alt=api,z=[];stS().nr=1;KO={};z.push(persT());api=async p=>p==='rpc/meine_nummer'?12:null;KO={r:'x',u:'u1',a:'a',x:Date.now()+9e9};await koNr();z.push(persT());stS().nr=3;z.push(persT());KO={};z.push(persT());api=alt;
          return z.join('|')==='Aushilfe|Nr. 0012|Nr. 0012 · Klon 3|Aushilfe · Klon 3'}"""))
        s.context.close()
        s = seite("Aufträge")
        pruefe("Aufträge passen zum Standort und schwächen dort den Vorstand", s.evaluate("""()=>{hub();for(let f=1;f<=LETZT;f++){if(istBoss(f))continue;for(let i=0;i<4;i++){run.floor=f-1;next();G.mode='pause';const o=SO[soI(f)];if(!o.warum||!L.ms||!o.auftraege[L.ms.k]||!misTxt().includes(o.auftraege[L.ms.k][0]))return false}}
          const hp=n=>{run.floor=15;run.mz=n;me.wep=mkW('rifle',1,0);enter();G.mode='pause';return L.boss.max};const a=hp(0),b=hp(2);run.floor=10;run.mz=2;next();G.mode='pause';const neu=run.mz===0;misDone();misDone();return neu&&run.mz===2&&Math.abs(b/a-.8)<.01}"""))
        s.context.close()
        for lage, breit, hoch in (("hoch", 390, 844), ("quer", 844, 390)):
            s = seite("Ansage", breit, hoch)
            s.evaluate("()=>{save.w='sued';stS().so=2;hub();worldPanel()}")
            gut = s.evaluate("panel.scrollWidth<=panel.clientWidth+1&&pin.innerText.includes(SO[2].warum)")
            if os.environ.get("BILD"): s.screenshot(path=os.environ["BILD"] + lage + "1.png")
            s.evaluate("()=>{panel.hidden=true;launch();G.faT=0;me.inv=1e9}"); s.wait_for_timeout(700)
            gut = gut and s.evaluate("(()=>{const t=$('toast').getBoundingClientRect();return $('toast').textContent.includes(SO[2].warum)&&t.left>=0&&t.right<=innerWidth+1})()")
            if os.environ.get("BILD"): s.screenshot(path=os.environ["BILD"] + lage + "2.png")
            gut = gut and warte(s, "$('toast').textContent.includes(misT(L.ms.k)[0])", 45000)
            if os.environ.get("BILD"): s.wait_for_timeout(400); s.screenshot(path=os.environ["BILD"] + lage + "3.png")
            pruefe(f"Ansage: Ort, Grund und Auftrag, {lage}", gut)
            s.context.close()
        s = seite("Orte")
        pruefe("Nebenräume: Toiletten nur im Bad, alles erreichbar, passende Räume", s.evaluate("""()=>{hub();let nr=0,n=0,pass=0,ding=0;const im=o=>L.rooms.find(r=>r.typ==='neben'&&o.x>r.x*T&&o.x<(r.x+r.w)*T&&o.y>r.y*T&&o.y<(r.y+r.h)*T);
          const heil=()=>{const w=L.w,d=new Uint8Array(w*L.h),q=[Math.floor(pl.y/T)*w+Math.floor(pl.x/T)];d[q[0]]=1;for(const c of q)for(const e of[1,-1,w,-w])if(!d[c+e]&&(L.t[c+e]===0||L.t[c+e]===8&&L.br?.[c+e])){d[c+e]=1;q.push(c+e)}return(L.nr||[]).every(r=>{const[x,y]=nrK(r,0,3);return d[y*w+x]})};
          if(!L.obj.some(o=>o.k==='klo'&&im(o)?.th==='bad')||!heil())return'Basis';
          for(let i=0;i<24;i++){run.floor=[0,5,10,15,20,25][i%6]+(i%2);next();G.mode='pause';n++;if(L.nr.length)nr++;if(L.obj.some(o=>o.k==='klo'&&im(o)?.th!=='bad'))return'Klo';if(!heil())return'Weg '+run.floor;
            for(const o of L.obj)if(ORT[o.k]&&o.k!=='klo'){ding++;const r=im(o)||L.rooms.find(r=>r.th&&o.x>r.x*T&&o.x<(r.x+r.w)*T&&o.y>r.y*T&&o.y<(r.y+r.h)*T);if(r&&ORT[o.k].includes(r.th))pass++}}
          return nr/n>.6&&pass/ding>.5?true:[nr/n,pass/ding].join()}""") is True)
        s.context.close()
        for lage, breit, hoch in (("hoch", 390, 844), ("quer", 844, 390)):
            s = seite("Gefahr", breit, hoch)
            pruefe(f"Gefahrenstufe: Rohrpost zeigt Beute und Stärke und passt, {lage}", s.evaluate("""()=>{hub();save.dg=1;G.mode='panel';worldPanel();const t=()=>pin.querySelector('.dg').innerText,a=/Selten/.test(t())&&/Deine Stärke \\d+/.test(t());for(let i=0;i<3;i++)pickW('+');return a&&/Legendär/.test(t())&&panel.scrollWidth<=panel.clientWidth+1}"""))
            if os.environ.get("BILD"): s.locator(".dg").scroll_into_view_if_needed(); s.screenshot(path=os.environ["BILD"] + lage + ".png")
            s.context.close()
        s = seite("Musik")
        pruefe("Klassiker eingeschaltet: in normalen Abschnitten Stücke für Kenner, die Ohrwürmer nur bei Handlanger und Vorstand", s.evaluate("""()=>{einSet('klt',1);hub();const hits=new Set([...Object.values(KORT),...KBOSS]);for(let i=0;i<6;i++){const k=[];for(let j=0;j<JE;j++){run.floor=i*JE+j;next();if(L.va?.k==='flucht')L.va=null;setTrk();k.push(TRK[mus].k||'');G.mode='pause'}if(hits.has(k[1])||hits.has(k[0])||hits.has(k[3])||!k[0]||!k[3]||k[0]===k[3]||!hits.has(k[2])||!hits.has(k[4]))return i+': '+k}return true}""") is True)
        pruefe("Spielautomat: kostet 5, Walzen halten nacheinander, Gewinn kommt danach, das Haus gewinnt auf Dauer", s.evaluate("""()=>{const Z=zock,warte=()=>{for(let i=0;i<60*3;i++){G.time+=1/60;stepProps(1/60)}};const spiel=(r,vor)=>{hub();G.mode='play';save.cr=100;const o=L.obj.find(o=>o.k==='arcade');if(!o)return'kein Automat';me.x=o.x-Math.sin(o.a)*30;me.y=o.y+Math.cos(o.a)*30;me.busy=null;zock=()=>r;use(me);useObj();zock=Z;const a=save.cr;warte();return a+','+save.cr};
          const e=[[0,0,0],[1,1,1],[2,2,2],[1,3,1],[0,1,2]].map(r=>spiel(r)).join(' ');if(e!=='95,135 95,110 95,100 95,100 95,95')return e;let g_=0;const N=60000;for(let i=0;i<N;i++){const r=Z(),n=new Set(r).size;g_+=n===1?[40,15,5,5,20][r[0]]:n===2?5:0}if(g_/N>4.95||g_/N<4.2)return'Quote '+g_/N;
          run.floor=6;next();G.mode='play';run.earn=50;const o={k:'arcade',x:me.x,y:me.y-20,a:0,u:0};L.obj=[o];me.hp=20;const sp=r=>{o.cd=0;zock=()=>r;use(me);useObj();zock=Z;warte()};sp([2,2,2]);if(!(me.hp>20))return'Herz';me.ac=9;sp([3,3,3]);if(me.ac>0)return'Blitz';const n=pick_.length;sp([4,4,4]);if(pick_.length!==n+1)return'Modul';run.earn=3;sp([0,0,0]);const ok=run.earn===3;SLO=[];return ok||'umsonst'}""") is True)
        pruefe("Klassiker: Melodie und Akkorde gleich lang, jeder Ort hat einen Titel", s.evaluate("""()=>{hub();for(const t of KLA)if(t.len!==t.hl||!t.M.some(Boolean)||t.H.length!==t.len||t.M.some(m=>m&&!(m[0]>60&&m[0]<3000)))return t.k;const a=TRK[mus].k==='elise';for(let i=1;i<33;i++){run.floor=i-1;next();G.mode='pause';if(!TRK[mus])return i}const b=TRK[mus].k==='tocc';einSet('klt',0);setTrk();const c=TRK[mus].k==='herta';return a&&b&&c}""") is True)
        pruefe("Eigener Soundtrack: ab Werk an, jeder Ort klingt anders, kein Klassiker", s.evaluate("""()=>{einSet('klt',0);const own=new Set(OST.map(t=>t.k)),F={};for(const f of[0,1,2,3,4,5,10,6,11,16,21,26,31,32]){run.floor=f;if(!f)hub();else enter();if(L.va?.k==='flucht')L.va=null;setTrk();G.mode='pause';const k=TRK[mus].k;if(!own.has(k))return f+': '+k;F[f]=k}if(new Set([1,6,11,16,21,26].map(f=>F[f])).size!==6||F[1]!==F[2]||F[3]===F[1]||F[5]===F[10]||F[0]!=='pause'||F[32]!=='herta')return JSON.stringify(F);G.mode='menu';const m=aktTrk().k;G.mode='panel';G.mk=['spesen',.3];const s=aktTrk().k;G.mk=null;G.mode='pause';return m==='licht'&&s==='spesen'}""") is True)
        klang = s.evaluate("""async()=>{const R=[];for(const T_ of OST){const S=22050,C=new OfflineAudioContext(2,S*9,S),M=mkMx(C,C.destination),st=60/T_.t/4;M.dl.delayTime.value=st*3;let t=.05,n=Math.max(0,T_.fo.indexOf('b'))*32;while(t<8.8){taktN(M,n++,t,st,.85,T_,1);t+=st}const b=(await C.startRendering()).getChannelData(0);let q=0,m=0;for(const v of b){q+=v*v;m=Math.max(m,Math.abs(v))}q=Math.sqrt(q/b.length);if(!(q>.05&&q<.4&&m<1.6))R.push(T_.k+' '+q.toFixed(3)+' '+m.toFixed(2))}return R.join()}""")
        pruefe("Jedes Stück klingt: nicht stumm, nicht übersteuert", klang == "", klang)
        s.context.close()
        s = seite("Beute")
        pruefe("Beute: Episch erst ab Stufe 2, Legendär ab 4, Läden folgen der geschafften Stufe", s.evaluate("""()=>{hub();const mx=(d,f)=>{run.dg=d;run.floor=f;let m=0;for(let i=0;i<3000;i++)m=Math.max(m,gRoll(.3).q,newWep(.35).r);return m};const a=[1,2,3,4,7].map(d=>mx(d,11)).join();run.floor=0;save.dg=9;save.dgm=1;let b=0;for(let i=0;i<800;i++)b=Math.max(b,...ware().map(o=>o.q),...wafWare(me).map(w=>w.r));save.dgm=4;let c=0;for(let i=0;i<800;i++)c=Math.max(c,...ware().map(o=>o.q));return a==='1,2,2,3,3'&&b===1&&c===3}"""))
        pruefe("Vorstand: ab dem dritten reicht einfaches Durchlaufen nicht, Überstunden machen ihn stärker", s.evaluate("""()=>{hub();const S=[1,2,3,4,5].map(i=>soll(i*JE,1));if(S.some((v,i)=>i&&v<=S[i-1])||S[3]-S[0]<6)return'Kurve '+S;run.dg=1;run.floor=3*JE-1;next();const e=L.boss;if(!e)return'kein Vorstand';me.inv=1e9;G.mode='play';ps=[me];const d0=e.dm;e.zk=0;ueStd(e,UEB-1);if(e.dm!==d0)return'zu früh';let q=0;for(let i=0;i<20;i++)q=ueStd(e,1);return e.dm>d0*1.5&&e.dm<=d0*3.6&&q>1&&q<=1.5||'Überstunden '+e.dm/d0+' '+q}""") is True)
        pruefe("Vorstand: Ausdauer steigt mit Stufe und Standort, bessere Waffen verkürzen den Kampf", s.evaluate("""()=>{const hp=(d,f,w)=>{run.dg=d;run.floor=f;run.w=wOf(f);me.wep=mkW('rifle',w,0);calc(me);const e=addE('boss',500,500);bossIn(e);ens=[];return[e.max,e.max/dpsV(me)]};const a=hp(1,5,1),b=hp(4,5,1),c=hp(1,25,1),d=hp(1,25,14);return b[0]>a[0]*1.4&&c[0]>a[0]*1.5&&d[0]===c[0]&&d[1]<c[1]*.7}"""))
        pruefe("Alte Spielstände behalten Ausrüstung und bekommen eine geschaffte Stufe", s.evaluate("""()=>{const alt={cr:5,up:{},dg:3,best:9,gear:[{s:'kopf',t:0,q:3,l:6,a:[['hp',3],['dmg',1],['rate',1],['mag',1]],h:'crit'}],stash:[{k:'rifle',l:10,r:3,m:[]}],hero:{name:'A',role:'soldner',w1:{k:'smg',l:8,r:2},xp:900}},a=cleanSave(alt),b=cleanSave(a),c=cleanSave({...alt,dg:1});return a.gear[0].q===3&&a.stash[0].r===3&&a.dgm===3&&b.dgm===3&&c.dgm===1}"""))
        s.context.close()
        s = seite("Bänder")
        pruefe("Fertigungsstraßen: von Wand zu Wand, frei und mit Maschinen", s.evaluate("""()=>{hub();let n=0;for(let i=0;i<12;i++){run.floor=[10,11,15,20][i%4];next();G.mode='pause';for(const b of L.bd){n++;const e=b.e,m=e.length,w=(x,y)=>[[1,0],[-1,0],[0,1],[0,-1]].some(([a,c])=>at(x+a,y+c)===1);
          if(!w(e[0],e[1])||!w(e[m-2],e[m-1])||b.k.size<7||!b.st.length)return false;for(const k of b.k.keys())if(L.t[k]!==0||dist(L.exit,{x:(k%L.w+.5)*T,y:(Math.floor(k/L.w)+.5)*T})<100)return false}}return n>=12}"""))
        pruefe("Band nimmt Spieler mit, Presse trifft Gegner und Spieler", s.evaluate("""()=>{let b;for(let i=0;i<20&&!b;i++){run.floor=10;next();b=L.bd.find(b=>b.st.some(s=>s.k==='presse'))}if(!b)return false;G.mode='play';G.faT=0;KF=null;ens=[];bz=[];const q=b.p[40];me.x=q[0];me.y=q[1];for(let i=0;i<30;i++)stepBd(1/60,1);const weg=dist(me,{x:q[0],y:q[1]});
          const s=b.st.find(s=>s.k==='presse');bz=[];s.w=0;const e=addE('guard',s.x,s.y);me.inv=0;me.sh=0;me.hp=100;for(let i=0;i<70;i++){me.x=e.x=s.x;me.y=e.y=s.y;me.inv=0;use(me);stepZ(1/60,1);stepBd(1/60,1)}G.mode='pause';return weg>15&&weg<30&&me.hp<100&&e.hp<e.max}"""))
        pruefe("Straßen vom Gastgeber werden geprüft", s.evaluate("""()=>{run.floor=10;next();G.mode='pause';const a=L.bd.map(b=>b.e.join()+b.st.map(s=>s.k+s.i));bdEin(JSON.parse(JSON.stringify(L.bd.map(b=>b.e))));const b=L.bd.map(b=>b.e.join()+b.st.map(s=>s.k+s.i));bdEin([[1,2,3],'x',[1,1,5,5],[NaN,1e9,2,2]]);return a.join()===b.join()&&a.length>0&&!L.bd.length}"""))
        s.context.close()
        s = seite("Bruch")
        s.evaluate("()=>{save.snd=false;stS().s=['gintro'];hub();start();run.floor=6;enter();G.mode='pause'}")
        PLATZ = """const rm=L.rooms.slice().sort((a,b)=>b.w*b.h-a.w*a.h)[0],i=Math.floor(rm.cx/T),j=Math.floor(rm.cy/T);for(const o of L.dk)if(o)dkWeg(felder(o)[0],0);for(let y=-3;y<5;y++)for(let x=-4;x<6;x++)L.t[(j+y)*L.w+i+x]=0;"""
        fehl = s.evaluate("""()=>{"""+PLATZ+"""const F=[];for(const k of DKK){const D=DKO[k];if(D.hp>1e8)continue;ens=[];pick_=[];L.sw=[];L.na=[];const o={k,i,j,r:0};dkSetz(o);const e=addE('guard',o.x+D.w*24+30,o.y),h=e.hp;me.x=o.x-300;me.y=o.y;use(me);hitTile(i,j,3);const z=o.hz===G.time;hitTile(i,j,9999);for(let q=0;q<150;q++){G.time+=1/60;stepRk(1/60,1)}if(!z||L.dk.includes(o)||(ZUEND[k]&&e.hp>=h))F.push(k)}return F.join()}""")
        pruefe("Jedes Möbel zuckt, geht kaputt und wirkt ohne Fehler", fehl == "", fehl)
        pruefe("Strom trifft Nasse doppelt", s.evaluate("""()=>{const f=n=>{const R=Math.random;Math.random=()=>.5;ens=[];L.na=[];const e=addE('guard',me.x+60,me.y);e.hp=e.max=1e5;if(n)L.na.push({x:e.x,y:e.y,r:40,t:G.time+9});use(me);entlade(me.x,me.y,3,20);Math.random=R;return 1e5-e.hp},a=f(0),b=f(1);ens=[];L.na=[];return a>0&&Math.abs(b/a-2)<.05}"""))
        pruefe("Last am Haken: Winde kaputt, Last fällt auf Gegner", s.evaluate("""()=>{let n=0;for(let v=0;v<24;v++){run.floor=[2,7,12,17,22,27][v%6];enter();G.mode='pause';const q=L.last[0];if(!q)continue;n++;ens=[];const e=addE('guard',q.x,q.y),h=e.hp;me.inv=9;use(me);hitTile(q.n%L.w,Math.floor(q.n/L.w),9999);if(!q.f)return false;for(let i=0;i<40;i++){G.time+=1/60;stepRk(1/60,1)}if(!q.w||e.hp>=h)return false}return n>12}"""))
        pruefe("Mehnersmoos: einmal je Standort, dreimal zupfen, Mütze bleibt", s.evaluate("""()=>{run.mm={};let ok=true;for(let s=0;s<6;s++){let n=0;for(let a=1;a<=5;a++){run.floor=s*5+a;enter();const o=L.obj.find(o=>o.k==='moos');if(!o)continue;n++;G.mode='play';me.x=o.x;me.y=o.y+30;use(me);for(let i=0;i<3;i++){G.time+=1.2;useObj()}ok&&=o.u===1&&me.hut==='moos'}ok&&=n===1}G.mode='pause';return ok&&cleanSave(JSON.parse(JSON.stringify(save))).hut==='moos'}"""))
        s.context.close()
        s = seite("Erste Hilfe")
        pruefe("Ohne Erste-Hilfe-Kurs kein Aufhelfen und kein Verbinden, mit Kurs beides", s.evaluate("""()=>{stS().s=['gintro'];hub();start();run.floor=2;enter();G.mode='pause';ens=[];const q=mkP(1,'soldner',save.up,{},cleanHero({name:'Kai',w1:mkW('rifle',3,1)}));calc(q);fresh(q);ps.push(q);
 const lauf=n=>{for(let i=0;i<n;i++){G.time+=1/60;q.x=me.x+30;q.y=me.y;me.mv=0;use(q);stepP(q,1/60)}use(me)},um=e=>{me.eh=e;q.eh=0;q.down=true;q.hp=0;q.rv=0;txt=[];lauf(240);return[q.down,txt.some(t=>/Kurs fehlt/.test(t.s))]};
 const ohne=um(0),mit=um(1);const ver=e=>{me.eh=e;me.vz=0;q.down=false;q.calm=0;q.hp=q.st.hp*.4;const a=q.hp;lauf(120);const h=(q.hp-a)/q.st.hp;lauf(120);return[h,(q.hp-a)/q.st.hp]},v0=ver(0),v1=ver(1);
 const alt=cleanHero({name:'Alt'}).eh,neu=cleanHero(JSON.parse(JSON.stringify({...save.hero,eh:1}))).eh,netz=heldNeu({},heldOut(me)).eh;ps.pop();return ohne[0]&&ohne[1]&&!mit[0]&&v0[1]===0&&Math.abs(v1[0]-.25)<.02&&v1[1]===v1[0]&&alt===0&&neu===1&&netz===1}"""))
        pruefe("Erste-Hilfe-Kurs: Reihenfolge, Takt, bestanden und gespeichert", s.evaluate("""()=>{me.eh=0;hub();me.eh=0;const m=L.mach.find(m=>m.k==='puppe');use(me);openMach(me,m);const t=i=>pin.querySelector(`[data-ku="${i}"]`).click();t(2);const f=KU.i===0;t(0);t(1);t(2);const n=()=>{KU.l=performance.now()-545;kursD()};KU.l=performance.now()-100;kursD();const z=KU.n===0;for(let i=0;i<KUZ;i++)n();const r=f&&z&&me.eh===1&&save.hero.eh===1&&cleanSave(JSON.parse(JSON.stringify(save))).hero.eh===1;machDo(me,'close');return r&&panel.hidden}"""))
        s.context.close()
        s = seite("Teile")
        s.evaluate("()=>{save.hero||=cleanHero({name:'n',look:{a:0,b:1},role:'soldner',w1:mkW('rifle',8,1)});save.best=20;hub()}")
        pruefe("Teile: Zerlegen gibt ein Drittel, kein Weg macht aus Nichts etwas", s.evaluate("""()=>{const F=[];for(const a in KOST)for(let q=0;q<KOST[a].length;q++){const K=KOST[a][q],z=teRaus(a,q);if(z.some((n,i)=>n!==Math.floor(n)||n*3!==K[i]))F.push('Drittel '+a+q);if(q<KOST[a].length-1){const m=teMehr(a,q);if(m.some(n=>n<0))F.push('Schritt '+a+q);
          /* Aufwerten und zerlegen darf nie mehr bringen als es kostet */if(teRaus(a,q+1).some((n,i)=>n-z[i]>m[i]))F.push('Gewinn '+a+q)}}if(KOST.w.length!==7||KOST.g.length!==7||KOST.m.length!==4)F.push('Stufen');if(bauW('pistol',3).m.length)F.push('Waffe mit Modulen');return F}""") == [])
        pruefe("Teile: Waffe, Modul und Ausrüstung zerlegen, Bauplan lernen, nachbauen, besser machen", s.evaluate("""()=>{const F=[],ok=(n,b)=>b||F.push(n);stS().so=3;save.te=[0,0,0,0];save.plan={};save.mods={};save.gear=[];save.stash=[];
          ok('Nichts ohne Bauplan',(LOK.bau('smg'),!save.stash.length));zerl('w',{...mkW('smg',5,1),m:[['punkt',0]]});ok('Waffe',save.te.join()==='6,0,2,0'&&kenn('w_smg')&&save.mods.punkt0===1);
          Tq.q=1;LOK.bau('smg');ok('Zu teuer',!save.stash.length);save.te=[99,99,99,9];LOK.bau('smg');const w=save.stash[0];ok('Gebaut',w?.k==='smg'&&w.r===1&&!w.m.length&&w.l>=eigL()&&save.te[0]===81);
          const m=L.mach.find(m=>m.k==='schmiede');use(me);me.wep=mkW('rifle',8,0);me.wep.m=[];calc(me);openMach(me,m);sAsk='';BEN.zer('punkt0');ok('Fragt nach',save.mods.punkt0===1);BEN.zer('punkt0');ok('Modul',!save.mods.punkt0&&kenn('m_punkt'));Tq.q=0;BEN.bau('punkt');ok('Modul gebaut',me.wep.m.some(q=>q[0]==='punkt'&&q[1]===0));BEN.mbes('3');ok('Modul besser',me.wep.m.some(q=>q[0]==='punkt'&&q[1]===1));
          BEN.bes();ok('Waffe besser',me.wep.r===1&&!me.wep.p);BEN.bes();ok('Plus',me.wep.r===1&&me.wep.p===1);BEN.bes();ok('Episch',me.wep.r===2&&!me.wep.p);BEN.bes();ok('Episch + erst nach dem vierten Vorstand',me.wep.r===2&&!me.wep.p);machDo(me,'close');
          me.gear.kopf=mkG('kopf',0,4,0);save.gear=[mkG('kopf',0,1,4),mkG('brust',0,1,0)];const u=L.mach.find(m=>m.k==='umk');openMach(me,u);CHO.alle();ok('Alle fragt',save.gear.length===2);CHO.alle();ok('Alle',!save.gear.length&&kenn('g_kopf4')&&kenn('g_brust0'));CHO.bau('kopf4');ok('Ausrüstung gebaut',me.gear.kopf.t===4&&me.gear.kopf.l>=4&&save.gear.length===1);CHO.bes('kopf');ok('Ausrüstung besser',me.gear.kopf.q===1&&me.gear.kopf.a.length===2);
          ok('Nie negativ',save.te.every(n=>n>=0));machDo(me,'close');return F}""") == [])
        pruefe("Teile: alte und kaputte Spielstände laden, Netz wird geprüft", s.evaluate("""()=>{const o=JSON.parse(JSON.stringify(save));delete o.te;delete o.plan;const a=cleanSave(o);o.te=[5,-3,'x',1e9];o.plan={w_smg:1,w_quatsch:1,g_kopf9:1,g_kopf99:1,m_punkt:1,toString:1};const b=cleanSave(o);
          return a.te.join()==='0,0,0,0'&&!Object.keys(a.plan).length&&b.te.join()==='5,0,0,1000000'&&Object.keys(b.plan).sort().join()==='g_kopf9,m_punkt,w_smg'&&cleanTv('x')===null&&cleanTv([1,999])[1]===20}""") is True)
        pruefe("Teile: liegen herum und kommen beim Aufsammeln an", s.evaluate("""()=>{run.floor=2;run.w=wOf(2);enter();G.mode='play';ens=[];pick_=[];save.te=[0,0,0,0];use(me);teLeg(me.x+8,me.y,2,3);const p=pick_[0];step(.016);return save.te[2]===3&&!pick_.includes(p)}""") is True)
        pruefe("Baustufen: jeder Vorstand schaltet eine frei, das Plus zählt und übersteht Speichern und Netz", s.evaluate("""()=>{const F=[],ok=(n,b)=>b||F.push(n),v=stS().so,W=[],M=[];for(let i=0;i<8;i++){stS().so=i;W.push(bauMax('w'));M.push(bauMax('m'))}stS().so=v;ok('Waffen '+W,W.join()==='0,1,2,3,4,5,6,6');ok('Module '+M,M.join()==='0,1,1,2,2,3,3,3');
          let alt=0;for(let i=0;i<7;i++){const w=cleanW(bauW('rifle',i)),g_=bauG('brust',0,i);ok('Stufe '+i,stuf(w)===i&&stuf(g_)===i&&stuf(cleanG(JSON.parse(JSON.stringify(g_))))===i&&stuf(uw(JSON.parse(JSON.stringify(pw(w)))))===i);const k=rarM(w)+g_.a[0][1];ok('Stärker '+i,k>alt);alt=k}
          ok('Kein Plus ohne Seltenheit',!cleanW({k:'rifle',l:1,r:0,p:1}).p);let o=bauG('kopf',0,0);for(let i=1;i<7;i++){o=gBess(o);ok('Aufwerten '+i,stuf(o)===i&&o.a.length===o.q+1)}return F}""") == [])
        pruefe("Sonderstücke: vier je Vorstand, sauber gebaut, nie im Laden, in Kisten oder als Bauplan", s.evaluate("""()=>{const F=[],ok=(n,b)=>b||F.push(n);save.dg=1;for(let b=0;b<6;b++){ok('Zahl '+b,SOB[b].length===4&&SOB[b].filter(o=>o.a==='h').length===1&&SOB[b].filter(o=>o.a==='w').length===1);
          for(const o of SOB[b]){const x=soBau(o,b),n=(o.a==='g'?SOG:SOW)[o.id];if(o.a==='g'){const c=cleanG(JSON.parse(JSON.stringify(x)));ok(o.id,c?.so===o.id&&stuf(c)===b+1&&GT[n.s][n.t]&&Object.keys(n.p).every(k=>PERK[k]));ok('Wirkung '+o.id,(()=>{const a=me.gear;me.gear={[n.s]:c};bPass(me);const g_=Object.keys(n.p).every(k=>me.perks[k]>=n.p[k])&&me.look.so;me.gear=a;bPass(me);return g_})());ok('Falscher Platz '+o.id,!cleanG({...c,t:c.t?0:1}).so)}
           else{const c=uw(pw(cleanW(x)));ok(o.id,c.k===o.id&&stuf(c)===b+1&&HV(o.id)===(o.a==='h')&&!!gunImg({...c,m:[]})&&!PLAN('w_'+o.id)&&!HVK.includes(o.id)&&!WT_.flat().includes(o.id)&&fits(o.id,'punkt')===fits(n.von,'punkt'));const v=raus('w',c),k=wWert({k:o.id,l:9,r:1,m:[],x:0,u:0}).kraft/wWert({k:n.von,l:9,r:1,m:[],x:0,u:0}).kraft;ok('Bonus',v[3]===KOST.w[b+1][3]/3+1);ok('Stärke '+o.id+' '+k,k>.98&&k<1.35)}}}return F}""") == [])
        pruefe("Sonderstücke: jeder Sieg genau eins, mit der Zeit alle vier, Liegengelassenes kommt mit", s.evaluate("""()=>{const F=[],ok=(n,b)=>b||F.push(n);stS().so=0;save.fund={};for(let b=0;b<6;b++){const f=(b+1)*JE;let n=0;while(n<40&&SOB[b].some(o=>!save.fund[o.id])){n++;run.floor=f;run.w=wOf(f);run.dg=1;enter();G.mode='play';use(me);const e=L.boss;if(!e){F.push('kein Vorstand '+b);break}save.stash=[];save.gear=[];pick_=[];e.un=0;killE(e);
           const l=pick_.filter(q=>q.k==='wep'&&SOW[q.w.k]||q.k==='gear'&&q.v.so);ok('Zahl '+b+' '+l.length,l.length===1);ok('Waffen '+b,pick_.filter(q=>q.k==='wep').length===1);const x=l[0];ok('Richtiger '+b,x&&(x.k==='wep'?SOW[x.w.k]:SOG[x.v.so]).b===b);bergen();ok('Mitgenommen '+b,save.stash.some(w=>SOW[w.k])||save.gear.some(o=>o.so)||Object.values(me.gear).some(o=>o.so));me.gear={};held(me)}ok('Alle '+b+' nach '+n,n<40);ok('Baustufe '+b,stS().so===b+1)}return F}""") == [])
        pruefe("Sonderstücke zu mehreren: jeder bekommt ein eigenes, Gäste nur einmal je Vorstand", s.evaluate("""()=>{const F=[],ok=(n,b)=>b||F.push(n),h=N.host,g_=N.guest,hm=N.heim,cs=N.conns,za=()=>save.stash.filter(w=>SOW[w.k]).length+save.gear.filter(o=>o.so).length+Object.values(me.gear).filter(o=>o.so).length,leer=()=>{save.stash=[];save.gear=[];me.gear={};held(me)};
          run.floor=5;run.w=wOf(5);enter();G.mode='play';use(me);const raus_=[],q={...me,id:7,net:{c:{readyState:'open',send:x=>raus_.push(x)}}};leer();N.host=true;N.guest=false;N.heim=false;N.conns=[];ps.push(q);const w=soFall(L.boss);ps.pop();ok('Gastgeber '+za(),w===null&&za()===1);ok('Nachricht '+raus_,raus_.some(x=>JSON.parse(x).t==='sb'));
          N.host=false;N.guest=true;leer();for(let i=0;i<3;i++)guestMsg({},{t:'sb'});ok('Gast '+za(),za()===1);run.floor=4;L.sbF=0;leer();guestMsg({},{t:'sb'});ok('Nur beim Vorstand',za()===0);N.host=h;N.guest=g_;N.heim=hm;N.conns=cs;return F}""") == [])
        pruefe("Sonderwaffen schießen ohne Fehler, auch als schwere Waffe", s.evaluate("""()=>{const F=[];run.floor=2;run.w=wOf(2);enter();G.mode='play';use(me);for(const k in SOW)try{const hv=HV(k),w=cleanW(bauW(k,1));me.wep=mkW('rifle',5,0);me.hw=null;me.hv=0;if(hv){w.am=WEP[k].hv;me.hw=w;me.hv=1}else me.wep=w;calc(me);me.am=hv?w.am:st.mag;me.spn=1;me.down=false;const n=bul.length+bz.length;for(let i=0;i<4;i++){use(me);shoot()}for(let i=0;i<20;i++)step(.016);render();me.hv=0}catch(e){F.push(k+': '+e.message)}bul=[];return F}""") == [])
        s.context.close()
        s = seite("Schrank")
        s.evaluate("()=>{save.stash=[mkW('tesla',9,2),mkW('rifle',3,0)];hub();const m=L.mach.find(m=>m.k==='arm');use(me);openMach(me,m)}")
        pruefe("Waffenschrank: Zerlegen fragt einmal nach und zerlegt dann", s.evaluate("""()=>{const k=q=>{const b=pin.querySelector(q);b?.click();return b},n=save.te[0];k('.fach [data-l=pv]');k('[data-l=del]');
          const a=save.stash.length===2&&pin.querySelector('[data-l=del]')?.textContent==='Wirklich zerlegen?';k('[data-l=del]');return a&&save.stash.length===1&&save.stash[0].k==='rifle'&&save.te[0]===n+12&&kenn('w_tesla')&&!kenn('w_rifle')}"""))
        s.context.close()
        for lage, breit, hoch in (("hoch", 390, 844), ("quer", 844, 390)):
            s = seite("Ruhe", breit, hoch)
            pruefe(f"Zerlegen: Nachfrage bleibt unter dem Finger, {lage}", s.evaluate("""()=>{for(let i=0;i<24;i++)save.stash.push(mkW(['tesla','rifle','smg'][i%3],3+i,i%4));for(let i=0;i<9;i++)save.gear.push(mkG('kopf',i%4,2,i));hub();const auf=k=>{const m=L.mach.find(m=>m.k===k);use(me);openMach(me,m)},y=q=>q.getBoundingClientRect().top,sicht=q=>{const r=q.getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight+1};
              auf('arm');let a=[...pin.querySelectorAll('.fach>[data-l=pv]')].at(-4);a.scrollIntoView({block:'center'});const id=a.dataset.k,y0=y(a);a.click();a=pin.querySelector(`.fach>[data-k="${id}"]`);let d=pin.querySelector('[data-l=del]');const w1=Math.abs(y(a)-y0)<140&&sicht(d),y1=y(d);d.click();d=pin.querySelector('[data-l=del]');const w2=Math.abs(y(d)-y1)<2&&/Wirklich/.test(d.textContent);d.click();const w3=save.stash.length===23;machDo(me,'close');
              auf('umk');CHO.sel('kopf');let g=[...pin.querySelectorAll('[data-h=weg]')].at(-2);g.scrollIntoView({block:'center'});const k=g.dataset.k,y2=y(g);g.click();g=pin.querySelector(`[data-h=weg][data-k="${k}"]`);const w4=Math.abs(y(g)-y2)<2&&/^Sicher/.test(g.textContent);const n=save.gear.length,st=panel.scrollTop;g.click();return w1&&w2&&w3&&w4&&save.gear.length===n-1&&Math.abs(panel.scrollTop-st)<260}"""))
            s.evaluate("()=>{machDo(me,'close');openMach(me,L.mach.find(m=>m.k==='arm'));pin.querySelectorAll('.fach>[data-l=pv]')[4].click();pin.querySelector('[data-l=del]').click()}")
            if os.environ.get("BILD"): s.screenshot(path=os.environ["BILD"] + lage + ".png")
            s.context.close()
        # Viele Karten hintereinander machen den Browser träge, das Weitere bekommt deshalb einen frischen
        b.close()
        b = starte()
        s = seite("iPhone")
        pruefe("iPhone: Vollbild zeigt die Anleitung und führt zurück", s.evaluate("""()=>{Object.defineProperty(navigator,'userAgent',{value:'iPhone',configurable:true});const E=Element.prototype;delete E.requestFullscreen;delete E.webkitRequestFullscreen;delete E.webkitRequestFullScreen;menu();fs();
          const a=!!document.querySelector('ol.hh')&&$('panel').scrollWidth<=innerWidth;$('hhZ').click();const b=!$('menu').hidden;stS().s=['gintro'];hub();pause();fs();const c=!!document.querySelector('ol.hh');$('hhZ').click();return a&&b&&c&&G.mode==='pause'&&!document.querySelector('ol.hh')}"""))
        s.context.close()
        s = seite("Update")
        pruefe("App lädt Updates selbst und zeigt den Stand", s.evaluate("""()=>{const b=$('mUpd');UPD={c:VER+1,v:'9.9',n:'Neu'};updShow();ntUpd('lade',43);const a=b.textContent;updShow();const c=b.textContent;ntUpd('fertig',100);const d=b.textContent;ntUpd('netz',0);
          return a.includes('43 %')&&a===c&&d.includes('Aktualisieren')&&b.textContent.includes('noch einmal')&&!b.querySelector('script')}"""))
        s.context.close()
        for lage, breit, hoch in (("hoch", 390, 844), ("quer", 844, 390)):
            s = seite("Einstellungen", breit, hoch)
            pruefe(f"Einstellungen: Regler, Schalter, zurück ins Menü, {lage}", s.evaluate("""()=>{menu();ACT.ein();const q=k=>pin.querySelector(k),z=(k,v)=>{const r=q(`[data-r=${k}]`);r.value=v;r.oninput()};const passt_=panel.scrollWidth<=panel.clientWidth+1&&[...pin.querySelectorAll('button,.er')].every(b=>b.offsetHeight>=40);
              z('mu',0);z('wa',50);z('so',100);const a=laut('mu')===0&&laut('wa')>.2&&laut('wa')<.5&&laut('so')===1&&save.snd;q('[data-e=wack]').click();G.shake=0;shake(9);const b=G.shake===0;q('[data-e=blt]').click();const c=!bloodOn();q('[data-e=gr]').click();const d=q('[data-e=gr] i').textContent==='Immer scharf';
              const e=ein('mu')===0&&JSON.parse(localStorage.getItem(SKEY(slot))).ein.mu===0;$('eZ').click();return passt_&&a&&b&&c&&d&&e&&!$('menu').hidden}"""))
            pruefe(f"Einstellungen: aus der Pause und zurück, {lage}", s.evaluate("()=>{stS().s=['gintro'];hub();pause();ACT.ein();const a=!!$('eZ');$('eZ').click();return a&&G.mode==='pause'&&!!pin.querySelector('[data-a=resume]')&&!$('eZ')}"))
            s.context.close()
        s = seite("Waffenshop")
        pruefe("Waffenshop: kaufen, alte Waffe in den Schrank, zahlen", s.evaluate("""()=>{stS().s=['gintro'];save.cr=9000;hub();const auf=()=>{const m=L.mach.find(m=>m.k==='waf');use(me);openMach(me,m);return m},m=auf(),of=m.of[me.id],alt=[me.wep.k],n=save.stash.length,c=wPreis(of[0],0),neu=of[0].k;
          pin.querySelector('[data-m=wkauf]').click();const a=me.wep.k===neu&&save.cr===9000-c&&save.stash.length===n+1&&save.stash.at(-1).k===alt[0]&&of[0]===null&&save.hero.w1.k===neu;
          pin.querySelector('[data-wf="3"]').click();const h=of[3].k;pin.querySelector('[data-m=wkauf]').click();const b=me.hw?.k===h&&me.hw.am>0;save.cr=0;machDo(me,'wkauf','1');const d=!!of[1]&&save.cr===0;pin.querySelector('[data-m=close]').click();return a&&b&&d&&G.mode==='play'}"""))
        pruefe("Eine Waffe: die alte zweite landet einmal im Schrank, Aufheben tauscht, nichts geht verloren", s.evaluate("""()=>{const alt=n=>({cr:1,up:{},best:3,hero:{name:'A',role:'soldner',w1:mkW('rifle',3),w2:mkW('shotgun',7,2),hw:mkW('rocket',2)},stash:Array.from({length:n},()=>mkW('smg',2))}),z=a=>a.stash.filter(w=>w.k==='shotgun'&&w.l===7).length;
          const a=cleanSave(alt(2)),b=cleanSave(a),c=cleanSave(alt(40));if(z(a)!==1||z(b)!==1||a.stash.length!==3||'w2'in a.hero||a.hero.w1.k!=='rifle'||a.hero.hw?.k!=='rocket')return'Übernahme';if(z(c)!==1||c.stash.length!==41)return'voll '+c.stash.length;
          start();G.mode='play';ens=[];const k=me.wep.k,n=save.stash.length,w=mkW('plasma',4),e={k:'wep',w,x:me.x,y:me.y};pick_=[e];me.near=e;use(me);take();if(me.wep.k!=='plasma'||pick_.length!==1||pick_[0].w.k!==k)return'Tausch';bergen();return save.stash.length===n+1&&save.stash.at(-1).k===k&&!$('bSw')||'Schrank'}""") is True)
        pruefe("Zuschlagen: Ring füllt sich, dann Rundumschlag, Schwert trifft härter, weiter und wirft Kugeln zurück", s.evaluate("""()=>{run.floor=2;enter();G.mode='play';G.rauch=0;ens=[];bul=[];mates=[];L.obj=[];L.mach=[];L.br=null;me.inv=1e9;for(let y=1;y<L.h-1;y++)for(let x=1;x<L.w-1;x++)L.t[y*L.w+x]=0;me.x=(L.w>>1)*T;me.y=(L.h>>1)*T;me.a=0;
          const leer=()=>{ens=[];bul=[];me.nk=0;me.ht=0},geg=(x,y)=>{const e=addE('brute',me.x+x,me.y+y);e.hp=e.max=1e6;return e},hau=()=>{me.ht=0;use(me);hieb()},alt=me.gear.rueck,cr=Math.random;Math.random=()=>.99;
          const lauf=g=>{if(g)me.gear.rueck=g;else delete me.gear.rueck;calc(me);use(me);leer();let e=geg(40,0);hau();const d=1e6-e.hp,nk=me.nk;leer();e=geg(95,0);hau();const w=e.hp<1e6;leer();bul=[{x:me.x+40,y:me.y,vx:-200,vy:0,r:4,d:5,l:2,en:1,h:[]}];hau();return[d,nk,w,!bul[0].en]};
          const f=lauf(null),s=lauf({s:'rueck',t:2,q:2,l:5,a:[['critd',1]],h:''});leer();const a=geg(40,0),b=geg(-40,0);me.a=0;hau();const eins=(a.hp<1e6)+(b.hp<1e6);let n=0;while(me.nk<1&&n++<20)hau();const h0=a.hp,h1=b.hp;hau();const rund=a.hp<h0&&b.hp<h1&&me.nk===0;me.ht=G.time+.3;const z=me.hn;hieb();const warte_=me.hn===z;Math.random=cr;if(alt)me.gear.rueck=alt;else delete me.gear.rueck;calc(me);use(me);ens=[];bul=[];
          return f[0]>0&&f[1]>0&&!f[2]&&!f[3]&&s[0]>f[0]*1.8&&s[2]&&s[3]&&eins===1&&n>3&&n<9&&rund&&warte_||JSON.stringify([f,s,eins,n,rund,warte_])}""") is True)
        pruefe("Hut wandert mit dem Kopf, wenn die Figur sich in den Lauf legt", s.evaluate("""()=>{hub();if(!usable3())return true;const o=me.hut,x0=me.x;me.hut='krone';me.a=0;me.an=null;const bild=()=>{G.time+=1/60;cam.x=me.x;cam.y=me.y;render()};for(let i=0;i<10;i++)bild();const a=kopfOrt(me,1.78)[0]-me.x;for(let i=0;i<8;i++){me.x+=220/60;bild()}const b=kopfOrt(me,1.78)[0]-me.x;me.x=x0;me.hut=o;return Math.abs(a)<1&&b>8&&b<24||JSON.stringify([a,b])}""") is True)
        pruefe("Knöpfe liegen im Bogen um den Schieß-Stick und überlappen nicht", s.evaluate("""()=>{run.floor=2;enter();G.mode='play';me.hw=cleanH(mkW('mini',2));calc(me);hud();const[x,y]=stMitte(),B=['bHb','bRe','bAb','bHv'].map(i=>{const r=$(i).getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2,r.width/2]}),ok=B.every(q=>Math.abs(Math.hypot(q[0]-x,q[1]-y)-112)<3)&&B.every((q,i)=>!i||Math.hypot(q[0]-B[i-1][0],q[1]-B[i-1][1])>=q[2]+B[i-1][2]);return ok||JSON.stringify([x,y,B])}""") is True)
        pruefe("Waffenshop kommt auch in den Abschnitten vor", s.evaluate("()=>{start();let w=0,a=0;for(let i=0;i<100;i++){run.floor=[2,6,12,22][i%4];run.w=wOf(run.floor);build();w+=L.mach.some(m=>m.k==='waf');a+=L.mach.some(m=>m.k==='auto')}return w>=4&&a>=4}"))
        s.context.close()
        s = seite("Tafeln")
        pruefe("Je Abschnitt genau ein Plakat, die alten sind weg", s.evaluate("""()=>{stS().s=['gintro'];hub();start();const alt=['spruch','bmonat','bplakat','live','klonnr','bilanz','ahne','pappe'],r=[];for(const f of[1,2,3,5,6,10,11,16,20,21,25,26,30]){run.floor=f;enter();r.push(L.obj.filter(o=>o.k==='onkel').length===1&&!L.obj.some(o=>alt.includes(o.k)));for(const o of L.obj)if(o.k==='onkel'){o.vs=1;DEK.onkel(o)}}return r.every(Boolean)&&/Onkels/.test(TXT.onkel)}"""))
        s.context.close()
        s = seite("Spielzeit")
        pruefe("Spielzeit zählt nur beim Spielen und geht nicht verloren", s.evaluate("""()=>{const alt=frame;frame=()=>{};save.zeit=0;menu();for(let i=0;i<50;i++)zeitZu(.1);const a=zeitS(save)===0;stS().s=['gintro'];hub();for(let i=0;i<105;i++)zeitZu(.1);zeitZu(500);const b=zeitS(save)===10;
          save.zeit=7560;const c=cleanSave(JSON.parse(JSON.stringify(save))).zeit===7560&&cleanSave({cr:1,up:{}}).zeit===0;const d=zeitT(7560)==='2,1 Stunden'&&zeitT(1500)==='25 Minuten'&&zeitT(3700)==='1 Stunde'&&zeitT(4500000)==='1.250 Stunden'&&zeitT(20)==='';
          menu();const e=$('best').textContent.includes('2,1 Stunden gespielt');KO.slot=slot;const n=cleanSave(save);n.zeit=60;koNimm(n,1);const f=zeitS(save)===7560;KO={};return a&&b&&c&&d&&e&&f}"""))
        s.context.close()
        s = seite("Hinweise")
        s.evaluate("()=>{TIP.push(['lauf','Test','t:!',()=>'Text',()=>true]);hub()}")
        gut = warte(s, "G.mode==='pause'&&!!$('tOk')&&!$('tOk').disabled")
        t0 = s.evaluate("G.time")
        s.wait_for_timeout(600)
        pruefe("Hinweis hält das Spiel an", gut and s.evaluate("G.time") == t0)
        s.click("#tOk")
        pruefe("Nach dem Bestätigen geht es weiter", warte(s, "G.mode==='play'&&panel.hidden"))
        s.evaluate("()=>{save.tip=[];tpG=0;hostRoom()}")
        s.wait_for_timeout(4500)
        pruefe("Im Mehrspieler kommen keine Hinweise", s.evaluate("G.mode==='play'&&!save.tip.length"))
        s.context.close()

        # Zähler, Vorstände, Finale und die drei Enden
        # Umweg über den Server: ein nachgebauter Nachrichtendienst (eine Leitung, mehrere Kanäle), der jedes zehnte Paket verliert
        import functools
        import http.server
        import threading

        class Still(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass
        dienst = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Still, directory=str(ORDNER)))
        threading.Thread(target=dienst.serve_forever, daemon=True).start()
        # Kleine Flächen rechnet Chrome ohne Grafikkarte. Malt man etwas von der Grafikkarte hinein, wartet das ganze Bild: in der App 9 ms je Mal
        mk_ = b.new_context(viewport={"width": 360, "height": 780}, device_scale_factor=2)
        mk_.add_init_script("(" + r"""()=>{const G_=128*129,kl=new WeakSet,mu=new WeakMap,cp=c=>kl.has(c)||c.width*c.height<G_,Z=window.ZUR={n:0,w:{},an:0},C=CanvasRenderingContext2D.prototype,gc=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(a,o,...r){if(o?.willReadFrequently)kl.add(this);return gc.call(this,a,o,...r)};
 const gpu=s=>s instanceof HTMLCanvasElement&&!cp(s),ort=()=>(new Error().stack.split('\\n').slice(3,6).map(l=>(l.match(/at (\\S+)/)||[])[1]).join('<')),m=(x,s)=>{if(Z.an&&cp(x.canvas)&&s){Z.n++;const k=ort()+' '+x.canvas.width+'x'+x.canvas.height;Z.w[k]=(Z.w[k]||0)+1}};
 const d=C.drawImage;C.drawImage=function(s,...r){m(this,gpu(s));return d.call(this,s,...r)};const p=C.createPattern;C.createPattern=function(s,...r){const q=p.call(this,s,...r);if(q&&gpu(s))mu.set(q,1);return q};for(const f of['fillRect','fill']){const o=C[f];C[f]=function(...r){m(this,typeof this.fillStyle==='object'&&mu.has(this.fillStyle));return o.apply(this,r)}}}""" + ")()")
        m = mk_.new_page()
        m.goto((ORDNER / "index.html").as_uri(), wait_until="domcontentloaded")
        m.wait_for_timeout(2500)
        zur = m.evaluate("""()=>{save.snd=false;TIP.length=0;save.hero=cleanHero({name:'n',role:'soldner',w1:mkW('rifle',8,1)});stS().he={start:1};save.best=20;save.ein={film:0,tipp:0,gr:1};stS().s=['gintro'];hub();requestAnimationFrame=()=>0;resCap=1;resize();if(!usable3())return'';
          const Z=ZUR,lauf_=n=>{for(let i=0;i<n;i++){G.mode='play';me.inv=9;me.x+=2.5;step(1/60);G.mode='play';render();hud()}};const r=[];for(const[sp,f]of[[false,0],[false,2],[false,12],[false,5],[true,12]]){spar=sp;if(f){run.floor=f;enter()}else hub();lauf_(4);Z.n=0;Z.w={};Z.an=1;lauf_(12);Z.an=0;if(Z.n)r.push(f+(sp?' sparsam ':' ')+Object.keys(Z.w).slice(0,2))}return r.join('; ')}""")
        pruefe("Tempo: nichts wird im laufenden Spiel von der Grafikkarte zurückgeholt", zur == "", zur)
        mk_.close()
        raum_ = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
        raum_.add_init_script("""(()=>{const bc=new BroadcastChannel('rt');let n=0;window.VERL=0;window.PAKETE=0;window.WebSocket=class{constructor(u){this.readyState=0;this.T=new Set();this.rt=u.includes('/realtime/');if(!this.rt||window.OHNE){setTimeout(()=>{this.readyState=3;this.onerror?.();this.onclose?.()},60);return}
          bc.addEventListener('message',e=>{const m=JSON.parse(e.data);if(this.readyState===1&&this.T.has(m.topic))this.onmessage?.({data:e.data})});setTimeout(()=>{this.readyState=1;this.onopen?.()},40)}
          send(x){const m=JSON.parse(x);if(m.event==='phx_join'){this.T.add(m.topic);setTimeout(()=>this.onmessage?.({data:JSON.stringify({topic:m.topic,event:'phx_reply',ref:m.ref,payload:{status:'ok',response:{}}})}),30)}else if(m.event==='phx_leave')this.T.delete(m.topic);else if(m.event==='broadcast'&&this.T.has(m.topic)){window.PAKETE++;if(++n%10===0){window.VERL++;return}setTimeout(()=>bc.postMessage(x),50)}}
          close(){if(this.readyState>2)return;this.readyState=3;setTimeout(()=>this.onclose?.(),5)}}})()""")

        def umseite(name):
            s = raum_.new_page()
            s.on("pageerror", lambda e: pannen.append(f"{name}: {(e.stack or str(e))[:400]}"))
            s.goto(f"http://localhost:{dienst.server_port}/index.html", wait_until="domcontentloaded")
            s.wait_for_timeout(400)
            s.evaluate(HELD, name)
            # keine direkte Verbindung möglich
            s.evaluate("()=>{const O=RTCPeerConnection;save.ein={...save.ein,film:false};mkOffer=()=>new Promise(()=>{})}")
            return s
        h, g = umseite("Umweg Gastgeber"), umseite("Umweg Gast")
        h.evaluate("hostRoom()")
        pruefe("Umweg: Raum ist auch ohne Vermittlung für Direktverbindungen online", warte(h, "N.net==='ok'"))
        g.evaluate("c=>join(c,1)", h.evaluate("N.code"))
        pruefe("Umweg: Gast kommt hinein und beide sehen sich", warte(g, "N.heim&&N.guest&&N.conns[0].um===1&&N.kol.size===1") and warte(h, "N.conns.length===1&&N.kol.size===1"))
        g.evaluate("()=>{raumAuf()}")
        warte(h, "N.conns[0]&&N.conns[0].r")
        h.evaluate("()=>{panel.hidden=true;N.view='lobby';NET.go()}")
        pruefe("Umweg: Gast geht mit in die Runde", warte(g, "run&&run.floor===1&&G.mode==='play'&&ps.length===2") or warte(h, "ps.length===2"))
        h.evaluate("()=>{for(let i=0;i<3;i++){run.floor=1+i;next()}for(const p of ps)p.inv=1e9}")
        pruefe("Umweg: Abschnitte und Bewegungen kommen trotz verlorener Pakete an", warte(g, "run&&run.floor===4&&N.got>20&&ens.length>0&&ps.length===2") and warte(h, "VERL>1") and warte(g, "VERL>1") and h.evaluate("JSON.stringify([...L.t])") == g.evaluate("JSON.stringify([...L.t])"))
        n1 = h.evaluate("PAKETE") + g.evaluate("PAKETE")
        h.wait_for_timeout(4000)
        n2 = h.evaluate("PAKETE") + g.evaluate("PAKETE")
        pruefe("Umweg: bleibt sparsam", n2 - n1 < 4 * 22, n2 - n1)
        g.evaluate("()=>{tx(N.conns[0],{t:'bye'});N.conns[0].raus();menu()}")
        pruefe("Umweg: Abmelden kommt an", warte(h, "N.conns.length===0"))
        h.evaluate("()=>{menu()}")
        g.evaluate("join('QQQQ',1)")
        pruefe("Umweg: Raum ohne Gastgeber wird verständlich gemeldet", warte(g, "/Den Raum gibt es nicht mehr/.test(pin.innerText)&&!N.guest&&!N.um"))
        raum_.close()
        dienst.shutdown()

        s = seite("Handlanger")
        pruefe("Handlanger: je Standort einer im dritten Abschnitt, mit Namen, Attacke und Karte", s.evaluate("""()=>{hub();save.ein={...save.ein,film:false};const F=[];for(let i=0;i<6;i++){run.floor=i*JE+2;next();const e=L.elite;if(!e?.mini||e.mini!==i+1||L.boss)return'fehlt '+i;
          G.mode='play';G.faT=0;me.inv=1e9;ens=[e];bz=[];bul=[];wake(e);if(!$('bt').textContent.includes(handl().name))return'Titel '+i;e.mt=0;use(me);miniSchlag(e,.1,200,true,0);if(!bz.length&&bul.length<3)return'Attacke '+i;for(let k=0;k<200;k++){step(1/60)}if(isNaN(e.x)||isNaN(me.hp))return'NaN';
          hud?.();pick_=[];e.dead=false;e.hp=1;use(me);hurtE(e,1e9,0,0,true);if(!pick_.some(p=>p.k==='key'))return'Karte '+i;F.push(handl().name)}return new Set(F).size===6}""") is True)
        pruefe("Schwierigkeit: fünf Abschnitte reichen genau so weit wie früher drei", s.evaluate("()=>[1,5,6,10,30,31,32].map(f3).join()==='1,3,4,6,18,19,20'&&Array.from({length:31},(_,i)=>stufe(i+2)-stufe(i+1)).every(d=>d>0)"))
        pruefe("Alte Spielstände zählen auf fünf Abschnitte um, aber nur einmal", s.evaluate("""()=>{const a=cleanSave({cr:1,up:{},best:8,hero:{name:'A',role:'soldner'},run:{floor:9,rb:900,role:'soldner',wep:{k:'rifle',l:3}}}),b=cleanSave(a);return a.best===13&&a.run.floor===15&&b.best===13&&b.run.floor===15&&[0,1,2,3,4,18,19,20].map(neuF).join()==='0,1,3,5,6,30,31,32'}"""))
        s.context.close()
        for lage, breit, hoch in (("hoch", 390, 844), ("quer", 844, 390)):
            s = seite("Horst", breit, hoch)
            s.evaluate("()=>{save.ein={...save.ein,film:false};hub();stS().he.start=1;run.floor=1;next();me.inv=1e9}")
            pruefe(f"Horst sagt vor jedem Abschnitt, wer als Nächstes kommt, {lage}", warte(s, "!$('rad').hidden&&$('radT').textContent===SO[0].funk.etage[1]&&$('radW').textContent.includes(SO[0].handlanger.name)&&$('radW').querySelectorAll('i').length===5&&$('radW').offsetHeight>12&&(()=>{const r=$('rad').getBoundingClientRect();return r.left>=0&&r.right<=innerWidth+1&&r.top>=0&&r.top<90&&r.bottom<175&&getComputedStyle($('goal')).visibility==='hidden'})()", 25000))
            if os.environ.get("BILD"): s.screenshot(path=os.environ["BILD"] + lage + ".png")
            pruefe(f"Pause zeigt den Weg zum Vorstand, {lage}", s.evaluate("()=>{G.mode='play';pause();return /Abschnitt 2 von 5/.test(pin.innerText)&&/Nächster Gegner: Ute Stempel/.test(pin.innerText)&&panel.scrollWidth<=panel.clientWidth+1}"))
            s.context.close()
        s = seite("Geschichte")
        texte = s.evaluate("()=>[SO.length,Object.keys(TXT.herta).length,SO.every(o=>o.name&&o.plakat&&o.boss.name&&o.boss.amt&&o.handlanger.satz&&o.funk.etage.length===JE-1&&[o.funk.basis,o.funk.nach,o.funk.weg,...o.funk.etage].every(t=>t&&t.length<130))]")
        pruefe("Texte der Geschichte vollständig", texte == [6, 5, True], texte)
        s.evaluate("()=>{run=newRun();me=mkMe();ps=[me];use(me)}")
        staende = s.evaluate("""()=>SO.map((o,i)=>{run.floor=i*JE+JE-1;next();for(const q of ens)if(['rack','barren','holo'].includes(q.k))q.dead=true;L.boss.sch=0;hurtE(L.boss,1e9,0,0,true);return stS().so===i+1&&!('rb'in run)})""")
        pruefe("Jeder Vorstand bringt die Geschichte weiter", all(staende), staende)
        pruefe("Personalnummer steht in der Basis, nicht in der Runde, Restbelegschaft nirgends", s.evaluate("""()=>{hub();hud();const a=$('nr').hidden;run.floor=1;next();hud();return a||!$('nr').hidden||$('rest')||/Restbeleg/.test($('hud').innerHTML)?'zeigt':true}""") is True)
        for k in (1, 3, 2):
            # Nach jedem Ende kommen die Filme wieder. Hier geht es um das Finale, also gelten sie als gesehen
            s.evaluate("()=>{stS().s.push('fh1');run={...newRun(),floor:KELLER-1};me=mkMe();ps=[me];next();me.inv=1e9;for(const q of ens)if(q.k==='rack')hurtE(q,1e9,0,0,true)}")
            warte(s, "L.boss&&!L.boss.sch")
            s.evaluate("()=>{L.boss.p2=L.boss.p3=1;hurtE(L.boss,1e9,0,0,true)}")
            pruefe(f"Drei Wege stehen offen, Ende {k}", warte(s, "!!L.wege", 60000))
            s.evaluate("k=>{me.inv=1e9;if(k===1)hurtE(ens.find(e=>e.k==='anlage'),1e9,0,0,true);else{const w=WEG[k===2?'sessel':'tuer'];me.x=w[0]*T;me.y=w[1]*T}}", k)
            pruefe(f"Ende {k} beginnt", warte(s, f"L.ende&&L.ende.k==={k}", 60000))
            s.evaluate("()=>setInterval(()=>filmWeiter(),300)")  # durchblättern, in voller Länge prüft das „Filme“
            weiter = "run.floor===1&&run.loop===1" if k == 2 else "run.floor===0"
            pruefe(f"Ende {k}: danach geht es weiter", warte(s, f"G.mode==='play'&&!L.ende&&{weiter}", 120000))
        s.evaluate("()=>{stS().lp=0;run={...newRun(),floor:11};me=mkMe();ps=[me];next();me.sh=me.inv=0;hurtP(1e9)}")
        warte(s, "!panel.hidden&&!!pin.querySelector('[data-a=hub]')", 60000)
        s.evaluate("ACT.hub()")
        pruefe("Tod: neuer Klon, gleicher Standort", warte(s, "run.floor===0&&stS().nr===2&&startF()===11", 60000))
        s.context.close()

        h, g = seite("Gastgeber"), seite("Gast")
        h.evaluate("hostRoom()")
        pruefe("Raum öffnen führt in die Basis", warte(h, "G.mode==='play'&&!!N.heim&&N.host"))
        angebot = h.evaluate("async()=>{const[c,o]=await mkOffer(false);N.offer=c;return o}")
        antwort = g.evaluate("async o=>{N.guest=true;N.host=false;N.code='';N.view='join';const[c,a]=await mkAnswer(o,false);N.conns=[c];c.fail=()=>{};return a}", angebot)
        h.evaluate("a=>{N.ans=1;scanned(a)}", antwort)
        pruefe("Gast kommt in die Basis", warte(g, "G.mode==='play'&&!!N.heim&&N.guest"))
        plan = "JSON.stringify([L.w,L.h,[...L.t],L.mach.map(m=>[m.k,m.x,m.y]),L.obj.map(o=>[o.k,Math.round(o.x),Math.round(o.y)])])"
        pruefe("Gemeinsame Basis: gleicher Raum, beide sehen sich", warte(h, "N.kol.size===1") and warte(g, "N.kol.size===1") and h.evaluate(plan) == g.evaluate(plan) and h.evaluate("ps.length===1") and g.evaluate("Math.hypot(me.x-N.kol.get(0).x,me.y-N.kol.get(0).y)>30&&N.kol.get(0).name===N.list[0][2]"))
        g.evaluate("()=>{const m=L.mach.find(m=>m.k==='arm');save.stash=[mkW('tesla',3,1)];const[u,v]=rueck(m);me.x=m.x-u*30;me.y=m.y-v*30;openMach(me,m)}")
        pruefe("Gastgeber sieht den Gast am Waffenschrank, jeder hat eigene Waffen", warte(h, "(()=>{const p=[...N.kol.values()][0],m=L.mach.find(m=>m.k==='arm');return p&&MAK[p.wo-2]==='arm'&&Math.hypot(p.x-m.x,p.y-m.y)<70})()") and h.evaluate("!save.stash.some(w=>w.k==='tesla')"))
        g.evaluate("()=>{machDo(me,'close');save.stash=[]}")
        # Wer noch in der Basis ist, wird angezeigt, nicht mitgerissen und kann nachkommen
        h.evaluate("raumAuf()")
        pruefe("Gastgeber sieht, wer noch in der Basis ist", warte(h, "/Gast.* noch in der Basis/.test(pin.innerText)&&!!pin.querySelector('[data-net=wart]')&&panel.scrollWidth<=panel.clientWidth+1"))
        g.evaluate("save.zeit=45000")
        g.evaluate("N.hs=''")
        pruefe("Gastgeber sieht die Spielzeit des Gasts", warte(h, "/12 Std\\./.test(pin.innerText)"))
        h.evaluate("NET.go()")
        pruefe("Früher starten lässt den Gast in seiner Basis", warte(h, "G.mode==='play'&&run.floor===1&&ps.length===1&&!N.heim") and warte(g, "N.running&&N.heim&&G.mode==='play'"))
        g.evaluate("raumAuf()")
        pruefe("Gastgeber merkt, dass der Gast bereit ist", warte(h, "N.conns[0].r===1"))
        h.evaluate("()=>{for(const p of ps)p.inv=1e9;floorDone()}")
        pruefe("Gast kommt im nächsten Abschnitt dazu", warte(h, "G.mode==='play'&&run.floor===2&&ps.length===2") and warte(g, "G.mode==='play'&&!N.heim&&run.floor===2&&ps.length===2"))
        h.evaluate("ACT.again()")
        pruefe("Danach sind beide wieder in der Basis und keiner ist bereit", warte(g, "N.heim&&G.mode==='play'&&run.floor===0") and warte(h, "N.heim&&!N.conns[0].r"))
        h.evaluate("()=>{raumAuf();NET.wart()}")
        g.wait_for_timeout(600)
        gewartet = h.evaluate("G.mode==='lobby'&&!!N.wart")
        g.evaluate("raumAuf()")
        pruefe("Warten startet von selbst, sobald alle bereit sind", gewartet and warte(h, "G.mode==='play'&&run.floor===1&&ps.length===2"))
        pruefe("Runde startet beim Gast", warte(g, "G.mode==='play'&&run&&run.floor===1&&ps.length===2&&!N.heim"))
        h.evaluate("()=>{const p=ps[1];pick_.push({k:'wep',w:mkW('tesla',9,3),x:p.x+20,y:p.y})}")
        warte(g, "!!me.near")
        g.evaluate("schickAb('boden')")
        pruefe("Rohrpost bringt die Waffe zum Gast", warte(g, "save.stash.some(w=>w.k==='tesla')"))
        h.evaluate("()=>{const p=ps.find(p=>p!==me);p.nk=0;p.hn=0;ens=ens.filter(e=>dist(e,p)>200);const e=addE('brute',p.x+34,p.y);e.hp=e.max=1e6;e.stun=99;window.hz_=e}")
        g.evaluate("()=>{G.mode='play';panel.hidden=true;me.ht=0;schlagen()}")
        pruefe("Zuschlagen: der Schlag des Gasts trifft beim Gastgeber, der Ring kommt zurück", warte(h, "hz_.hp<1e6") and warte(g, "me.nk>0"))
        h.evaluate("()=>{run.floor=0;for(let i=0;i<9;i++){run.floor=0;next();if(L.nr.length)break}for(const p of ps)p.inv=1e9}")
        warte(g, "run&&run.floor===1&&G.mode==='play'&&L.rooms.some(r=>r.th==='bad'||r.th==='pause'||r.th==='umkleide'||r.th==='kammer')")
        raum = "JSON.stringify([L.rooms.map(r=>r.th||''),L.dk.filter(Boolean).map(o=>o.k+o.i+'-'+o.j+'-'+o.r).sort()])"
        pruefe("Gast sieht dieselben Räume und Möbel", h.evaluate(raum) == g.evaluate(raum))
        h.evaluate("()=>{run.floor=10;next();for(const p of ps)p.inv=1e9}")
        warte(g, "run&&run.floor===11&&G.mode==='play'")
        pruefe("Gast sieht dieselben Fertigungsstraßen", h.evaluate("L.bd.length>0&&JSON.stringify(L.bd.map(b=>b.e))") == g.evaluate("JSON.stringify(L.bd.map(b=>b.e))"))
        for i in (3, 5, 10, 20, 25, 30, 31, 32):
            h.evaluate("i=>{run.floor=i-1;next();for(const p of ps)p.inv=1e9}", i)
            gut = warte(g, f"run&&run.floor==={i}&&(!istBoss({i})||!!L.boss)")
            g.wait_for_timeout(900)
            if i == 3:
                pruefe("Gast sieht den Handlanger und hört Horst", warte(g, "L.elite?.mini===1&&!!L.elite&&($('radT').textContent===SO[0].funk.etage[2]||RQ.some(q=>q.f))"))
            if not gut:
                pruefe(f"Gast sieht Abschnitt {i}", False)
        # Der Film läuft in echter Zeit weiter. Auf langsamen Rechnern ist er vorbei, bevor man nachsehen kann, also mitschreiben
        for q in (h, g):
            q.evaluate("()=>{window.gesehen='';const f=film;film=(...a)=>{f(...a);gesehen=L.boss&&G.mode==='film'?($('skip').hidden?'zu':'auf'):gesehen}}")
        h.evaluate("()=>{const s=stS();s.s=s.s.filter(q=>q!=='fs1');run.floor=5;enter()}")
        pruefe("Auftritt läuft bei beiden", warte(h, "gesehen==='auf'") and warte(g, "gesehen==='zu'"))
        h.evaluate("filmAus()")
        pruefe("Überspringen gilt für beide", warte(h, "G.mode==='play'&&!KF") and warte(g, "G.mode==='play'&&!KF&&!$('hud').hidden"))
        h.evaluate("()=>{run.floor=6;enter()}")
        warte(g, "run.floor===6&&G.mode==='play'")
        h.evaluate("rauchen()")
        pruefe("Raucherpause gilt auch beim Gast", warte(g, "G.rauch>0"))
        h.evaluate("()=>{run.floor=32;enter()}")
        pruefe("Gast steht wieder im Keller", warte(g, "run.floor===32&&!!L.boss&&ens.some(e=>e.k==='rack')"))
        pruefe("Gast kommt bis in den Keller", g.evaluate("run.floor===32&&ens.some(e=>e.k==='rack')&&L.obj.some(o=>o.k==='klontank')"))
        h.evaluate("()=>{for(const q of ens)if(q.k==='rack')hurtE(q,1e9,0,0,true)}")
        warte(h, "L.boss&&!L.boss.sch")
        h.evaluate("()=>{L.boss.p2=L.boss.p3=1;hurtE(L.boss,1e9,0,0,true)}")
        pruefe("Gast sieht die drei Wege", warte(g, "!!L.wege&&L.obj.some(o=>o.k==='sessel')", 60000))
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
