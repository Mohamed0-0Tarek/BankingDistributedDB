import logging
import time
import uuid

from db import open_pool, close_pool, transfer, get_account

logging.basicConfig(level=logging.INFO)

SENDER, RECEIVER = "1000000001", "1000000002"
DURATION = 60

if __name__ == "__main__":
    open_pool()
    try:
        before = get_account(SENDER)[2]
        ok = dup = errors_count = 0
        start = time.time()
        print("running for", DURATION, "seconds - stop a node now...")

        while time.time() - start < DURATION:
            try:
                r = transfer(SENDER, RECEIVER, 1, str(uuid.uuid4()))
                if r["status"] == "ok":
                    ok += 1
                else:
                    dup += 1
            except Exception as e:
                errors_count += 1
                print("ERROR:", type(e).__name__, e)
            time.sleep(0.1)

        after = get_account(SENDER)[2]
        print("ok:", ok, "duplicate:", dup, "errors:", errors_count)
        print("sender before:", before, "after:", after, "expected:", before - ok)
        print("PASS" if errors_count == 0 and after == before - ok else "CHECK")
    finally:
        close_pool()