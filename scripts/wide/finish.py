import pathlib as P, json, statistics as S, collections as C, math, zipfile, shutil, datetime
w=P.Path(__file__).resolve().parent; r=w/'raw'; dest=P.Path.home()/'.sushi/benchmarks'/('deepseek-wide-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.zip')
def rows(n):
 p=r/(n+'.jsonl'); return [json.loads(s) for s in p.read_text().splitlines()] if p.exists() else []
def med(a):
 a=[x for x in a if x is not None]; return round(S.median(a),3) if a else None
def pct(a,p):
 a=sorted(x for x in a if x is not None);return round(a[math.ceil(p*len(a))-1],3) if a else None
def group(a,key):
 out=C.defaultdict(list)
 for x in a:out[key(x)].append(x)
 return out
summary={}
for f, key in [('quality',lambda x:x['group']),('prefill',lambda x:str(x['target_context'])),('concurrency',lambda x:f"{x['design']}/{x['concurrency']}")]:
 summary[f]={}
 for k,g in group(rows(f),key).items():
  ok=[x for x in g if 'error' not in x]; s={'attempts':len(g),'errors':len(g)-len(ok),'length_stops':sum(x.get('finish')=='length' for x in ok),'median_seconds':med([x.get('seconds') for x in ok]),'p95_seconds':pct([x.get('seconds') for x in ok],.95),'median_ttft':med([x.get('ttft') for x in ok]),'p95_ttft':pct([x.get('ttft') for x in ok],.95),'median_prompt_tokens':med([x.get('usage',{}).get('prompt_tokens') for x in ok]),'median_output_tokens':med([x.get('usage',{}).get('completion_tokens') for x in ok]),'median_stream_decode_tps':med([x.get('stream_decode_tps') for x in ok])}
  if f!='concurrency':s['correct']=sum(bool(x.get('correct')) for x in ok)
  else:
   waves=[]
   for _,j in group(g,lambda x:x['rep']).items():
    dur=max(x['end_monotonic'] for x in j)-min(x['start_monotonic'] for x in j); count=sum(x.get('usage',{}).get('completion_tokens') or 0 for x in j); waves.append({'seconds':round(dur,3),'output_tokens':count,'aggregate_e2e_tps':round(count/dur,3) if count else None})
   s['waves']=waves;s['median_wave_aggregate_e2e_tps']=med([x['aggregate_e2e_tps'] for x in waves])
  summary[f][k]=s
tele=rows('telemetry'); summary['telemetry']={'samples':len(tele),'peak_sushi_rss_gib':round(max((x.get('rss_kib') or 0 for x in tele),default=0)/1048576,2),'swap_observations':sorted(set(x.get('swap','') for x in tele))}
(r/'summary.json').write_text(json.dumps(summary,indent=2)+'\n'); dest.parent.mkdir(parents=True,exist_ok=True)
with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
 for f in r.rglob('*'):
  if f.is_file():z.write(f,str(f.relative_to(w)))
 for name in ('run.py','finish.py'):
  z.write(w/name,name)
with zipfile.ZipFile(dest) as z:
 assert z.testzip() is None
print('WIDE BENCHMARK ARCHIVE:',dest,flush=True)
print(json.dumps(summary),flush=True)
