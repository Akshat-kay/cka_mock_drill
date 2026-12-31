# Work through a question in KubeDrill

**Two prompts are involved.** Start Python in the VS Code terminal. After you see `kubedrill Q07>`, enter the practice commands there. The simulator works offline. All lab hostnames, resources, processes and files are fictional. You are already at the requested host. There is no SSH step.

## 1. Open a question

Open the folder containing `pyproject.toml` in VS Code. Choose **Terminal → New Terminal**. Use Python 3.10 or newer. On Windows you can substitute `py -3` for `python3`.

```sh
python3 -m kubedrill list
python3 -m kubedrill open 7
```

The second command combines `start` and `shell`. You can also use the ID, for example `python3 -m kubedrill open CKA-ARC-002`. Reopening the current question resumes it if still active. The table below gives a first inspection command for each question.

| Q | Task | First command at the practice prompt |
|---|---|---|
| 1 | Repair the checkout Service | `k -n payments get pods,svc --show-labels` |
| 2 | Repair the reader Role | `k -n ops get role reader -o yaml` |
| 3 | Restore authorized catalog traffic | `k -n catalog get svc,netpol -o yaml` |
| 4 | Adjust worker capacity | `k -n jobs get deploy worker -o yaml` |
| 5 | Bind an existing volume | `k get pv data-pv -o yaml` |
| 6 | Identify BestEffort Pods | `k -n project-lime get pods -o json` |
| 7 | Install cert-manager and create an issuer | `cat cluster-issuer.yaml` |
| 8 | Restrict API egress | `k -n project-otter get pods -o wide --show-labels` |
| 9 | Scale a StatefulSet | `k -n project-cedar describe pod journal-1` |
| 10 | Provision and mount static storage | `ls` |

## 2. Orient yourself and check progress

At the practice prompt enter these commands one at a time.

```text
brief
pwd
ls
cat question.txt
help
check
```

`check` prints points for each criterion. It keeps the attempt open, adds no hints and writes no history. Repeat it whenever you like. For a separate read-only view from the same project and state directory, use `python3 -m kubedrill check` in another terminal. Only one process should make changes.

| Display | What to do |
|---|---|
| pass | This criterion is satisfied. |
| fail | Compare the current object or saved file to the requirement. |
| unverified | The desired state is present. Run the requested list or probe again after the last change. |
| Order pending | The named prerequisite or verification is still missing. |
| Out of order | The storage files were applied in a different sequence. Apply them in the requested order to recover. |
| Order OK | The simulator observed the required resource events in order. |

Sequence is checked where the task requires it. Q7 needs a namespace before the release and enabled CRDs before the issuer. Q10 tracks each object's most recent successful apply. Q1, Q3, Q8 and Q9 require verification after the final change. Other steps can be done in any valid order. The simulator does not attempt to infer every keystroke. The prescribed storage sequence is a practice constraint.

## 3. Edit a file

The question directory is virtual. A file such as `/course/7/cluster-issuer.yaml` exists inside your session. Try these commands on a scratch file in any question.

```text
echo test > notes.txt
vi notes.txt
:%s/test/test2/gp
:wq
cat notes.txt
```

The output should be `test2`. Both `vi` and `vim` open a **line-based** editor. Press Enter after every command. To compose a list, open a file, enter `i`, type each line, then type a single dot or the word `Esc` on its own line and press Enter. Finish with `:wq`.

| Keys | Effect |
|---|---|
| `gg`, `G`, a line number, `j`, `k` | Move the selected line |
| `i`, `o`, `cc`, `dd` | Insert before, insert after, replace or delete a line |
| `:s/old/new/` or `:%s/old/new/g` | Replace a literal string on this line or across the file |
| `:%s#old/path#new/path#g` | Replace a path without escaping slashes |
| `:w`, `:wq`, `:q!` | Save, save and close, discard unsaved edits |

The editor prints line numbers and the selected line. It has no shell escapes, plugins, arbitrary Ex commands or regex substitution. Starter manifests use JSON syntax, which is valid YAML 1.2. Preserve the braces, quotes and commas when working without dependencies. Block YAML requires a local installation of PyYAML. Only one document can be applied at a time.

To edit an existing object in Q1–Q5, export it to a virtual file with `k -n jobs get deploy worker -o yaml > worker.yaml` in Q4, for example. Run `vi worker.yaml`, save, then `k apply -f worker.yaml`. Preserve protected fields and metadata. Recheck the result. Plain `>` replaces a virtual file and `>>` appends. Surround these operators with spaces.

### Use your real Vim or VS Code instead

First type `exit` in the simulator. Use these commands in a macOS or Linux terminal with Q7 active. They send a copy through standard output and read your edits back from standard input. The simulator never launches the editor. Use this only for your practice files.

```sh
workdir="$(mktemp -d)"
python3 -m kubedrill export cluster-issuer.yaml > "$workdir/cluster-issuer.yaml"
vi "$workdir/cluster-issuer.yaml"
python3 -m kubedrill import cluster-issuer.yaml < "$workdir/cluster-issuer.yaml"
python3 -m kubedrill shell
```

For VS Code, replace the `vi` line with `code --wait "$workdir/cluster-issuer.yaml"` or open the temporary file through **File → Open File**. Save and close it before importing. Import changes the virtual file. Run the appropriate `k apply -f` inside the simulator to update the resource.

## 4. Try the other tools

```text
tmux new -s lab
tmux split-window -h
tmux list-panes
tmux select-pane -t 0
ps aux
tmux detach
tmux ls
tmux attach -t lab
```

Simulated tmux maintains sessions, logical panes and an active pane marker in the prompt. The panes share one question and filesystem. There is no graphical split or background job execution. `ps`, `ps -ef` and `ps aux` show simulated processes. For a real split on a Mac with tmux installed, run `tmux new -s practice` in your **host terminal**, then use Ctrl+B followed by % and use a second pane for the read-only check command.

For optional native practice on macOS, the system includes `ps`. If you already use Homebrew, `brew install tmux vim helm` installs the other tools on your Mac. Check them from the host terminal with `tmux -V`, `vim --version`, `ps -ef` and `helm version`. Native tools are separate from the simulation. You do not need them to complete any of these questions.

Q7 has an offline chart model. Try `helm repo list` and `helm list -A`. After installation, inspect `helm status cert-manager -n cert-manager` and `helm get values cert-manager -n cert-manager`. If the release exists with incorrect values, use `helm upgrade`. The model supports one chart, a single Boolean value, and no network or actual certificate issuance. Run practice Helm commands only at the KubeDrill prompt.

<details>
<summary>Worked example with spoilers · Question 7 from start to finish</summary>

From the VS Code terminal, run `python3 -m kubedrill open 7` on a fresh attempt. At the practice prompt, enter the following. The lines beginning with a colon belong at the vi prompt.

```text
brief
check
kubectl create namespace cert-manager
helm repo add jetstack https://charts.jetstack.io
helm repo update
helm install cert-manager jetstack/cert-manager -n cert-manager --set crds.enabled=true
helm list -A
check
vi cluster-issuer.yaml
:%s#http://old.invalid/list#https://pki.example.org/lab.crl#g
:wq
check
kubectl apply -f cluster-issuer.yaml
kubectl get clusterissuer lab-root -o yaml
check
submit
```

On a fresh question the four checks should show 0, 15, 19 and 25 out of 25. The third check proves the distinction between writing a file and applying it. If you submitted, use `python3 -m kubedrill solution` in VS Code to compare with the reference.

</details>

## 5. Pause, finish or take a mock

- `hint` increments the hint count. `exit` leaves the question open with saved changes. `python3 -m kubedrill shell` returns to it.
- `submit` records the final score once and exits. Then run `python3 -m kubedrill solution` or `python3 -m kubedrill progress` outside the simulator.
- A single state folder holds one current attempt. Only use `open 9 --replace` if you intend to discard an unfinished standalone attempt. Use a separate `KUBEDRILL_HOME` folder for a second independent session.
- Run `python3 -m kubedrill mock` for all ten, `mock --set original` for Q1–5, or `mock --set new` for Q6–10. Finish your standalone attempt first.
- For each task run `python3 -m kubedrill shell`, work, run `check`, and type `submit`. Back in VS Code run `python3 -m kubedrill mock-next` after **every** submission, including the last. Use `python3 -m kubedrill mock-results` for the report. A mock cannot be overwritten with an unrelated standalone start.
- Each five-question set is worth 100 practice points. The full run has 200 raw points and a normalized score of 100 × earned / 200. The suggested time is 99 minutes total. The clock measures elapsed time without enforcing a deadline. These are practice scores only.

For more details see [supported syntax](usage.md).
