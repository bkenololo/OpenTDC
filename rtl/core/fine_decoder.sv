`timescale 1ns / 1ps

// NOTE:
// A valid pattern does not guarantee correct acquisition.
// Metastability may produce an adjacent valid phase.

module fine_decoder (
    input logic [8:0] taps,

    output logic [4:0] phase,
    output logic       valid
);

  always_comb begin

    // Assume valid until proven otherwise
    valid = 1'b1;

    case (taps)

      9'b010101010: phase = 5'd0;
      9'b010101011: phase = 5'd1;
      9'b010101001: phase = 5'd2;
      9'b010101101: phase = 5'd3;
      9'b010100101: phase = 5'd4;
      9'b010110101: phase = 5'd5;
      9'b010010101: phase = 5'd6;
      9'b011010101: phase = 5'd7;
      9'b001010101: phase = 5'd8;

      9'b101010101: phase = 5'd9;
      9'b101010100: phase = 5'd10;
      9'b101010110: phase = 5'd11;
      9'b101010010: phase = 5'd12;
      9'b101011010: phase = 5'd13;
      9'b101001010: phase = 5'd14;
      9'b101101010: phase = 5'd15;
      9'b100101010: phase = 5'd16;
      9'b110101010: phase = 5'd17;

      default: begin
        phase = 5'd0;
        valid = 1'b0;
      end

    endcase

  end

endmodule

