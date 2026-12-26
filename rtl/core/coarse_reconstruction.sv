`timescale 1ns / 1ps

module coarse_reconstruction (
    input logic [11:0] coarse_a,
    input logic [11:0] coarse_b,

    input logic [4:0] fine_phase,
    input logic       fine_valid,

    output logic [11:0] coarse,
    output logic        valid
);

  always_comb begin

    coarse = '0;
    valid  = 1'b0;

    if (fine_valid && (fine_phase < 5'd18)) begin

      valid = 1'b1;

      if (fine_phase < 5'd6) coarse = coarse_b;

      else if (fine_phase < 5'd15) coarse = coarse_a - 12'd1;

      else coarse = coarse_b - 12'd1;

    end

  end

endmodule
