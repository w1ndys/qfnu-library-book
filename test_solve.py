"""End-to-end check of the production path: solve_slider() as get_ids_token uses it.

Verifies the shipped code (SETTLE wait + radial walk from u) rather than a bespoke
probe, and reports attempts per solve so a regression to the old "scan until it
works" behaviour is visible.
"""
import sys
import time

sys.path.insert(0, "py")

from ids_utils.slider_captcha import LOGIN_URL, new_session, solve_slider


def main(n=12):
    attempts, fails = [], []
    for i in range(n):
        sess = new_session()
        sess.get(LOGIN_URL, timeout=20)
        t0 = time.time()
        try:
            res = solve_slider(sess)
        except Exception as e:
            print(f"[{i}] EXCEPTION {e}", flush=True)
            fails.append(i)
            continue
        dt = time.time() - t0
        dbg = res.get("_debug", {})
        ok = res.get("errorCode") == 1
        if ok:
            attempts.append(dbg.get("attempts"))
        else:
            fails.append(i)
        print(f"[{i}] ok={ok} attempts={dbg.get('attempts')} move={dbg.get('move')} "
              f"u={dbg.get('u')} W={dbg.get('orig_w')} {dt:.1f}s", flush=True)
        time.sleep(0.3)

    print(f"\nsolved {len(attempts)}/{n}  failures={fails}")
    if attempts:
        print(f"attempts per solve: {attempts}  mean {sum(attempts)/len(attempts):.2f}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 12))
