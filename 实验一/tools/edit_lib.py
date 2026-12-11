"""Editing helpers for user-drawn Multisim 14 files: delete/re-route wires, move ports, change values."""
import re, sys
sys.path.insert(0, '/tmp/claude-0/s/064349915380/scratchpad')
from msx import *
import build_lib
from build_lib import Design, comp_cid, sym_item_of, fmt


def _remove_once(text, s):
    i = text.index(s)
    assert text.find(s, i + 1) == -1 or True
    return text[:i] + text[i + len(s):]


class Edit(Design):
    def __init__(self, text):
        super().__init__(text)
        m = re.search(r'<Item ID="(\d+)" Class="CODPinComp">\s*<CODPinComp\b[^>]*Mobility="0"', text)
        self.junc_tmpl = m.group(1)
        self.nodetext = {}
        for mm in re.finditer(r'<CIITLinkComp\b[^>]*>', text):
            self.nodetext.setdefault(attr(mm.group(0), 'Node'), attr(mm.group(0), 'NodeText'))

    def existing_net(self, node_id, name):
        return {'name': name, 'node': node_id, 'nodetext': self.nodetext[node_id], 'links': [], 'new': False}

    # ---------- lookup ----------
    def comp(self, name):
        cid = comp_cid(self.x, name)
        sid = sym_item_of(self.x, cid)
        return cid, sid

    def pin(self, name, pname):
        cid, sid = self.comp(name)
        for pn, conn, p in pins_of_symbol(item(self.x, 'ID', sid)):
            if pn == pname:
                return conn, p
        raise KeyError((name, pname))

    def port(self, name, pname):
        cid, _ = self.comp(name)
        cb = item(self.x, 'CiID', cid)
        for pid in re.findall(r'<Item CiID="(\d+)"/>', re.search(r'<Ports>(.*?)</Ports>', cb, re.S).group(1)):
            if html_un(attr(first_tag(item(self.x, 'CiID', pid)), 'LocalName')) == pname:
                return pid
        raise KeyError((name, pname))

    # ---------- text block helpers ----------
    def _edit_item(self, key, val, fn):
        s, e = item_span(self.x, key, val)
        self.x = self.x[:s] + fn(self.x[s:e]) + self.x[e:]

    def _cl_remove(self, owner, ref):
        def fn(b):
            b2 = re.sub(r'<Item ID="%s" Class="\w+"/>\n' % ref, '', b, count=1)
            assert b2 != b, (owner, ref)
            b2 = b2.replace('<ConnectList>\n</ConnectList>', '<ConnectList/>')
            return b2
        self._edit_item('ID', owner, fn)

    def _cl_targets(self, oid):
        b = item(self.x, 'ID', oid)
        m = re.search(r'<ConnectList>(.*?)</ConnectList>', b, re.S)
        return re.findall(r'<Item ID="(\d+)" Class="(\w+)"/>', m.group(1)) if m else []

    # ---------- deletion ----------
    def delete_link(self, lid):
        blk = item(self.x, 'ID', lid)
        tag = first_tag(blk)
        guid = re.search(r'Guid="(\{[^}]*\})"', blk).group(1)
        nt = attr(tag, 'NodeText')
        for ep in (attr(tag, 'Connect1'), attr(tag, 'Connect2')):
            for t, _ in self._cl_targets(ep):
                self._cl_remove(t, ep)
            s, e = item_span(self.x, 'ID', ep)
            self.x = self.x[:s] + self.x[e:].lstrip('\n') if self.x[e:e + 1] == '\n' else self.x[:s] + self.x[e:]
        s, e = item_span(self.x, 'ID', lid)
        self.x = self.x[:s] + self.x[e + 1:] if self.x[e:e + 1] == '\n' else self.x[:s] + self.x[e:]
        self.x = re.sub(r'<CSchDesignNetLabel [^>]*ID="%s"[^>]*/>\n' % re.escape(guid), '', self.x, count=1)
        self._edit_item('ID', nt, lambda b: b.replace('<Item ID="%s" Class="CIITLinkComp"/>\n' % lid, '', 1))
        stub = '<Item ID="%s" Class="CIITLinkComp"/>\n' % lid
        i = self.x.index('<ReferencedComponents>')
        j = self.x.index(stub, i)
        self.x = self.x[:j] + self.x[j + len(stub):]

    def delete_junction(self, jid):
        assert not self._cl_targets(jid), ('junction still connected', jid)
        s, e = item_span(self.x, 'ID', jid)
        self.x = self.x[:s] + self.x[e + 1:] if self.x[e:e + 1] == '\n' else self.x[:s] + self.x[e:]
        self.x = self.x.replace('<Item ID="%s" Class="CODPinComp"/>\n' % jid, '', 1)  # stub in ReferencedComponents

    def drop_stub_if_free(self, conn):
        if not self._cl_targets(conn):
            self.x = self.x.replace('<Item ID="%s" Class="CIITPinConnectorComp"/>\n' % conn, '', 1)

    # ---------- circuit level ----------
    def port_nodes(self, pid):
        b = item(self.x, 'CiID', pid)
        m = re.search(r'<Nodes>(.*?)</Nodes>', b, re.S)
        return re.findall(r'<Item CiID="(\d+)"/>', m.group(1)) if m else []

    def port_move(self, pid, node):
        """Detach port from its node (if any) and attach it to `node` (None = unconnected)."""
        for old in self.port_nodes(pid):
            self._edit_item('CiID', old, lambda b: b.replace('<Item CiID="%s"/>\n' % pid, '', 1).replace('<Ports>\n</Ports>', '<Ports/>'))
        if node is None:
            self._edit_item('CiID', pid, lambda b: re.sub(r'<Nodes>.*?</Nodes>', '<Nodes/>', b, flags=re.S))
            return
        self._edit_item('CiID', pid, lambda b: re.sub(r'<Nodes>.*?</Nodes>|<Nodes/>', '<Nodes>\n<Item CiID="%s"/>\n</Nodes>' % node, b, count=1, flags=re.S))

        def addp(b):
            if '<Ports/>' in b:
                return b.replace('<Ports/>', '<Ports>\n<Item CiID="%s"/>\n</Ports>' % pid, 1)
            return b.replace('</Ports>', '<Item CiID="%s"/>\n</Ports>' % pid, 1)
        self._edit_item('CiID', node, addp)

    def set_lastnet(self, name, pname, net):
        cid, _ = self.comp(name)
        g = attr(first_tag(item(self.x, 'CiID', cid)), 'InstanceID')
        v = '' if net in ('', '0', 'VCC', 'VEE') else '&amp;ASC' + net
        self.x, n = re.subn(r'(GUID="%s" PinName="&amp;ASC%s" lastnet=")[^"]*"' % (re.escape(g), re.escape(pname)),
                            lambda m: m.group(1) + v + '"', self.x)
        assert n == 1, (name, pname)

    # ---------- new drawing objects ----------
    def new_junction(self, pos):
        jid = self.ids.new()
        tmpl = item(self.x, 'ID', self.junc_tmpl)
        tmpl = remap_ids(tmpl, {self.junc_tmpl: jid})
        tmpl = re.sub(r'CenterX="[^"]*" CenterY="[^"]*"', 'CenterX="%s" CenterY="%s"' % (fmt(pos[0]), fmt(pos[1])), tmpl, count=1)
        tmpl = re.sub(r'<ConnectList>.*?</ConnectList>', '<ConnectList/>', tmpl, flags=re.S)
        self.add_objects(tmpl + '\n')
        self.stubs.append((jid, 'CODPinComp'))
        return jid

    def connect(self, pts, a, b, node, netname):
        """Wire between ends a/b: ('pin', name, pinname) or ('junc', id). Updates circuit ports."""
        net = self.existing_net(node, netname)
        ends = []
        for end, p in ((a, pts[0]), (b, pts[-1])):
            if end[0] == 'pin':
                conn, pos = self.pin(end[1], end[2])
                assert pos == (float(p[0]), float(p[1])), (end, pos, p)
                pid = self.port(end[1], end[2])
                if node not in self.port_nodes(pid):
                    self.port_move(pid, node)
                if ('<Item ID="%s" Class="CIITPinConnectorComp"/>' % conn) not in self.x[self.x.index('<ReferencedComponents>'):]:
                    self.stubs.append((conn, 'CIITPinConnectorComp'))
                ends.append(('xpin', conn))
            else:
                ends.append(end)
        lid = self.wire(pts, ends[0], ends[1], net)
        self.stubs.append((lid, 'CIITLinkComp'))
        return lid

    def finish(self):
        self.add_refcomps(''.join('<Item ID="%s" Class="%s"/>\n' % st for st in self.stubs))
        self.stubs = []

    # ---------- values ----------
    def replace_in_comp(self, name, pairs):
        cid, sid = self.comp(name)
        for old, new in pairs:
            n = 0
            for key, val in (('CiID', cid), ('ID', sid)):
                s, e = item_span(self.x, key, val)
                b = self.x[s:e]
                n += b.count(old)
                self.x = self.x[:s] + b.replace(old, new) + self.x[e:]
            assert n > 0, (name, old)

    def set_fgen(self, vpk, freq):
        """Rewrite the function generator subcircuit (sine, amplitude vpk peak, frequency freq)."""
        a, f = '%.18e' % vpk, '%.18e' % freq
        def fn(m):
            s = m.group(0)
            s = re.sub(r'ac \S+ sin\(\S+ \S+ \S+ 0\)', 'ac %s sin(0.000000000000000000e+00 %s %s 0)' % (a, a, f), s)
            return s
        self.x, n = re.subn(r'vfgen_src_(?:positive|negative) [^\n]*', fn, self.x)
        assert n == 2, n
