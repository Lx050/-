import re,sys,html
x=open(sys.argv[1]).read()
# map item CiID -> block text
items=re.split(r'(?=<Item CiID="\d+" Class="Ci(?:Component|Port|Node)">)',x)
comp={};port={};node={}
for it in items:
    m=re.match(r'<Item CiID="(\d+)" Class="Ci(Component|Port|Node)">',it)
    if not m: continue
    cid,k=m.groups()
    name=re.search(r'LocalName="&amp;ASC([^"]*)"',it).group(1)
    blk=it
    if k=='Component':
        ports=re.findall(r'<Item CiID="(\d+)"/>',re.search(r'<Ports>(.*?)</Ports>',blk,re.S).group(1))
        vals=re.findall(r'<CiaCString Class="CiaCString" String="&amp;ASC([^"]*)"/>',blk)
        comp[cid]=(name,ports,vals[:3])
    elif k=='Port':
        c=re.search(r'Component="(\d+)"',blk).group(1)
        nm=re.search(r'<Nodes>(.*?)</Nodes>',blk,re.S)
        port[cid]=(name,c,re.findall(r'CiID="(\d+)"',nm.group(1)) if nm else [])
    else:
        ps=re.search(r'<Ports>(.*?)</Ports>',blk,re.S)
        node[cid]=(name,re.findall(r'CiID="(\d+)"',ps.group(1)) if ps else [])
cid2name={k:v[0] for k,v in comp.items()}
for cid,(n,ps,v) in comp.items(): print('COMP',n,v,[port[p][0]+'->'+','.join(node[q][0] for q in port[p][2] if q in node) for p in ps if p in port])
for cid,(n,ps) in node.items(): print('NODE',n,[cid2name.get(port[p][1],'?')+'.'+port[p][0] for p in ps if p in port])
