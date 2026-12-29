# Verifikasi fine_capture (Issue #3)

## Cara menjalankan
Di container IIC-OSIC-TOOLS 2026.12:

    cd /foss/designs/OpenTDC/verification/fine_capture
    make

## Hasil
- RTL asli: 4/4 PASS (cocotb 2.1.0, Icarus 14.0 devel, host WSL2)
- Rusakan 1 (bank STOP dipicu start_event): 1 PASS, 3 FAIL
- Rusakan 2 (reset tidak asinkron): 4/4 FAIL
- Bug fungsional pada RTL asli: tidak ditemukan

## Batasan
Hanya RTL fungsional. Metastability, aperture, dan CDC tidak diuji.
Jeda antar-event acak (seed 12345), lebar pulsa tetap.
RTL commit yang diuji: b8ad9e3
