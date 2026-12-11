"""Reference simulations for experiment 1 (ngspice). Prints the numbers used in the write-up."""
import subprocess, re, math, os

D = '/tmp/claude-0/s/064349915380/scratchpad/sim/'
AD = 'AD620'


def ng(net):
    open(D + '_tmp.cir', 'w').write(net)
    p = subprocess.run(['ngspice', '-b', '_tmp.cir'], capture_output=True, text=True, cwd=D, timeout=300)
    out = p.stdout + p.stderr
    vals = dict((k.lower(), float(v)) for k, v in re.findall(r'^(\w+)\s*=\s*([-+0-9.eE]+)', out, re.M))
    return vals, out


def circuit(kind, rc=None, rl=1e12, src='dc 0 ac 1'):
    if kind == 'bjt':
        return f"""bjt
.include 2n2222.lib
VCC vcc 0 12
VS src 0 {src}
C1 src b 10u
R2 vcc b 40k
R1 b 0 10k
Q1 c b e 2N2222
R4 vcc c {rc or 5.1e3}
R3 e 0 2k
C2 e 0 100u
C3 c out 10u
RL out 0 {rl}
"""
    if kind == 'fet':
        return f"""fet
.include irf540.lib
VCC vcc 0 20
VS src 0 {src}
C1 src g 10u
R1 vcc m 150k
R2 m 0 44k
R5 m g 1Meg
X1 d g s IRF540
R3 vcc d {rc or 10e3}
R4 s 0 1k
C3 s 0 10u
C2 d out 10u
RL out 0 {rl}
"""
    if kind == 'ad620':
        rg = rc or 51e3 * 0.75
        return f"""ad620
.include ad620.lib
VCC vcc 0 5
VEE vee 0 -5
VS src 0 {src}
R1 src 0 10k
X1 src 0 vcc vee out 0 rg1 rg2 {AD}
R2 rg1 rg2 {rg}
RL out 0 {rl}
"""


def ac_point(kind, f, **kw):
    net = circuit(kind, **kw) + f"""
.control
op
print v(vcc)
ac lin 1 {f} {f}
let g = mag(v(out))
let zin = mag(v(src)/i(vs))
print g zin
.endc
.end
"""
    v, out = ng(net)
    return v['g'], v['zin'], out


def op(kind, **kw):
    nodes = {'bjt': 'v(b) v(e) v(c)', 'fet': 'v(m) v(g) v(s) v(d)', 'ad620': 'v(out)'}[kind]
    net = circuit(kind, **kw) + f"""
.control
op
print {nodes}
.endc
.end
"""
    v, out = ng(net)
    return {k: v[k] for k in v if k.startswith('v(') or k in ('v',)}, out


def opvals(kind, **kw):
    net = circuit(kind, **kw) + """
.control
op
print all
.endc
.end
"""
    v, out = ng(net)
    return dict((k.lower(), float(x)) for k, x in re.findall(r'^(v\(\w+\)|\w+)\s*=\s*([-+0-9.eE]+)', out, re.M))


def sweep(kind, fstart, fstop, **kw):
    net = circuit(kind, **kw) + f"""
.control
ac dec 50 {fstart} {fstop}
let g = mag(v(out))
wrdata bode_{kind}.txt g
.endc
.end
"""
    ng(net)
    rows = []
    for line in open(D + f'bode_{kind}.txt'):
        p = line.split()
        if len(p) >= 2:
            rows.append((float(p[0]), float(p[1])))
    gmax = max(g for _, g in rows)
    fpk = [f for f, g in rows if g == gmax][0]
    thr = gmax / math.sqrt(2)
    lo = [f for f, g in rows if f < fpk and g < thr]
    hi = [f for f, g in rows if f > fpk and g < thr]
    return gmax, (lo[-1] if lo else None), (hi[0] if hi else None), rows


def tran(kind, vpk, f, cycles=5, **kw):
    net = circuit(kind, src=f'sin(0 {vpk} {f})', **kw) + f"""
.control
tran {1 / f / 200} {cycles / f}
meas tran vomax max v(out) from={(cycles - 2) / f} to={cycles / f}
meas tran vomin min v(out) from={(cycles - 2) / f} to={cycles / f}
.endc
.end
"""
    v, out = ng(net)
    return v.get('vomax'), v.get('vomin'), out


if __name__ == '__main__':
    import json
    R = {}
    for kind, f, rcs, fs in (('bjt', 10e3, [5.1e3, 3e3, 10e3], (1, 1e9)), ('fet', 1e3, [10e3, 5e3, 20e3], (0.1, 1e9)),
                             ('ad620', 1.0, [51e3 * 0.75, 51e3 * 0.25, 51e3], (0.01, 1e8))):
        o = opvals(kind)
        print('=====', kind, 'OP', {k: round(v, 4) for k, v in o.items() if k.startswith('v(') or k.endswith('#branch')})
        for rc in rcs:
            g0, zin, _ = ac_point(kind, f, rc=rc)
            gl, _, _ = ac_point(kind, f, rc=rc, rl=1e3)
            ro = (g0 / gl - 1) * 1e3
            print(f'  R={rc:9.1f}  Au(open)={g0:9.3f}  Au(RL=1k)={gl:9.3f}  Ri={zin:12.1f}  Ro={ro:10.1f}')
        gmax, fl, fh, rows = sweep(kind, *fs)
        print(f'  bode: Amax={gmax:.3f} fL={fl} fH={fh}')
        for fx in (fs[0], 10, 100, 1e3, 1e4, 1e5, 1e6, 1e7):
            g = min(rows, key=lambda r: abs(math.log10(r[0]) - math.log10(fx)))
            print(f'     f={g[0]:10.3g} Hz  Au={g[1]:9.3f}')
    for kind, vpk, f in (('bjt', 0.5e-3, 10e3), ('fet', 0.5e-3, 1e3), ('ad620', 0.05e-3, 1.0)):
        mx, mn, out = tran(kind, vpk, f)
        print('tran', kind, 'Vout p-p =', (mx - mn) if mx is not None else out[-1500:])
