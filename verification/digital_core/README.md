# Verifikasi opentdc_core (Issue #11)

## Cara menjalankan
Di container IIC-OSIC-TOOLS 2026.12:

    cd /foss/designs/OpenTDC/verification/digital_core
    make
    sh synth_check.sh

Waveform (di host, venv proyek): python plot_waveform.py

## Hasil
- RTL asli: 7/7 PASS, termasuk 10000 pengukuran acak (seed 12345)
- Sintesis generik: check PASS, tanpa latch, 102 flip-flop
- Edge Counter B salah: 2 PASS, 5 FAIL
- fine_stop disambung ke start_phase: 2 PASS, 5 FAIL

## Syarat dan batasan
Reset dilepas saat Q0 = 0 (temuan Issue #10). Event diberikan di tengah bin,
tidak tepat di tepi RO. Tes membaca sinyal internal start/stop coarse dan phase.
RTL commit yang diuji: b8ad9e3
