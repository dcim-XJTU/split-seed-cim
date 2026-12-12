# Split-Seed CIM

Digital RTL and verification code for **Split-Seed Accumulation With Bias Folding for Signed Bit-Serial SRAM Compute-in-Memory**.

Split-Seed makes each output bit final as it leaves the bit-serial loop. It corrects the incoming partial sum (the *seed*) before splitting it, preloads the low bits on the first activation plane, and adds only the high bits at writeback. For 128 rows and signed 8-bit operands, this reduces both the seed snapshot and the writeback adder from 32 to 24 bits per lane while retaining a 16-bit loop adder.

This repository includes two NAND readout mappings, five accumulator architectures, a dual-lane digital pipeline, and independent checks of the arithmetic and control logic. All test inputs are generated locally. No model downloads, process libraries, or commercial EDA tools are needed.

## Quick start

Run commands from the repository root. For a Python-only check, run `make model`. To reproduce the worked example in Figs. 2 and 3, run

```sh
make quick
```

The quick check runs the integer model, verifies both Wallace trees, and simulates two overlapping dot products. Look for the following line near the end of the output.

```text
PASS E9 FIFO write, E10 output 0x800000CD, E18 second output
```

Inspect the waveform in `build/trace/planes.vcd` or read the cycle-by-cycle register values in `build/trace/edges.json`. To run all checks, including the quick check, use

```sh
make check
```

### Requirements

| Task | Tools |
|---|---|
| Generate RTL and check the integer model | Python 3.9 or later and Make. Python scripts use the standard library only |
| Run the testbenches | Verilator with timing support, a C++ compiler, and Make |
| Run the formal and register checks | Yosys with the SAT solver |

Tested on macOS arm64 with Python 3.13.13, Verilator 5.054, and Yosys 0.71+post. To choose a Python interpreter, use `make PYTHON=python3.13 check`. Leave Python assertions enabled. Generated files stay under `build/`.

## Follow one dot product

For a raw 32-bit seed $S$, the register first stores $S' = (S+C) \bmod 2^{32}$. Folded uses $C=N+2^{B-1}-1$ and First-Use uses $C=2^{B-1}$, where $N$ is the row count and $B$ is the activation width. The split $S'=2^B H+L$ preserves any carry from the correction into $H$.

The first plane sets $r_0=L$. Each plane adds its recoded sum $v_b$ to $r_b$, emits the least significant bit of the sum, and shifts the signed sum right by one to obtain $r_{b+1}$. Later planes cannot change the emitted bits. The high field at writeback is $(H+r_B) \bmod 2^{32-B}$.

In the Folded W8A8 example, adding 255 to `0x800000FD` gives `0x800001FC`. The first plane adds 257 to 252, emits 1, and leaves a residue of 254. After eight planes, the residue is −1 and the low byte is `0xCD`. Decrementing the high field gives `0x800000CD`. The [trace checker](tools/trace.py) compares the RTL residue and emitted bits with the [integer walkthrough](tools/examples.py) after every plane.

## Generate synthesizable RTL

```sh
make rtl
verilator --lint-only --top-module folded_lsb_split_128x8a8_wallace \
  -f build/generated/folded_lsb_split_128x8a8_wallace/files.f
```

The [generator](tools/generate.py) emits a top-level wrapper, a matched Wallace tree, and a source list under `build/generated/<top>/`. Each tree uses the same module name, so compile one generated design at a time. To select First-Use with Shared carry-in, run

```sh
python3 -B tools/generate.py --side first --family carryin_shared --rows 128 --bits 8
```

| `--family` | RTL mode | Accumulation |
|---|---:|---|
| `lsb_split` (default) | 1 | Split-Seed preloads the corrected low bits on the first plane |
| `lsb_full` | 0 | LSB-Full adds the entire corrected seed at writeback |
| `carryin_shared` | 6 | Shared carry-in injects one seed bit per plane through the carry input |
| `classic` | 3 | Classic starts from the corrected seed and shifts each term by its plane index |
| `horner` | 2 | Horner processes the sign plane first and shifts the running sum left |

Use `--side folded` (default) or `--side first`. Weights are signed 8-bit integers. Supported pairs of `(--rows, --bits)` are (32, 8), (64, 8), (128, 8), (128, 4), and (128, 12). The five-mode simulation uses 128 rows and W8A8. The register check covers all five shapes.

## Digital interface

- **Readout** — The two lanes accept Boolean NAND outputs on `pp_u` and `pp_v`. Bit `col*N+row` is the complement of the AND of the weight bit at that column and the current activation bit for that row.
- **Plane transfer** — A plane transfers when `in_valid && in_ready`. Hold a blocked plane until accepted. Assert `first_dot` and `last_dot` on the first and last planes in processing order. Set `bit_index` to the actual activation bit position. Horner counts down from the sign plane. All other modes count up from bit 0.
- **Seed writes** — The active-low reset `rst_n` initializes the corrected seed for a raw seed of zero. With reset released, `seed_valid` writes both raw seeds independently of the plane handshake. Lane u takes `seed_data[31:0]`. Write the seed by the first plane's acceptance edge. On the next edge, the accumulator reads the corrected seed while the seed register can accept a new one.
- **Writeback** — A two-entry FIFO delivers `pair_o` as `{v,u}` when `out_valid && out_ready`. Each lane returns the low 32 bits of the seeded signed dot product. With continuous input and a ready sink, independent W8A8 dots start eight cycles apart and the sink receives each pair ten cycles after its first plane.

## Verification guide

| Target | What to inspect |
|---|---|
| `make model` | [Integer reference](model/arithmetic.py), [worked examples](tools/examples.py), and [compressor checks](tools/tree_certificate.py). The model exhausts all signed byte pairs for one row and tests extrema and random inputs across 42 arithmetic configurations |
| `make trace` | [Waveform testbench](tb/trace_tb.sv) for overlapping seed writes, snapshots, and FIFO capture in Figs. 2 and 3 |
| `make formal` | [One-step arithmetic proofs](formal/arith_step.sv) for Classic, LSB-Full, and Split-Seed on both mappings and eight planes. Separate induction checks cover [lane control](formal/lane_contract.sv) with abstract tree data and [FIFO order and capacity](formal/protocol.sv) with latency-matched abstract lanes |
| `make carryin` | [Cycle-by-cycle comparison](tb/carryin_tb.sv) of Split-Seed and Shared carry-in. Checks emitted bits, signed residues, and paired outputs with and without backpressure |
| `make sim` | [All ten mapping and mode combinations](tools/simulate.py) against signed integer dot products. A [feedback test](tb/chain_tb.sv) feeds actual hardware outputs into subsequent blocks using synthetic vectors |
| `make registers` | [Technology-independent register counts](tools/registers.py) for both mappings. Checks that two Split-Seed lanes save $2B$ flip-flop bits over LSB-Full and use the same number as Shared carry-in |

The main RTL consists of the [accumulator](rtl/plane_accumulator.sv), [dual-lane reducer](rtl/reducer.sv), [FIFO](rtl/fifo.v), and [generated Wallace tree](tools/heap.py). The [optional synthesis wrapper](rtl/acc_pareto_wrap.sv) registers the boundaries of an isolated accumulator pair.

The checks cover digital functionality, pipeline behavior, and register scaling. The physical implementation, workload traces, and area, timing, and energy datasets are outside the scope of this code release.
