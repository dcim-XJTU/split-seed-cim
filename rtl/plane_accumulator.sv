// MODE 0: LSB-first carry extraction, with full Seed merged in the FIFO cycle.
// MODE 1: LSB-first carry extraction seeded with the low byte; merge 24 high bits.
// MODE 6: Each Seed bit enters carry-in, reusing the low result register.
// MODE 2: MSB-first Horner, with full Seed merged in the FIFO cycle.
module plane_accumulator #(
    parameter FIRST_USE=0, parameter MODE=1,
    parameter W=15, parameter B=8, parameter N=128
)(
    input clk, rst_n, valid, first, last, sign_plane, seed_valid,
    input [$clog2(B)-1:0] phase,
    input signed [W-1:0] plane_sum,
    input [31:0] seed_data,
    output reg out_valid,
    output [31:0] result
);
    localparam [31:0] K = FIRST_USE ? (32'd1 << (B-1)) : N + (32'd1 << (B-1)) - 1;
    wire signed [W-1:0] word = (sign_plane == (FIRST_USE != 0)) ? ~plane_sum : plane_sum;
    reg [31:0] seed;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            seed <= K;
            out_valid <= 1'b0;
        end else begin
            if (seed_valid) seed <= seed_data + K;
            out_valid <= valid && last;
        end
    end

    generate if (MODE == 3) begin: variable_shift
        reg [31:0] acc, dot;
        wire [31:0] term = {{(32-W){word[W-1]}},word} << phase;
        wire [31:0] next_acc = (first ? seed : acc) + term;
        always @(posedge clk) begin
            if (valid) begin
                acc <= next_acc;
                if (last) dot <= next_acc;
            end
        end
        assign result = dot;
    end else if (MODE == 2) begin: horner
        localparam H = W+B;
        reg signed [H-1:0] acc;
        reg [31:0] dot_seed;
        always @(posedge clk) begin
            if (valid) begin
                acc <= (first ? {H{1'b0}} : acc << 1) + {{B{word[W-1]}}, word};
                if (first) dot_seed <= seed;
            end
        end
        assign result = dot_seed + {{(32-H){acc[H-1]}},acc};
    end else if (MODE == 6) begin: shared_seed
        localparam R = W;
        reg signed [R-1:0] carry;
        reg [B-1:0] low;
        reg [31-B:0] dot_seed;
        wire l_bit = first ? seed[0] : low[0];
        wire signed [R-1:0] carry_in = first ? {R{1'b0}} : carry;
        // The constant low operand bit generates a carry of l_bit into
        // the one shared adder. The discarded bit requires no sum logic.
        wire [R+1:0] add = {carry_in[R-1],carry_in,1'b1} + {word[W-1],word,l_bit};
        wire signed [R:0] total = add[R+1:1];
        always @(posedge clk) begin
            if (valid) begin
                carry <= total[R:1];
                // Unconsumed seed bits shift out as final result bits shift in.
                low <= first ? {total[0],seed[B-1:1]} : {total[0],low[B-1:1]};
                if (first) dot_seed <= seed[31:B];
            end
        end
        wire [31-B:0] high = dot_seed + {{(32-B-R){carry[R-1]}},carry};
        assign result = {high,low};
    end else begin: serial
        // After each addition, the low bit is final. The upper signed bits
        // feed the next plane, including for negative intermediate values.
        localparam R = MODE == 1 && B+1 > W ? B+1 : W;
        reg signed [R-1:0] carry;
        reg [B-1:0] low;
        localparam SEED_W = MODE == 1 ? 32-B : 32;
        reg [SEED_W-1:0] dot_seed;
        wire signed [R-1:0] carry_in = first
            ? (MODE == 1 ? $signed({{(R-B){1'b0}},seed[B-1:0]}) : {R{1'b0}})
            : carry;
        wire signed [R:0] total = {{1{carry_in[R-1]}},carry_in} + {{(R+1-W){word[W-1]}},word};
        always @(posedge clk) begin
            if (valid) begin
                carry <= total[R:1];
                low <= {total[0],low[B-1:1]};
                if (first) dot_seed <= seed[31:32-SEED_W];
            end
        end
        if (MODE == 1) begin: split_seed
            wire [31-B:0] high = dot_seed + {{(32-B-R){carry[R-1]}},carry};
            assign result = {high,low};
        end else begin: full_seed
            assign result = dot_seed + {{(32-B-W){carry[W-1]}},carry,low};
        end
    end endgenerate
endmodule
