import sys, re
sys.path.insert(0, '/tmp/claude-0/s/064349915380/scratchpad')
from build_lib import *

S = '/tmp/claude-0/s/064349915380/scratchpad/'
BASE = open(S + 'work/new.xml', newline='').read()
PSU = open(S + 'ref/psu1.xml').read()
B6 = open(S + 'ref/b6.xml').read()

NODE1, NODE2, NODE3 = '423545184', '423545904', '130549056'
VCC_NODE_T, GND_NODE_T = '423544176', '437027928'
J_NODE1, J_NODE2, J_NODE3 = '436178512', '476198736', '427243000'


def delta_for(D, c, pin, target):
    p = D.pins(c)[pin][1]
    return (target[0] - p[0], target[1] - p[1])


def place(D, src, tag, name, newname, pin, target, sym_text=None):
    c = D.clone(src, name, newname, src_tag=tag, sym_text=sym_text)
    D.pending.remove(c)
    dl = delta_for(D, c, pin, target)
    c = D.clone(src, name, newname, delta=dl, src_tag=tag, sym_text=sym_text)
    return c


def set_val(c, pairs):
    for old, new in pairs:
        n1 = c.cblk.count(old)
        c.cblk = c.cblk.replace(old, new)
        n2 = c.sblk.count(old)
        c.sblk = c.sblk.replace(old, new)
        assert n1 + n2 > 0, old


def res_val(c, old, new):
    set_val(c, [('&amp;ASC%s"' % old, '&amp;ASC%s"' % new), ('&amp;UNI%s_uc103a9' % old, '&amp;UNI%s_uc103a9' % new)])


# ---------------- module B: multimeter across the bridge ----------------
def mod_xmm(D):
    xmm = place(D, PSU, 'psu1', 'XMM1', 'XMM1', '1', (-54, 306))
    n1, n2 = D.existing_net(NODE1, '1'), D.existing_net(NODE2, '2')
    D.wire([(-36, 306), (-36, 324), (9, 324), (9, 270), (90, 270)], ('pin', xmm, '2'), ('junc', J_NODE2), n2)
    D.wire([(-54, 306), (-54, 342), (-72, 342), (-72, 234), (180, 234)], ('pin', xmm, '1'), ('junc', J_NODE1), n1)
    D.commit(xmm, 'XMM1', None, 'XMM', 1)


# ---------------- module C: swap R1 / R2 (night -> LED on) ----------------
def mod_swap(D):
    x = D.x
    R1C = {'1': '427699400', '2': '427700984'}
    R2C = {'1': '427698520', '2': '427698696'}
    R1S, R2S = '470506800', '470510040'

    def move_sym(x, sid, dy):
        s, e = item_span(x, 'ID', sid)
        b = x[s:e]
        t = first_tag(b)
        y = float(attr(t, 'Transformer-M21'))
        b = set_attr_first(b, 'CIITSymbolComp', 'Transformer-M21', fmt(y + dy))
        return x[:s] + b + x[e:]

    def set_cl(x, oid, refs):
        s, e = item_span(x, 'ID', oid)
        b = x[s:e]
        b = re.sub(r'<ConnectList>.*?</ConnectList>', '<ConnectList>\n' + ''.join('<Item ID="%s" Class="CODPinComp"/>\n' % r for r in refs) + '</ConnectList>', b, flags=re.S)
        return x[:s] + b + x[e:]

    def set_ep(x, eid, conn, pos):
        s, e = item_span(x, 'ID', eid)
        b = x[s:e]
        b = re.sub(r'CenterX="[^"]*" CenterY="[^"]*"', 'CenterX="%s" CenterY="%s"' % pos, b, count=1)
        b = re.sub(r'<ConnectList>.*?</ConnectList>', '<ConnectList>\n<Item ID="%s" Class="CIITPinConnectorComp"/>\n</ConnectList>' % conn, b, flags=re.S)
        return x[:s] + b + x[e:]

    def set_pts(x, link_connect1, pts):
        m = re.search(r'<CIITLinkComp\b[^>]*Connect1="%s"[^>]*>\s*<Points>.*?</Points>' % link_connect1, x, re.S)
        new = re.sub(r'<Points>.*?</Points>', '<Points>\n' + ''.join('<Item X="%d" Y="%d"/>\n' % p for p in pts) + '</Points>', m.group(0), flags=re.S)
        return x[:m.start()] + new + x[m.end():]

    x = move_sym(x, R1S, 135)    # R1 pins -> (90,297)/(90,342)
    x = move_sym(x, R2S, -117)   # R2 pins -> (90,162)/(90,225)
    # wire endpoints
    x = set_ep(x, '476197328', R2C['1'], ('90', '162'))       # VCC wire -> R2.1
    x = set_ep(x, '130656568', R2C['2'], ('90', '225'))       # node2 wire -> R2.2
    x = set_pts(x, '130656568', [(90, 225), (90, 270)])
    x = set_ep(x, '130658504', R1C['1'], ('90', '297'))       # node2 -> R1.1
    x = set_pts(x, '130658152', [(90, 270), (90, 297)])
    x = set_ep(x, '427244584', R1C['2'], ('90', '342'))       # GND wire -> R1.2
    x = set_cl(x, R2C['1'], ['476197328'])
    x = set_cl(x, R2C['2'], ['130656568'])
    x = set_cl(x, R1C['1'], ['130658504'])
    x = set_cl(x, R1C['2'], ['427244584'])
    # circuit ports
    r1 = item(x, 'CiID', '131333152'); r2 = item(x, 'CiID', '436647432')
    P = {}
    for comp, blk in (('R1', r1), ('R2', r2)):
        for pid in re.findall(r'<Item CiID="(\d+)"/>', re.search(r'<Ports>(.*?)</Ports>', blk, re.S).group(1)):
            P[(comp, html_un(attr(first_tag(item(x, 'CiID', pid)), 'LocalName')))] = pid
    newnode = {('R2', '1'): '437027280', ('R2', '2'): NODE2, ('R1', '1'): NODE2, ('R1', '2'): GND_NODE_T}
    for k, node in newnode.items():
        s, e = item_span(x, 'CiID', P[k])
        b = re.sub(r'<Nodes>.*?</Nodes>', '<Nodes>\n<Item CiID="%s"/>\n</Nodes>' % node, x[s:e], flags=re.S)
        x = x[:s] + b + x[e:]
    for node in ('437027280', NODE2, GND_NODE_T):
        s, e = item_span(x, 'CiID', node)
        b = x[s:e]
        ports = re.findall(r'<Item CiID="(\d+)"/>', re.search(r'<Ports>(.*?)</Ports>', b, re.S).group(1))
        ports = [p for p in ports if p not in P.values()] + [P[k] for k, n in newnode.items() if n == node]
        b = re.sub(r'<Ports>.*?</Ports>', '<Ports>\n' + ''.join('<Item CiID="%s"/>\n' % p for p in ports) + '</Ports>', b, flags=re.S)
        x = x[:s] + b + x[e:]
    # refdes pin lastnet (cosmetic)
    g1, g2 = '{3F6E57C5-2CB3-4D4E-BBB5-48CE10440659}', '{CC3D30FB-9C28-4B8F-A9CB-134106AA4571}'
    for g, pin, net in ((g1, '1', '&amp;ASC2'), (g1, '2', ''), (g2, '1', ''), (g2, '2', '&amp;ASC2')):
        x = re.sub(r'(GUID="%s" PinName="&amp;ASC%s" lastnet=")[^"]*"' % (re.escape(g), pin), lambda m: m.group(1) + net + '"', x)
    D.x = x


# ---------------- module D: PIR (switch) + delay + second comparator ----------------
def mod_delay(D):
    own = D.x
    S1 = place(D, B6, 'b6', 'S1', 'S1', '2', (126, 486))
    VCCs = place(D, own, 'own', 'VCC', 'VCC', 'VCC', (36, 468))
    GNDs = place(D, own, 'own', '0', '0', '1', (36, 540))
    D1 = place(D, PSU, 'psu1', 'D3', 'D1', 'A', (153, 486), sym_text='D1')
    C1 = place(D, PSU, 'psu1', 'C2', 'C1', '1', (153, 585), sym_text='C1')
    set_val(C1, [('&amp;ASC470u"', '&amp;ASC10u"'), ('&amp;UNI470_uc100b5F', '&amp;UNI10_uc100b5F')])
    GNDb = place(D, own, 'own', '0', '0', '1', (153, 657))
    R8 = place(D, own, 'own', 'R1', 'R8', '1', (189, 585), sym_text='R8'); res_val(R8, '50k', '1M')
    GNDc = place(D, own, 'own', '0', '0', '1', (189, 657))
    U3 = place(D, own, 'own', 'U2', 'U3', '1IN+', (306, 675), sym_text='U3A')
    VCCu = place(D, own, 'own', 'VCC', 'VCC', 'VCC', (342, 621))
    GNDu = place(D, own, 'own', '0', '0', '1', (342, 765))
    VCCd = place(D, own, 'own', 'VCC', 'VCC', 'VCC', (243, 621))
    R9 = place(D, own, 'own', 'R1', 'R9', '1', (243, 639), sym_text='R9'); res_val(R9, '50k', '10k')
    R10 = place(D, own, 'own', 'R1', 'R10', '1', (243, 738), sym_text='R10'); res_val(R10, '50k', '10k')
    GNDd = place(D, own, 'own', '0', '0', '1', (243, 810))
    J1, J2, J3 = D.new_junction((153, 558)), D.new_junction((189, 558)), D.new_junction((243, 711))
    n6, n7, n8 = D.new_net('6', NODE2), D.new_net('7', NODE2), D.new_net('8', NODE2)
    vS, vU, vD = (D.new_net('VCC', VCC_NODE_T) for _ in range(3))
    gS, gB, gC, gU, gD = (D.new_net('0', GND_NODE_T) for _ in range(5))
    n3 = D.existing_net(NODE3, '3')
    W = D.wire
    W([(36, 468), (36, 486), (63, 486)], ('pin', VCCs, 'VCC'), ('pin', S1, '3'), vS)
    W([(63, 513), (36, 513), (36, 540)], ('pin', S1, '1'), ('pin', GNDs, '1'), gS)
    W([(126, 486), (153, 486)], ('pin', S1, '2'), ('pin', D1, 'A'), n6)
    W([(153, 540), (153, 558)], ('pin', D1, 'K'), ('junc', J1), n7)
    W([(153, 558), (153, 585)], ('junc', J1), ('pin', C1, '1'), n7)
    W([(153, 630), (153, 657)], ('pin', C1, '2'), ('pin', GNDb, '1'), gB)
    W([(153, 558), (189, 558)], ('junc', J1), ('junc', J2), n7)
    W([(189, 558), (189, 585)], ('junc', J2), ('pin', R8, '1'), n7)
    W([(189, 630), (189, 657)], ('pin', R8, '2'), ('pin', GNDc, '1'), gC)
    W([(189, 558), (297, 558), (297, 675), (306, 675)], ('junc', J2), ('pin', U3, '1IN+'), n7)
    W([(342, 621), (342, 648)], ('pin', VCCu, 'VCC'), ('pin', U3, 'VS+'), vU)
    W([(342, 738), (342, 765)], ('pin', U3, 'VS-'), ('pin', GNDu, '1'), gU)
    W([(243, 621), (243, 639)], ('pin', VCCd, 'VCC'), ('pin', R9, '1'), vD)
    W([(243, 684), (243, 711)], ('pin', R9, '2'), ('junc', J3), n8)
    W([(243, 711), (306, 711)], ('junc', J3), ('pin', U3, '1IN-'), n8)
    W([(243, 711), (243, 738)], ('junc', J3), ('pin', R10, '1'), n8)
    W([(243, 783), (243, 810)], ('pin', R10, '2'), ('pin', GNDd, '1'), gD)
    W([(396, 693), (414, 693), (414, 306), (378, 306), (378, 252)], ('pin', U3, '1OUT'), ('junc', J_NODE3), n3)
    D.commit(S1, 'S1', None, 'S', 1)
    D1.src_refdes_key = 'D3'
    D.commit(D1, 'D1', None, 'D', 1)
    C1.src_refdes_key = 'C2'
    D.commit(C1, 'C1', None, 'C', 1)
    for r, n in ((R8, 8), (R9, 9), (R10, 10)):
        D.commit(r, 'R%d' % n, None, 'R', n)
    U3.src_refdes_key = 'U2A'
    D.commit(U3, 'U3', 'A', 'U', 3)
    for c in (VCCs, GNDs, GNDb, GNDc, VCCu, GNDu, VCCd, GNDd):
        D.commit(c)


def build(mods):
    D = Design(BASE, [PSU, B6])
    for m in mods:
        m(D)
    D.finish_nets()
    assert not D.pending, [c.name for c in D.pending]
    return D.x


if __name__ == '__main__':
    import subprocess
    outs = {
        'B_multimeter': [mod_xmm],
        'C_night_swap': [mod_swap],
        'D_pir_delay': [mod_delay],
        'F_final': [mod_xmm, mod_swap, mod_delay],
    }
    for name, mods in outs.items():
        x = build(mods)
        open(S + 'out/%s.xml' % name, 'w', newline='').write(x)
        print('built', name, len(x))
