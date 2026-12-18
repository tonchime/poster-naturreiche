"""Legt in der Poster-Ansicht (index.html, #pcanvas) über jede Steiner-Angabe der Note eine Tippfläche
auf fonti/libro.html#… (dieselben Ziele wie cite_links.py; danach ausführen). Aufruf: python3 poster_cites.py index.html POSTER.pdf"""
import sys, re, json, pymupdf
path, pdf = sys.argv[1], sys.argv[2]
s = open(path).read()
if 'class="hit cite"' in s: print('schon vorhanden'); sys.exit()
i = s.index('const D = ') + 10; D, _ = json.JSONDecoder().raw_decode(s, i)
pg = pymupdf.open(pdf)[0]; R = pg.rect
notes = D['notes']; hits = []; miss = []
for n, v in notes.items():
    top, x0, x1 = v['top'], v['x0'], v['x1']
    below = [w['top'] for w in notes.values() if abs(w['x0'] - x0) < 1 and w['top'] > top + 1]
    bot = min(below) if below else top + 600
    words = pg.get_text('words', clip=pymupdf.Rect(x0 - 2, top - 2, x1 + 2, bot - 2), sort=True)
    txt = ''; spans = []
    for w in words:
        if txt: txt += ' '
        spans.append((len(txt), len(txt) + len(w[4]), w)); txt += w[4]
    pos = 0
    for href, t in re.findall(r'<a class="cite" href="([^"]+)"[^>]*>([^<]+)</a>', v['h']):
        k = txt.find(t, pos)
        if k < 0: miss.append((n, t)); continue
        e = k + len(t); pos = e
        lines = {}
        for a, b, w in spans:
            if b > k and a < e:
                key = (w[5], w[6])
                # Teilwort: nur den Anteil des Tokens nehmen (z. B. „(O.O.“ oder „4);“)
                ca, cb = max(k, a) - a, min(e, b) - a; L = len(w[4]); wx0 = w[0] + (w[2] - w[0]) * ca / L; wx1 = w[0] + (w[2] - w[0]) * cb / L
                r = lines.setdefault(key, [wx0, w[1], wx1, w[3]]); r[0] = min(r[0], wx0); r[2] = max(r[2], wx1); r[1] = min(r[1], w[1]); r[3] = max(r[3], w[3])
        for r in lines.values():
            hits.append(f'<a class="hit cite" style="left:{r[0]/R.width*100:.3f}%;top:{(r[1]-1)/R.height*100:.3f}%;width:{(r[2]-r[0])/R.width*100:.3f}%;height:{(r[3]-r[1]+2)/R.height*100:.3f}%" href="{href}" target="_blank" rel="noopener" aria-label="Apri la fonte: {t}"></a>')
j = s.index('<main id="poster">'); k = s.index('\n  </div></div>\n</main>', j)
s = s[:k] + ''.join(hits) + s[k:]
open(path, 'w').write(s)
print('Tippflächen', len(hits), 'nicht gefunden', miss)
