// For each phase and polarity, check a symbolic transition of the actual RTL.
// No constraint is placed on the current residue, low bits, or Seed register.
module arith_step #(parameter FIRST_USE=0)(
    input clk, rst_n, valid, seed_valid,
    input [31:0] seed_data,
    input signed [14:0] q,
    input [2:0] phase
);
    localparam [31:0] K = FIRST_USE ? 128 : 255;
    wire first = phase == 0;
    wire last = phase == 7;
    wire [3:0] step = {1'b0,phase};
    wire [3:0] next_step = step + 1'b1;
    wire signed [31:0] q32 = {{17{q[14]}},q};
    wire signed [31:0] nand32 = -q32 - 32'sd128;
    wire signed [14:0] raw = FIRST_USE ? q : nand32[14:0];
    wire signed [31:0] raw32 = {{17{raw[14]}},raw};
    wire signed [31:0] term = ((FIRST_USE ?
        (last ? -q32 - 32'sd1 : q32) :
        (last ? -q32 - 32'sd128 : q32 + 32'sd127)) <<< phase);

    wire [31:0] cs, fs, ss, cacc, fd, sd, unused0, unused1, unused2;
    wire [31:0] cresult, fresult, sresult;
    wire [7:0] fl, sl;
    wire signed [14:0] fr, sr;
    wire cv, fv, sv;
    plane_accumulator #(.MODE(3),.FIRST_USE(FIRST_USE)) c(
        clk,rst_n,valid,first,last,last,seed_valid,phase,raw,seed_data,cv,cresult,
        cs,unused0,, ,cacc);
    plane_accumulator #(.MODE(0),.FIRST_USE(FIRST_USE)) f(
        clk,rst_n,valid,first,last,last,seed_valid,phase,raw,seed_data,fv,fresult,
        fs,fd,fr,fl,unused1);
    plane_accumulator #(.MODE(1),.FIRST_USE(FIRST_USE)) s(
        clk,rst_n,valid,first,last,last,seed_valid,phase,raw,seed_data,sv,sresult,
        ss,sd,sr,sl,unused2);

    function [31:0] prefix;
        input signed [14:0] residue;
        input [7:0] low;
        input integer processed;
        begin
            prefix = ($signed({{17{residue[14]}},residue}) <<< processed)
                   + ({24'b0,low} >> (8-processed));
        end
    endfunction

    wire [31:0] fprev = fd + prefix(fr,fl,step);
    wire [31:0] sprev = sd + prefix(sr,sl,step);
    wire [31:0] fnext = fd + prefix(fr,fl,next_step);
    wire [31:0] snext = sd + prefix(sr,sl,next_step);

    reg [31:0] next_cs, next_fs, next_ss, next_c, next_f, next_s, old_cresult, old_fresult, old_sresult;
    reg check_advance, check_hold, expected_valid, check_reset;
    always @(posedge clk) begin
        next_cs <= seed_valid ? seed_data+K : cs;
        next_fs <= seed_valid ? seed_data+K : fs;
        next_ss <= seed_valid ? seed_data+K : ss;
        next_c <= (first ? cs : cacc) + term;
        next_f <= (first ? fs : fprev) + term;
        next_s <= (first ? ss : sprev) + term;
        old_cresult <= cresult;
        old_fresult <= fresult;
        old_sresult <= sresult;
        check_advance <= valid && q <= 15'sd16256 && rst_n;
        check_hold <= !valid && rst_n;
        expected_valid <= valid && last && rst_n;
        check_reset <= !rst_n;
    end

    always @* begin
        if (q <= 15'sd16256) assert(raw32 == (FIRST_USE ? q32 : nand32));
        if (rst_n && !check_reset) begin
            assert(cs == next_cs && fs == next_fs && ss == next_ss);
            assert(cv == expected_valid && fv == expected_valid && sv == expected_valid);
            if (check_advance) begin
                assert(cacc == next_c && fnext == next_f && snext == next_s);
                if (last) assert(cresult == next_c && fresult == next_f && sresult == next_s);
            end
            if (check_hold) assert(cresult == old_cresult && fresult == old_fresult && sresult == old_sresult);
        end
        if (!rst_n || check_reset)
            assert(cs == K && fs == K && ss == K && !cv && !fv && !sv);
    end
endmodule
