`timescale 1ps / 1ps

// Ideal free-running ring oscillator.
// Simulation only -- not synthesizable.
// Phase convention matches Python model FreeRunningRO
// with initial_phase = 0.

module ro_model #(
    parameter int STAGE_DELAY_PS = 50
) (
    output logic [8:0] ro_taps
);

  integer tap_index;

  initial begin

    ro_taps   = 9'b010101010;
    tap_index = 0;

    forever begin

      #(STAGE_DELAY_PS);

      ro_taps[tap_index] = ~ro_taps[tap_index];

      if (tap_index == 8) tap_index = 0;
      else tap_index = tap_index + 1;

    end

  end

endmodule
