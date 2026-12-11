import sys, re, collections
sys.path.insert(0, '/tmp/claude-0/s/064349915380/scratchpad')
from msx import *

S = '/tmp/claude-0/s/064349915380/scratchpad/'


def validate(path, refs=()):
    x = open(path).read()
    errs = []
    import xml.dom.minidom as md
    md.parseString(x.encode('ascii', 'xmlcharrefreplace') if not x.isascii() else x)
    # 1. unique definitions
    defs = collections.Counter()
    cls = {}
    for m in re.finditer(r'<Item (ID|CiID)="(\d+)"(?: Class="(\w+)")?[^>]*?(/?)>', x):
        if m.group(4) != '/':
            defs[m.group(2)] += 1
            cls[m.group(2)] = m.group(3)
    dup = [k for k, v in defs.items() if v > 1]
    if dup: errs.append('duplicate defs %s' % dup[:10])
    # 2. references resolve
    refs_found = set(re.findall(r'<Item (?:ID|CiID)="(\d+)"[^>]*/>', x))
    for a in ('Connect1', 'Connect2', 'Node', 'NodeText', 'CiComponent', 'Component', 'Model', 'Scope', 'Circuit', 'SymCompID'):
        refs_found |= set(re.findall(r'\b%s="(\d+)"' % a, x))
    missing = [r for r in refs_found if r not in defs]
    if missing: errs.append('unresolved refs %s' % missing[:20])
    # 3. symbols: pins and geometry
    conn_pos, conn_owner = {}, {}
    for m in re.finditer(r'<Item ID="(\d+)" Class="(CIIT\w*SymbolComp)">', x):
        if m.group(2) == 'CIITPinSymbolComp':
            continue
        sb = item(x, 'ID', m.group(1))
        ci = attr(first_tag(sb), 'CiComponent')
        comp = item(x, 'CiID', ci)
        name = html_un(attr(first_tag(comp), 'LocalName'))
        if attr(first_tag(comp), 'SymCompID') != m.group(1) and name != 'U2':
            errs.append('SymCompID mismatch %s' % name)
        for pn, cid, p in pins_of_symbol(sb):
            conn_pos[cid] = p
            conn_owner[cid] = (name, ci, pn)
    # connector connect lists
    def cl(oid):
        b = item(x, 'ID', oid)
        m = re.search(r'<ConnectList>(.*?)</ConnectList>', b, re.S)
        return re.findall(r'ID="(\d+)"', m.group(1)) if m else []
    # endpoints & junctions
    pcs = {}
    for m in re.finditer(r'<Item ID="(\d+)" Class="CODPinComp">\s*<CODPinComp\b[^>]*>', x):
        t = m.group(0)
        pcs[m.group(1)] = (attr(t, 'Mobility'), (float(attr(t, 'CenterX')), float(attr(t, 'CenterY'))))
    for eid, (mob, c) in pcs.items():
        lst = cl(eid)
        for t in lst:
            if eid not in cl(t):
                errs.append('asym link %s->%s' % (eid, t))
            if mob == '1':
                tp = conn_pos.get(t) or pcs.get(t, (None, None))[1]
                if tp is None or (round(tp[0], 2), round(tp[1], 2)) != (round(c[0], 2), round(c[1], 2)):
                    errs.append('endpoint %s at %s but target %s at %s' % (eid, c, t, tp))
    for cid in conn_pos:
        for e in cl(cid):
            if cid not in cl(e):
                errs.append('asym connector %s' % cid)
    # wires
    wires = []
    for m in re.finditer(r'<CIITLinkComp\b[^>]*>\s*<Points>(.*?)</Points>', x, re.S):
        t = m.group(0)
        pts = [(float(a), float(b)) for a, b in re.findall(r'X="(-?[\d.]+)" Y="(-?[\d.]+)"', m.group(1))]
        c1, c2 = attr(t, 'Connect1'), attr(t, 'Connect2')
        if pcs[c1][1] != pts[0] or pcs[c2][1] != pts[-1]:
            errs.append('wire ends mismatch %s %s' % (c1, pts))
        for a, b in zip(pts, pts[1:]):
            if a[0] != b[0] and a[1] != b[1]:
                errs.append('diagonal segment %s' % pts)
        wires.append((c1, c2, attr(t, 'Node'), attr(t, 'NodeText')))
    # 4. drawing connectivity -> pin groups (union-find)
    parent = {}
    def f(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    def u(a, b): parent[f(a)] = f(b)
    for c1, c2, node, nt in wires:
        u(c1, c2)
        for e in (c1, c2):
            for t in cl(e):
                u(e, t)
    groups = collections.defaultdict(set)
    wire_nodes = collections.defaultdict(set)
    for cid, owner in conn_owner.items():
        if cid in parent:
            groups[f(cid)].add(owner)
    for c1, c2, node, nt in wires:
        wire_nodes[f(c1)].add(node)
    # circuit nodes
    port_info = {}
    for m in re.finditer(r'<Item CiID="(\d+)" Class="CiPort">\s*<CiPort\b[^>]*>', x):
        t = m.group(0)
        port_info[m.group(1)] = (attr(t, 'Component'), html_un(attr(t, 'LocalName')))
    node_ports = {}
    for m in re.finditer(r'<Item CiID="(\d+)" Class="CiNode">', x):
        b = item(x, 'CiID', m.group(1))
        pm = re.search(r'<Ports>(.*?)</Ports>', b, re.S)
        node_ports[m.group(1)] = set(port_info[p] for p in re.findall(r'CiID="(\d+)"', pm.group(1))) if pm else set()
        for p in re.findall(r'CiID="(\d+)"', pm.group(1)) if pm else []:
            pb = item(x, 'CiID', p)
            if m.group(1) not in pb:
                errs.append('port %s does not list node %s' % (p, m.group(1)))
    for g, owners in groups.items():
        nodes = wire_nodes[g]
        if len(nodes) != 1:
            errs.append('wire group with nodes %s' % nodes); continue
        node = nodes.pop()
        want = set((ci, pn) for _, ci, pn in owners)
        if node_ports.get(node) != want:
            errs.append('node %s ports %s != drawing %s' % (node, node_ports.get(node), want))
    # circuit lists
    ci = re.search(r'<Item CiID="(\d+)" Class="CiCircuit">', x).group(1)
    cb = item(x, 'CiID', ci)
    for lst, kind in (('Components', 'CiComponent'), ('Nodes', 'CiNode'), ('Models', 'CiModel')):
        listed = set(re.findall(r'CiID="(\d+)"', re.search(r'<%s>(.*?)</%s>' % (lst, lst), cb, re.S).group(1)))
        actual = set(re.findall(r'<Item CiID="(\d+)" Class="%s">' % kind, x))
        if listed != actual:
            errs.append('%s list mismatch +%s -%s' % (lst, actual - listed, listed - actual))
    # net labels cover all wire guids
    labels = set(re.findall(r'<CSchDesignNetLabel [^>]*ID="(\{[^}]*\})"', x))
    for g in re.findall(r'NetModifier="&amp;ASCNI_EWB_NET_(?:AUTONAMED|GLOBAL)">\s*<Item Value="[^"]*" Guid="(\{[^}]*\})"', x):
        if g not in labels:
            errs.append('guid without netlabel %s' % g)
    # GUIDs leaked from references
    for r in refs:
        rg = set(re.findall(r'\{[0-9A-F-]{36}\}', open(r).read()))
        leak = rg & set(re.findall(r'\{[0-9A-F-]{36}\}', x))
        if leak: errs.append('leaked guids from %s: %s' % (r, list(leak)[:5]))
    # refdes / pins summary
    comps = re.findall(r'<CiComponent Class="CiComponent" LocalName="&amp;ASC([^"]*)"', x)
    guids = re.findall(r'<CiComponent Class="CiComponent" LocalName="[^"]*"[^>]*InstanceID="(\{[^}]*\})"', x)
    for g in guids:
        if 'CiCompGUID="&amp;ASC%s"' % g not in x: errs.append('no RefDesGUIDsForSave for %s' % g)
        if 'GUID="%s" PinName' % g not in x: errs.append('no ComponentPins for %s' % g)
    return errs, comps


if __name__ == '__main__':
    for p in sys.argv[1:]:
        e, comps = validate(p, [S + 'ref/psu1.xml', S + 'ref/b6.xml'])
        print('==', p.split('/')[-1], 'components:', len(comps), sorted(comps))
        print('   ERRORS:' if e else '   OK', *e[:30], sep='\n   ')


def check_portids(x):
    errs = []
    for m in re.finditer(r'<Item ID="(\d+)" Class="(CIIT(?!Pin)\w*SymbolComp)">', x):
        sb = item(x, 'ID', m.group(1)); ci = attr(first_tag(sb), 'CiComponent')
        cb = item(x, 'CiID', ci); name = html_un(attr(first_tag(cb), 'LocalName'))
        mine = {}
        for pid in re.findall(r'<Item CiID="(\d+)"/>', re.search(r'<Ports>(.*?)</Ports>', cb, re.S).group(1)):
            mine[pid] = html_un(attr(first_tag(item(x, 'CiID', pid)), 'LocalName'))
        for pm in re.finditer(r'<CIITPinSymbolComp [^>]*PinName="([^"]*)"[^>]*PortID="(\d+)"', sb):
            if mine.get(pm.group(2)) != html_un(pm.group(1)):
                errs.append('PortID wrong %s.%s -> %s' % (name, html_un(pm.group(1)), pm.group(2)))
    return errs


if __name__ == '__main__':
    e = check_portids(open(sys.argv[1]).read())
    print('   PortID check:', 'OK' if not e else e[:10])
