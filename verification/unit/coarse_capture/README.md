# Verifikasi coarse_capture (Issue #4)

## Cara menjalankan
Di container IIC-OSIC-TOOLS 2026.12:

    cd /foss/designs/OpenTDC/verification/coarse_capture
    make WIDTH=12
    make WIDTH=24

## Hasil
- RTL asli: WIDTH=12 4/4 PASS, WIDTH=24 4/4 PASS
- Paruh bus bank START ditukar (WIDTH=24): 2 PASS, 2 FAIL
- Reset tidak asinkron (WIDTH=24): 4/4 FAIL
- Bug fungsional pada RTL asli: tidak ditemukan

## Batasan
Hanya RTL fungsional. RTL hanya punya satu bus, jadi urutan Counter A/B
diuji sebagai posisi bit; pemetaan A/B di level integrasi belum diuji.
Timing PVT, metastability, dan koherensi coarse-fine tidak diuji.
RTL commit yang diuji: b8ad9e3
