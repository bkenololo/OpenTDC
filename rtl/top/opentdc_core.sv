`timescale 1ns / 1ps

// OpenTDC V0.1 Ideal digital core.
// External nine-stage free-running RO.
// Nominal period: 900 ps.
// Nominal fine bin: 50 ps.
// No calibration, event controller,
// watchdog or production CDC.
// START and STOP sequencing is managed
// externally in V0.1.

module opentdc_core (
    input logic       reset_n,
    input logic [8:0] ro_taps,

    input logic start_event,
    input logic stop_event,

    output logic [21:0] interval_ps,
    output logic        start_valid,
    output logic        stop_valid
);

  logic [11:0] coarse_a;
  logic [11:0] coarse_b;

  logic [23:0] start_coarse_raw;
  logic [23:0] stop_coarse_raw;

  logic [8:0] start_taps;
  logic [8:0] stop_taps;

  logic [4:0] start_phase;
  logic [4:0] stop_phase;

  logic start_fine_valid;
  logic stop_fine_valid;

  logic [11:0] start_coarse;
  logic [11:0] stop_coarse;

  // Dual coarse counters
  coarse_counter counter_a (
      .clk(ro_taps[0]),
      .reset_n(reset_n),
      .count(coarse_a)
  );

  coarse_counter counter_b (
      .clk(~ro_taps[0]),
      .reset_n(reset_n),
      .count(coarse_b)
  );

  // Coarse event capture
  coarse_capture #(
      .WIDTH(24)
  ) coarse_sampler (
      .reset_n(reset_n),
      .coarse_data({coarse_b, coarse_a}),
      .start_event(start_event),
      .stop_event(stop_event),
      .start_coarse(start_coarse_raw),
      .stop_coarse(stop_coarse_raw)
  );

  // Fine event capture
  fine_capture fine_sampler (
      .reset_n(reset_n),
      .ro_taps(ro_taps),
      .start_event(start_event),
      .stop_event(stop_event),
      .start_taps(start_taps),
      .stop_taps(stop_taps)
  );

  // Fine phase decoding
  fine_decoder start_decoder (
      .taps (start_taps),
      .phase(start_phase),
      .valid(start_fine_valid)
  );

  fine_decoder stop_decoder (
      .taps (stop_taps),
      .phase(stop_phase),
      .valid(stop_fine_valid)
  );

  // Coarse reconstruction
  coarse_reconstruction start_reconstruction (
      .coarse_a(start_coarse_raw[11:0]),
      .coarse_b(start_coarse_raw[23:12]),
      .fine_phase(start_phase),
      .fine_valid(start_fine_valid),
      .coarse(start_coarse),
      .valid(start_valid)
  );

  coarse_reconstruction stop_reconstruction (
      .coarse_a(stop_coarse_raw[11:0]),
      .coarse_b(stop_coarse_raw[23:12]),
      .fine_phase(stop_phase),
      .fine_valid(stop_fine_valid),
      .coarse(stop_coarse),
      .valid(stop_valid)
  );

  // Timestamp subtraction
  timestamp_subtractor subtractor (
      .coarse_start(start_coarse),
      .coarse_stop(stop_coarse),
      .fine_start(start_phase),
      .fine_stop(stop_phase),
      .interval_ps(interval_ps)
  );

endmodule
