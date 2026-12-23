`timescale 1ns / 1ps

module coarse_counter (
    input  logic        clk,
    input  logic        reset_n,
    output logic [11:0] count
);

  // Partial carry prediction registers
  logic pre_low;
  logic pre_mid;
  logic pre_high;

  // Registered carry signals
  logic carry_3;
  logic carry_6;
  logic carry_9;

  always_ff @(posedge clk or negedge reset_n) begin
    if (!reset_n) begin
      count    <= '0;

      pre_low  <= 1'b0;
      pre_mid  <= 1'b0;
      pre_high <= 1'b0;

      carry_3  <= 1'b0;
      carry_6  <= 1'b0;
      carry_9  <= 1'b0;

    end else begin

      // Predict partial carry conditions
      pre_low <= (count[2:0] == 3'd5);
      pre_mid <= (count[5:3] == 3'd7);
      pre_high <= (count[8:6] == 3'd7);

      // Combine partial predictions
      carry_3 <= pre_low;
      carry_6 <= pre_low & pre_mid;
      carry_9 <= pre_low & pre_mid & pre_high;

      // Increment four independent counter groups
      count[2:0] <= count[2:0] + 3'd1;
      count[5:3] <= count[5:3] + {2'b00, carry_3};
      count[8:6] <= count[8:6] + {2'b00, carry_6};
      count[11:9] <= count[11:9] + {2'b00, carry_9};

    end
  end

endmodule

