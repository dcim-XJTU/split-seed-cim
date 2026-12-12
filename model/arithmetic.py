"""Independent integer checks of all recurrences and signed heap bounds."""

import random

MASK = (1 << 32) - 1


def check(weights, activations, a_bits, w_bits, seed):
    n = len(weights)
    width = w_bits + (n - 1).bit_length()
    q = [sum(w * ((a >> b) & 1) for w, a in zip(weights, activations))
         for b in range(a_bits)]
    u = [-value - n for value in q]
    dot = sum(w * a for w, a in zip(weights, activations))
    assert all(-(1 << (width-1)) <= x < (1 << (width-1)) for x in q + u)
    for first in (False, True):
        k = (1 << (a_bits-1)) if first else n + (1 << (a_bits-1)) - 1
        words = q[:-1] + [~q[-1]] if first else [~x for x in u[:-1]] + [u[-1]]
        assert (seed + k + sum(word << b for b, word in enumerate(words))) & MASK == (seed + dot) & MASK
        sign_bias = n << (w_bits-1)
        unsigned_words = [t+sign_bias for t in (q if first else u)]
        cap = (1 << width)-1
        assert all(0 <= value <= cap for value in unsigned_words)
        raw = unsigned_words[:-1]+[~unsigned_words[-1]] if first else [
            ~value for value in unsigned_words[:-1]]+[unsigned_words[-1]]
        bias_in_seed = k+sign_bias if first else k-sign_bias
        assert (seed+bias_in_seed+sum(word<<b for b,word in enumerate(raw))) & MASK == (seed+dot) & MASK
        h = 0
        for word in reversed(words):
            h = 2 * h + word
        assert -(1 << (width+a_bits-1)) <= h < (1 << (width+a_bits-1))
        initial = (seed + k) & MASK
        for split in (False, True):
            carry_width = max(width, a_bits+1) if split else width
            carry = initial % (1 << a_bits) if split else 0
            low = 0
            for b, word in enumerate(words):
                total = carry + word
                carry, bit = divmod(total, 2)
                low |= bit << b
                assert -(1 << (carry_width-1)) <= carry < (1 << (carry_width-1))
            tail = initial >> a_bits if split else 0
            result = ((tail + carry) << a_bits) | low
            if not split:
                result += initial
            assert result & MASK == (seed + dot) & MASK


if __name__ == '__main__':
    rng = random.Random(20261128)
    for ai in range(-128, 128):
        for wi in range(-128, 128):
            # An all-equal vector can be represented by its one weighted row,
            # but N also determines U's independent offset. Exercise N=1 here.
            check([wi], [ai], 8, 8, rng.getrandbits(32))
    for n in (1, 17, 32, 64, 128, 256, 512):
        for a_bits, w_bits in ((4, 4), (8, 4), (4, 8), (8, 8), (16, 8), (8, 16)):
            w_max = (1 << (w_bits-1))-1
            a_max = (1 << (a_bits-1))-1
            for a in (-a_max-1, -1, 0, 1, a_max):
                for w in (-w_max-1, -1, 0, 1, w_max):
                    for seed in (0, 0x7fffffff, 0x80000000, MASK):
                        check([w]*n, [a]*n, a_bits, w_bits, seed)
            for _ in range(128):
                weights = [rng.randint(-w_max-1, w_max) for _ in range(n)]
                activations = [rng.randint(-a_max-1, a_max) for _ in range(n)]
                check(weights, activations, a_bits, w_bits, rng.getrandbits(32))
    print('PASS arithmetic: 65,536 byte pairs plus signed extrema and mixed rows across 42 configurations')
