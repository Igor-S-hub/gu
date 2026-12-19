import collections
from gu_pipeline.termbase import Termbase
tb=Termbase.load('termbase.txt')
c=collections.Counter(e.zh for e in tb.entries)
print(len(tb.entries),[(z,n) for z,n in c.items() if n>1])
