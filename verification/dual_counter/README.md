# Verifikasi dual-counter timebase (Issue #10)

## Cara menjalankan
Di container IIC-OSIC-TOOLS 2026.12:

    cd /foss/designs/OpenTDC/verification/dual_counter
    make

Waveform (di host, venv proyek): python plot_waveform.py

## Hasil
- Desain asli: 3/3 PASS, 4100 periode termasuk rollover 12-bit
- Counter B memakai edge yang sama dengan A: 1 PASS, 2 FAIL
- Koreksi -1 Counter A dihapus: 3/3 FAIL

## Temuan
Reset yang dilepas saat Q0 = 1 (diuji fase 1, 5, 9) membuat timebase tidak
selaras. Reset harus dilepas saat Q0 = 0 (diuji fase 0, 10, 13, 17).

## Batasan
Reset dilepas di tengah bin; pelepasan tepat di tepi Q0 tidak diuji.
Sambungan memakai testbench wrapper, bukan opentdc_core.
RTL commit yang diuji: b8ad9e3
