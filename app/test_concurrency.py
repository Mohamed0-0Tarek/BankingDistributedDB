import logging
import uuid
from concurrent.futures import ThreadPoolExecutor

from db import open_pool, close_pool, transfer, get_account

logging.basicConfig(level=logging.INFO)

SENDER, RECEIVER = "1000000001", "1000000002"
N, AMOUNT = 20, 10

def one_transfer(_):
    return transfer(SENDER, RECEIVER, AMOUNT, str(uuid.uuid4()))

if __name__ == "__main__":
    open_pool()
    try:
        before = get_account(SENDER)[2]
        print("sender before:", before)

        with ThreadPoolExecutor(max_workers=N) as ex:
            results = list(ex.map(one_transfer, range(N)))

        after = get_account(SENDER)[2]
        ok = sum(1 for r in results if r["status"] == "ok")
        print("sender after: ", after)
        print("transfers ok: ", ok, "of", N)
        print("expected after:", before - N * AMOUNT)
        print("PASS" if after == before - N * AMOUNT and ok == N else "FAIL")
    finally:
        close_pool()