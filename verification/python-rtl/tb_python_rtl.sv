`timescale 1ps / 1ps

// Testbench: free-running RO model + OpenTDC core.
module tb_python_rtl;
  logic       reset_n;
  logic       start_event;
  logic       stop_event;
  logic [8:0] ro_taps;
  logic [21:0] interval_ps;
  logic       start_valid;
  logic       stop_valid;

  ro_model #(.STAGE_DELAY_PS(50)) ro (.ro_taps(ro_taps));

  opentdc_core core (
      .reset_n(reset_n),
      .ro_taps(ro_taps),
      .start_event(start_event),
      .stop_event(stop_event),
      .interval_ps(interval_ps),
      .start_valid(start_valid),
      .stop_valid(stop_valid)
  );
endmodule
