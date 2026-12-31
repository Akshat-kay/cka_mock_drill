"""Command-line interface; core operation needs only Python."""
import argparse, html, json, pathlib, sys, urllib.request, shlex
from . import __version__, engine as e

def show_report(r):
 print(f"{r['id']} [{r['backend']}] {r['earned']}/{r['possible']}")
 for c in r['checks']:print(f"  {c['result']:10} {c['earned']}/{c['possible']} {c['label']}")
 if r.get('order'):print(r['order'])
 if 'elapsed_seconds' in r:print(f"Elapsed: {r['elapsed_seconds']}s | Hints: {r['hints']}")
def start(id,replace=False,*,advance=False):
 if not advance and (e.home()/'mock.json').exists() and not json.loads((e.home()/'mock.json').read_text())['finished']:
  raise e.DrillError('Mock active. Use shell to resume or mock-next after submitting.')
 if (e.home()/'session.json').exists() and not e.load_state()['submitted'] and not replace:raise e.DrillError('Active session; submit it or explicitly use --replace')
 s=e.initial(id);e.save(s);return s
HELP = """Offline commands | everything stays in this question
  brief, hint, check, submit, exit    exit saves progress, submit locks the attempt
  pwd, ls, cat FILE, echo TEXT > FILE, echo TEXT >> FILE
  vi FILE or vim FILE               line mode, :%s/old/new/g, :wq or :q!
  tmux new -s lab, tmux split-window -h, tmux list-panes
  tmux select-pane -t 0, tmux detach, tmux ls, tmux attach -t lab, ps aux
  k get pods -A, k describe KIND NAME -n NS, k get KIND NAME -n NS -o yaml > file.yaml
  k apply -f FILE, k patch, k scale, k exec, k auth can-i
  Q7: helm repo add/list/update, install, upgrade, list -A, status, get values
Use the VS Code terminal outside this prompt for python -m kubedrill commands."""

def preview(s):
    if s['submitted']:
        print('Final report | already submitted')
        show_report(s['report'])
        return
    r = e.grade(s)
    print('Practice check | still open')
    show_report(r)
    if any(row['result']=='unverified' for row in r['checks']):
        print('Order pending | repeat the requested verification after the latest change.')
    elif not r.get('order'):
        if any('probe' in c or c.get('test')=='sts_read' for c in e.scenario(s['id'])['checks']):
            print('Verification order OK' if all(c['result']=='pass' for c in r['checks'])
                  else 'Order | repair first, then verify the latest state.')
        else:
            print('Order | independent steps, any sequence is valid.')
    if r['earned'] == r['possible']:
        print('All checks passed. Type submit when ready.')
    else:
        print('Keep working and type check again. Only submit records a score.')

def shell():
    state = e.load_state()
    if state['submitted']:
        preview(state)
        print('Use solution, mock-next or open NUMBER from your terminal.')
        return
    print(e.brief(state))
    print('Type help for tools, brief for the question or exit to pause.')
    while True:
        try:
            s = e.load_state()
            name = s.get('active')
            pane = f" {name}:{s['panes'][name]['index']}" if name else ''
            line = input(f"kubedrill Q{e.number(s['id']):02}{pane}> ").strip()
            if line == 'exit':
                return
            if not line:
                continue
            if line == 'submit':
                show_report(e.submit(s))
                return
            if line == 'check':
                preview(s)
                continue
            if line == 'brief':
                print(e.brief(s))
                continue
            if line == 'help':
                print(HELP)
                continue
            if line == 'hint':
                s['hints'] += 1
                result = e.scenario(s['id'])['hint']
            else:
                tokens = shlex.split(line)
                if tokens and tokens[0] in ('vi','vim') and '-c' not in tokens:
                    if 'root' not in s:
                        e.workspace.setup(s,e.scenario(s['id']),e.number(s['id']))
                    result = e.workspace.edit(s,tokens[1:],ask=input)
                else:
                    result = e.command(s,line)
            e.save(s)
            if result:
                print(result)
        except (EOFError, KeyboardInterrupt):
            print()
            return
        except (e.DrillError,ValueError,KeyError,TypeError) as err:
            print('error:',err)


def transfer(action, name):
    # The caller chooses redirection in their own terminal. No host paths are opened here.
    s = e.load_state()
    if 'root' not in s:
        e.workspace.setup(s,e.scenario(s['id']),e.number(s['id']))
    if action == 'export':
        sys.stdout.write(e.workspace.read(s, name))
        return
    if s['submitted']:
        raise e.DrillError('Session submitted. Import is disabled.')
    if sys.stdin.isatty():
        raise e.DrillError('Redirect a local file into import with < FILENAME')
    text = sys.stdin.read(e.workspace.MAX_FILE + 1)
    e.workspace.write(s, name, text)
    e.save(s)
    print('Saved in the virtual workspace. Use apply for a manifest.')


def mock_results(mock):
    reports = list(mock['reports'])
    if not mock['finished'] and (e.home()/'session.json').exists():
        active = e.load_state()
        if active['submitted'] and active['id']==mock['ids'][mock['index']]:
            reports.append(active['report'])
    raw = sum(r['earned'] for r in reports)
    maximum = sum(e.scenario(id)['points'] for id in mock['ids'])
    return dict(finished=mock['finished'],earned=round(100*raw/maximum,2),possible=100,
                raw_earned=raw,raw_possible=maximum,reports=reports)


def start_mock(group):
    catalog = [sc for sc in e.scenarios() if group=='all' or
               sc['id'].endswith('001' if group=='original' else '002')]
    ids = [sc['id'] for sc in catalog]
    state = start(ids[0])
    e.write_json(e.home()/'mock.json',dict(ids=ids,index=0,reports=[],finished=False))
    minutes = sum(sc['minutes'] for sc in catalog)
    print(f'Mock | {len(ids)} tasks | {minutes} minutes | score scaled to 100')
    print('Run shell, submit, then mock-next. Repeat through the last task.')
    print(e.brief(state))


def advance_mock():
    m = json.loads((e.home()/'mock.json').read_text())
    if m['finished']:
        raise e.DrillError('Mock finished')
    s = e.load_state()
    if not s['submitted'] or s['id'] != m['ids'][m['index']]:
        raise e.DrillError('Submit current mock task first')
    m['reports'].append(s['report'])
    m['index'] += 1
    m['finished'] = m['index'] == len(m['ids'])
    if m['finished']:
        print("Mock complete |", mock_results(m)['earned'], "/ 100")
    else:
        print(e.brief(start(m['ids'][m['index']],advance=True)))
    e.write_json(e.home()/'mock.json',m)

def dashboard(path):
 h=e.history();rows=''.join(f'<tr><td>{html.escape(str(r["id"]))}</td><td>{html.escape(str(r["backend"]))}</td><td>{r["earned"]}/{r["possible"]}</td></tr>' for r in h)
 bars=''
 for d,w in e.WEIGHTS.items():
  records=[r for r in h if r['domain']==d];pct=round(100*sum(r['earned'] for r in records)/sum(r['possible'] for r in records)) if records else 0
  bars+=f'<p>{d.title()} · {len(records)} attempts · {str(pct)+"%" if records else "No data"}<br><progress max="100" value="{pct}">{pct}%</progress></p>'
 path.write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>KubeDrill Progress</title><style>body{{font:16px system-ui;max-width:800px;margin:48px auto;padding:0 20px;color:#17243b;background:#f5f8fc}}section{{background:white;border:1px solid #d9e1ee;border-radius:12px;padding:24px;margin:18px 0}}h1{{color:#2456a6}}progress{{width:100%;height:18px;accent-color:#326ce5}}table{{width:100%;border-collapse:collapse}}td,th{{padding:10px;border-bottom:1px solid #ddd;text-align:left}}small{{color:#526077}}</style><h1>KubeDrill</h1><p>Local CKA practice · {len(h)} recorded attempts</p><section><h2>Domain performance</h2>{bars}<small>Practice scores combine simulated and live attempts; not official exam predictions.</small></section><section><h2>Attempt history</h2><table><thead><tr><th>Scenario</th><th>Backend</th><th>Score</th></tr></thead><tbody>{rows}</tbody></table></section></html>''',encoding='utf-8');return path

def recommend():
 h=e.history();avg={d:sum(r['earned'] for r in h if r['domain']==d)/sum(r['possible'] for r in h if r['domain']==d) for d in e.WEIGHTS if any(r['domain']==d for r in h)}
 catalog=e.scenarios()
 seen={r['id'] for r in h}
 remaining=[s for s in catalog if s['id'] not in seen]
 return min(remaining or catalog,key=lambda s:(avg.get(s['domain'],-1),-e.WEIGHTS[s['domain']],sum(r['id']==s['id'] for r in h)))['id']
def mentor(model,question):
 # fixed loopback, no proxy, no redirects; user installs and selects local model.
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*args,**kw):raise e.DrillError('Redirect refused')
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
 payload=json.dumps({'model':model,'stream':False,'prompt':'You are a CKA practice mentor. Explain only Kubernetes learning topics, never claim live execution, do not use recalled exam items. Do not grade. Question: '+question}).encode()
 req=urllib.request.Request('http://127.0.0.1:11434/api/generate',data=payload,headers={'Content-Type':'application/json'})
 try:
  with opener.open(req,timeout=120) as r:return json.load(r)['response']
 except (OSError,ValueError,KeyError) as err:raise e.DrillError('Local Ollama request failed: '+str(err)) from err

def main(argv=None):
 p=argparse.ArgumentParser(prog='kubedrill');p.add_argument('--version',action='version',version=__version__);sub=p.add_subparsers(dest='action',required=True)
 ls=sub.add_parser('list');ls.add_argument('--domain',choices=e.WEIGHTS);ls.add_argument('--difficulty',choices=['beginner','intermediate','advanced'])
 st=sub.add_parser('start');st.add_argument('id',nargs='?',default='CKA-TRB-001');st.add_argument('--replace',action='store_true');st.add_argument('--incident',action='store_true')
 cmd=sub.add_parser('run');cmd.add_argument('command',nargs=argparse.REMAINDER)
 for action in ('export','import'):
  io_cmd=sub.add_parser(action,help='Copy a virtual file to stdout or from stdin')
  io_cmd.add_argument('file')
 op=sub.add_parser('open',help='Start or resume a question and enter the simulator');op.add_argument('id');op.add_argument('--replace',action='store_true')
 mo=sub.add_parser('mock');mo.add_argument('--set',dest='group',choices=['all','original','new'],default='all')
 for c in ['shell','brief','hint','check','submit','solution','progress','recommend','mock-next','mock-results','live-grade','mcp']:sub.add_parser(c)
 da=sub.add_parser('dashboard');da.add_argument('--output',default='kubedrill-progress.html')
 me=sub.add_parser('mentor');me.add_argument('--model',required=True);me.add_argument('question')
 lv=sub.add_parser('live-start');lv.add_argument('id',default='CKA-TRB-001',nargs='?');lv.add_argument('--confirm-disposable',action='store_true')
 lc=sub.add_parser('live-cleanup');lc.add_argument('--confirm',action='store_true')
 a=p.parse_args(argv)
 try:
  if a.action=='list':
   for num,s in enumerate(e.scenarios(),1):
    if (not a.domain or s['domain']==a.domain) and (not a.difficulty or s['difficulty']==a.difficulty):print(f"{num:2}  {s['id']:12} {s['difficulty']:13} {s['domain']:16} {s['title']}")
  elif a.action=='start':
   if a.incident:print('Incident drill: minimize changes, preserve identity, verify recovery before closing the incident.')
   print(e.brief(start(a.id,a.replace)))
  elif a.action in ('export','import'):transfer(a.action,a.file)
  elif a.action=='open':
   question=e.resolve(a.id)
   current=e.load_state() if (e.home()/'session.json').exists() else None
   if not current or current['submitted'] or current['id']!=question or a.replace:start(question,a.replace)
   shell()
  elif a.action=='check':preview(e.load_state())
  elif a.action=='shell':shell()
  elif a.action=='run':
   s=e.load_state();line=' '.join(a.command) if len(a.command)==1 else shlex.join(a.command);print(e.command(s,line));e.save(s)
  elif a.action=='brief':print(e.brief(e.load_state()))
  elif a.action=='hint':
   s=e.load_state()
   if s['submitted']:raise e.DrillError('Already submitted. Use solution instead.')
   s['hints']+=1;e.save(s);print(e.scenario(s['id'])['hint'])
  elif a.action=='submit':show_report(e.submit(e.load_state()))
  elif a.action=='solution':
   s=e.load_state()
   if not s['submitted']:raise e.DrillError('Submit before viewing solutions')
   print('\n'.join(e.scenario(s['id'])['solution']))
  elif a.action=='progress':print(json.dumps(e.history(),indent=2))
  elif a.action=='recommend':print(recommend())
  elif a.action=='dashboard':print(dashboard(pathlib.Path(a.output)))
  elif a.action=='mentor':
   # Explicitly independent of examiner session; never sends cluster or history.
   print(mentor(a.model,a.question))
  elif a.action=='mock':start_mock(a.group)
  elif a.action=='mock-next':advance_mock()
  elif a.action=='mock-results':print(json.dumps(mock_results(json.loads((e.home()/'mock.json').read_text())),indent=2))
  elif a.action.startswith('live-'):
   from . import live
   if a.action=='live-start':
    if not a.confirm_disposable:raise e.DrillError('Explicit --confirm-disposable required')
    print(live.start(a.id))
   elif a.action=='live-grade':show_report(live.grade())
   else:
    if not a.confirm:raise e.DrillError('Explicit --confirm required')
    print(live.cleanup())
  elif a.action=='mcp':
   from .mcp import serve
   serve()
  return 0
 except (e.DrillError,ValueError,KeyError,TypeError,OSError) as err:print('error:',err,file=sys.stderr);return 1
