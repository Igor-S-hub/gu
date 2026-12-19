import csv,glob,re
t=' '.join(open(f,encoding='utf-8').read().lower() for f in glob.glob('/mnt/projects/non-tech/gu/translation/ru/**/*.md',recursive=True))
fin={(r[0],r[1]):r[3] for r in csv.reader(open('final-decisions.tsv',encoding='utf-8'),delimiter='\t')}
w=csv.writer(open('final-duplicates.tsv','w',encoding='utf-8'),delimiter='\t',lineterminator='\n')
w.writerow(['zh','keep_ru','counts_in_translation','others','note'])
for r in list(csv.reader(open('duplicates.tsv',encoding='utf-8'),delimiter='\t'))[1:]:
  ents=[re.sub(r'\s*\([^)]*\)$','',e.strip()).strip() for e in r[2].split('||')]
  c={e:t.count(e.lower()) for e in ents}
  best=max(ents,key=lambda e:c[e])
  dead=all(fin.get((r[0],e))=='УДАЛИТЬ' for e in ents)
  note='ВСЕ варианты удалены в final-decisions' if dead else ('решение пользователя: правило стиля меняется под перевод' if r[0]=='火蛊' else ('ничья 0/0, выбрано первое' if max(c.values())==0 else ''))
  w.writerow([r[0],best,str(c),' || '.join(e for e in ents if e!=best),note])
