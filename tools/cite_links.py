"""Macht in index.html jede Steiner-Angabe „(O.O. …)“ in den Note antippbar: Link auf den gelben Absatz in fonti/libro.html.
Aufruf: python3 cite_links.py index.html   (nach page.py; idempotent). Braucht quellen/web/map.py."""
import re, json, sys, html as H
sys.path.insert(0, '/mnt/project-files/poster-mensch-naturreiche/quellen/web')
from map import SRC
UNITS, HL = {}, {}
for nr, title, units in SRC:
    for k, lab, h in units:
        ga, rest = k.split('_', 1); UNITS[(ga[2:].lstrip('0'), rest)] = k; HL[k] = h
CIT = re.compile(r'\((?:[^()]|\([^()]*\))*?O\.O\.[^()]*\)')
REPORT = []
def groups(cit):
    for g in re.finditer(r'O\.O\. (\w+), ([^;)]*)', cit):
        ga, body, b0 = g.group(1), g.group(2), g.start(2)
        toks = []
        if body.startswith('cap.'):
            for m in re.finditer(r'(\d+)(?:–(\d+))?', body):
                toks.append([b0 + m.start(), b0 + m.end(), [f'c{int(m.group(1)):02d}']])
        else:
            my = re.search(r'(\d+)\.(\d+)\.(\d{4})$', body.strip())
            if not my: continue
            mon, yr = int(my.group(2)), my.group(3)
            if '.–' in body:
                a = re.match(r'(\d+)\.–', body).group(1)
                toks.append([b0, b0 + len(body.rstrip()), [f'{yr}{mon:02d}{int(a):02d}']])
            else:
                for m in re.finditer(r'\d+(?:\.\d+\.\d{4})?', body):
                    toks.append([b0 + m.start(), b0 + m.end(), [f'{yr}{mon:02d}{int(m.group(0).split(".")[0]):02d}']])
        if toks: toks[0][0] = g.start()          # erster Link umfasst „O.O. 122, …“
        yield ga, toks
def linkify(s, n, seen):
    if 'class="cite"' in s: return s
    # Links aus der PDF (seit v367 liegen URI-Links auf den Angaben) zuerst zu Text machen
    s = re.sub(r'<a href="https://tonchime\.github\.io/poster-naturreiche/fonti/[^"]*"[^>]*>(.*?)</a>', r'\1', s)
    def rep(mc):
        cit = mc.group(0); out = []; pos = 0
        for ga, toks in groups(cit):
            for a, b, sels in toks:
                k = UNITS.get((ga, sels[0]))
                if not k: REPORT.append(f'[{n}] {cit}: kein Text für O.O. {ga} {sels[0]}'); continue
                paras = [p for p in sorted(HL[k]) if any(u.startswith(f'Nota [{n}] ') for u in HL[k][p])]
                if paras:
                    i = seen.get((n, k), 0); seen[(n, k)] = i + 1
                    tg = f'{k}-{paras[min(i, len(paras) - 1)]}'
                else:
                    tg = k; REPORT.append(f'[{n}] {cit[a:b]}: kein gelber Absatz für Nota [{n}] in {k}, Link auf den Vortrag')
                out.append(cit[pos:a]); out.append(f'<a class="cite" href="fonti/libro.html?v=5#{tg}" target="_blank" rel="noopener">{cit[a:b]}</a>'); pos = b
        out.append(cit[pos:]); return ''.join(out)
    return CIT.sub(rep, s)
def main(path):
    s = open(path).read()
    # 1) Lettura: <article class="note" id="nN"> … </article>
    def art(m):
        n = m.group(1); seen = {}
        body = re.sub(r'(<p(?: [^>]*)?>)(.*?)(</p>)', lambda p: p.group(1) + linkify(p.group(2), n, seen) + p.group(3), m.group(2), flags=re.S)
        return f'<article class="note" id="n{n}">{body}</article>'
    s = re.sub(r'<article class="note" id="n(\d+)">(.*?)</article>', art, s, flags=re.S)
    # 2) Fenster: const D = {...}
    i = s.index('const D = ') + len('const D = ')
    D, j = json.JSONDecoder().raw_decode(s, i)
    for n, v in D['notes'].items():
        v['h'] = linkify(v['h'], n, {})
    s = s[:i] + json.dumps(D, ensure_ascii=False).replace('</', '<\\/') + s[j:]
    css = 'a.cite{color:inherit;text-decoration:underline;text-decoration-color:#2e7d32;text-decoration-thickness:1.5px;text-underline-offset:2px}'
    if 'a.cite{' not in s: s = s.replace('</style>', css + '</style>', 1)
    open(path, 'w').write(s)
    print('Links:', s.count('class="cite"'))
    for r in dict.fromkeys(REPORT): print(r)
if __name__ == '__main__': main(sys.argv[1])
