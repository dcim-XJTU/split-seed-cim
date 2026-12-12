"""Integer and cycle-exact checks against Split-Seed and Shared carry-in."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

from generate import BUILD, ROOT, generate
MASK = 0xffffffff


def math_and_fixture(root):
    # Invariant for arbitrary signed 15-bit words: [-16384, 16383] is
    # closed under floor((carry + word + bit)/2). The 16-bit sum is bounded.
    assert (-16384 + -16384 + 0, 16383 + 16383 + 1) == (-32768, 32767)
    limits = {side: [0, 0] for side in ("folded", "first")}
    all_positive_weights = {side: [0, 0] for side in limits}
    wraps = 0
    rows = [0] * 4
    gold = []
    ext = (0, 0x7fffffff, 0x80000000, 0xffffffff, 0x123456fe, 0x123456aa, 0x12345655)
    scenarios = [(a, ext[i % len(ext)]) for i, a in enumerate(range(-128, 128))]
    # These seed writes make the corrected low byte all-zero or all-one
    # for the matching polarity and reach both analytical extremes.
    scenarios += [(-128, 1), (127, 0), (-128, 128), (127, 127)]
    for index, (a, u_seed) in enumerate(scenarios):
        activations, weights = (a, 127 if a == -128 else -a), (127, -128)
        seeds = (u_seed, ext[(index + 2) % len(ext)])
        expected = 0
        for lane, (activation, weight, seed) in enumerate(zip(activations, weights, seeds)):
            dot = 128 * activation * weight
            wraps += not -(2**31) <= (seed if seed < 2**31 else seed - 2**32) + dot < 2**31
            expected |= ((seed + dot) & MASK) << (32 * lane)
            q = [128 * weight * (activation >> phase & 1) for phase in range(8)]
            for side, k in (("folded", 255), ("first", 128)):
                word = ([x + 127 for x in q[:-1]] + [-q[-1] - 128]) if side == "folded" else q[:-1] + [~q[-1]]
                corrected = (seed + k) & MASK
                low = corrected & 255
                r1, r6 = low, 0
                emitted = 0
                for phase, w in enumerate(word):
                    total6 = r6 + w + (low >> phase & 1)
                    assert -32768 <= total6 <= 32767
                    mn, mx = limits[side]
                    limits[side] = [min(mn, total6), max(mx, total6)]
                    if weight == 127:
                        mn, mx = all_positive_weights[side]
                        all_positive_weights[side] = [min(mn, total6), max(mx, total6)]
                    r6, bit6 = divmod(total6, 2)
                    r1, bit1 = divmod(r1 + w, 2)
                    assert bit1 == bit6 and r1 - r6 == low >> (phase + 1)
                    emitted |= bit6 << phase
                assert ((((corrected >> 8) + r6) << 8) | emitted) & MASK == (seed + dot) & MASK
        gold.append(expected)
        for phase in range(8):
            pp = 0
            for lane, (activation, weight) in enumerate(zip(activations, weights)):
                for column in range(8):
                    nand = 1 ^ ((activation >> phase) & (weight >> column) & 1)
                    pp |= nand * ((1 << 128) - 1) << (1024 * (1 - lane) + 128 * column)
            seed_word = (seeds[1] << 32) | seeds[0]
            seed_write = phase == 0 or (phase == 3 and index % 3 == 0)
            if phase == 3 and seed_write:
                seed_word = 0x89ABCDEF01234567
            rows.append((3 << 2119) | (pp << 71) | (phase << 68) | (int(phase == 0) << 67)
                        | (int(phase == 7) << 66) | (int(seed_write) << 65) | (seed_word << 1) | 1)
    rows.extend([1 << 2120 | 1] * 20)
    for name, values in (("extrema_trace.hex", rows), ("extrema_gold.hex", gold)):
        (root / name).write_text("".join(f"{n:x}\n" for n in values))
    assert wraps > 0
    for side, bounds in (("folded", [(127, 16383)] * 7 + [(-16384, -128)]),
                         ("first", [(0, 16256)] * 7 + [(-16257, -1)])):
        lo_carry = hi_carry = 0
        totals = []
        for lo_word, hi_word in bounds:
            lo_total, hi_total = lo_carry + lo_word, hi_carry + hi_word + 1
            totals.append((lo_total, hi_total))
            lo_carry, hi_carry = lo_total // 2, hi_total // 2
        assert all_positive_weights[side] == [min(p[0] for p in totals), max(p[1] for p in totals)]
    return limits, all_positive_weights, wraps

def run(args, path, cwd):
    env = dict(os.environ, TMPDIR=str(cwd), TMP=str(cwd), TEMP=str(cwd))
    with path.open("w") as log:
        subprocess.run(list(map(str, args)), cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT,
                       check=True, timeout=210)

def main():
    sim = BUILD / "carryin"
    sim.mkdir(parents=True, exist_ok=True)
    limits, plus127, wraps = math_and_fixture(sim)
    rows = []
    for side in ("folded", "first"):
        name1, top1, sources, _ = generate(side, "lsb_split")
        name6, top6, sources6, _ = generate(side, "carryin_shared")
        assert sources[1:3] == sources6[1:3] and sources[-1] == sources6[-1]
        assert sources[3].read_bytes() == sources6[3].read_bytes()
        dest = sim / side
        dest.mkdir(exist_ok=True)
        run(["verilator", "--binary", "--timing", "--top-module", "carryin_tb", "--Wno-fatal",
             "-j", "4", "--Mdir", dest / "obj", f"+define+MODE1_TOP={top1}", f"+define+MODE6_TOP={top6}",
             *sources, sources6[0], ROOT / "tb/carryin_tb.sv"], dest / "compile.log", dest)
        case = "extrema"
        trace = sim / f"{case}_trace.hex"
        golden = sim / f"{case}_gold.hex"
        beats, count = [len(path.read_text().splitlines()) for path in (trace, golden)]
        assert count == 260
        for stall in (0, 1):
            log = dest / f"{case}_{stall}.log"
            run([dest / "obj/Vcarryin_tb", f"+TRACE={trace}", f"+GOLD={golden}", f"+BEATS={beats}",
                 f"+COUNT={count}", f"+STALL={stall}"], log, dest)
            passed = next(line for line in log.read_text().splitlines() if line.startswith("PASS RTL"))
            print(side, case, passed, flush=True)
            rows.append(dict(side=side, case=case, backpressure=bool(stall), result=passed,
                             inputs={path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                                     for path in (trace, golden)}))
    (sim / "rtl_validation.json").write_text(json.dumps(dict(signed_16bit_bound=[-32768, 32767],
        extrema_expected_total_range=limits, all_plus127_total_range=plus127, signed_wraps=wraps, rows=rows), indent=2) + "\n")

if __name__ == "__main__":
    main()
