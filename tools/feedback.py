"""Drive the original FIFO feedback bench with synthetic integer blocks."""
import random
MASK = 0xffffffff


def pair(x):
    return (int(x[0]) & MASK) | ((int(x[1]) & MASK) << 32)


def encode(a, w):
    # Port convention is column-major bit cell readout with a NAND output.
    signals = []
    for b in range(8):
        word = 0
        for u in range(2):
            for c in range(8):
                for r in range(128):
                    term = (int(a[r]) >> b) & (int(w[u][r]) >> c) & 1
                    word |= (1 ^ term) << (1024*u + 128*c + r)
        signals.append(word)
    return signals


def make_fixture(work):
    rng = random.Random(48203)
    stimuli, entries = [], []

    def push(chain, kind, a, w, seed, golden):
        stimuli.extend(encode(a, w))
        entries.append((chain << 130) | (kind << 128) | (pair(seed) << 64) | pair(golden))

    # Each group interleaves eight independent four-block dot products.
    for group in range(2):
        tokens = [[rng.randint(-128, 127) for _ in range(512)] for _ in range(8)]
        weights = [[rng.randint(-128, 127) for _ in range(512)] for _ in range(2)]
        for block in range(4):
            lo, hi = block * 128, (block + 1) * 128
            for offset, token in enumerate(tokens):
                def dot(n):
                    return [sum(x*y for x, y in zip(token[:n], row[:n])) for row in weights]
                push(8*group+offset, int(block>0), token[lo:hi],
                     [row[lo:hi] for row in weights], dot(lo), dot(hi))
    a, w = [1]*128, [[127]*128, [-128]*128]
    seed, delta = [2**31-1, -2**31], [127*128, -128*128]
    push(16, 2, a, w, seed, [s+x for s,x in zip(seed,delta)])
    push(17, 2, a, w, [s-x for s,x in zip(seed,delta)], seed)
    assert len(entries)==66
    (work / 'beats.hex').write_text(''.join(f'{w:0512x}\n' for w in stimuli))
    (work / 'meta.hex').write_text(''.join(f'{w:034x}\n' for w in entries))
