// Abstract only the lane payload and valid pipeline. Keep the actual top and FIFO.
module study_lane #(
    parameter N=128, W=8, B=8, FIRST_USE=0, MODE=1, ZERO_PLANE=0
)(
    input clk,rst_n,valid,
    input [N*W-1:0] pp,
    input [$clog2(B)-1:0] phase,
    input first,last,seed_valid,zero_plane,
    input [31:0] seed_data,
    output reg out_valid,
    output reg [31:0] result
);
    reg last_tree;
    reg payload_tree;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            last_tree <= 0;
            out_valid <= 0;
        end else begin
            last_tree <= valid && last;
            out_valid <= last_tree;
        end
    end
    always @(posedge clk) begin
        if (valid && last) payload_tree <= pp[0];
        if (last_tree) result <= {31'b0,payload_tree};
    end
endmodule

module protocol(input clk,rst_n,in_valid,out_ready,input [1:0] token);
    reg [2:0] phase;
    wire first = phase == 0;
    wire last = phase == 7;
    wire in_ready,out_valid;
    wire [63:0] pair_o;
    wire accept = in_ready && in_valid;
    wire pop = out_valid && out_ready;
    wire [1:0] reserved, fifo_n;
    wire push, uvalid, vvalid;
    wire [63:0] data0, data1;
    wire rp, wp;
    study_top dut(clk,rst_n,in_valid,in_ready,{1023'b0,token[0]},{1023'b0,token[1]},
        phase,first,last,1'b0,64'b0,out_valid,out_ready,pair_o,1'b0,
        reserved,fifo_n,push,uvalid,vvalid,data0,data1,rp,wp);

    // Independent FIFO scoreboard. The first queued token is always in head.
    reg [1:0] q_count;
    reg [1:0] head, tail;
    reg [1:0] complete;
    reg [1:0] last_token_0, last_token_1;
    reg seen_clock = 1'b0;
    always @(posedge clk) begin
        if (!seen_clock) assume(!rst_n);
        seen_clock <= 1'b1;
    end
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            phase <= 0;
            q_count <= 0;
            complete <= 0;
        end else begin
            if (accept) phase <= phase + 1'b1;
            complete <= {complete[0],accept && last};
            case ({complete[1],pop})
                2'b10: q_count <= q_count + 1'b1;
                2'b01: q_count <= q_count - 1'b1;
                default: ;
            endcase
        end
    end
    always @(posedge clk) begin
        if (accept && last) last_token_0 <= token;
        if (complete[0]) last_token_1 <= last_token_0;
        case ({complete[1],pop})
            2'b10: if (q_count == 0) head <= last_token_1; else tail <= last_token_1;
            2'b01: if (q_count == 2) head <= tail;
            2'b11: if (q_count == 2) begin head <= tail; tail <= last_token_1; end
                   else head <= last_token_1;
            default: ;
        endcase
    end

    wire [1:0] d0 = {data0[32],data0[0]};
    wire [1:0] d1 = {data1[32],data1[0]};
    always @* if (seen_clock && rst_n) begin
        assert(push == complete[1] && uvalid == vvalid);
        assert(q_count == fifo_n && q_count <= 2);
        assert(reserved <= 2);
        assert({1'b0,reserved} == {1'b0,q_count} + complete[0] + complete[1] + (phase != 0));
        assert(!(push && !pop && q_count == 2));
        assert(out_valid == (q_count != 0));
        assert(wp == (rp ^ q_count[0]));
        if (q_count != 0) assert(head == (rp ? d1 : d0));
        if (q_count == 2) assert(tail == (rp ? d0 : d1));
        if (out_valid) assert({pair_o[32],pair_o[0]} == head);
        if (!first) assert(in_ready);
        if (first) assert(in_ready == (reserved < 2));
        assert(!(complete[1] && complete[0]));
        if (complete[0]) assert(phase == 0);
        if (complete[1]) assert(phase <= 1);
    end
endmodule
