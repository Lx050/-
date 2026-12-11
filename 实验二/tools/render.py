import sys,re; sys.path.insert(0,'/tmp/claude-0/s/064349915380/scratchpad')
from msx import *
x=open(sys.argv[1]).read(); out=sys.argv[2]
els=[]
for m in re.finditer(r'<Item ID="(\d+)" Class="(CIIT(?!Pin)\w*SymbolComp)">',x):
    sb=item(x,'ID',m.group(1)); ci=attr(first_tag(sb),'CiComponent')
    name=html_un(attr(first_tag(item(x,'CiID',ci)),'LocalName'))
    b=bbox_of_symbol(sb)
    els.append('<rect x="%f" y="%f" width="%f" height="%f" fill="#eef" stroke="#33a"/>'%(b[0],b[1],b[2]-b[0],b[3]-b[1]))
    els.append('<text x="%f" y="%f" font-size="9" fill="#a00">%s</text>'%(b[2]+2,b[1]+8,name))
    for pn,cid,p in pins_of_symbol(sb):
        els.append('<circle cx="%f" cy="%f" r="2" fill="#090"/><text x="%f" y="%f" font-size="6" fill="#090">%s</text>'%(p[0],p[1],p[0]+2,p[1]-2,pn))
for m in re.finditer(r'<CIITLinkComp\b[^>]*>\s*<Points>(.*?)</Points>',x,re.S):
    pts=re.findall(r'X="(-?[\d.]+)" Y="(-?[\d.]+)"',m.group(1))
    els.append('<polyline points="%s" fill="none" stroke="#d00" stroke-width="1.2"/>'%' '.join('%s,%s'%p for p in pts))
for m in re.finditer(r'<CODPinComp\b[^>]*Mobility="0"[^>]*>',m and x):
    els.append('<circle cx="%s" cy="%s" r="3" fill="#000"/>'%(attr(m.group(0),'CenterX'),attr(m.group(0),'CenterY')))
svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="-20 -20 1100 790" width="1650" height="1185"><rect x="-20" y="-20" width="1100" height="790" fill="#ddd"/><rect x="0" y="0" width="1052" height="744" fill="white" stroke="#000"/><rect x="27" y="27" width="998" height="690" fill="none" stroke="#999" stroke-dasharray="4"/>%s</svg>'%''.join(els)
open(out,'w').write(svg)
