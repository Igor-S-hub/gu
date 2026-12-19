import csv,glob,sys
fs=[open(f,encoding='utf-8').read() for f in glob.glob('/mnt/projects/non-tech/gu/original/**/*.md',recursive=True)]
rows=list(csv.reader(open('decisions.tsv',encoding='utf-8'),delimiter='\t'))[1:]
w=csv.writer(open('counts.tsv','w',encoding='utf-8'),delimiter='\t')
for r in rows: w.writerow(r[:5]+[sum(r[0] in t for t in fs)])
