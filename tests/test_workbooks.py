"""Run with python -m unittest discover -s tests -v. No cluster or native tools."""
import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from kubedrill import cli, engine as e, labs, workspace


class Workbooks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {'KUBEDRILL_HOME': folder.name})
        env.start()
        self.addCleanup(env.stop)

    def call(self, *args, keys=(), code=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), patch(
                'builtins.input', side_effect=keys):
            self.assertEqual(cli.main(list(args)), code, out.getvalue())
        return out.getvalue()

    def solve(self, n):
        s = e.initial(n)
        for line in e.scenario(s['id'])['solution']:
            e.command(s, line)
        self.assertEqual(e.grade(s)['earned'], e.grade(s)['possible'])
        return s

    def test_catalog_and_open(self):
        listing = self.call('list')
        self.assertEqual(len(listing.splitlines()), 10)
        self.assertIn('10  CKA-STO-002', listing)
        self.assertIn('Question 7', self.call('open','07',keys=['brief','exit']))
        self.assertIn('Active session', self.call('open','8',code=1))
        self.assertIn('Question 7',self.call('open','CKA-ARC-002',keys=['exit']))
        self.assertIn('Question 8',self.call('open','8','--replace',keys=['exit']))
        self.assertIn('Unknown question',self.call('open','11',code=1))

    def test_preview_is_read_only_all_ten(self):
        for n in range(1,11):
            with self.subTest(n=n):
                self.call('start',str(n),'--replace')
                before = e.load_state()
                self.assertIn('still open',self.call('check'))
                self.assertIn('still open',self.call('shell',keys=['check','exit']))
                self.assertEqual(before, e.load_state())
                self.assertEqual(e.history(), [])
                self.assertIn('Submit before',self.call('solution',code=1))
        self.call('submit')
        self.assertIn('Final report',self.call('check'))
        self.assertEqual(len(e.history()),1)
        self.call('submit',code=1)

    def test_qos_editor_resume_and_partial(self):
        keys=['vi pods-first.txt','i','exporter','Esc',':wq','check','exit']
        self.assertIn('20/30',self.call('open','6',keys=keys))
        keys=['vim pods-first.txt','G','o','sweeper','.','wq','check','exit']
        self.assertIn('30/30',self.call('shell',keys=keys))
        self.call('run','echo ledger >> pods-first.txt')
        self.assertIn('20/30',self.call('check'))
        self.call('run','echo sweeper >> pods-first.txt')
        self.assertIn('10/30',self.call('check'))
        self.call('run','echo nonsense > pods-first.txt')
        self.assertNotIn('30/30',self.call('check'))

    def test_editor_replace_discard_and_invalid_file(self):
        keys=['echo apple > fruit','vim fruit',':%s/apple/cherry/gp',':q!', 'cat fruit','exit']
        self.call('open','7',keys=keys)
        s=e.load_state()
        self.assertEqual(e.command(s,'cat fruit'),'apple')
        e.command(s,"vi -c '%s/apple/cherry/gp' -c wq fruit")
        self.assertEqual(e.command(s,'cat fruit'),'cherry')
        e.command(s,'echo bad > cluster-issuer.yaml')
        with self.assertRaises(e.DrillError):
            e.command(s,'k apply -f cluster-issuer.yaml')
        self.assertEqual(e.grade(s)['earned'],0)
        self.assertEqual(s['resources'],[])

    def test_files_roundtrip_original_scenarios(self):
        s=e.initial(4)
        for command in ['k -n jobs get deploy worker -o yaml > worker.yaml',
                        "vi -c '%s/100m/200m/g' -c wq worker.yaml",
                        'k apply -f worker.yaml','k -n jobs scale deploy worker --replicas 3']:
            e.command(s,command)
        self.assertEqual(e.grade(s)['earned'],15)
        e.command(s,"vi -c '%s/nginx/other/g' -c wq worker.yaml")
        with self.assertRaises(e.DrillError):
            e.command(s,'k apply -f worker.yaml')
        self.assertEqual(e.grade(s)['earned'],15)
        s=e.initial(5)
        e.command(s,'k get pv data-pv -o yaml > data.yaml')
        e.command(s,"vi -c '%s/local-manual/manual/g' -c wq data.yaml")
        e.command(s,'k apply -f data.yaml')
        self.assertEqual(e.grade(s)['earned'],10)

    def test_tmux_processes_persist(self):
        s=e.initial(8)
        for c in ['tmux new-session -s qa','tmux split-window -h','tmux select-pane -t 0',
                  'echo abc > test','tmux detach']:
            e.command(s,c)
        e.save(s)
        s=e.load_state()
        self.assertIn('2 panes',e.command(s,'tmux ls'))
        e.command(s,'tmux attach -t qa')
        self.assertIn('0: shell (active)',e.command(s,'tmux list-panes'))
        self.assertIn('shell qa:1',e.command(s,'ps -ef'))
        self.assertEqual(e.command(s,'cat test'),'abc')
        self.assertEqual(s['revision'],0)
        self.assertRaises(e.DrillError,e.command,s,'tmux select-pane -t 5')

    def test_helm_crd_gate_and_upgrade(self):
        s=e.initial(7)
        lines=e.scenario(s['id'])['solution']
        self.assertRaises(e.DrillError,e.command,s,lines[4])
        e.command(s,lines[1])
        self.assertRaises(e.DrillError,e.command,s,lines[2])
        e.command(s,lines[0])
        self.assertIn('cert-manager',e.command(s,'k get ns'))
        e.command(s,lines[2].split(' --set')[0])
        self.assertRaises(e.DrillError,e.command,s,lines[4])
        self.assertIn('false',e.command(s,'helm get values cert-manager -n cert-manager'))
        e.command(s,lines[2].replace('install','upgrade'))
        self.assertIn('deployed',e.command(s,'helm ls -A'))
        e.command(s,lines[4])
        e.command(s,lines[3])
        self.assertEqual(e.grade(s)['earned'],19)
        e.command(s,lines[4])
        self.assertEqual(e.grade(s)['earned'],25)
        self.assertIn('Order OK',e.grade(s)['order'])
        self.assertIn('lab-root',e.command(s,'k get clusterissuers'))
        s=e.initial(7)
        e.command(s,lines[1])
        e.command(s,lines[2]+' --create-namespace')
        self.assertEqual(e.grade(s)['earned'],15)

    def test_egress_needs_current_probes_and_exact_pairs(self):
        s=self.solve(8)
        e.command(s,'k apply -f egress.yaml')
        self.assertEqual(e.grade(s)['earned'],10)
        self.assertEqual([r['result'] for r in e.grade(s)['checks']][-3:],['unverified']*3)
        obj=json.loads(workspace.read(s,'egress.yaml'))
        rules=obj['spec']['egress']
        rules[0]['ports'].extend(rules[1]['ports'])
        rules[0]['to'].extend(rules[1]['to'])
        rules.pop()
        workspace.write(s,'egress.yaml',json.dumps(obj))
        e.command(s,'k apply -f egress.yaml')
        for command in e.scenario(s['id'])['solution'][-3:]:
            e.command(s,command)
        self.assertEqual(e.grade(s)['earned'],14)
        obj['spec']['egress']=[{}]
        workspace.write(s,'egress.yaml',json.dumps(obj))
        self.assertRaises(e.DrillError,e.command,s,'k apply -f egress.yaml')

    def test_statefulset_verification_is_revision_bound(self):
        s=e.initial(9)
        commands=e.scenario(s['id'])['solution']
        e.command(s,commands[-1])
        e.command(s,commands[1])
        self.assertEqual(e.grade(s)['earned'],12)
        self.assertNotIn('journal-1',e.command(s,commands[2]))
        self.assertEqual(e.grade(s)['earned'],15)
        e.command(s,'k -n project-cedar scale sts/journal --replicas 2')
        self.assertIn('journal-1',e.command(s,commands[2]))
        self.assertEqual(e.grade(s)['earned'],0)
        self.assertRaises(e.DrillError,e.command,s,'k -n project-cedar scale sts journal --replicas=999')

    def test_storage_order_recovery_and_binding(self):
        s=e.initial(10)
        lines=e.scenario(s['id'])['solution']
        for i in (0,2,5,3,1,6):
            e.command(s,lines[i])
        self.assertEqual(e.grade(s)['earned'],8)
        self.assertIn('Out of order',e.grade(s)['order'])
        for i in (1,3,6):
            e.command(s,lines[i])
        self.assertEqual(e.grade(s)['earned'],10)
        self.assertIn('Order OK',e.grade(s)['order'])
        e.command(s,"vi -c '%s/2Gi/1Gi/g' -c wq pv.yaml")
        e.command(s,lines[1])
        self.assertIn('Pending',e.command(s,'k -n project-dune get pvc'))
        self.assertFalse(labs.archive(s)['archive_bound'])

    def test_virtual_boundary(self):
        s=e.initial(7)
        before=copy.deepcopy(s)
        for cmd in ['cat /etc/passwd','cat ../../outside','vi -c wq /tmp/test','vi ../test',
                    'k apply -f https://invalid.test/file', 'echo stop > question.txt',
                    'echo nope > ../x', 'tmux run-shell whoami','bash -c date',
                    'helm repo add test https://invalid.test','ps aux | cat',
                    'k get ns ; whoami', 'k get pod --context other', "vi -c '!date' -c wq test"]:
            with self.subTest(cmd=cmd):
                self.assertRaises(e.DrillError,e.command,s,cmd)
                self.assertEqual(s,before)

    def test_mock_all_and_new(self):
        for args,n,raw in [([],10,200),(['--set','new'],5,100)]:
            self.assertIn(f'{n} tasks', self.call('mock',*args))
            self.call('mock-next',code=1)
            self.call('start','2','--replace',code=1)
            scores=[]
            for _ in range(n):
                s=e.load_state()
                if s['id'].endswith('-002'):
                    for line in e.scenario(s['id'])['solution']:
                        e.command(s,line)
                    e.save(s)
                self.call('check')
                scores.append(e.grade(s)['earned'])
                self.call('submit')
                interim=json.loads(self.call('mock-results'))
                self.assertEqual(interim['raw_earned'],sum(scores))
                self.call('mock-next')
            results=json.loads(self.call('mock-results'))
            self.assertTrue(results['finished'])
            self.assertEqual(len(results['reports']),n)
            self.assertEqual(results['raw_possible'],raw)
            self.assertEqual(results['possible'],100)
            self.assertEqual(results['earned'],sum(scores)*100/raw)
            self.assertLessEqual(results['earned'],100)

    def test_legacy_session(self):
        s=e.initial(1)
        for field in ['root','files','cwd','active','panes','events']:
            del s[field]
        e.save(s)
        self.assertIn('question.txt',self.call('shell',keys=['ls','exit']))
        self.assertEqual(e.load_state()['resources'],s['resources'])

    def test_external_editor_roundtrip(self):
        self.call('start','7')
        text = self.call('export','cluster-issuer.yaml')
        revised = text.replace('http://old.invalid/list',labs.ISSUER_URL)
        with patch('sys.stdin',io.StringIO(revised)):
            self.call('import','cluster-issuer.yaml')
        self.assertEqual(self.call('export','cluster-issuer.yaml'),revised)
        self.assertEqual(e.grade(e.load_state())['earned'],4)
        self.call('export','/etc/hosts',code=1)
        self.call('submit')
        with patch('sys.stdin',io.StringIO('x')):
            self.call('import','cluster-issuer.yaml',code=1)

    def test_unrecognized_names_do_not_score(self):
        s=e.initial(6)
        e.command(s,'echo example > pods-first.txt')
        self.assertEqual(e.grade(s)['earned'],0)

    def test_valid_yaml_when_extra_is_installed(self):
        try:
            import yaml
        except ImportError:
            with self.assertRaises(e.DrillError):
                labs.decode("kind: Pod\n")
        else:
            s=e.initial(7)
            original=json.loads(workspace.read(s,'cluster-issuer.yaml'))
            self.assertEqual(labs.decode(yaml.safe_dump(original)),original)
            self.assertRaises(e.DrillError, labs.decode,'test: &loop [*loop]')
