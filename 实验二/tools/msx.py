"""Text-level tools for Multisim 14 XML (keeps every untouched byte identical)."""
import re, uuid

ITEM_TAG = re.compile(r'<Item\b((?:[^>"]|"[^"]*")*?)(/?)>|</Item>')


def item_span(text, key, val, start=0):
    """Span of the first <Item key="val" ...> ... </Item> that has a body."""
    pat = re.compile(r'<Item %s="%s"[^>]*?(?<!/)>' % (key, re.escape(str(val))))
    for m in pat.finditer(text, start):
        depth = 0
        for t in ITEM_TAG.finditer(text, m.start()):
            if t.group(0) == '</Item>':
                depth -= 1
                if depth == 0:
                    return m.start(), t.end()
            elif t.group(2) != '/':
                depth += 1
        raise ValueError('unbalanced')
    raise KeyError((key, val))


def item(text, key, val):
    s, e = item_span(text, key, val)
    return text[s:e]


def attr(block, name, default=None):
    m = re.search(r'\b%s="([^"]*)"' % re.escape(name), block)
    return m.group(1) if m else default


def set_attr_first(block, tag, name, value):
    """Set attribute `name` on the first <tag ...> in block."""
    m = re.search(r'<%s\b[^>]*>' % tag, block)
    t = m.group(0)
    t2, n = re.subn(r'(\s%s=")[^"]*(")' % re.escape(name), lambda mm: mm.group(1) + str(value) + mm.group(2), t, count=1)
    assert n == 1, (tag, name)
    return block[:m.start()] + t2 + block[m.end():]


def xf(block):
    """Affine transform (m00,m01,m10,m11,m20,m21) from a tag's attributes."""
    g = lambda k, d: float(attr(block, 'Transformer-' + k, d))
    return (g('M00', 1), g('M01', 0), g('M10', 0), g('M11', 1), g('M20', 0), g('M21', 0))


def apply(t, p):
    x, y = p
    return (x * t[0] + y * t[2] + t[4], x * t[1] + y * t[3] + t[5])


def first_tag(block):
    return re.search(r'<(?!Item\b)[A-Za-z]\w*\b[^>]*>', block).group(0)


def pins_of_symbol(symblock):
    """[(pinname, connectorID, (x,y) absolute)] for a CIITSymbolComp item block."""
    st = xf(first_tag(symblock))
    out = []
    for m in re.finditer(r'<Item ID="(\d+)" Class="CIITPinSymbolComp">', symblock):
        s, e = item_span(symblock, 'ID', m.group(1))
        pb = symblock[s:e]
        ptag = re.search(r'<CIITPinSymbolComp\b[^>]*>', pb).group(0)
        pt = xf(ptag)
        cm = re.search(r'<Item ID="(\d+)" Class="CIITPinConnectorComp">\s*<CIITPinConnectorComp\b[^>]*>', pb)
        ctag = cm.group(0)
        ct = xf(ctag)
        c = (float(attr(ctag, 'ptCenterX')), float(attr(ctag, 'ptCenterY')))
        p = apply(st, apply(pt, apply(ct, c)))
        out.append((html_un(attr(ptag, 'PinName')), cm.group(1), (round(p[0], 3), round(p[1], 3))))
    return out


def html_un(s):
    return s.replace('&amp;ASC', '').replace('&amp;', '&')


def new_guid():
    return '{%s}' % str(uuid.uuid4()).upper()


class IdAlloc:
    ATTRS = ('ID', 'CiID', 'Component', 'Model', 'SymCompID', 'CiComponent', 'Connect1', 'Connect2',
             'Node', 'NodeText', 'Circuit', 'Scope', 'PortID')

    def __init__(self, *texts):
        used = set()
        for t in texts:
            for a in self.ATTRS:
                used.update(int(v) for v in re.findall(r'\b%s="(\d+)"' % a, t))
        self.used = used
        self.next = 700000000

    def new(self):
        while self.next in self.used:
            self.next += 8
        v = self.next
        self.used.add(v)
        self.next += 8
        return str(v)


def remap_ids(block, mapping):
    """Replace numeric IDs in reference attributes according to mapping."""
    def rep(m):
        v = m.group(2)
        return m.group(1) + mapping.get(v, v) + '"'
    return re.sub(r'(\b(?:%s)=")(\d+)"' % '|'.join(IdAlloc.ATTRS), rep, block)


def defined_ids(block):
    """IDs of all items with a body defined in block (both ID= and CiID=)."""
    ids = []
    for m in re.finditer(r'<Item (?:ID|CiID)="(\d+)"[^>]*?(/?)>', block):
        if m.group(2) != '/':
            ids.append(m.group(1))
    return ids


def bbox_of_symbol(symblock):
    """Absolute bounding box of a symbol's border rect(s)."""
    st = xf(first_tag(symblock))
    xs, ys = [], []
    for m in re.finditer(r'<CIITSymbolBorderRect\b[^>]*>', symblock):
        t = m.group(0); ct = xf(t)
        for px, py in ((attr(t, 'pt0X'), attr(t, 'pt0Y')), (attr(t, 'pt1X'), attr(t, 'pt1Y'))):
            p = apply(st, apply(ct, (float(px), float(py))))
            xs.append(p[0]); ys.append(p[1])
        break
    return (min(xs), min(ys), max(xs), max(ys))
