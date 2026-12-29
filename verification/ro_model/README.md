# Verifikasi ro_model (Issue #8)

## Cara menjalankan
Di container IIC-OSIC-TOOLS 2026.12:

    cd /foss/designs/OpenTDC/verification/ro_model
    make
    make DELAY=1
    make DELAY=7
    make DELAY=123

## Hasil
- RTL asli: 3/3 PASS pada delay 50, 1, 7, dan 123 ps
- Cocok dengan FreeRunningRO (M3), initial_phase = 0
- Delay default 55 ps: 1 PASS, 2 FAIL
- Tap ke-9 tidak pernah berubah: 1 PASS, 2 FAIL
- Bug pada RTL asli: tidak ditemukan

## Batasan
Model simulasi ideal; jitter, mismatch, startup, dan PVT tidak diuji.
Commit yang diuji: b8ad9e3
Model FreeRunningRO sama dengan Azka/models; config.py di sana hanya menambah konstanta coarse counter.
