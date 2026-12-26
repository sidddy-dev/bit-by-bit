Think of a core as one cook in a kitchen. One cook can only chop one thing at a time. Four cooks can chop four things at once.

Example: your API receives 4 login requests together, and checking each password hash takes 1 second of CPU work.
- 1 core: the checks share one core, so all 4 take about 4 seconds in total.
- 4 cores: each core takes one check, so all 4 finish in about 1 second.

```python
# cores.py
import hashlib, time
from concurrent.futures import ProcessPoolExecutor

def hash_password(password):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), b"salt", 2_000_000)

if __name__ == "__main__":
    passwords = ["alice", "bob", "carol", "dave"]

    for cores in (1, 4):
        start = time.time()
        with ProcessPoolExecutor(max_workers=cores) as pool:
            list(pool.map(hash_password, passwords))
        print(f"{cores} worker(s): {time.time() - start:.2f}s")
```

```bash
python3 cores.py
1 worker(s): 1.51s
4 worker(s): 0.20s
```

On a machine with at least 4 free cores, the second run should be much faster, though not always exactly 4 times.
More cores don't make one task faster here. A single password check still takes about the same time; you can just do more of them at once.


![alt text](../../Images/Linux/core.png)