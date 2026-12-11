import sys
sys.path.insert(0, '/tmp/claude-0/s/064349915380/scratchpad')
from edit_lib import Edit

S = '/tmp/claude-0/s/064349915380/scratchpad/l1/'


def fix_d1():
    E = Edit(open(S + 'd1.xml', newline='').read())
    GND, NODE5, NODE2 = '249165576', '252427368', '249165072'
    # 1. generator: ground COM instead of "-"; input wire from "+" to C1
    for lid in ('253367504', '253370096', '253368368', '253362968'):
        E.delete_link(lid)
    E.delete_junction('112742480')
    E.port_move(E.port('XFG1', '3'), None)
    E.port_move(E.port('C1', '1'), None)
    E.drop_stub_if_free(E.pin('XFG1', '3')[0])
    E.connect([(171, 234), (171, 414), (378, 414)], ('pin', 'XFG1', '2'), ('junc', '250172632'), GND, '0')
    jp = E.new_junction((135, 234))
    E.connect([(603, 144), (603, 153), (135, 153), (135, 234)], ('pin', 'XSC1', '1'), ('junc', jp), NODE5, '5')
    E.connect([(135, 234), (153, 234)], ('junc', jp), ('pin', 'XFG1', '1'), NODE5, '5')
    E.connect([(135, 234), (135, 288), (225, 288)], ('junc', jp), ('pin', 'C1', '1'), NODE5, '5')
    # 2. C2 bypasses R3 (emitter node)
    E.delete_link('253358216')
    je = E.new_junction((432, 342))
    E.connect([(432, 324), (432, 342)], ('pin', 'Q1', 'E'), ('junc', je), NODE2, '2')
    E.connect([(432, 342), (432, 351)], ('junc', je), ('pin', 'R3', '1'), NODE2, '2')
    E.connect([(432, 342), (549, 342)], ('junc', je), ('pin', 'C2', '1'), NODE2, '2')
    E.finish()
    for n, p, net in (('XFG1', '1', '5'), ('XFG1', '2', ''), ('XFG1', '3', ''), ('C1', '1', '5'), ('C2', '1', '2')):
        E.set_lastnet(n, p, net)
    # 3. values
    E.replace_in_comp('R4', [('&amp;ASC5K1"', '&amp;ASC5.1k"'), ('&amp;UNI5K1_uc103a9', '&amp;UNI5.1k_uc103a9')])
    E.replace_in_comp('R5', [('&amp;ASC1k"', '&amp;ASC10k"'), ('&amp;UNI1k_uc103a9', '&amp;UNI10k_uc103a9')])
    E.set_fgen(0.5e-3, 10e3)       # 1 mVpp, 10 kHz
    return E.x


def fix_d2():
    E = Edit(open(S + 'd2.xml', newline='').read())
    GND, NODE5 = '131680848', '131680776'
    for lid in ('476026656', '476025576'):
        E.delete_link(lid)
    E.port_move(E.port('XFG1', '3'), None)
    E.drop_stub_if_free(E.pin('XFG1', '3')[0])
    E.connect([(63, 189), (63, 396), (207, 396)], ('pin', 'XFG1', '2'), ('junc', '113634344'), GND, '0')
    jp = E.new_junction((45, 279))
    E.connect([(45, 189), (45, 279)], ('pin', 'XFG1', '1'), ('junc', jp), NODE5, '5')
    E.connect([(45, 279), (45, 450), (495, 450), (495, 99)], ('junc', jp), ('pin', 'XSC1', '1'), NODE5, '5')
    E.connect([(45, 279), (144, 279)], ('junc', jp), ('pin', 'C1', '1'), NODE5, '5')
    E.finish()
    for n, p, net in (('XFG1', '1', '5'), ('XFG1', '2', ''), ('XFG1', '3', ''), ('C1', '1', '5')):
        E.set_lastnet(n, p, net)
    E.replace_in_comp('R5', [('&amp;ASC1m"', '&amp;ASC1M"'), ('&amp;UNI1m_uc103a9', '&amp;UNI1M_uc103a9')])
    E.replace_in_comp('VCC', [('<Item Value="&amp;ASC5.0"/>', '<Item Value="&amp;ASC20"/>'), ('Output="&amp;ASC5.0V"', 'Output="&amp;ASC20V"')])
    E.set_fgen(0.5e-3, 1e3)        # 1 mVpp, 1 kHz
    return E.x


def fix_d3():
    E = Edit(open(S + 'd3.xml', newline='').read())
    E.set_fgen(0.05e-3, 1.0)       # 0.1 mVpp, 1 Hz
    return E.x


if __name__ == '__main__':
    for n, f in ((1, fix_d1), (2, fix_d2), (3, fix_d3)):
        open(S + 'f%d.xml' % n, 'w', newline='').write(f())
        print('built f%d' % n)
