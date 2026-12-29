# Verifikasi fine_decoder (Issue #5)

## Cara menjalankan
Di container IIC-OSIC-TOOLS 2026.12:

    cd /foss/designs/OpenTDC/verification/fine_decoder
    make
    sh check_storage.sh

## Hasil
- RTL asli: 4/4 PASS; 18 pola sah, 494 tidak sah
- Fault 1 bit: detected=126, adjacent=36, other=0
- Tidak ada latch/flip-flop (Yosys)
- Uji kepekaan: fase 4 -> 5 = 4/4 FAIL; default phase dihapus = latch terdeteksi
- Bug fungsional pada RTL asli: tidak ditemukan

## Batasan
Memakai konvensi fase ideal (fase 0 = 010101010). Urutan tap fisik,
metastability, dan PVT belum diuji.
RTL commit yang diuji: b8ad9e3
