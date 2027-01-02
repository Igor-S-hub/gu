import subprocess,sys,collections
sys.path.insert(0,'.')
from gu_pipeline.termbase import *
def load(c):
    out=[]
    for l in subprocess.check_output(['git','show',c+':termbase.txt'],text=True).splitlines():
        if l.strip() and not l.startswith('#'):
            f=[x.strip() for x in l.split('|')]; out.append((f[0],[a.strip() for a in (f[5].split(',') if len(f)>5 else []) if a.strip()]))
    return {z for z,_ in out}
cur=[e for e in Termbase.load('termbase.txt').entries if e.status==CURRENT]
K={c:load(c) for c in ['5e27a71','9f9b590','08d3655','d47180f','95bde71']}
new=[e for e in cur if e.zh not in K['95bde71']]
m1=[e for e in cur if e.zh in K['9f9b590']-K['5e27a71']]
m2=[e for e in cur if e.zh in K['d47180f']-K['08d3655'] and e not in m1]
print(len(cur),len(new),len(m1),len(m2))
S=new+m1+m2
print(collections.Counter(e.type for e in S))
from gu_pipeline.termbase import _stem
import re,glob,os,difflib
from pathlib import Path
chs=[]
for f in glob.glob('original/volume */*.md'):
    chs.append((int(Path(f).stem) if Path(f).stem.isdigit() else -1,f))
vols=collections.defaultdict(list)
for f in glob.glob('original/volume */*.md'): vols[int(Path(f).parent.name.split()[1])].append(f)
order=[]
for v in sorted(vols): order+=sorted(vols[v],key=lambda f:int(Path(f).stem))
T=[Path(f).read_text() for f in order]; big='\x01'.join(T); print('chapters',len(T))
import bisect
starts=[0]
for t in T: starts.append(starts[-1]+len(t)+1)
def info(e):
    seen=set(); first=None
    for k in (e.zh,*e.aliases):
        i=big.find(k)
        while i>=0:
            c=bisect.bisect_right(starts,i); seen.add(c)
            if first is None or i<first[0]: first=(i,k)
            i=big.find(k,starts[c])
    return len(seen),first
SS={e.zh for e in S}
import pickle,multiprocessing as mp
if os.path.exists('/tmp/inf.pkl'): INF=pickle.load(open('/tmp/inf.pkl','rb'))
else:
    with mp.get_context('fork').Pool(min(6,max(1,(os.cpu_count() or 2)-2))) as p: INF=dict(zip([e.zh for e in cur],p.map(info,cur,chunksize=50)))
    pickle.dump(INF,open('/tmp/inf.pkl','wb'))
def snip(e):
    f=INF[e.zh][1]
    if not f: return 'НЕТ В ТЕКСТЕ'
    i=f[0]; return re.sub(r'[\s\x01]+',' ',big[max(0,i-18):i+len(f[1])+28])
def row(e,s=True,mark=False):
    r=[e.zh,e.ru,e.type,e.note,str(e.first or ''),','.join(e.aliases[:4]),f'{INF[e.zh][0]}ch']
    if s: r.append('«'+snip(e)+'»')
    return ('' if not mark else ('+ ' if e.zh in SS else '- '))+' | '.join(r)
stem=lambda z:_stem(z)[::-1]
by=collections.defaultdict(list)
for e in S: by[e.type].append(e)
def cut(l,n):
    k=-(-len(l)//n); return [l[i:i+k] for i in range(0,len(l),k)]
rev=lambda l:sorted(l,key=lambda e:stem(e.zh))
sl={'01':sorted(by['персонаж'],key=lambda e:e.zh)}
a=cut(rev(by['гу']),2); sl['02'],sl['03']=a
a=cut(rev(by['приём']),2); sl['04'],sl['05']=a
a=cut(rev(by['место']),2); sl['06']=a[0]; sl['07']=a[1]
a=cut(rev(by['понятие']),2); sl['08'],sl['09']=a
sl['10']=rev(by['существо'])
sl['11']=rev(by['предмет'])+rev(by['произведение'])
sl['12']=rev(by['титул/прозвище'])+rev(by['организация'])
D='.scratch/final-review/data/termbase'; os.makedirs(D,exist_ok=True)
for k,l in sl.items():
    t='\n'.join(row(e,k!='01') for e in l); Path(f'{D}/{k}.txt').write_text(t+'\n'); print(k,len(l),len(t))
# identical ru
g=collections.defaultdict(list)
for e in cur: g[e.ru.lower()].append(e)
same=[v for v in g.values() if len(v)>1 and any(e.zh in SS for e in v)]
# base/suffixed
pairs=[]; idx={e.zh:e for e in cur}
for e in cur:
    for b in {e.zh.removesuffix('蛊'),e.zh.removesuffix('仙蛊')}-{e.zh}:
        o=idx.get(b)
        if o and (e.zh in SS or o.zh in SS):
            n=lambda s:re.sub(r'^гу ','',s.lower())
            if n(o.ru)!=n(e.ru): pairs.append((o,e))
# components
def stems(ru): return {w[:4] for w in re.findall(r'[а-я]+',ru.lower()) if len(w)>2}
comp=collections.defaultdict(list)
for e in cur:
    if e.type=='персонаж': continue
    for n in (2,3,4):
        for s in {e.zh[i:i+n] for i in range(len(e.zh)-n+1)}: comp[s].append(e)
out=[]
for s,l in comp.items():
    if len(l)<2 or s in GENERIC_PARTS or not any(e.zh in SS for e in l): continue
    c=collections.Counter(x for e in l for x in stems(e.ru)); top,cnt=c.most_common(1)[0] if c else ('',0)
    if cnt==len(l): continue
    out.append((s,l,top,cnt))
# drop n-gram if a longer one covers the same set
key={}
for s,l,t,c in out:
    k=frozenset(e.zh for e in l)
    if k not in key or len(s)>len(key[k][0]): key[k]=(s,l,t,c)
out=list(key.values())
strong=[o for o in out if o[3]>=2 or len(o[0])>=3]
print('same',len(same),'pairs',len(pairs),'comp',len(out),len(strong))
def cs(o):
    s,l,t,c=o
    odd=[e for e in l if t not in stems(e.ru)]; ok=[e for e in l if e not in odd]
    f=lambda e:('+' if e.zh in SS else '-')+e.zh+'='+e.ru
    return f'## {s}: {len(l)} entries, {c} share «{t}…»\nsame: '+'; '.join(map(f,ok[:3]))+'\ndiffer: '+'; '.join(map(f,odd[:25]))
strong.sort(key=lambda o:(-len(o[1]),o[0]))
t='\n'.join(map(cs,strong)); print(len(t))
t1='\n'.join(' || '.join(row(e,False,True) for e in v) for v in same); t2='\n'.join(row(a,False,True)+' || '+row(b,False,True) for a,b in pairs)
print(len(t1),len(t2))
Path('/tmp/comp.txt').write_text(t); Path(f'{D}/same-ru.txt').write_text(t1+'\n'); Path(f'{D}/pairs.txt').write_text(t2+'\n')
