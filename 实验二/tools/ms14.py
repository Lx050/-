"""Multisim .ms14 <-> XML codec (PKWARE DCL implode/explode, pure Python)."""
import struct, sys

SIG = b"MSMCompressedElectronicsWorkbenchXML"

LITLEN = [11, 124, 8, 7, 28, 7, 188, 13, 76, 4, 10, 8, 12, 10, 12, 10, 8, 23, 8,
          9, 7, 6, 7, 8, 7, 6, 55, 8, 23, 24, 12, 11, 7, 9, 11, 12, 6, 7, 22, 5,
          7, 24, 6, 11, 9, 6, 7, 22, 7, 11, 38, 7, 9, 8, 25, 11, 8, 11, 9, 12,
          8, 12, 5, 38, 5, 38, 5, 11, 7, 5, 6, 21, 6, 10, 53, 8, 7, 24, 10, 27,
          44, 253, 253, 253, 252, 252, 252, 13, 12, 45, 12, 45, 12, 61, 12, 45,
          44, 173]
LENLEN = [2, 35, 36, 53, 38, 23]
DISTLEN = [2, 20, 53, 230, 247, 151, 248]
BASE = [3, 2, 4, 5, 6, 7, 8, 9, 10, 12, 16, 24, 40, 72, 136, 264]
EXTRA = [0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8]


def expand(rep):
    out = []
    for b in rep:
        out += [b & 15] * ((b >> 4) + 1)
    return out


def canon(lengths):
    """Return {code_bits_string: symbol} and symbol->(code,len) (canonical)."""
    order = sorted((l, s) for s, l in enumerate(lengths) if l)
    codes = {}
    code, prev = 0, order[0][0]
    for l, s in order:
        code <<= (l - prev); prev = l
        codes[s] = (code, l)
        code += 1
    return codes


LIT = canon(expand(LITLEN)); LEN = canon(expand(LENLEN)); DIST = canon(expand(DISTLEN))
assert len(LIT) == 256 and len(LEN) == 16 and len(DIST) == 64


def decoder(codes):
    return {(l, c): s for s, (c, l) in codes.items()}


class BitIn:
    def __init__(self, d, p): self.d, self.p, self.buf, self.n = d, p, 0, 0
    def bits(self, k):
        while self.n < k:
            self.buf |= self.d[self.p] << self.n; self.p += 1; self.n += 8
        v = self.buf & ((1 << k) - 1); self.buf >>= k; self.n -= k
        return v
    def sym(self, table):
        c = l = 0
        while True:
            c = (c << 1) | (self.bits(1) ^ 1); l += 1
            if (l, c) in table: return table[(l, c)]
            if l > 16: raise ValueError("bad code")


DLIT, DLEN, DDIST = decoder(LIT), decoder(LEN), decoder(DIST)


def explode(d):
    lit, dic = d[0], d[1]
    bi = BitIn(d, 2); out = bytearray()
    while True:
        if bi.bits(1):
            s = bi.sym(DLEN); ln = BASE[s] + bi.bits(EXTRA[s])
            if ln == 519: break
            sh = 2 if ln == 2 else dic
            dist = (bi.sym(DDIST) << sh) + bi.bits(sh) + 1
            for _ in range(ln): out.append(out[-dist])
        else:
            out.append(bi.sym(DLIT) if lit else bi.bits(8))
    return bytes(out)


class BitOut:
    def __init__(self): self.o = bytearray(); self.buf = 0; self.n = 0
    def bits(self, v, k):
        self.buf |= v << self.n; self.n += k
        while self.n >= 8:
            self.o.append(self.buf & 255); self.buf >>= 8; self.n -= 8
    def sym(self, codes, s):
        c, l = codes[s]
        for i in range(l - 1, -1, -1): self.bits(((c >> i) & 1) ^ 1, 1)
    def flush(self):
        if self.n: self.o.append(self.buf & 255)
        return bytes(self.o)


def len_sym(ln):
    for s in range(15, -1, -1):
        if BASE[s] <= ln < BASE[s] + (1 << EXTRA[s]): return s, ln - BASE[s]
    raise ValueError(ln)


def implode(data, dic=6):
    bo = BitOut(); bo.o += bytes([1, dic])
    maxd = 64 << dic; n = len(data); i = 0; heads = {}
    while i < n:
        best_l = best_d = 0
        if i + 2 < n:
            key = data[i:i + 3]; cand = heads.get(key, [])
            for j in reversed(cand[-48:]):
                d = i - j
                if d > maxd: break
                l = 3
                while l < 518 and i + l < n and data[j + l] == data[i + l]: l += 1
                if l > best_l: best_l, best_d = l, d
                if l == 518: break
        if best_l < 3 and i + 1 < n:  # try length-2 match within 256
            for d in range(1, min(256, i) + 1):
                if data[i - d] == data[i] and data[i - d + 1] == data[i + 1]:
                    best_l, best_d = 2, d; break
        if best_l >= 2:
            bo.bits(1, 1); s, e = len_sym(best_l); bo.sym(LEN, s); bo.bits(e, EXTRA[s])
            sh = 2 if best_l == 2 else dic; dd = best_d - 1
            bo.sym(DIST, dd >> sh); bo.bits(dd & ((1 << sh) - 1), sh)
            step = best_l
        else:
            bo.bits(0, 1); bo.sym(LIT, data[i]); step = 1
        for k in range(i, min(i + step, n - 2)):
            heads.setdefault(data[k:k + 3], []).append(k)
        i += step
    bo.bits(1, 1); bo.sym(LEN, 15); bo.bits(255, 8)
    return bo.flush()


def ms14_to_xml(raw):
    assert raw.startswith(SIG)
    p = len(SIG); total = struct.unpack_from("<I", raw, p)[0]; p += 8; out = b""
    while len(out) < total:
        u, c = struct.unpack_from("<II", raw, p); p += 8
        blk = explode(raw[p:p + c]); assert len(blk) == u; out += blk; p += c
    return out


def xml_to_ms14(xml, blk=900000):
    body = b""
    for k in range(0, len(xml), blk):
        part = xml[k:k + blk]; comp = implode(part)
        assert explode(comp) == part
        body += struct.pack("<II", len(part), len(comp)) + comp
    return SIG + struct.pack("<II", len(xml), 0) + body


if __name__ == "__main__":
    mode, src, dst = sys.argv[1:4]
    data = open(src, "rb").read()
    open(dst, "wb").write(ms14_to_xml(data) if mode == "d" else xml_to_ms14(data))
