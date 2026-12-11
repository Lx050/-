import re, sys
sys.path.insert(0, '/tmp/claude-0/s/064349915380/scratchpad')
from msx import *

PATH = r'C:\Users\Leruca\Desktop\l2-Design1.ms14'


def sym_item_of(x, cid):
    m = re.search(r'<Item ID="(\d+)" Class="(CIIT\w*SymbolComp)">\s*<\2\b[^>]*\bCiComponent="%s"' % cid, x)
    return m.group(1)


def comp_cid(x, name):
    return re.search(r'<Item CiID="(\d+)" Class="CiComponent">\s*<CiComponent Class="CiComponent" LocalName="&amp;ASC%s"' % re.escape(name), x).group(1)


class Comp:
    pass


class Design:
    def __init__(self, text, refs=()):
        self.x = text
        self.ids = IdAlloc(text, *refs)
        self.circuit = re.search(r'<Item CiID="(\d+)" Class="CiCircuit">', text).group(1)
        self.model_map = {}  # (srcdoc id, src model id) -> our model id
        self.new_nets = []
        self.stubs = []
        self.pending = []

    # ---------- generic insertion ----------
    def insert_before(self, anchor, s, nth=0):
        idx = -1
        for _ in range(nth + 1):
            idx = self.x.index(anchor, idx + 1)
        self.x = self.x[:idx] + s + self.x[idx:]

    def main_objects_end(self):
        i = self.x.index('<ReferencedComponents>\n')
        j = self.x.rindex('</Objects>\n', 0, i)
        assert j + len('</Objects>\n') == i
        return j

    def add_objects(self, s):
        j = self.main_objects_end()
        self.x = self.x[:j] + s + self.x[j:]

    def add_refcomps(self, s):
        self.insert_before('</ReferencedComponents>\n</CODComposite>\n</Components>', s)

    def add_circuit_items(self, s):
        self.insert_before('<Item CiID="%s" Class="CiCircuit">' % self.circuit, s)

    def circuit_list_add(self, lst, cid):
        ci_s, ci_e = item_span(self.x, 'CiID', self.circuit)
        blk = self.x[ci_s:ci_e]
        if lst == 'Components':
            blk = blk.replace('</Components>\n</CiCircuit>', '<Item CiID="%s"/>\n</Components>\n</CiCircuit>' % cid)
        else:
            if '<%s/>' % lst in blk:
                blk = blk.replace('<%s/>' % lst, '<%s>\n<Item CiID="%s"/>\n</%s>' % (lst, cid, lst), 1)
            else:
                blk = blk.replace('</%s>' % lst, '<Item CiID="%s"/>\n</%s>' % (cid, lst), 1)
        self.x = self.x[:ci_s] + blk + self.x[ci_e:]

    # ---------- component cloning ----------
    def clone(self, src, src_name, new_name, pos=None, delta=None, sym_text=None, src_tag='own'):
        """Clone component `src_name` from document text `src`. pos: place pin-0 at this abs point."""
        cid = comp_cid(src, src_name)
        cblk = item(src, 'CiID', cid)
        sid = sym_item_of(src, cid)
        sblk = item(src, 'ID', sid)
        pids = re.findall(r'<Item CiID="(\d+)"/>', re.search(r'<Ports>(.*?)</Ports>', cblk, re.S).group(1))
        pblks = [item(src, 'CiID', p) for p in pids]
        mapping = {}
        for b in [sblk, cblk] + pblks:
            for d in defined_ids(b):
                mapping[d] = self.ids.new()
        mapping[attr(first_tag(cblk), 'Circuit')] = self.circuit
        model = attr(first_tag(cblk), 'Model')
        if model:
            if src is self.x or src_tag == 'own':
                pass
            else:
                key = (src_tag, model)
                if key not in self.model_map:
                    mblk = item(src, 'CiID', model)
                    nm = self.ids.new()
                    mblk = remap_ids(mblk, {model: nm, attr(first_tag(mblk), 'Scope'): self.circuit})
                    self.insert_before('</Elements>', mblk + '\n')
                    self.circuit_list_add('Models', nm)
                    self.model_map[key] = nm
                mapping[model] = self.model_map[key]
        sblk, cblk = remap_ids(sblk, mapping), remap_ids(cblk, mapping)
        pblks = [remap_ids(b, mapping) for b in pblks]
        # fresh GUIDs
        guid = new_guid()
        cblk = re.sub(r'InstanceID="\{[^}]*\}"', 'InstanceID="%s"' % guid, cblk, count=1)
        power_guids = []
        def ng(m):
            g = new_guid(); power_guids.append((g, m.group(1))); return 'Value="%s" Guid="%s"' % (m.group(1), g)
        sblk = re.sub(r'Value="([^"]*)" Guid="\{[^}]*\}"', ng, sblk)
        # disconnect pins
        sblk = re.sub(r'(<CIITPinConnectorComp\b[^>]*>\s*<ElectricalObject[^>]*>\s*<ModifierInfo/>\s*</ElectricalObject>\s*)<ConnectList>.*?</ConnectList>',
                      r'\1<ConnectList/>', sblk, flags=re.S)
        pblks = [re.sub(r'<Nodes>.*?</Nodes>', '<Nodes/>', b, flags=re.S) for b in pblks]
        # rename
        new_sid = mapping[sid]
        cblk = set_attr_first(cblk, 'CiComponent', 'LocalName', '&amp;ASC' + new_name)
        cblk = set_attr_first(cblk, 'CiComponent', 'SymCompID', new_sid)
        if sym_text is not None:
            sblk = re.sub(r'(<CIITSymTextCompName\b[^>]*\bOutput=")[^"]*"', lambda m: m.group(1) + '&amp;ASC' + sym_text + '"', sblk)
        # placement
        stag = first_tag(sblk)
        t = xf(stag)
        c = Comp()
        c.name, c.cid, c.guid, c.sid = new_name, mapping[cid], guid, new_sid
        c.power_guids = power_guids
        pins0 = pins_of_symbol(sblk)
        if pos is not None:
            p0 = pins0[0][2]
            delta = (pos[0] - p0[0], pos[1] - p0[1])
        if delta and stag.startswith('<CIITAnimationSymbolComp'):
            sblk = shift_animation_symbol(sblk, delta)
        elif delta:
            sblk = set_attr_first(sblk, stag[1:stag.index(' ')], 'Transformer-M20', fmt(t[4] + delta[0]))
            sblk = set_attr_first(sblk, stag[1:stag.index(' ')], 'Transformer-M21', fmt(t[5] + delta[1]))
        c.sblk, c.cblk, c.pblks = sblk, cblk, pblks
        c.ports = {}
        for b in pblks:
            c.ports[html_un(attr(first_tag(b), 'LocalName'))] = re.match(r'<Item CiID="(\d+)"', b).group(1)
        c.src, c.src_name = src, src_name
        c._pinnets = []
        c.src_refdes_key = src_name
        self.pending.append(c)
        return c

    def pins(self, c):
        """{pinname: (connector id, pos)} for top-level pins (first occurrence)."""
        out = {}
        for n, cid, p in pins_of_symbol(c.sblk if hasattr(c, 'sblk') else c):
            out.setdefault(n, (cid, p))
        return out

    def commit(self, c, refdes=None, section=None, prefix=None, number=None):
        """Insert the cloned component blocks into the document."""
        self.pending.remove(c)
        self.add_objects(c.sblk + '\n')
        self.add_circuit_items(c.cblk + '\n' + ''.join(b + '\n' for b in c.pblks))
        self.circuit_list_add('Components', c.cid)
        for g, val in c.power_guids:
            mod = '2' if 'VCC' in val else '1'
            self.add_netlabel(g, html_un(val), modifier=mod, overrule=html_un(val))
        # refdes manager
        pins = c._pinnets
        s = ''.join('<CSCH_CAPVirtualComponentPin Class="CSCH_CAPVirtualComponentPin" GUID="%s" PinName="&amp;ASC%s" lastnet="%s"/>\n'
                    % (c.guid, pn, '' if net in ('VCC', '0', '') else '&amp;ASC' + net) for pn, net in pins)
        self.insert_before('</Items>\n</Item>\n</ComponentPins>', s)
        tmpl = re.search(r'<Item TreeInstancePath="[^"]*" TreeInstanceGuidPath="[^"]*" CiCompGUID="[^"]*" InstanceGUID="[^"]*"[^>]*/>', self.x).group(0)
        tmpl = re.sub(r'CiCompGUID="[^"]*"', 'CiCompGUID="&amp;ASC%s"' % c.guid, tmpl)
        tmpl = re.sub(r'InstanceGUID="[^"]*"', 'InstanceGUID="%s"' % new_guid(), tmpl)
        self.insert_before('</RefDesGUIDsForSave>', tmpl + '\n')
        if refdes:
            self.add_refdes_info(c, refdes, section, prefix, number)

    def add_refdes_info(self, c, refdes, section, prefix, number):
        key = c.src_refdes_key
        m = re.search(r'<CIRToInfoMapItem CIRKey="&amp;ASC%s">.*?</CIRToInfoMapItem>' % re.escape(key), c.src, re.S)
        blk = m.group(0)
        cir = refdes + (section or '')
        blk = blk.replace('CIRKey="&amp;ASC%s"' % key, 'CIRKey="&amp;ASC%s"' % cir, 1)
        blk = re.sub(r'IRNumber="-?\d+"', 'IRNumber="%d"' % number, blk, count=1)
        blk = re.sub(r'IRPrefix="[^"]*"', 'IRPrefix="&amp;ASC%s"' % prefix, blk, count=1)
        rd = '!0!0!0%s!0%s!01!0l2-Design1!0' % (refdes, PATH)
        size = len(rd.replace('!0', '\0')) + 2
        blk = re.sub(r'RefDesStrSize="\d+"', 'RefDesStrSize="%d"' % size, blk, count=1)
        blk = re.sub(r'RefDes="[^"]*"', lambda mm: 'RefDes="&amp;ASC%s"' % rd, blk, count=1)
        blk = re.sub(r'(<RefDesInfoData\b[^>]*\bNumber=")\d+"', r'\g<1>%d"' % number, blk, count=1)
        self.insert_before('</CIRToInfoMap>', blk + '\n')
        # prefix usage
        pm = re.search(r'<RefDesPrefixUsage RefDes="&amp;ASC%s" Class="CIITRefDesPrefixUsage"[^>]*>.*?</MultisectionUsage>\n</RefDesPrefixUsage>\n' % re.escape(prefix), self.x, re.S)
        if pm:
            b = pm.group(0)
            b2 = b.replace('</RefDesPrefixUsage>\n<MultisectionUsage', '<NumbersUsedVTwo NumberUsed="%d"/>\n</RefDesPrefixUsage>\n<MultisectionUsage' % (number + 1), 1)
            if section:
                ms = '<MultisectionItem NumberOfMultisection="%d">\n<SectionUsage>\n<SectionUsageItem SectionUsed="1"/>\n</SectionUsage>\n</MultisectionItem>\n' % (number + 1)
                b2 = b2.replace('</MultisectionUsage>', ms + '</MultisectionUsage>') if '<MultisectionUsage>' in b2 else b2.replace('<MultisectionUsage/>', '<MultisectionUsage>\n' + ms + '</MultisectionUsage>')
            self.x = self.x.replace(b, b2, 1)
        else:
            b = ('<RefDesPrefixUsage RefDes="&amp;ASC{p}" Class="CIITRefDesPrefixUsage" Prefix="&amp;ASC{p}" NextNumber="1">\n'
                 '<RefDesPrefixUsage>\n<NumbersUsedVTwo NumberUsed="{n}"/>\n</RefDesPrefixUsage>\n<MultisectionUsage/>\n</RefDesPrefixUsage>\n').format(p=prefix, n=number + 1)
            self.insert_before('</RefDesPrefixUsageMap>', b)

    # ---------- nets ----------
    def add_netlabel(self, guid, netname, modifier='256', overrule=''):
        ov = '&amp;ASC' + overrule if overrule else ''
        s = ('<CSchDesignNetLabel Class="CSchDesignNetLabel" Modifier="%s" Value="" ID="%s" Priority="0" '
             'LastOverruleName="%s" LastNetName="&amp;ASC%s" LastLocalName="%s"/>\n') % (modifier, guid, ov, netname, ov)
        self.insert_before('</Items>\n</Item>\n</NetLabels>', s)

    def new_net(self, name, template_node):
        """Create a CiNode (cloned from template node id) plus node text. Returns net dict."""
        nb = item(self.x, 'CiID', template_node)
        nid = self.ids.new()
        nb = remap_ids(nb, {template_node: nid})
        nb = set_attr_first(nb, 'CiNode', 'LocalName', '&amp;ASC' + name)
        nb = re.sub(r'<Ports>.*?</Ports>', '<Ports/>', nb, flags=re.S)
        net = {'name': name, 'node': nid, 'nodetext': self.ids.new(), 'links': [], 'textpos': None, 'new': True,
               'nblk': nb}
        self.new_nets.append(net)
        h = self.x[self.x.index('<CNetPropertyHandler'):]
        h = h[:h.index('</CNetPropertyHandler>')]
        if name not in ('VCC', '0') and '<Element Key="&amp;ASC%s">' % name not in h:
            blob = new_guid().strip('{}').replace('-', '')
            s = ('<Element Key="&amp;ASC%s">\n<CDataElement Class="CDataElement" Type="6" Data="0">\n<CDataElementMap Class="CDataElementMap">\n'
                 '<MapData>\n<Element Key="&amp;ASCNI_EWB_NET_GUID">\n<CDataElement Class="CDataElement" Type="7" Data="16" BlobData="%s"/>\n'
                 '</Element>\n</MapData>\n</CDataElementMap>\n</CDataElement>\n</Element>\n') % (name, blob)
            self.insert_before('</MapData>\n</CDataElementMap>\n</CNetPropertyHandler>', s)
        return net

    def existing_net(self, node_id, name):
        nt = None
        for m in re.finditer(r'<CIITLinkComp\b[^>]*\bNode="%s"[^>]*>' % node_id, self.x):
            nt = attr(m.group(0), 'NodeText')
        return {'name': name, 'node': node_id, 'nodetext': nt, 'links': [], 'new': False}

    def net_add_port(self, net, port_id):
        if net.get('new'):
            nb = net['nblk']
            nb = nb.replace('<Ports/>', '<Ports>\n</Ports>', 1)
            net['nblk'] = nb.replace('</Ports>', '<Item CiID="%s"/>\n</Ports>' % port_id, 1)
        else:
            s, e = item_span(self.x, 'CiID', net['node'])
            nb = self.x[s:e]
            nb = nb.replace('</Ports>', '<Item CiID="%s"/>\n</Ports>' % port_id, 1)
            self.x = self.x[:s] + nb + self.x[e:]

    def port_set_node(self, c, pname, node_id):
        for i, b in enumerate(c.pblks):
            if html_un(attr(first_tag(b), 'LocalName')) == pname:
                c.pblks[i] = b.replace('<Nodes/>', '<Nodes>\n<Item CiID="%s"/>\n</Nodes>' % node_id, 1)
                return c.ports[pname]
        raise KeyError(pname)

    def new_junction(self, pos):
        jid = self.ids.new()
        tmpl = item(self.x, 'ID', '476198736')
        tmpl = remap_ids(tmpl, {'476198736': jid})
        tmpl = re.sub(r'CenterX="[^"]*" CenterY="[^"]*"', 'CenterX="%s" CenterY="%s"' % (fmt(pos[0]), fmt(pos[1])), tmpl, count=1)
        tmpl = re.sub(r'<ConnectList>.*?</ConnectList>', '<ConnectList/>', tmpl, flags=re.S)
        self.add_objects(tmpl + '\n')
        self.stubs.append((jid, 'CODPinComp'))
        return jid

    def _connect_list_add(self, owner_id, new_ref, cls):
        """Append a reference to the ConnectList of object owner_id (in doc or in pending comps)."""
        for c in self.pending:
            s, e = None, None
            try:
                s, e = item_span(c.sblk, 'ID', owner_id)
            except KeyError:
                continue
            c.sblk = c.sblk[:s] + _cl_add(c.sblk[s:e], new_ref, cls) + c.sblk[e:]
            return
        s, e = item_span(self.x, 'ID', owner_id)
        self.x = self.x[:s] + _cl_add(self.x[s:e], new_ref, cls) + self.x[e:]


    def wire(self, pts, a, b, net):
        """a,b: ('pin', comp_or_None, pinname/connector) or ('junc', junction_id). pts: list of (x,y)."""
        eps = []
        for end, p in ((a, pts[0]), (b, pts[-1])):
            eid = self.ids.new()
            if end[0] == 'pin':
                comp, pname = end[1], end[2]
                target, tcls = self.pins(comp)[pname][0], 'CIITPinConnectorComp'
                assert self.pins(comp)[pname][1] == (float(p[0]), float(p[1])), (comp.name, pname, self.pins(comp)[pname][1], p)
                port = self.port_set_node(comp, pname, net['node'])
                self.net_add_port(net, port)
                comp._pinnets.append((pname, net['name']))
                self.stubs.append((target, tcls))
            elif end[0] == 'xpin':
                target, tcls = end[1], 'CIITPinConnectorComp'
            else:
                target, tcls = end[1], 'CODPinComp'
            ep = ('<Item ID="{id}" Class="CODPinComp">\n<CODPinComp Class="CODPinComp" instID="0" Stretchable="1" Moveable="1" '
                  'LabelSelectable="1" Selectable="1" LockedPenColor="0" LockedBrushColor="0" Layer="511" Text="" Internal="0" '
                  'CenterX="{x}" CenterY="{y}" Mobility="1" Pen-Style="5" Pen-Width="1" Pen-Color="0" Hidden="0">\n'
                  '<ElectricalObject HiddenName="0">\n<ModifierInfo/>\n</ElectricalObject>\n'
                  '<ConnectList>\n<Item ID="{t}" Class="{tc}"/>\n</ConnectList>\n</CODPinComp>\n</Item>\n').format(
                id=eid, x=fmt(p[0]), y=fmt(p[1]), t=target, tc=tcls)
            self.add_refcomps(ep)
            self._connect_list_add(target, eid, 'CODPinComp')
            eps.append(eid)
        lid = self.ids.new()
        g = new_guid()
        ptxt = ''.join('<Item X="%s" Y="%s"/>\n' % (fmt(x), fmt(y)) for x, y in pts)
        lk = ('<Item ID="{id}" Class="CIITLinkComp">\n<CIITLinkComp Class="CIITLinkComp" instID="0" Stretchable="1" Moveable="1" '
              'LabelSelectable="1" Selectable="1" LockedPenColor="0" LockedBrushColor="0" Layer="511" ArrowAtSource="0" ArrowAtTarget="0" '
              'LineHidden="0" PenColor="255" FgColor="0" BgColor="16777215" Pen-Style="0" Pen-Width="1" Pen-Color="255" Hidden="0" '
              'ShowWhenNetSet="0" Connect1="{a}" Connect2="{b}" IsElvisHiddenWireFlags="0" Node="{n}" NodeText="{nt}">\n'
              '<Points>\n{pts}</Points>\n<ElectricalObject HiddenName="0">\n<ModifierInfo>\n<Element NetModifier="&amp;ASCNI_EWB_NET_AUTONAMED">\n'
              '<Item Value="" Guid="{g}"/>\n</Element>\n</ModifierInfo>\n</ElectricalObject>\n</CIITLinkComp>\n</Item>\n').format(
            id=lid, a=eps[0], b=eps[1], n=net['node'], nt=net['nodetext'], pts=ptxt, g=g)
        self.add_objects(lk)
        self.add_netlabel(g, net['name'])
        net['links'].append(lid)
        if net.get('textpos') is None:
            net['textpos'] = (pts[0][0] + 3, pts[0][1] - 13)
        if not net.get('new'):
            s, e = item_span(self.x, 'ID', net['nodetext'])
            blk = self.x[s:e].replace('</Links>', '<Item ID="%s" Class="CIITLinkComp"/>\n</Links>' % lid, 1)
            self.x = self.x[:s] + blk + self.x[e:]
        return lid

    def finish_nets(self):
        self.add_refcomps(''.join('<Item ID="%s" Class="%s"/>\n' % st for st in self.stubs))
        for net in self.new_nets:
            self.add_circuit_items(net['nblk'] + '\n')
            self.circuit_list_add('Nodes', net['node'])
            if net['links']:
                tp = net['textpos']
                s = ('<Item ID="{id}" Class="CODNodeTextComp">\n<CODNodeTextComp Class="CODNodeTextComp" instID="0" Stretchable="0" '
                     'Moveable="1" LabelSelectable="1" Selectable="1" LockedPenColor="0" LockedBrushColor="0" Layer="511" Output="" '
                     'PenColor="255" FgColor="0" BgColor="16777215" Font-Height="-13" Font-Width="0" Font-Escapement="0" Font-Orientation="0" '
                     'Font-Weight="700" Font-Italic="0" Font-Underline="0" Font-StrikeOut="0" Font-CharSet="0" Font-OutPrecision="3" '
                     'Font-ClipPrecision="2" Font-Quality="1" Font-PitchAndFamily="34" Font-FaceName="&amp;ASCArial" Transformer-M00="1" '
                     'Transformer-M01="0" Transformer-M10="0" Transformer-M11="1" Transformer-M20="{x}" Transformer-M21="{y}" Hidden="0" '
                     'HorizontalAlign="0" VerticalAlign="0" KeepCurrentFont="0">\n<Links>\n{links}</Links>\n</CODNodeTextComp>\n</Item>\n').format(
                    id=net['nodetext'], x=fmt(tp[0]), y=fmt(tp[1]),
                    links=''.join('<Item ID="%s" Class="CIITLinkComp"/>\n' % l for l in net['links']))
                self.add_objects(s)


def _cl_add(blk, ref, cls):
    i = blk.index('<ConnectList')
    if blk.startswith('<ConnectList/>', i):
        return blk[:i] + '<ConnectList>\n<Item ID="%s" Class="%s"/>\n</ConnectList>' % (ref, cls) + blk[i + len('<ConnectList/>'):]
    j = blk.index('</ConnectList>', i)
    return blk[:j] + '<Item ID="%s" Class="%s"/>\n' % (ref, cls) + blk[j:]


def fmt(v):
    v = float(v)
    return str(int(v)) if v == int(v) else repr(v)


def shift_animation_symbol(sblk, delta):
    """Animation symbols keep absolute translations on every object outside pin symbols."""
    out, pos, stack, n = [], 0, [], 0
    for m in re.finditer(r'<(/?)([A-Za-z_][\w\-]*)((?:[^>"]|"[^"]*")*?)(/?)>', sblk):
        close, tag, attrs, selfc = m.groups()
        if close:
            if stack and stack[-1] == tag:
                stack.pop()
            continue
        t = m.group(0)
        if 'CIITPinSymbolComp' not in stack and 'Transformer-M20=' in t and tag != 'CIITAnimationSymbolComp':
            def sh(mm, d):
                v = mm.group(2)
                nv = float(v) + d
                txt = (str(int(nv)) + '.') if v.endswith('.') and nv == int(nv) else fmt(nv)
                return mm.group(1) + txt + '"'
            t2 = re.sub(r'(Transformer-M20=")([^"]*)"', lambda mm: sh(mm, delta[0]), t, count=1)
            t2 = re.sub(r'(Transformer-M21=")([^"]*)"', lambda mm: sh(mm, delta[1]), t2, count=1)
            out.append(sblk[pos:m.start()]); out.append(t2); pos = m.end(); n += 1
        if not selfc:
            stack.append(tag)
    out.append(sblk[pos:])
    assert n > 0
    return ''.join(out)
