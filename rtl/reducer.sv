module study_lane #(
    parameter N=128, W=8, B=8, FIRST_USE=0, MODE=1, ZERO_PLANE=0
)(
    input clk,rst_n,valid,
    input [N*W-1:0] pp,
    input [$clog2(B)-1:0] phase,
    input first,last,seed_valid,zero_plane,
    input [31:0] seed_data,
    output out_valid,
    output [31:0] result
);
    localparam SW = W+$clog2(N);
    wire [N*W-1:0] rows;
    for (genvar row=0; row<N; row=row+1) begin: r
        for (genvar col=0; col<W; col=col+1) begin: c
            assign rows[row*W+col] = pp[col*N+row];
        end
    end

    wire tree_valid;
    wire signed [SW-1:0] sum;
    study_tree tree(clk,rst_n,valid,rows,ZERO_PLANE && zero_plane,tree_valid,sum);
    reg [$clog2(B)-1:0] saved_phase;
    reg saved_first,saved_last,saved_zero;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            saved_phase <= 0;
            saved_first <= 0;
            saved_last <= 0;
            saved_zero <= 0;
        end else begin
            saved_phase <= phase;
            saved_first <= first;
            saved_last <= last;
            saved_zero <= zero_plane;
        end
    end
    localparam signed [SW-1:0] ZERO_SUM = FIRST_USE ? 0 : -N;
    wire signed [SW-1:0] selected_sum = ZERO_PLANE && saved_zero ? ZERO_SUM : sum;
    plane_accumulator #(.FIRST_USE(FIRST_USE),.MODE(MODE),.W(SW),.B(B),.N(N))
        acc(clk,rst_n,tree_valid,saved_first,saved_last,saved_phase == $clog2(B)'(B-1),
            seed_valid,saved_phase,selected_sum,seed_data,out_valid,result);
endmodule

module study_top #(
    parameter N=128,W=8,B=8,FIRST_USE=0,MODE=1,ZERO_PLANE=0
)(
    input clk,rst_n,in_valid,
    output in_ready,
    input [N*W-1:0] pp_u,pp_v,
    input [$clog2(B)-1:0] bit_index,
    input first_dot,last_dot,seed_valid,
    input [63:0] seed_data,
    output out_valid,
    input out_ready,
    output [63:0] pair_o,
    input zero_plane
);
    localparam [$clog2(B)-1:0] START = MODE == 2 ? $clog2(B)'(B-1) : 0;
    reg [1:0] reserved;
    wire start = first_dot && bit_index == START;
    assign in_ready = !start || reserved < 2;
    wire accept = in_valid && in_ready;
    wire pop = out_valid && out_ready;
    wire uv,vv;
    wire [31:0] u,v;
    study_lane #(N,W,B,FIRST_USE,MODE,ZERO_PLANE) ucore(
        clk,rst_n,accept,pp_u,bit_index,first_dot,last_dot,seed_valid,zero_plane,seed_data[31:0],uv,u);
    study_lane #(N,W,B,FIRST_USE,MODE,ZERO_PLANE) vcore(
        clk,rst_n,accept,pp_v,bit_index,first_dot,last_dot,seed_valid,zero_plane,seed_data[63:32],vv,v);
    p8_weighted_result_fifo #(.W(64)) hold_pair(clk,rst_n,uv,{v,u},out_valid,out_ready,pair_o);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) reserved <= 0;
        else case ({accept && start,pop})
            2'b10: reserved <= reserved+1'b1;
            2'b01: reserved <= reserved-1'b1;
            default: ;
        endcase
    end
endmodule
