# Verifikasi coarse_reconstruction (Issue #9)

## Cara menjalankan
Di container IIC-OSIC-TOOLS 2026.12:

    cd /foss/designs/OpenTDC/verification/coarse_reconstruction
    make
    sh check_storage.sh

## Model referensi
Counter A naik di rising edge Q0, B di falling edge Q0 (Issue #10),
keduanya mulai dari 0.

## Hasil
- RTL asli: 4/4 PASS (73728 kombinasi ideal), tidak ada latch/flip-flop
- Batas fase 6 diubah 7: 3 PASS, 1 FAIL
- Koreksi -1 Counter A dihapus: 1 PASS, 3 FAIL
- Bug fungsional pada RTL asli: tidak ditemukan

## Batasan
Input decoder tidak sah diuji lewat fine_valid=0, belum disambung ke
fine_decoder asli. Timing fisik dan metastability tidak diuji.
RTL commit yang diuji: b8ad9e3
