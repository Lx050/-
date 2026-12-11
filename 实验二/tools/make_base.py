import sys,re; sys.path.insert(0,'/tmp/claude-0/s/064349915380/scratchpad')
from build_lib import *
S='/tmp/claude-0/s/064349915380/scratchpad/'
x=open(S+'work/orig.xml',newline='').read()
def set_slot(x,name,idx,val):
    cid=comp_cid(x,name); s,e=item_span(x,'CiID',cid); b=x[s:e]
    a0=b.index('<Attributes>')+len('<Attributes>\n')
    pos=a0; depth=0; n=0
    for m in re.finditer(r'<Item\b[^>]*?/>|<Item\b[^>]*>|</Item>',b[a0:]):
        t=m.group(0)
        if depth==0:
            if n==idx:
                st=a0+m.start()
                if t.endswith('/>'): en=a0+m.end()
                else:
                    d=0
                    for mm in re.finditer(r'<Item\b[^>]*?/>|<Item\b[^>]*>|</Item>',b[st:]):
                        tt=mm.group(0)
                        if tt=='</Item>': d-=1
                        elif not tt.endswith('/>'): d+=1
                        if d==0: en=st+mm.end(); break
                old=b[st:en]
                new='<Item>\n<CiaDOUBLE Class="CiaDOUBLE" Double="%s"/>\n</Item>'%val
                print(name,'slot',idx,'old:',old.replace('\n',' '),'-> new')
                return x[:s]+b[:st]+new+b[en:]+x[e:]
            n+=1
        if t=='</Item>': depth-=1
        elif not t.endswith('/>'): depth+=1
    raise Exception('slot not found')
x=set_slot(x,'R2',46,'40')
for nm in ('R2','R4'):
    for i in (36,37): x=set_slot(x,nm,i,'1')
x=set_slot(x,'R4',46,'100')
L=x.split('\n')
assert 'Output="&amp;ASC50 %"' in L[8352] and 'Output="&amp;ASC50 %"' in L[8573]
L[8352]=L[8352].replace('Output="&amp;ASC50 %"','Output="&amp;ASC40 %"')
L[8573]=L[8573].replace('Output="&amp;ASC50 %"','Output="&amp;ASC100 %"')
open(S+'work/base2.xml','w',newline='').write('\n'.join(L))
