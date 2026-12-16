"""Cloud side: decrypt jobs/*.enc, answer each prompt with the CPU student, write results/<name>.enc, delete the job.
Prints counts only (the repo is public; logs are public)."""
import json, os, pathlib, subprocess, time, urllib.request

KEY = os.environ['JOB_KEY']


def crypt(data, decrypt):
    args = ['openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-iter', '200000', '-pass', 'env:JOB_KEY'] + (['-d'] if decrypt else [])
    return subprocess.run(args, input=data, capture_output=True, check=True, env={**os.environ, 'JOB_KEY': KEY}).stdout


def ask(prompt, opts):
    body = json.dumps({'model': 'qwen2.5:7b-instruct', 'prompt': prompt, 'stream': False,
                       'options': {'num_predict': 1024, 'temperature': 0, **opts}}).encode()
    rq = urllib.request.Request('http://127.0.0.1:11434/api/generate', data=body, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(rq, timeout=1800) as r:
        return json.loads(r.read()).get('response', '')


start = time.time()
for job in sorted(pathlib.Path('jobs').glob('*.enc')):
    items = json.loads(crypt(job.read_bytes(), True))
    out = {}
    for it in items:
        if time.time() - start > 4.5 * 3600:      # stay inside the 5 h job limit; the rest waits for the next run
            break
        try:
            out[it['id']] = ask(it['prompt'], it.get('options') or {})
        except Exception:
            out[it['id']] = None
    pathlib.Path('results').mkdir(exist_ok=True)
    pathlib.Path('results', job.stem + '.enc').write_bytes(crypt(json.dumps(out).encode(), False))
    left = [it for it in items if it['id'] not in out]
    if left:
        job.write_bytes(crypt(json.dumps(left).encode(), False))
    else:
        job.unlink()
    print('%s: %d answered, %d left' % (job.stem, len(out), len(left)))
