# Scenario as code

Copy an existing JSON file in `kubedrill/scenarios`. Keep a unique ID, a primary CKA domain, title, difficulty, positive minutes and points, a candidate-facing brief without spoilers, resource objects, checks, reference solution and hint. `live` must be false unless a real runner explicitly supports it. Do not copy real exam questions.

Example check:

```json
{"label":"Service port preserved","points":5,"resource":"Service","name":"checkout","namespace":"payments","path":"spec.ports.0.port","equals":8080}
```

Check variants include `probe` (namespace/source/target/port/allowed, optional direct IPs), `auth` (existing RBAC drill only), and `binding` (existing storage drill only). Engine has fixed assumptions for certain drills, including role names and Pod IPs. New variants require changes to engine/tests. Each numbered set has one task per domain. IDs ending in 001 form the original set and 002 the second. The list sorts first by set and then by descending domain weight. Maintain the mapping of question numbers to virtual paths when changing that order. A full mock scales both sets to 100. See tests/test_workbooks.py for the scoring and sequence tests.

The optional files map seeds virtual filenames with text. The optional order array gives the named event sequence. Record events only after successful changes. Use a test field for the additional validators in kubedrill/labs.py. Check both saved file contents and applied state when required. Keep simulated user commands inside the model. Do not invoke a host shell or edit the real kubeconfig.

Each initial state must be below full score and a tested supported reference solution must achieve full score. Include negative tests that reject incomplete fixes, excessive access and stale verification. Do not assume CNI enforcement or readiness from manifests alone. Live exercises require integration tests with a healthy baseline, injected failure, successful remediation, negative tests, cleanup, and exact supported versions.
