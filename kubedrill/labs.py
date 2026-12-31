"""Extra offline resources and graders. All inputs act on the session dictionary."""
import json

from . import engine as e
from . import workspace as fs

REPO = 'https://charts.jetstack.io'
CHART = 'jetstack/cert-manager'
ISSUER_URL = 'https://pki.example.org/lab.crl'
STORAGE = 'project-dune'
NETWORK = 'project-otter'
WORK = 'project-cedar'
CLUSTER = {'PersistentVolume', 'ClusterIssuer', 'Namespace'}


def note(s, step):
    # Keep the last successful action for each step. Reapplying can repair order.
    events = s.setdefault('events', [])
    if step in events:
        events.remove(step)
    events.append(step)


def order(s, sc):
    desired = sc.get('order', [])
    events = [x for x in s.get('events', []) if x in desired]
    if not desired:
        return ''
    if desired[0]=='namespace' and 'release' in events and not s.get('release',{}).get('crds'):
        return 'Order pending | enable CRDs on the release before applying the issuer'
    expected = ' -> '.join(desired)
    if events == desired:
        return 'Order OK | ' + expected
    if events == desired[:len(events)]:
        return 'Order pending | next: ' + desired[len(events)] + ' | ' + expected
    return 'Out of order | saw ' + ' -> '.join(events) + ' | reapply: ' + expected


def namespace(s, name):
    if s['id'] != 'CKA-ARC-002' or name != 'cert-manager':
        raise e.DrillError('Only the requested cert-manager namespace can be created')
    if s.get('namespace'):
        raise e.DrillError('Namespace already exists')
    s['namespace'] = name
    note(s, 'namespace')
    s['revision'] += 1
    return 'namespace/cert-manager created'


def helm(s, args):
    if s['id'] != 'CKA-ARC-002':
        if args in (['list'], ['ls'], ['list', '-A'], ['ls', '-A']):
            return 'NAME  NAMESPACE  STATUS  CHART'
        raise e.DrillError('The offline chart is available in Question 7')
    if args[:2] == ['repo', 'add'] and len(args) == 4:
        if args[2] != 'jetstack' or args[3].rstrip('/') != REPO:
            raise e.DrillError('Only the bundled Jetstack chart repository is modeled')
        s['repo'] = REPO
        return 'jetstack added (offline)'
    if args in (['repo', 'list'], ['repo', 'ls']):
        return 'NAME  URL' + (f'\njetstack  {REPO}' if s.get('repo') else '')
    if args == ['repo', 'update'] and s.get('repo'):
        return 'Using bundled chart metadata (offline)'
    words, ns, flags, setting = [], 'default', set(), None
    it = iter(args)
    for arg in it:
        if arg in ('--namespace', '-n', '--set'):
            val = next(it, None)
            if not val:
                raise e.DrillError('Missing value for ' + arg)
            if arg == '--set':
                setting = val
            else:
                ns = val
        elif arg.startswith('--namespace='):
            ns = arg.split('=', 1)[1]
        elif arg.startswith('--set='):
            setting = arg.split('=', 1)[1]
        elif arg in ('--create-namespace', '--install', '--wait', '-A', '--all-namespaces'):
            flags.add(arg)
        elif arg.startswith('-'):
            raise e.DrillError('Unsupported Helm flag: ' + arg)
        else:
            words.append(arg)
    rel = s.get('release')
    if words in (['ls'], ['list']):
        show = rel and (ns == rel['namespace'] or flags & {'-A', '--all-namespaces'})
        return 'NAME  NAMESPACE  STATUS  CHART' + (
            f"\n{rel['name']}  {rel['namespace']}  deployed  {CHART}" if show else '')
    if words[:1] == ['status'] or words[:2] == ['get', 'values']:
        if not rel or ns != rel['namespace'] or words not in (
                ['status', rel['name']], ['get', 'values', rel['name']]):
            raise e.DrillError('Release not found in this namespace')
        if words[0] == 'get':
            return json.dumps({'crds': {'enabled': rel['crds']}})
        return f"NAME: {rel['name']}\nNAMESPACE: {ns}\nSTATUS: deployed (simulated)"
    if len(words) != 3 or words[0] not in ('install', 'upgrade') or words[2] != CHART:
        raise e.DrillError('Use helm install RELEASE jetstack/cert-manager -n NAMESPACE --set KEY=VALUE')
    action, name, chart = words
    if ns != 'cert-manager' or name != 'cert-manager':
        raise e.DrillError('Use the release name and namespace from the brief')
    if not s.get('repo'):
        raise e.DrillError('Register jetstack before installation')
    if setting not in (None, 'crds.enabled=true', 'crds.enabled=false'):
        raise e.DrillError('Only crds.enabled=true or false is modeled')
    if rel and action == 'install':
        raise e.DrillError('Already installed. Use helm upgrade to change the values.')
    if not rel and action == 'upgrade' and '--install' not in flags:
        raise e.DrillError('Install the release first or use upgrade --install')
    if not s.get('namespace'):
        if '--create-namespace' not in flags:
            raise e.DrillError('Create the namespace before installing the release')
        namespace(s, ns)
    enabled = setting == 'crds.enabled=true'
    if rel and rel['crds'] and not enabled:
        raise e.DrillError('Removing existing CRDs is outside this drill')
    s['release'] = dict(name=name, chart=chart, namespace=ns, crds=enabled)
    if not rel:
        note(s, 'release')
    s['revision'] += 1
    return f'{name} deployed (simulated). CRDs enabled: {enabled}'


def decode(text):
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        try:
            import yaml
        except ImportError:
            raise e.DrillError(f'Invalid JSON near line {exc.lineno}. Keep the JSON-style YAML or install PyYAML.') from exc
        try:
            obj = yaml.safe_load(text)
        except yaml.YAMLError as err:
            raise e.DrillError('Invalid YAML. Check indentation and quotes.') from err
    if not isinstance(obj, dict):
        raise e.DrillError('Expected a single object')
    # Do not admit YAML aliases with cycles, non-JSON types, or huge nested expansions.
    def inspect(value, depth, seen):
        if depth > 32:
            raise e.DrillError('Manifest nesting too deep')
        if isinstance(value, (dict, list)):
            if id(value) in seen:
                raise e.DrillError('YAML aliases are unsupported')
            seen.add(id(value))
            if isinstance(value, dict) and not all(isinstance(k, str) for k in value):
                raise e.DrillError('Use string field names')
            for child in value.values() if isinstance(value, dict) else value:
                inspect(child, depth+1, seen)
        elif value is not None and type(value) not in (str, int, float, bool):
            raise e.DrillError('Use JSON-compatible scalar values')
    inspect(obj, 0, set())
    return obj


def pairs(spec):
    """Reduce each egress rule to the Cartesian product of peers and ports."""
    result = set()
    for rule in spec['egress']:
        if set(rule) != {'to', 'ports'} or not rule['to'] or not rule['ports']:
            raise e.DrillError('Each egress rule needs explicit peers and TCP ports')
        for peer in rule['to']:
            app = e.value(peer, 'podSelector.matchLabels.app')
            if not isinstance(app, str) or not app or peer != {'podSelector': {'matchLabels': {'app': app}}}:
                raise e.DrillError('Use a same-namespace app label for each peer')
            for item in rule['ports']:
                port = item['port']
                if (set(item)-{'protocol','port'} or item.get('protocol','TCP') != 'TCP'
                        or type(port) is not int or not 0 < port < 65536):
                    raise e.DrillError('Use numbered TCP ports only')
                result.add((app, port))
    return result


def egress_allowed(s, src, dst, port):
    policy = e.find(s, 'NetworkPolicy', 'isolate-api', NETWORK)
    if not policy or src['metadata']['namespace'] != NETWORK:
        return True
    spec = policy['spec']
    if not e.matches(src['metadata']['labels'], spec['podSelector'].get('matchLabels', {})):
        return True
    return (dst['metadata']['namespace'] == NETWORK and
            (dst['metadata']['labels']['app'], port) in pairs(spec))


def valid_issuer(obj):
    return (e.value(obj, 'apiVersion') == 'cert-manager.io/v1' and
            e.value(obj, 'kind') == 'ClusterIssuer' and
            e.value(obj, 'metadata.name') == 'lab-root' and
            not e.value(obj, 'metadata.namespace') and
            e.value(obj, 'spec') == {'selfSigned': {'crlDistributionPoints': [ISSUER_URL]}})


def apply(s, name, namespace_flag):
    """Validate a single virtual file against the exercise's permitted changes."""
    obj = decode(fs.read(s, name))
    kind, meta, spec = obj['kind'], obj['metadata'], obj.get('spec')
    ns = meta.get('namespace', '' if kind in CLUSTER else namespace_flag or 'default')
    if namespace_flag and kind not in CLUSTER and ns != namespace_flag:
        raise e.DrillError('Manifest and requested namespace differ')
    if kind not in CLUSTER:
        meta['namespace'] = ns
    key = (kind, meta['name'], ns)
    current = e.find(s, *key)
    step = None
    if s['id'].endswith('-001') or kind == 'StatefulSet':
        if not current:
            raise e.DrillError('Apply only to an existing editable object in this drill')
        if 'status' in obj and obj['status'] == e.render_resource(s, current).get('status'):
            obj.pop('status')
            if 'status' in current:
                obj['status'] = current['status']
        e.validate_mutation(current, obj)
    elif s['id'] == 'CKA-ARC-002' and key == ('ClusterIssuer', 'lab-root', ''):
        if not s.get('release', {}).get('crds'):
            raise e.DrillError('Out of order: install the release with CRDs before applying an issuer')
        if obj['apiVersion'] != 'cert-manager.io/v1' or not isinstance(spec['selfSigned'], dict):
            raise e.DrillError('Expected a cert-manager.io/v1 self-signed issuer')
        step = 'issuer'
    elif s['id'] == 'CKA-NET-002' and key == ('NetworkPolicy', 'isolate-api', NETWORK):
        if (obj['apiVersion'] != 'networking.k8s.io/v1' or spec['policyTypes'] != ['Egress']
                or set(spec) != {'podSelector', 'policyTypes', 'egress'}
                or not isinstance(spec['egress'], list) or not isinstance(spec['podSelector'], dict)
                or set(spec['podSelector'])-{'matchLabels'}
                or not isinstance(spec['podSelector'].get('matchLabels', {}), dict)):
            raise e.DrillError('Use an Egress policy with matchLabels and egress rules')
        pairs(spec)
    elif s['id'] == 'CKA-STO-002' and key in {
            ('PersistentVolume', 'archive-pv', ''),
            ('PersistentVolumeClaim', 'archive-pvc', STORAGE),
            ('Deployment', 'archive', STORAGE)}:
        step = {'PersistentVolume':'pv', 'PersistentVolumeClaim':'pvc', 'Deployment':'deployment'}[kind]
        template = json.loads(e.scenario(s['id'])['files'][('deploy' if step == 'deployment' else step)+'.yaml'])
        # The workbooks expose only these fields. Protect labels, selectors and object identity.
        allowed = {
            'pv':['capacity.storage','hostPath.path'],
            'pvc':['resources.requests.storage'],
            'deployment':['template.spec.containers.0.volumeMounts.0.mountPath']
        }[step]
        for field in allowed:
            replacement = e.value(spec, field)
            if not isinstance(replacement, str) or not replacement:
                raise e.DrillError('Expected a nonempty string at spec.' + field)
            parent, leaf = field.rsplit('.', 1)
            e.value(template['spec'], parent)[leaf] = replacement
        if kind == 'PersistentVolume' and spec.get('storageClassName') == '':
            template['spec']['storageClassName'] = ''
        if template != obj or type(spec.get('replicas', 1)) is not int:
            raise e.DrillError('Keep the supplied structure, names, labels, access modes and image')
    else:
        raise e.DrillError('That object is outside the current exercise')
    if current:
        s['resources'][s['resources'].index(current)] = obj
    else:
        s['resources'].append(obj)
    if step:
        note(s, step)
    if kind == 'StatefulSet':
        reconcile(s, obj)
    s['revision'] += 1
    return f"{kind}/{meta['name']} " + ('configured' if current else 'created')


def reconcile(s, sts):
    """Model stable ordinals for the only StatefulSet in the catalog."""
    pods = [r for r in e.scenario(s['id'])['resources']
            if r['kind'] == 'Pod' and r['metadata']['name'].startswith('journal-')]
    s['resources'][:] = [r for r in s['resources'] if r not in pods]
    s['resources'].extend(pods[:sts['spec']['replicas']])


def archive(s):
    pv = e.find(s,'PersistentVolume','archive-pv','')
    pvc = e.find(s,'PersistentVolumeClaim','archive-pvc',STORAGE)
    dep = e.find(s,'Deployment','archive',STORAGE)
    vol = e.value(pv,'spec') or {}
    claim = e.value(pvc,'spec') or {}
    template = e.value(dep,'spec.template.spec') or {}
    cap = e.value(vol,'capacity.storage')
    req = e.value(claim,'resources.requests.storage')
    mode = ['ReadWriteOnce']
    match = (pv and pvc and claim.get('volumeName') == 'archive-pv'
             and vol.get('storageClassName','') == claim.get('storageClassName') == ''
             and vol.get('accessModes') == claim.get('accessModes') == mode)
    # Only whole-Gi values are part of this workbook.
    bound = (match and all(isinstance(v,str) and v.endswith('Gi') and v[:-2].isdigit()
                           and len(v) < 10 for v in (cap,req)) and int(cap[:-2]) >= int(req[:-2]) > 0)
    return {
        'archive_pv':cap == '2Gi' and e.value(vol,'hostPath.path') == '/srv/archive'
            and vol.get('accessModes') == mode and not vol.get('storageClassName'),
        'archive_pvc':req == '2Gi' and claim.get('volumeName') == 'archive-pv'
            and claim.get('accessModes') == mode and claim.get('storageClassName') == '',
        'archive_bound':bool(bound),
        'archive_mount':e.value(dep,'spec.replicas') == 1
            and e.value(template,'containers.0.image') == 'httpd:2-alpine'
            and e.value(template,'volumes.0.persistentVolumeClaim.claimName') == 'archive-pvc'
            and e.value(template,'containers.0.volumeMounts.0.name') == e.value(template,'volumes.0.name')
            and e.value(template,'containers.0.volumeMounts.0.mountPath') == '/mnt/archive',
        'archive_order':s.get('events') == ['pv','pvc','deployment']
    }


def evaluate(s, sc, key):
    if key.startswith('qos_'):
        lines = fs.read(s,'pods-first.txt').splitlines()
        wanted = {p['metadata']['name'] for p in sc['resources'] if p['status']['qosClass']=='BestEffort'}
        return {'qos_names':wanted <= set(lines), 'qos_only':bool(lines) and set(lines) <= wanted,
                'qos_lines':bool(lines) and set(lines) <= {p['metadata']['name'] for p in sc['resources']} and len(lines)==len(set(lines)) and
                    all(line and len(line.split()) == 1 and line == line.strip() for line in lines)}[key]
    if key.startswith('archive_'):
        return archive(s)[key]
    if key.startswith('sts_'):
        sts = e.find(s,'StatefulSet','journal',WORK)
        pods = [p for p in s['resources'] if p['kind']=='Pod']
        original = [p for p in sc['resources'] if p['metadata']['name'] in ('probe','journal-0')]
        ok = (e.value(sts,'spec.replicas') == 1)
        return {'sts_replicas':ok,'sts_pods':e.value(sts,'spec.template') == sc['resources'][0]['spec']['template']
                and len(pods)==2 and all(p in pods for p in original),
                'sts_read':ok and s.get('listed') == s['revision']}[key]
    if key.startswith('egress_'):
        policy = e.find(s,'NetworkPolicy','isolate-api',NETWORK)
        if not policy:
            return False
        spec = policy['spec']
        return {'egress_scope':spec['podSelector']=={'matchLabels':{'app':'api'}} and spec['policyTypes']==['Egress'],
                'egress_rules':pairs(spec)=={('db-a',1111),('db-b',2222)}}[key]
    rel = s.get('release', {})
    if key == 'issuer_file':
        try:
            return valid_issuer(decode(fs.read(s,'cluster-issuer.yaml')))
        except (e.DrillError, ValueError, TypeError, RecursionError):
            return False
    return {'helm_setup':s.get('repo') == REPO and s.get('namespace') == 'cert-manager',
            'helm_release':rel.get('chart') == CHART and rel.get('name') == rel.get('namespace') == 'cert-manager',
            'helm_crds':rel.get('crds', False),
            'issuer_live':s.get('events') == sc['order'] and valid_issuer(e.find(s,'ClusterIssuer','lab-root',''))}[key]
