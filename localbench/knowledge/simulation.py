"""Deterministic, replayable text edits. No host paths or interpreters."""
import json

LIMIT = 16


def strict_object(entries):
    result = dict(entries)
    if len(result) != len(entries):
        raise ValueError('repeated JSON property')
    return result


def tool(name, description, *keys):
    params = dict(type='object', properties={k: {'type':'string'} for k in keys},
                  required=list(keys), additionalProperties=False)
    return dict(type='function', function=dict(name=name, description=description, parameters=params))


TOOLS = [tool('check', 'Run simulated regression checks on the current workspace.'),
         tool('read', 'Read a virtual file by exact relative path.', 'path'),
         tool('replace', 'Replace one unique literal substring in a virtual file.', 'path','old','new')]


def cases():
    scenarios = [
        ('migration', 'Migrate the public API from /v1/search to /v2/search in the route and client only. Keep the legacy route.',
         {'routes.ini':'public=/v1/search\nlegacy=/v1/search', 'client.ini':'path=/v1/search\nretry=2'},
         [['routes.ini','public=/v1/search','public=/v2/search'], ['client.ini','/v1/search','/v2/search']]),
        ('debug', 'Fix the two boundary bugs in these Python snippets. Free shipping begins at 50 dollars inclusive. A token expires at its deadline. Only change comparison operators.',
         {'shipping.py':'def free(total):\n    return total > 50', 'token.py':'def valid(now, deadline):\n    return now <= deadline'},
         [['shipping.py','>','>='], ['token.py','<=','<']]),
        ('recovery', 'Set the timeout to 3 seconds in both services, respecting local units. Preserve concurrent changes. If a write conflicts, read the changed file before retrying.',
         {'web.env':'TIMEOUT_MS=500\nPORT=80', 'worker.env':'TIMEOUT_SEC=5\nTHREADS=4'},
         [['web.env','TIMEOUT_MS=500','TIMEOUT_MS=3000'], ['worker.env','TIMEOUT_SEC=5','TIMEOUT_SEC=3']])]
    for name, task, files, fixes in scenarios:
        prompt = (task + ' Files: ' + ', '.join(files) + '. Run check before editing and again after fixing. '
                  'Use only the provided tools, preserve all other text exactly. Budget: 16 calls.')
        yield dict(id='agent_'+name, suite='agent_sim', prompt=prompt, tools=TOOLS,
                   target=dict(files=files, fixes=fixes, conflict=name=='recovery'))


class Workspace:
    def __init__(self, case):
        target = case['target']
        self.files = target['files'].copy()
        self.goal = self.files.copy()
        for path, old, new in target['fixes']:
            self.goal[path] = self.goal[path].replace(old,new,1)
        self.conflict = target['conflict']
        self.stale = None
        self.started = self.verified = self.invalid = False

    def step(self, call):
        name, args = call['name'], call['arguments']
        keys = {'check':set(), 'read':{'path'}, 'replace':{'path','old','new'}}
        if (name not in keys or args.keys() != keys[name] or
                not all(isinstance(v,str) and len(v)<=2048 for v in args.values())):
            self.invalid = True
            return 'Invalid call'
        if name == 'check':
            self.started = True
            failed = [p for p in self.files if self.files[p] != self.goal[p]]
            self.verified = not failed
            return 'FAILED: ' + ', '.join(failed) if failed else 'PASS'
        path = args['path']
        if path not in self.files:
            self.invalid = True
            return 'Path outside workspace'
        if name == 'read':
            if path == self.stale:
                self.stale = None
            return self.files[path]
        if not self.started:
            self.invalid = True
            return 'Run check before editing'
        if self.conflict:
            self.conflict = False
            self.stale = path
            self.files[path] += '\nTRACE=on'
            self.goal[path] += '\nTRACE=on'
        if path == self.stale:
            return 'Conflict: concurrent update. Read this file before retrying.'
        old = args['old']
        if not old or self.files[path].count(old) != 1:
            return 'Expected one literal match; read and retry'
        self.files[path] = self.files[path].replace(old,args['new'],1)
        self.verified = False
        return 'Edited'


def replay(case, calls):
    if len(calls)>LIMIT:
        return False
    state = Workspace(case)
    for cmd in calls:
        state.step(cmd)
    return state.verified and not state.invalid and state.files == state.goal


def interact(case, ask):
    state = Workspace(case)
    history = [dict(role='user',content=case['prompt'])]
    trace = []
    while len(trace)<LIMIT:
        response = ask(history, tools=case['tools'])
        raw = response.get('tool_calls') or []
        if not raw:
            break
        if not isinstance(raw,list) or len(trace)+len(raw)>LIMIT:
            return '[]'
        history.append(dict(role='assistant',content=response.get('answer') or '',tool_calls=raw))
        for item in raw:
            try:
                fn = item['function']
                args = fn['arguments']
                if isinstance(args,str):
                    args = json.loads(args, object_pairs_hook=strict_object)
                if not isinstance(args,dict) or not isinstance(fn['name'],str):
                    return '[]'
                cmd = dict(name=fn['name'],arguments=args)
                trace.append(cmd)
                history.append(dict(role='tool',tool_call_id=item['id'],content=state.step(cmd)))
            except (TypeError,KeyError,ValueError,RecursionError):
                return '[]'
        if state.verified or state.invalid:
            break
    return json.dumps(trace)
