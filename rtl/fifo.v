module p8_weighted_result_fifo #(parameter W=32)(input clk,input rst_n,input push,input [W-1:0] din,
 output valid,input ready,output [W-1:0] dout);
 reg [W-1:0] data[0:1];reg wp,rp;reg [1:0] n;
 assign valid=n!=0;assign dout=data[rp];wire pop=valid&&ready;
 always @(posedge clk or negedge rst_n)begin
  if(!rst_n)begin wp<=0;rp<=0;n<=0;end
  else begin
   if(push)begin data[wp]<=din;wp<=!wp;end
   if(pop)rp<=!rp;
   case({push,pop})2'b10:n<=n+1'b1;2'b01:n<=n-1'b1;default:;endcase
  end
 end
endmodule
