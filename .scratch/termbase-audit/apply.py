import csv, sys, collections
D='/mnt/projects/non-tech/gu/'
KEEP16={'тайный рецепт','боевая формация','Самость','неотступная мысль','Самостоятельность','родственная любовь','поединок со ставками','призрачный огонь','грязевая жижа','первооснова','сияние сокровища','демоническая природа','злая мысль','лучший ученик','энергия инь','небесные цветы'}
dec={};bykey=collections.defaultdict(list)
for r in csv.DictReader(open(D+'.scratch/termbase-audit/final-decisions.tsv',encoding='utf-8'),delimiter='\t'):
    v=(r['final_verdict'] or '').strip()
    if not v: sys.exit(f"empty verdict {r['zh']} {r['ru']}")
    dec[(r['zh'],r['ru'])]=v
lines=open(D+'termbase.txt',encoding='utf-8',newline='').read().split('\n')
def fl(ln):
    f=ln.split('|');return f,f[0].strip(),f[1].strip(),(f[6].strip() if len(f)>6 else '')
cur=collections.defaultdict(list)
for ln in lines:
    if ln.strip() and not ln.startswith('#'):
        f,z,r,s=fl(ln)
        if s!='устаревший': cur[z].append(r)
def verdict(z,r,s):
    if s!='устаревший' and (z,r) in dec: k=(z,r)
    else:
        ks=[(z,x) for x in cur[z] if (z,x) in dec]
        if not ks: return None,None
        k=ks[0]
    v=dec[k]
    if v=='УДАЛИТЬ' and k[1] in KEEP16: v='понятие'
    return v,k
out=[];st=collections.Counter();lost=set()
for ln in lines:
    if not ln.strip() or ln.startswith('#'): out.append(ln);continue
    f,z,r,s=fl(ln);v,k=verdict(z,r,s)
    if v is None: out.append(ln);continue
    if v=='УДАЛИТЬ':
        st['deleted']+=1
        if s!='устаревший': st['deleted current']+=1
        continue
    old=f[2].strip()
    if old!=v: st[f'{old}->{v}']+=1
    f[2]=f[2].replace(old,v,1);out.append('|'.join(f))
open(D+'termbase.txt','w',encoding='utf-8',newline='').write('\n'.join(out))
print(dict(st))
