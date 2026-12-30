import argparse,concurrent.futures as cf,json,math,pathlib,random,re,statistics,threading,time,urllib.error,urllib.request
p=argparse.ArgumentParser(); p.add_argument('base'); p.add_argument('out',type=pathlib.Path); p.add_argument('limit',type=int); p.add_argument('--smoke',action='store_true'); p.add_argument('--ab',action='store_true'); p.add_argument('--only-retrieval',type=int,choices=(128000,400000,800000)); p.add_argument('--retrieval-cap',type=int,default=512,choices=(512,1024,2048,4096)); a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
def api(path,body=None,timeout=2100):
 return urllib.request.urlopen(urllib.request.Request(a.base+path,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'}),timeout=timeout)
with api('/v1/models',timeout=10) as f: model=json.load(f)['data'][0]['id']
def run(prompt,expected,cap=256,bar=None):
 msg=dict(model=model,messages=[dict(role='user',content=prompt)],temperature=0,max_tokens=cap,stream=True,stream_options=dict(include_usage=True))
 if bar:bar.wait()
 t=time.monotonic(); first=None; text=''; reasoning=''; usage={}; stop=None; error=None
 try:
  with api('/v1/chat/completions',msg) as f:
   for l in f:
    if not l.startswith(b'data:'):continue
    if l[5:].strip()==b'[DONE]':break
    obj=json.loads(l[5:]); usage=obj.get('usage') or usage
    if obj.get('error'):error=str(obj['error']); break
    for c in obj.get('choices',[]):
     d=c.get('delta',{}); s=d.get('content') or ''; r=d.get('reasoning_content') or d.get('reasoning') or ''; stop=c.get('finish_reason') or stop
     if s or r:first=first or time.monotonic()
     if isinstance(s,str):text+=s
     if isinstance(r,str):reasoning+=r
 except Exception as e: error=repr(e)+(e.read(1000).decode(errors='replace') if isinstance(e,urllib.error.HTTPError) else '')
 end=time.monotonic(); marks=re.findall(r'\bRZ[0-9]{8}ZX\b',text)
 strict=text.strip()==(', '.join(expected) if isinstance(expected,list) else expected)
 correct=(marks[:len(expected)]==expected if isinstance(expected,list) else re.search(r'(?<!\d)'+re.escape(expected)+r'(?!\d)',text) is not None)
 return dict(model=model,expected=expected,response=text,reasoning=reasoning,usage=usage,finish=stop,error=error,ttft=first-t if first else None,wall=end-t,strict=bool(strict and not error),correct=bool(correct and not error))
def record(kind,summary,rr):
 with (a.out/'probe.jsonl').open('a') as f:f.write(json.dumps(dict(kind=kind,summary=summary,rows=rr))+'\n')
 print(kind,json.dumps(summary),flush=True)
def case(i):
 x=17+i;y=31+3*i
 return f'Add {x} and {y}. Reply with only the decimal integer, no other text.',str(x+y)
if a.smoke:
 r=run(*case(0),cap=512); record('smoke',{'correct':r['correct'],'finish':r['finish'],'error':r['error']},[r]); raise SystemExit(0 if r['correct'] and r['finish'] else 1)
for n in (() if a.only_retrieval else (1,) if a.ab else (1,4,8,20)):
 tasks=list(map(case,range(80))); allrows=[]; start=time.monotonic()
 for i in range(0,len(tasks),n):
  batch=tasks[i:i+n]; bar=threading.Barrier(len(batch));
  with cf.ThreadPoolExecutor(max_workers=n) as pool: allrows.extend(pool.map(lambda xy:run(*xy,bar=bar),batch))
 wall=time.monotonic()-start; tt=sorted(r['ttft'] for r in allrows if r['ttft'] is not None); tokens=sum(r['usage'].get('completion_tokens',0) or 0 for r in allrows if not r['error']); counted=sum(bool(r['usage'].get('completion_tokens')) for r in allrows)
 record('short',dict(clients=n,cases=len(allrows),correct=sum(r['correct'] for r in allrows),strict=sum(r['strict'] for r in allrows),usage_rows=counted,tokens=tokens,wall_s=wall,aggregate_tps=tokens/wall if counted==len(allrows) else None,p95_ttft=tt[math.ceil(.95*len(tt))-1] if tt else None,errors=sum(bool(r['error']) for r in allrows)),allrows)
words='audit schema record balance ledger archive notice model batch service import index field group value vector sample table detail entry module region contract budget source check result test report network context'.split()
for depth in ((a.only_retrieval,) if a.only_retrieval else (128000,400000,800000)):
 if depth+a.retrieval_cap+512>a.limit:record('retrieval',dict(target=depth,status='above configured limit',output_cap=a.retrieval_cap),[]); continue
 rng=random.Random(417+depth); w=rng.choices(words,k=depth-180); expected=[]
 for i,position in enumerate((.12,.49,.86),1):
  old=f'RZ{rng.randrange(10000000,99999999)}ZX'; active=f'RZ{rng.randrange(10000000,99999999)}ZX'; expected.append(active)
  w[int((position-.06)*len(w))]=f'\nDesk {i}, superseded code {old}.\n'; w[int(position*len(w))]=f'\nDesk {i}, current approved code {active}.\n'
 prompt='Read this audit log.\n'+' '.join(w)+'\nReturn only the current approved codes for desks 1, 2 and 3, in that order, separated by comma and space. Ignore superseded codes.'
 r=run(prompt,expected,cap=a.retrieval_cap); metered=r['usage'].get('prompt_tokens'); within=bool(metered and abs(metered-depth)<.025*depth)
 record('retrieval',dict(target=depth,prompt_tokens=metered,validated_length=within,correct=r['correct'] if within else None,strict=r['strict'] if within else None,wall_s=r['wall'],ttft=r['ttft'],error=r['error'],output_cap=a.retrieval_cap,finish=r['finish'],visible_answer=bool(r['response'].strip()),reasoning_tokens=(r['usage'].get('completion_tokens_details') or {}).get('reasoning_tokens')), [r])
