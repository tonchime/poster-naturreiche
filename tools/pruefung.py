"""Gewichtspruefung vor jeder Ablage (PDF in Drive, Webseite auf GitHub).

Regel (Tony, 4.12.2026): keine Lagen, die das ganze Poster ueberdecken oder ausschneiden.
Vor jeder Ablage Lagen und Objekte zaehlen, Ladezeiten messen und mit der Vorfassung vergleichen.
Steigen die Werte, wird erst bereinigt.

    python3 tools/pruefung.py --fassung 203 --pdf Poster_v203.pdf --web SEITENORDNER [--speichern]

Misst:
  PDF      Dateigroesse, Formulare, Verschachtelungstiefe, Zeichenbefehle (einmal im Inhalt / beim
           Zeichnen tatsaechlich ausgefuehrt), Renderzeit MuPDF bei 72 dpi.
  Webseite Groesse von poster.svg, poster_m.webp, index.html; SVG-Elemente (einmal / beim Zeichnen
           ausgefuehrt, d. h. mit allen <use>-Verweisen aufgeloest); Ladezeiten in Chromium
           (Computer: Postergrafik fertig gezeichnet; Handy: Seite und Posterbild geladen).
Vergleicht mit dem letzten gueltigen Eintrag in tools/messwerte.json.
Ergebnis: Exit 0 = in Ordnung, Exit 1 = zu schwer (nicht ablegen, erst bereinigen).
--speichern traegt die Werte bei Erfolg als neue Vergleichsfassung ein.
--akzeptieren "Grund" laesst einen bewussten Anstieg zu (z. B. neue Erlaeuterung) und speichert ihn mit Grund.
"""
import argparse, json, os, re, statistics, subprocess, sys, threading, time, datetime
import http.server, socketserver, functools
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, 'messwerte.json')

# Grenzen
MAX_TIEFE = 1            # Formular in Formular ist nicht erlaubt (Tiefe 1 = Formulare nur direkt auf der Seite)
MAX_FAKTOR = 1.5         # ausgefuehrt / einmal im Inhalt: >1.5 heisst, Teile werden mehrfach gezeichnet
ANSTIEG = 1.25           # mehr als +25 % gegenueber der Vorfassung = zu schwer
ZEIT_SPIEL = {'pdf_render_s': 0.15, 'web_computer_ms': 400, 'web_handy_ms': 400}   # Messrauschen

def pdf_werte(path):
    import pikepdf, pymupdf
    pdf = pikepdf.open(path)
    page = pdf.pages[0].obj
    cache = {}
    def ops(o):
        k = o.objgen if o.is_indirect else id(o)
        if k not in cache: cache[k] = pikepdf.parse_content_stream(o)
        return cache[k]
    einmal = {}
    stat = dict(tiefe=0, ausgefuehrt=0)
    def lauf(owner, res, tiefe):
        stat['tiefe'] = max(stat['tiefe'], tiefe)
        lst = ops(owner)
        einmal[owner.objgen] = len(lst)
        stat['ausgefuehrt'] += len(lst)
        xo = res.get('/XObject', {}) if res is not None else {}
        for operands, op in lst:
            if str(op) == 'Do':
                x = xo.get(operands[0])
                if x is not None and x.get('/Subtype') == '/Form':
                    lauf(x, x.get('/Resources', res), tiefe + 1)
    lauf(page, page.get('/Resources'), 0)
    formulare = sum(1 for o in pdf.objects if isinstance(o, pikepdf.Stream) and o.get('/Subtype') == '/Form')
    doc = pymupdf.open(path)
    zeiten = []
    for _ in range(3):
        t = time.time(); doc[0].get_pixmap(dpi=72); zeiten.append(time.time() - t)
    w = dict(pdf_bytes=os.path.getsize(path), pdf_formulare=formulare, pdf_tiefe=stat['tiefe'],
             pdf_befehle=sum(einmal.values()), pdf_ausgefuehrt=stat['ausgefuehrt'],
             pdf_render_s=round(statistics.median(zeiten), 3))
    w['pdf_faktor'] = round(w['pdf_ausgefuehrt'] / max(1, w['pdf_befehle']), 2)
    return w

def svg_werte(path):
    """<use> auf kleine Ziele (Schriftzeichen, Symbole) ist normal; <use> auf grosse Gruppen sind Lagen."""
    tree = ET.parse(path); root = tree.getroot()
    ids = {}
    for el in root.iter():
        i = el.get('id')
        if i: ids[i] = el
    isuse = lambda el: el.tag.endswith('}use') or el.tag == 'use'
    isdefs = lambda el: el.tag.endswith('}defs') or el.tag == 'defs'
    memo = {}; besuch = set(); lagen = [0]
    def groesse(el):
        k = id(el)
        if k in memo: return memo[k]
        if k in besuch: return 0
        besuch.add(k)
        n = 1 + sum(groesse(c) for c in el if not isdefs(c))
        if isuse(el):
            ref = el.get('{http://www.w3.org/1999/xlink}href') or el.get('href') or ''
            if ref.startswith('#') and ref[1:] in ids:
                g = groesse(ids[ref[1:]])
                if g > 100: lagen[0] += 1; n += g      # Lage: ganze Gruppe wird noch einmal gezeichnet
        memo[k] = n
        return n
    einmal = sum(1 for _ in root.iter())
    aus = groesse(root)
    return dict(svg_bytes=os.path.getsize(path), svg_elemente=einmal, svg_lagen=lagen[0],
                svg_ausgefuehrt=aus, svg_faktor=round(aus / max(1, einmal), 2))

def web_zeiten(webdir):
    js = os.path.join(HERE, 'webzeit.js')
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=webdir)
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    handler = functools.partial(Q, directory=webdir)
    srv = socketserver.TCPServer(('127.0.0.1', 0), handler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    try:
        r = subprocess.run(['node', js, 'http://127.0.0.1:%d/index.html' % port], capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            print('  (Ladezeit nicht gemessen: %s)' % (r.stderr.strip().splitlines() or ['?'])[-1]); return {}
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception as e:
        print('  (Ladezeit nicht gemessen: %s)' % e); return {}
    finally:
        srv.shutdown()

def web_werte(webdir, zeiten=True):
    w = svg_werte(os.path.join(webdir, 'poster.svg'))
    for f, k in (('poster_m.webp', 'webp_bytes'), ('index.html', 'html_bytes')):
        p = os.path.join(webdir, f)
        if os.path.exists(p): w[k] = os.path.getsize(p)
    if zeiten: w.update(web_zeiten(webdir))
    return w

NAMEN = {'pdf_bytes': 'PDF Dateigroesse', 'pdf_formulare': 'PDF Formulare (Lagen)', 'pdf_tiefe': 'PDF Verschachtelungstiefe',
         'pdf_befehle': 'PDF Zeichenbefehle im Inhalt', 'pdf_ausgefuehrt': 'PDF Zeichenbefehle beim Zeichnen',
         'pdf_faktor': 'PDF Mehrfachzeichnung (Faktor)', 'pdf_render_s': 'PDF Renderzeit MuPDF 72 dpi (s)',
         'svg_bytes': 'poster.svg Dateigroesse', 'svg_elemente': 'SVG Elemente', 'svg_lagen': 'SVG Lagen (<use> auf grosse Gruppen)',
         'svg_ausgefuehrt': 'SVG Elemente beim Zeichnen', 'svg_faktor': 'SVG Mehrfachzeichnung (Faktor)',
         'webp_bytes': 'poster_m.webp (Handy) Dateigroesse', 'html_bytes': 'index.html Dateigroesse',
         'web_computer_ms': 'Webseite Computer: Poster fertig (ms)', 'web_handy_ms': 'Webseite Handy: geladen (ms)'}

def pruefe(neu, alt):
    fehler = []
    if neu.get('pdf_tiefe', 0) > MAX_TIEFE:
        fehler.append('PDF enthaelt verschachtelte Lagen (Tiefe %d). Mit tools/pdf_flach.py entschachteln.' % neu['pdf_tiefe'])
    for k in ('pdf_faktor', 'svg_faktor'):
        if neu.get(k, 1) > MAX_FAKTOR:
            fehler.append('%s = %s: Teile werden mehrfach gezeichnet (Lagen ueber dem ganzen Poster). Erst bereinigen.' % (NAMEN[k], neu[k]))
    if alt:
        for k, v in neu.items():
            if k not in alt or not isinstance(v, (int, float)) or k in ('pdf_tiefe', 'pdf_faktor', 'svg_faktor'): continue
            grenze = alt[k] * ANSTIEG + ZEIT_SPIEL.get(k, 0)
            if alt[k] > 0 and v > grenze:
                fehler.append('%s steigt von %s auf %s (Grenze %s).' % (NAMEN.get(k, k), alt[k], v, round(grenze, 3)))
    return fehler

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fassung', required=True); ap.add_argument('--pdf'); ap.add_argument('--web')
    ap.add_argument('--ohne-zeiten', action='store_true'); ap.add_argument('--speichern', action='store_true')
    ap.add_argument('--akzeptieren', metavar='GRUND')
    a = ap.parse_args()
    daten = json.load(open(STORE)) if os.path.exists(STORE) else {'eintraege': []}
    gueltig = [e for e in daten['eintraege'] if e.get('gueltig', True)]
    alt = gueltig[-1]['werte'] if gueltig else {}
    neu = {}
    if a.pdf: neu.update(pdf_werte(a.pdf))
    if a.web: neu.update(web_werte(a.web, zeiten=not a.ohne_zeiten))
    vorf = gueltig[-1]['fassung'] if gueltig else '-'
    print('Pruefung Fassung %s (Vergleich mit Fassung %s)' % (a.fassung, vorf))
    for k, v in neu.items():
        print('  %-42s %12s   vorher %s' % (NAMEN.get(k, k), v, alt.get(k, '-')))
    fehler = pruefe(neu, alt)
    if fehler and not a.akzeptieren:
        print('\nZU SCHWER - nicht ablegen, erst bereinigen:')
        for f in fehler: print('  - ' + f)
        sys.exit(1)
    if fehler: print('\nAnstieg bewusst zugelassen: ' + a.akzeptieren)
    else: print('\nIn Ordnung.')
    if a.speichern or a.akzeptieren:
        e = dict(fassung=a.fassung, datum=datetime.date.today().isoformat(), werte=neu)
        if a.akzeptieren: e['grund'] = a.akzeptieren
        # gleiche Fassung erneut gemessen: Eintrag ersetzen, Werte zusammenfuehren
        if daten['eintraege'] and daten['eintraege'][-1]['fassung'] == a.fassung and daten['eintraege'][-1].get('gueltig', True):
            alt_e = daten['eintraege'].pop(); alt_e['werte'].update(neu); e['werte'] = alt_e['werte']
        daten['eintraege'].append(e)
        json.dump(daten, open(STORE, 'w'), indent=1, ensure_ascii=False)
        print('Gespeichert in tools/messwerte.json')

if __name__ == '__main__':
    main()
