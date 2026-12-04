# v205 (Tony 4.12.2026, Karte „Androgina und Polifemo vereinen“): ein Schild „Forma androgina con l'occhio di Polifemo“
# statt zwei, „Corpo di calore“ bekommt [29], Erläuterung [2] neu (5 Zeilen) - die Legende darunter rückt 27 pt nach unten.
# Regel 4.12.: keine Lagen. Alte Schilder und Zeilen werden mit tools/pdf_flach.py wirklich entfernt; das Verschieben
# geschieht über drei Ausschnitte derselben Seite, die pdf_flach danach wieder zu einem flachen Inhaltsstrom auflöst.
import pymupdf, pikepdf, sys, os, importlib.util
SP = '/tmp/claude-0/-home-user/befca60e-12e6-560a-80fa-32399720ddf4/scratchpad'
_s = importlib.util.spec_from_file_location('pdf_flach', '/home/user/poster-naturreiche/tools/pdf_flach.py'); PF = importlib.util.module_from_spec(_s); _s.loader.exec_module(PF)
sys.path.insert(0, SP + '/v204'); sys.path.insert(0, SP + '/v205')
from wrap import wrap; from text2 import T2
FD = SP + '/fonts/'
FILES = dict(r='OpenSans-Regular.ttf', b='OpenSans-Bold.ttf', s='OpenSans-SemiBold.ttf', i='OpenSans-Italic.ttf')
F = {k: pymupdf.Font(fontfile=FD + v) for k, v in FILES.items()}
FN = {k: 'os%s205' % k for k in FILES}
VER, VDATE = '205', '4.12.2026'
INK = (0x16/255, 0x2f/255, 0x33/255); MUTED = (0x50/255, 0x64/255, 0x67/255)
GREEN = (0, 0x62/255, 0x48/255); SHIELD_INK = (0x17/255, 0x4e/255, 0x56/255)
BG = (1.0, 0.992156982421875, 0.9725189805030823)
TINT = (0.956833004951477, 0.964676022529602, 0.9411470293998718)
SH_FILL = (1.0, 0.9960479736328125, 0.9803619980812073); SH_LINE = (0.09017939865589142, 0.30587801337242126, 0.3372499942779541)
LS = 13.5
BODY_X, BODY_W, BODY_FS, BODY_Y0 = 400.0, 1192.0, 12.199, 1894.098
L2 = wrap(T2, F['r'], BODY_FS, BODY_W)
DH = (len(L2) - 3) * LS                      # [2] hatte 3 Zeilen
YCUT, XCUT = 1910.0, 1775.0                  # ab hier (links der Fonti) rückt die Legende um DH nach unten
ROW2 = (31.0, 1879.8, 1760.0, 1925.8)        # Zeile [2] in v204
SH_A, SH_P = (786.1, 226.5, 870.1, 289.5), (879.1, 226.5, 976.1, 289.5)
SH_NEW = (786.1, 226.5, 976.1, 289.5)
CORPO_NUM = (1030.0, 257.5, 1073.0, 270.0)   # „[2] [19]“ im Schild Corpo di calore
TO2 = pymupdf.Point(31.0, 1879.0982); TO19 = pymupdf.Point(1795.0, 1692.0612); TO19c = pymupdf.Point(1795.0, 1692.0493)
TO27 = pymupdf.Point(1795.0, 1840.0795)

STYLE = dict(r='Regular', b='Bold', s='SemiBold', i='Italic')
def merge_fonts(d, p):
    """Schriften früherer Fassungen aus denselben TTF-Dateien (Glyphennummern erhalten) auf die neue Schrift umlenken,
    damit nach subset_fonts je Schnitt nur eine Teilschrift im PDF steht (sonst +60 KB je Fassung)."""
    import io, re as _re
    from fontTools.ttLib import TTFont
    rx = d.xref_get_key(p.xref, 'Resources')
    assert rx[0] == 'dict', rx
    fonts = dict(_re.findall(r'/(\S+?)\s+(\d+) 0 R', d.xref_get_key(p.xref, 'Resources/Font')[1]))
    new = {k: int(fonts[FN[k]]) for k in FILES}
    ng = {k: TTFont(FD + FILES[k])['maxp'].numGlyphs for k in FILES}
    n = 0
    for name, xr in fonts.items():
        xr = int(xr)
        if name in FN.values(): continue
        bf = d.xref_get_key(xr, 'BaseFont')[1]
        for k in FILES:
            if bf.endswith('+Open#20Sans#20' + STYLE[k]) or bf.endswith('+Open Sans ' + STYLE[k]):
                buf = d.extract_font(xr)[3]
                if buf and TTFont(io.BytesIO(buf))['maxp'].numGlyphs == ng[k]:
                    d.xref_set_key(p.xref, 'Resources/Font/' + name, '%d 0 R' % new[k]); n += 1
    print('Schriften zusammengelegt:', n)

def main(src, out):
    s0 = pymupdf.open(src); p0 = s0[0]; W, H = p0.rect.width, p0.rect.height
    to29 = sorted({(round(l['to'].x, 4), round(l['to'].y, 4)) for l in p0.get_links() if l['kind'] == 1
                   and p0.get_textbox(l['from'] + (-1, -1, 1, 1)).strip() == '[29]'})
    assert to29 and to29[-1][1] - to29[0][1] < 0.1, to29
    TO29 = pymupdf.Point(*to29[0]); s0.close()
    # 1) Schilder, Nummern in Corpo di calore, Text von [2] und Autorenzeilen wirklich entfernen
    rm_text = [(SH_A[0] + 2, SH_A[1] + 2, SH_A[2] - 2, SH_A[3] - 2), (SH_P[0] + 2, SH_P[1] + 2, SH_P[2] - 2, SH_P[3] - 2), CORPO_NUM,
               (398.0, 1880.5, 1612.0, 1925.5), (2040.0, 2653.0, 2360.0, 2711.0)]
    rm_paths = [(SH_A[0] - 10, SH_A[1] - 10, SH_A[2] + 10, SH_A[3] + 10), (SH_P[0] - 10, SH_P[1] - 10, SH_P[2] + 10, SH_P[3] + 10)]   # Striche: Kasten inkl. Strichbreite
    t1 = out + '.t1.pdf'; PF.main(src, t1, rm_text, rm_paths)
    # 2) drei Ausschnitte: oben und Fonti bleiben, Legende links unten rückt um DH nach unten; Seite um DH länger
    pdf = pikepdf.open(t1); page = pdf.pages[0]; pg = page.obj
    mb = [float(v) for v in pg.MediaBox]; TOP = mb[3]; yc = TOP - YCUT
    cs = pg.Contents; data = b'\n'.join(x.read_bytes() for x in cs) if isinstance(cs, pikepdf.Array) else cs.read_bytes()
    form = pdf.make_stream(data, Type=pikepdf.Name.XObject, Subtype=pikepdf.Name.Form, BBox=pikepdf.Array(mb),
                           Resources=pdf.make_indirect(pg.Resources))
    pg.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Fm0=form))
    c = ('q 0 %.4f %.4f %.4f re W n /Fm0 Do Q\n' % (yc, mb[2], TOP - yc) +
         'q %.4f %.4f %.4f %.4f re W n /Fm0 Do Q\n' % (XCUT, mb[1], mb[2] - XCUT, yc - mb[1]) +
         'q 1 0 0 1 0 %.4f cm 0 %.4f %.4f %.4f re W n /Fm0 Do Q\n' % (-DH, mb[1], XCUT, yc - mb[1]))
    pg.Contents = pdf.make_stream(c.encode())
    pg.MediaBox = pikepdf.Array([mb[0], mb[1] - DH, mb[2], mb[3]])
    if '/CropBox' in pg: del pg['/CropBox']
    t2 = out + '.t2.pdf'; pdf.save(t2); pdf.close()
    t3 = out + '.t3.pdf'; PF.main(t2, t3)
    d = pymupdf.open(t3); p = d[0]
    assert abs(p.rect.height - (H + DH)) < 0.01, p.rect
    for k in FILES: p.insert_font(fontname=FN[k], fontfile=FD + FILES[k])
    # 3) Links: Legende links unten und Sprungziele dorthin um DH verschieben; alte Schildlinks weg
    moved = kept = 0
    for l in p.get_links():
        fr = l['from']; cen = (fr.tl + fr.br) / 2
        if any(pymupdf.Rect(r).contains(cen) for r in (SH_A, SH_P, CORPO_NUM)):
            p.delete_link(l); continue
        nl = dict(l); ch = False
        if fr.x1 <= XCUT and fr.y0 >= YCUT: nl['from'] = fr + (0, DH, 0, DH); ch = True
        if l['kind'] == 1 and l['to'].x < XCUT and l['to'].y >= YCUT: nl['to'] = l['to'] + (0, DH); ch = True
        if ch:
            p.delete_link(l)
            q = {'kind': l['kind'], 'from': nl['from']}
            if l['kind'] == 1: q.update(page=0, to=nl['to'], zoom=0.0)
            else: q['uri'] = l['uri']
            p.insert_link(q); moved += 1
        else: kept += 1
    print('Links verschoben', moved, 'unverändert', kept)
    # 4) Lücke in Zeile [2] und unten rechts füllen, neuer Text [2]
    sh = p.new_shape()
    sh.draw_rect(pymupdf.Rect(0, YCUT - 0.3, XCUT, YCUT + DH + 0.3)); sh.finish(fill=BG, color=None, width=0)
    sh.draw_rect(pymupdf.Rect(ROW2[0], YCUT - 0.3, ROW2[2], YCUT + DH + 0.3)); sh.finish(fill=TINT, color=None, width=0)
    sh.draw_rect(pymupdf.Rect(XCUT - 0.3, H - 0.3, W, H + DH)); sh.finish(fill=BG, color=None, width=0)
    # 5) ein Schild statt zwei
    sh.draw_oval(pymupdf.Rect(SH_NEW)); sh.finish(fill=SH_FILL, color=None, width=0)
    sh.draw_oval(pymupdf.Rect(SH_NEW)); sh.finish(color=SH_LINE, width=1.229659914970398, dashes='[2.944255 2.2947872] 0', closePath=False)
    sh.commit()
    for k, line in enumerate(L2):
        p.insert_text((BODY_X, BODY_Y0 + k * LS), line, fontname=FN['r'], fontsize=BODY_FS, color=INK)
    cx = (SH_NEW[0] + SH_NEW[2]) / 2
    for t, y in (('Forma androgina', 249.41), ("con l'occhio di Polifemo", 262.37)):
        p.insert_text((cx - F['s'].text_length(t, 10.799) / 2, y), t, fontname=FN['s'], fontsize=10.799, color=SHIELD_INK)
    def nums(parts, cx, y):
        sp = F['b'].text_length(' ', 9.499); x = cx - (sum(F['b'].text_length(t, 9.499) for t, _ in parts) + sp * (len(parts) - 1)) / 2
        for t, to in parts:
            w = F['b'].text_length(t, 9.499)
            p.insert_text((x, y), t, fontname=FN['b'], fontsize=9.499, color=GREEN)
            p.insert_link({'kind': pymupdf.LINK_GOTO, 'from': pymupdf.Rect(x, y - 9.15, x + w, y + 1.72), 'page': 0, 'to': to, 'zoom': 0.0})
            x += w + sp
    nums([('[2]', TO2), ('[19]', TO19), ('[27]', TO27)], cx, 273.38)
    nums([('[2]', TO2), ('[19]', TO19c), ('[29]', TO29)], (1007.5 + 1095.5) / 2, 266.9)
    # 6) Autorenzeilen und Versionszeile an den neuen unteren Rand
    RX = 2348.7; YB = 2559.9 + 108.0 + DH
    credit = [[('Elaborato di Tony Chimento a partire dallo schema di', 'r')], [('Kees Zoeteman, ', 'r'), ('Gaiasofia', 'i'), (', Filadelfia Editore, fig. 5.4', 'r')]]
    for k, segs in enumerate(credit):
        x = RX - sum(F[f].text_length(t, 12.2) for t, f in segs)
        for t, f in segs:
            p.insert_text((x, YB + k * 17.0), t, fontname=FN[f], fontsize=12.2, color=INK); x += F[f].text_length(t, 12.2)
    v = 'Versione %s · %s' % (VER, VDATE)
    p.insert_text((RX - F['r'].text_length(v, 12.2), YB + 39.0), v, fontname=FN['r'], fontsize=12.2, color=MUTED)
    merge_fonts(d, p)
    d.subset_fonts()
    d.save(out, garbage=3, deflate=True)
    for t in (t1, t2, t3): os.remove(t)
    print('Zeilen [2]:', len(L2), 'Seite +', DH, 'pt ->', H + DH)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
