"""PDF entschachteln (Poster, Seite 1).

Fassungen, die aus Ausschnitten einer Vorfassung zusammengesetzt sind (PyMuPDF show_pdf_page),
enthalten das ganze Poster als Formular, das pro Ausschnitt neu gezeichnet und nur weggeschnitten
wird; bei mehreren Stufen multipliziert sich das (v202: 11 Mio. Zeichenbefehle, Edge sehr langsam).
Dieses Skript schreibt alle Formulare in einen einzigen Inhaltsstrom und laesst alles weg, was
ausserhalb des jeweils geltenden Ausschnitts liegt. Bild, Text, Schriften und Links bleiben gleich.

    python3 tools/pdf_flach.py EIN.pdf AUS.pdf [x0,y0,x1,y1 ...]

Optionale Rechtecke (PyMuPDF-Koordinaten, y von oben): Textbloecke, deren Mitte darin liegt, werden
wirklich entfernt (zum Ersetzen eines Textes ohne Abdeckung; neuer Text danach mit insert_text).

Danach immer tools/pruefung.py laufen lassen (Bildvergleich und Messwerte)."""
import sys, pikepdf
from pikepdf import Name, Operator, ContentStreamInstruction as CSI, ContentStreamInlineImage

EPS = 1.0   # pt tolerance when testing intersection (conservative)

def mul(a, b):  # PDF matrices [a b c d e f]; result = a then b
    return [a[0]*b[0] + a[1]*b[2], a[0]*b[1] + a[1]*b[3],
            a[2]*b[0] + a[3]*b[2], a[2]*b[1] + a[3]*b[3],
            a[4]*b[0] + a[5]*b[2] + b[4], a[4]*b[1] + a[5]*b[3] + b[5]]
def tp(m, x, y):
    return (m[0]*x + m[2]*y + m[4], m[1]*x + m[3]*y + m[5])
def bbox_pts(pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))
def rect_t(m, r):
    return bbox_pts([tp(m, r[0], r[1]), tp(m, r[2], r[1]), tp(m, r[0], r[3]), tp(m, r[2], r[3])])
def inter(a, b):
    return (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
def hits(r, clip):
    if clip[0] > clip[2] + EPS or clip[1] > clip[3] + EPS: return False     # empty clip: nothing is visible
    return r[0] <= clip[2] + EPS and r[2] >= clip[0] - EPS and r[1] <= clip[3] + EPS and r[3] >= clip[1] - EPS
def empty(r):
    return r[0] > r[2] or r[1] > r[3]
def scale_of(m):
    return max(abs(m[0]) + abs(m[2]), abs(m[1]) + abs(m[3]))
def num(x): return float(x)

PATH_CONS = {'m', 'l', 'c', 'v', 'y', 're', 'h'}
PAINT = {'S', 's', 'f', 'F', 'f*', 'B', 'B*', 'b', 'b*', 'n'}
SHOW = {'Tj', 'TJ', "'", '"'}
DEVICE_CS = {'/DeviceRGB', '/DeviceGray', '/DeviceCMYK', '/Pattern'}

class FontInfo:
    def __init__(self, f):
        self.two = str(f.get('/Subtype')) == '/Type0'
        self.w = {}; self.dw = 1000.0
        bb = None
        if self.two:
            d = f.DescendantFonts[0]
            self.dw = num(d.get('/DW', 1000))
            W = d.get('/W', [])
            i = 0
            while i < len(W):
                c0 = int(W[i])
                if isinstance(W[i+1], pikepdf.Array):
                    for k, wv in enumerate(W[i+1]): self.w[c0 + k] = num(wv)
                    i += 2
                else:
                    c1 = int(W[i+1]); wv = num(W[i+2])
                    for c in range(c0, c1 + 1): self.w[c] = wv
                    i += 3
            fd = d.get('/FontDescriptor')
        else:
            fc = int(f.get('/FirstChar', 0))
            for k, wv in enumerate(f.get('/Widths', [])): self.w[fc + k] = num(wv)
            fd = f.get('/FontDescriptor')
            if fd is not None and '/MissingWidth' in fd: self.dw = num(fd.MissingWidth)
            elif '/Widths' in f: self.dw = 0.0
            else: self.dw = 600.0   # standard 14 without widths: rough
            if '/Widths' not in f: self.w = {}; self.dw = 1000.0   # be generous
        if fd is not None and '/FontBBox' in fd:
            bb = [num(v) / 1000 for v in fd.FontBBox]
        self.bb = bb if bb and bb[2] > bb[0] and bb[3] > bb[1] else [-0.6, -0.6, 1.6, 1.6]
        self.bb = [min(self.bb[0], -0.2), min(self.bb[1], -0.4), max(self.bb[2], 1.2), max(self.bb[3], 1.2)]
    def codes(self, s):
        b = bytes(s)
        if self.two: return [(b[i] << 8) | b[i+1] for i in range(0, len(b) - 1, 2)]
        return list(b)

class Flattener:
    def __init__(self, pdf, remove=(), remove_paths=(), remove_exact=()):
        self.pdf = pdf
        self.remove = list(remove)   # rects (PDF user space): text blocks centred inside are really removed
        self.removed = []
        self.remove_paths = list(remove_paths)   # rects (PDF user space): painted paths lying wholly inside are really removed
        self.removed_paths = []
        self.remove_exact = list(remove_exact)   # path bboxes (PDF user space, without line width) removed when matching within 0.3 pt
        self.newres = {k: pikepdf.Dictionary() for k in ('/Font', '/ExtGState', '/ColorSpace', '/Pattern', '/Shading', '/XObject', '/Properties')}
        self.names = {}       # (cat, key) -> new name
        self.fontinfo = {}
        self.parsed = {}
        self.out = []
        self.count = 0
        self.dropped = 0
    def rename(self, res, cat, name):
        if res is None or cat not in res or name not in res[cat]:
            raise KeyError((cat, str(name)))
        obj = res[cat].get(name)
        if obj.is_indirect: key = (cat, obj.objgen)
        else: key = (cat, res.objgen if res.is_indirect else id(res), str(name))
        if key not in self.names:
            nn = Name('/%s%d' % ({'/Font': 'F', '/ExtGState': 'G', '/ColorSpace': 'C', '/Pattern': 'P',
                                   '/Shading': 'Sh', '/XObject': 'X', '/Properties': 'M'}[cat], len(self.names)))
            self.names[key] = nn
            self.newres[cat][nn] = obj if obj.is_indirect else self.pdf.make_indirect(obj)
        return self.names[key]
    def font(self, res, name):
        obj = res['/Font'][name]
        k = obj.objgen if obj.is_indirect else id(obj)
        if k not in self.fontinfo: self.fontinfo[k] = FontInfo(obj)
        return self.fontinfo[k]
    def ops_of(self, stream_owner):
        k = stream_owner.objgen
        if k not in self.parsed: self.parsed[k] = pikepdf.parse_content_stream(stream_owner)
        return self.parsed[k]
    def emit(self, operands, op):
        self.out.append(CSI(operands, Operator(op)))
    def run(self, ops, res, ctm, clip):
        gs = dict(ctm=ctm, clip=clip, lw=1.0, tc=0.0, tw=0.0, th=1.0, tl=0.0, ts=0.0, tr=0, font=None, fs=0.0)
        stack = []
        path_ops = []; path_pts = []; isclip = False
        intext = False; text_buf = []; text_bbox = None; text_force = False
        tm = tlm = None
        for ins in ops:
            if isinstance(ins, ContentStreamInlineImage):
                r = rect_t(gs['ctm'], (0, 0, 1, 1))
                if hits(r, gs['clip']):
                    (text_buf if intext else self.out).append(ins)
                continue
            operands, op = list(ins.operands), str(ins.operator)
            self.count += 1
            # ---- path construction / painting
            if op in PATH_CONS:
                m = gs['ctm']
                v = [num(x) for x in operands]
                if op == 're':
                    x, y, w, h = v
                    path_pts += [tp(m, x, y), tp(m, x + w, y), tp(m, x, y + h), tp(m, x + w, y + h)]
                elif op != 'h':
                    for i in range(0, len(v), 2): path_pts.append(tp(m, v[i], v[i+1]))
                path_ops.append((operands, op)); continue
            if op in ('W', 'W*'):
                isclip = True; path_ops.append((operands, op)); continue
            if op in PAINT:
                keep = True
                if path_pts:
                    pb = raw = bbox_pts(path_pts)
                    if op in ('S', 's', 'B', 'B*', 'b', 'b*'):
                        e = gs['lw'] * scale_of(gs['ctm']) * 5 + 2
                        pb = (pb[0] - e, pb[1] - e, pb[2] + e, pb[3] + e)
                else:
                    pb = None
                if isclip:
                    if pb is not None: gs['clip'] = inter(gs['clip'], pb)
                elif op == 'n' or pb is None or not hits(pb, gs['clip']):
                    keep = False
                elif self.remove_exact and any(all(abs(raw[i] - r[i]) <= 0.3 for i in range(4)) for r in self.remove_exact):
                    keep = False; self.removed_paths.append(tuple(round(v, 1) for v in raw))
                elif self.remove_paths and any(r[0] <= pb[0] and r[1] <= pb[1] and pb[2] <= r[2] and pb[3] <= r[3] for r in self.remove_paths):
                    keep = False; self.removed_paths.append(tuple(round(v, 1) for v in pb))
                if keep:
                    for o2, p2 in path_ops: self.emit(o2, p2)
                    self.emit(operands, op)
                else:
                    self.dropped += 1
                path_ops = []; path_pts = []; isclip = False; continue
            # ---- graphics state
            if op == 'q':
                stack.append(dict(gs)); self.emit([], 'q'); continue
            if op == 'Q':
                gs = stack.pop(); self.emit([], 'Q'); continue
            if op == 'cm':
                gs['ctm'] = mul([num(x) for x in operands], gs['ctm']); self.emit(operands, op); continue
            if op == 'w':
                gs['lw'] = num(operands[0]); self.emit(operands, op); continue
            if op == 'gs':
                self.emit([self.rename(res, '/ExtGState', operands[0])], op); continue
            if op in ('cs', 'CS'):
                n = operands[0]
                if str(n) not in DEVICE_CS: n = self.rename(res, '/ColorSpace', n)
                self.emit([n], op); continue
            if op in ('scn', 'SCN') and operands and isinstance(operands[-1], Name):
                operands = operands[:-1] + [self.rename(res, '/Pattern', operands[-1])]
                self.emit(operands, op); continue
            if op in ('BDC', 'DP') and isinstance(operands[1], Name):
                self.emit([operands[0], self.rename(res, '/Properties', operands[1])], op); continue
            if op == 'sh':
                if hits(gs['clip'], gs['clip']) and not empty(gs['clip']):
                    self.emit([self.rename(res, '/Shading', operands[0])], op)
                continue
            if op == 'Do':
                x = res['/XObject'][operands[0]]
                if x.get('/Subtype') == '/Form':
                    fm = [num(v) for v in x.get('/Matrix', [1, 0, 0, 1, 0, 0])]
                    ctm2 = mul(fm, gs['ctm'])
                    bb = [num(v) for v in x.BBox]
                    clip2 = inter(gs['clip'], rect_t(ctm2, bb))
                    if empty(clip2) or not hits(clip2, clip2):
                        self.dropped += 1; continue
                    if '/Group' in x: raise ValueError('form with transparency group: not inlined')
                    self.emit([], 'q')
                    if fm != [1, 0, 0, 1, 0, 0]: self.emit(fm, 'cm')
                    self.emit([bb[0], bb[1], bb[2] - bb[0], bb[3] - bb[1]], 're'); self.emit([], 'W'); self.emit([], 'n')
                    self.run(self.ops_of(x), x.get('/Resources', res), ctm2, clip2)
                    self.emit([], 'Q')
                else:
                    r = rect_t(gs['ctm'], (0, 0, 1, 1))
                    if hits(r, gs['clip']): self.emit([self.rename(res, '/XObject', operands[0])], op)
                    else: self.dropped += 1
                continue
            # ---- text
            if op == 'BT':
                intext = True; text_buf = [CSI([], Operator('BT'))]; text_info = [None]; text_bbox = None; text_force = False
                tm = [1, 0, 0, 1, 0, 0]; tlm = list(tm); continue
            if op == 'ET':
                text_buf.append(CSI([], Operator('ET'))); text_info.append(None)
                vis = text_force or (text_bbox is not None and hits(text_bbox, gs['clip']))
                if vis and text_bbox is not None and self.remove and not text_force:
                    # whole block only if every text show in it is centred inside a remove rect (else per show, below)
                    def inside(b): return any(r[0] <= (b[0] + b[2]) / 2 <= r[2] and r[1] <= (b[1] + b[3]) / 2 <= r[3] for r in self.remove)
                    if all(inside(inf[0]) for inf in text_info if inf is not None):
                        vis = False; self.removed.append(tuple(round(v, 1) for v in text_bbox))
                # per text-show culling: a block that crosses the clip edge keeps only the visible shows,
                # each placed with an absolute Tm (relative positioning ops are dropped)
                shows = [k for k, inf in enumerate(text_info) if inf is not None]
                opvis = {k: (hits(text_info[k][0], gs['clip']) if (vis and not text_force) else vis) for k in shows}
                if vis and self.remove and not text_force:      # single text shows centred inside a remove rect (labels inside a larger block)
                    for k in shows:
                        b = text_info[k][0]; cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
                        if opvis[k] and any(r[0] <= cx <= r[2] and r[1] <= cy <= r[3] for r in self.remove):
                            opvis[k] = False; self.removed.append(tuple(round(v, 1) for v in b))
                partial = vis and not text_force and not all(opvis.values())
                for k, t in enumerate(text_buf):
                    name = opname(t)
                    if k in opvis:
                        if not opvis[k]:
                            self.dropped += 1
                            if partial and name == '"':
                                self.out.append(CSI([t.operands[0]], Operator('Tw'))); self.out.append(CSI([t.operands[1]], Operator('Tc')))
                            continue
                        if partial:
                            self.out.append(CSI([round(v, 6) for v in text_info[k][1]], Operator('Tm')))
                            if name in ("'", '"'):
                                if name == '"':
                                    self.out.append(CSI([t.operands[0]], Operator('Tw'))); self.out.append(CSI([t.operands[1]], Operator('Tc')))
                                self.out.append(CSI([t.operands[-1]], Operator('Tj'))); continue
                        self.out.append(t); continue
                    if partial and name in ('Td', 'Tm', 'T*'): continue
                    if partial and name == 'TD':
                        self.out.append(CSI([-num(t.operands[1])], Operator('TL'))); continue
                    self.out.append(t)
                intext = False; continue
            if op == 'Tf':
                gs['font'] = self.font(res, operands[0]); gs['fs'] = num(operands[1])
                operands = [self.rename(res, '/Font', operands[0]), operands[1]]
            elif op == 'Tc': gs['tc'] = num(operands[0])
            elif op == 'Tw': gs['tw'] = num(operands[0])
            elif op == 'Tz': gs['th'] = num(operands[0]) / 100
            elif op == 'TL': gs['tl'] = num(operands[0])
            elif op == 'Ts': gs['ts'] = num(operands[0])
            elif op == 'Tr':
                gs['tr'] = int(operands[0])
                if gs['tr'] >= 4: text_force = True
            elif op == 'Td':
                tlm = mul([1, 0, 0, 1, num(operands[0]), num(operands[1])], tlm); tm = list(tlm)
            elif op == 'TD':
                gs['tl'] = -num(operands[1]); tlm = mul([1, 0, 0, 1, num(operands[0]), num(operands[1])], tlm); tm = list(tlm)
            elif op == 'Tm':
                tlm = [num(v) for v in operands]; tm = list(tlm)
            elif op == 'T*':
                tlm = mul([1, 0, 0, 1, 0, -gs['tl']], tlm); tm = list(tlm)
            elif op in SHOW:
                if op in ("'", '"'):
                    if op == '"': gs['tw'] = num(operands[0]); gs['tc'] = num(operands[1])
                    tlm = mul([1, 0, 0, 1, 0, -gs['tl']], tlm); tm = list(tlm)
                f = gs['font']; fs = gs['fs']; th = gs['th']
                items = operands[0] if op == 'TJ' else [operands[-1]]
                x = 0.0
                for it in items:
                    if isinstance(it, (pikepdf.String, bytes)):
                        for c in f.codes(it):
                            w = f.w.get(c, f.dw) / 1000
                            x += (w * fs + gs['tc'] + (gs['tw'] if (not f.two and c == 32) else 0)) * th
                    else:
                        x -= num(it) / 1000 * fs * th
                bb = f.bb
                r = (min(0, x) + bb[0] * fs * th - abs(fs), bb[1] * fs + gs['ts'], max(0, x) + bb[2] * fs * th + abs(fs), bb[3] * fs + gs['ts'])
                trm = mul(tm, gs['ctm'])
                rb = rect_t(trm, r)
                text_bbox = rb if text_bbox is None else (min(text_bbox[0], rb[0]), min(text_bbox[1], rb[1]), max(text_bbox[2], rb[2]), max(text_bbox[3], rb[3]))
                show_info = (rb, list(tm))
                tm = mul([1, 0, 0, 1, x, 0], tm)
            if intext:
                text_buf.append(CSI(operands, Operator(op)))
                text_info.append(show_info if op in SHOW else None)
            else:
                self.emit(operands, op)
        assert not stack, 'unbalanced q/Q'

PAINTS = {'S', 's', 'f', 'F', 'f*', 'B', 'B*', 'b', 'b*', 'sh', 'Do', 'Tj', 'TJ', "'", '"', 'EI'}
TSTATE = {'Tf', 'Tc', 'Tw', 'Tz', 'TL', 'Ts', 'Tr', 'rg', 'RG', 'g', 'G', 'k', 'K', 'cs', 'CS', 'sc', 'SC', 'scn', 'SCN', 'gs'}
def opname(t):
    return 'EI' if isinstance(t, ContentStreamInlineImage) else str(t.operator)
def prune(ins):
    """Drop q..Q blocks that paint nothing; BT..ET without text shows keep only their state operators."""
    out = []; marks = []       # marks: (start index in out, painted?)
    painted = False
    i = 0
    while i < len(ins):
        t = ins[i]; o = opname(t)
        if o == 'BT':
            j = i
            while opname(ins[j]) != 'ET': j += 1
            blk = ins[i:j+1]
            if any(opname(x) in PAINTS for x in blk):
                out += blk; painted = True
            else:
                out += [x for x in blk if opname(x) in TSTATE]
            i = j + 1; continue
        if o == 'q':
            marks.append((len(out), painted)); painted = False; out.append(t)
        elif o == 'Q':
            start, outer = marks.pop()
            if not painted: del out[start:]
            else: out.append(t)
            painted = painted or outer
        else:
            out.append(t)
            if o in PAINTS: painted = True
        i += 1
    return out

def main(src, dst, remove_top=(), remove_paths_top=(), remove_exact_top=()):
    """remove_top: rects in PyMuPDF coordinates (y from the top) whose text blocks are removed (replace text without layers);
    remove_paths_top: rects in the same coordinates; painted paths (fills, rules) lying wholly inside are removed"""
    pdf = pikepdf.open(src)
    page = pdf.pages[0]
    mb = [num(v) for v in page.obj.MediaBox]
    H = num(page.obj.MediaBox[3])
    fl = Flattener(pdf, [(r[0], H - r[3], r[2], H - r[1]) for r in remove_top], [(r[0], H - r[3], r[2], H - r[1]) for r in remove_paths_top],
                   [(r[0], H - r[3], r[2], H - r[1]) for r in remove_exact_top])
    fl.run(pikepdf.parse_content_stream(page.obj), page.obj.Resources, [1, 0, 0, 1, 0, 0], tuple(mb))
    n0 = len(fl.out); fl.out = prune(fl.out); print('pruned', n0, '->', len(fl.out))
    data = pikepdf.unparse_content_stream(fl.out)
    page.obj.Contents = pdf.make_stream(data)
    res = pikepdf.Dictionary()
    for k, d in fl.newres.items():
        if len(d): res[k] = d
    page.obj.Resources = res
    pdf.remove_unreferenced_resources()
    pdf.save(dst, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate,
             stream_decode_level=pikepdf.StreamDecodeLevel.generalized, recompress_flate=True)
    if remove_top: print('removed text blocks', len(fl.removed), fl.removed)
    if remove_paths_top or remove_exact_top: print('removed paths', len(fl.removed_paths), fl.removed_paths)
    print('ops processed', fl.count, 'emitted', len(fl.out), 'dropped units', fl.dropped)

if __name__ == '__main__':
    rm = [tuple(float(v) for v in a.split(',')) for a in sys.argv[3:]]
    main(sys.argv[1], sys.argv[2], rm)
