module acc_pareto_wrap #(
    parameter MODE=1
)(
    input clk, rst_n,
    input [29:0] plane_sum,
    input [1:0] valid, first, last, sign_plane, seed_valid,
    input [5:0] phase,
    input [63:0] seed_data,
    output reg [63:0] out_reg,
    output reg [1:0] out_valid,
    output reg [5:0] phase_echo
);
    reg [29:0] plane_q;
    reg [1:0] valid_q, first_q, last_q, sign_q, seed_valid_q;
    reg [5:0] phase_q;
    reg [63:0] seed_q;
    wire [63:0] result;
    wire [1:0] result_valid;

    always @(posedge clk) begin
        {plane_q, valid_q, first_q, last_q, sign_q, seed_valid_q, phase_q, seed_q}
            <= {plane_sum, valid, first, last, sign_plane, seed_valid, phase, seed_data};
        out_reg <= result;
        out_valid <= result_valid;
        // Preserve registered phase in every variant, including those that
        // don't use it to select a shift. This path is audited with all others.
        phase_echo <= phase_q;
    end

    plane_accumulator #(.MODE(MODE), .W(15), .B(8), .N(128)) acc_u
        (clk, rst_n, valid_q[0], first_q[0], last_q[0], sign_q[0], seed_valid_q[0],
         phase_q[2:0], plane_q[14:0], seed_q[31:0], result_valid[0], result[31:0]);
    plane_accumulator #(.MODE(MODE), .W(15), .B(8), .N(128)) acc_v
        (clk, rst_n, valid_q[1], first_q[1], last_q[1], sign_q[1], seed_valid_q[1],
         phase_q[5:3], plane_q[29:15], seed_q[63:32], result_valid[1], result[63:32]);
endmodule
