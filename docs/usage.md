# Simulator syntax and semantics

`python -m kubedrill shell` accepts one command per line. `python -m kubedrill run 'kubectl ...'` accepts a quoted single command. Use the interactive shell to avoid host-shell quoting errors, particularly on Windows. Commands are tokenized with shlex, never executed. The default namespace is `default`; use `-n` or `-A`. `k` is an alias. The offline model has virtual files and selected redirections. It has no real API, asynchronous controllers, actual Linux processes, unrestricted host file access, pipelines, interactive container shell or arbitrary apply. See the [practice walkthrough](practice.md) for the terminal tools and editor. `get -o wide` and default output both use a simplified table.

Supported resources: Pod, Service, EndpointSlice, NetworkPolicy, Namespace, Deployment, Role, RoleBinding, ServiceAccount, PV, PVC, StatefulSet and ClusterIssuer. Aliases such as `svc`, `po`, `deploy`, `netpol` are recognized.

- `kubectl get pods,svc -A --show-labels`
- `kubectl -n payments get svc checkout -o yaml` (JSON output, YAML-compatible)
- `kubectl -n payments describe svc checkout` (structured JSON)
- `kubectl -n payments get endpointslice -l kubernetes.io/service-name=checkout`
- `kubectl -n payments patch svc checkout --type=merge -p '<JSON object>'`
- `kubectl -n payments patch svc checkout --type=json -p '<JSON patch array>'`
- Service also supports a narrow default strategic merge on selector and one port keyed by service port. General strategic merge is not implemented.
- `kubectl -n jobs scale deployment worker --replicas=3`
- `kubectl -n payments exec probe -- curl --max-time 5 http://HOST:PORT`
- `kubectl -n payments exec probe -- wget -T 5 -O- http://HOST:PORT`
- `kubectl -n payments exec probe -- nslookup HOST`
- `kubectl auth can-i list pods --as=system:serviceaccount:ops:reporter -n ops`

HTTP is modeled with selected curl and wget flags. Connectivity requires the correct Service or Pod destination, modeled listener port and applicable ingress or egress policy. Q8 models explicit same-namespace app selectors and numeric TCP ports. An egress rule with both database peers and both ports permits all four pairs and loses points. For grading, use the exact FQDN specified in the brief and the direct Pod IPs when requested. Successful/denied tests are credited only at the current state revision; any patch invalidates previous test evidence. A timeout in the networking model represents an ingress policy denial, not a general real-cluster diagnosis. Actual Kubernetes networking can behave differently. RBAC checks model the supplied Role and binding only; storage models Gi sizes, matching access modes and class. Q10 uses the supplied PV, PVC and Deployment templates. Change the requested size, hostPath and mountPath fields. The simulator models a static binding and the mount specification only. You can correct and reapply the workbooks even where a real cluster would require recreation. Deployment grading checks desired spec, not readiness. `submit` freezes a session and records partial credit. `solution` displays example commands after submitting; alternate valid supported patches are accepted. `hint` increments the local hint counter. `start --replace` explicitly discards an unfinished drill. Time is recorded without a deadline. Use one process per KUBEDRILL_HOME to avoid conflicting writes.
