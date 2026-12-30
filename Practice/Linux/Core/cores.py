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