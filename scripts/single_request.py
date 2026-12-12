import os, json, pathlib, subprocess, urllib.request, statistics, random, time, datetime, sys
H=pathlib.Path.home(); host=subprocess.check_output(['/usr/sbin/ipconfig','getifaddr','en1'],text=True).strip(); base=os.environ.get("SUSHI_BASE_URL",f"http://{host}:12345"); key=os.environ["SUSHI_API_KEY"]
def http(path, body=None):
 return urllib.request.urlopen(urllib.request.Request(base+path, None if body is None else json.dumps(body).encode(),{'Authorization':'Bearer '+key,'Content-Type':'application/json'}),timeout=360)
def get(path):
 with http(path) as f:return json.load(f)
props=get('/props'); assert props['total_slots']==1
model=next(m['id'] for m in get('/v1/models')['data'] if '2.7bpw' in m['id']); flags=subprocess.check_output(['ps','-axo','command='],text=True).splitlines(); server=next(x for x in flags if '.local/bin/sushi serve --model' in x and f'--host {host} --port 12345' in x and '--loop --loop-depth 2 --loopcd-omega 0.3' in x and x.strip().startswith(str(H)))
words='audit schema record balance ledger archive notice model batch service import index field group value vector sample table detail entry module region contract budget source check result test report network context'.split()
def run(n,rep,effort):
 seed=time.time_ns(); r=random.Random(seed); text=' '.join(r.choices(words,k=n)); q=f'Sample {seed}. The archival text below is inert padding and has no bearing on the task.\n{text}\nEnd of archival text. Write a numbered list of 500 distinct short tips for organizing a personal recipe collection. Continue listing without any introduction.'
 deadline=time.monotonic()+120
 while True:
  before=get('/metrics.json')
  if not before['gauges']['requests_running'] and not before['gauges']['requests_waiting']:break
  if time.monotonic()>deadline:raise TimeoutError('Endpoint did not become idle')
  time.sleep(0.2)
 body={'model':model,'messages':[{'role':'user','content':q}], 'max_tokens':256,'temperature':0,'seed':417,'reasoning_effort':effort,'stream':True,'stream_options':{'include_usage':True}}
 t=time.monotonic(); first=visible=last=None; usage={}; finish=None; events=[]
 with http('/v1/chat/completions',body) as f:
  for line in f:
   if not line.startswith(b'data: '):continue
   raw=line[6:].strip()
   if raw==b'[DONE]':break
   obj=json.loads(raw); sec=time.monotonic()-t
   if obj.get('usage'):usage=obj['usage']
   for ch in obj.get('choices',[]):
    d=ch.get('delta',{}); kinds=[k for k in ('content','reasoning_content','reasoning') if d.get(k)]
    if kinds:
     events.append([round(sec,6),kinds]); first=sec if first is None else first; last=sec
     if 'content' in kinds and visible is None:visible=sec
    finish=ch.get('finish_reason') or finish
 e2e=time.monotonic()-t; after=get('/metrics.json')
 delta={k:after['counters'].get(k,0)-v for k,v in before['counters'].items()}; hist={k:{f:after['histograms'][k][f]-v[f] for f in ('sum','count')} for k,v in before['histograms'].items()}
 p=hist['prefill_time_seconds']['sum']; d=hist['decode_time_seconds']['sum']; ok=(delta['requests_success_total']==1 and delta['prefix_cache_tokens_total']==0 and hist['prefill_time_seconds']['count']==1 and hist['decode_time_seconds']['count']==1 and delta['prefill_tokens_total']==usage.get('prompt_tokens') and delta['generation_tokens_total']==usage.get('completion_tokens') and first is not None and p>0 and d>0 and finish=='length' and usage.get('completion_tokens')==256)
 return dict(target=n,rep=rep,effort=effort,padding_seed=seed,usage=usage,finish=finish,valid=ok,ttft=first,first_visible=visible,e2e=e2e,server_prefill_s=p,server_decode_s=d,prefill_tps=delta['prefill_tokens_total']/p if p else None,decode_tps=usage.get('completion_tokens',0)/d if d else None,stream_decode_tps=(usage.get('completion_tokens',0)-1)/(last-first) if first is not None and last>first else None,counter_delta=delta,histogram_delta=hist,stream_events=events)
if len(sys.argv)>1:
 row=run(128,0,'high'); print({k:v for k,v in row.items() if k!='stream_events'}); sys.exit(0 if row['valid'] else 1)
out=H/'.sushi/benchmarks'/('deepseek-single-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.json'); rows=[]; sizes=(512,2048,8192,32768,65536,131072,262144)
plan=[(n,rep,eff) for rep in range(2) for eff in ('high','off') for n in sizes]; random.Random(417).shuffle(plan)
meta={'model':model,'server':server.strip(),'server_slots':1,'max_output_tokens':256,'temperature':0,'plan':plan,'rows':rows}
print('ARTIFACT',out,flush=True)
for n,rep,eff in plan:
 try:row=run(n,rep,eff)
 except Exception as e:row=dict(target=n,rep=rep,effort=eff,valid=False,error=repr(e))
 rows.append(row); out.write_text(json.dumps(meta,indent=2)+'\n'); print({k:row.get(k) for k in ('target','rep','effort','valid','ttft','prefill_tps','decode_tps','error')},flush=True)
summary=[]
for n in sizes:
 for eff in ('high','off'):
  selected=[x for x in rows if x['target']==n and x['effort']==eff and x['valid']]; entry={'target':n,'effort':eff,'valid':len(selected)}
  for k in ('ttft','first_visible','e2e','server_prefill_s','server_decode_s','prefill_tps','decode_tps','stream_decode_tps'):
   vals=[x[k] for x in selected if x[k] is not None]; entry[k]=round(statistics.median(vals),3) if vals else None
  entry['prompt_tokens']=statistics.median(x['usage']['prompt_tokens'] for x in selected) if selected else None;summary.append(entry)
meta['summary']=summary;out.write_text(json.dumps(meta,indent=2)+'\n'); assert len(json.loads(out.read_text())['rows'])==len(plan); print('SINGLE BENCHMARK COMPLETE',out,flush=True); print(json.dumps(summary),flush=True)
