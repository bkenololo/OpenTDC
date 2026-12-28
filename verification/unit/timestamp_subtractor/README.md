# Verifikasi timestamp_subtractor (Issue #7)

## Cara menjalankan
Di container IIC-OSIC-TOOLS 2026.12:

    cd /foss/designs/OpenTDC/verification/timestamp_subtractor
    make
    sh check_storage.sh

## Hasil
- RTL asli: 4/4 PASS, tidak ada latch/flip-flop
- Koreksi WRAP_PS dihapus: 2 PASS, 2 FAIL
- Bin 50 ps diubah 55 ps: 4/4 FAIL
- Bug fungsional pada RTL asli: tidak ditemukan

## Catatan
Jika coarse sama dan fase STOP < fase START, hasilnya dianggap hampir satu
putaran counter (sekitar 3,69 us). Tidak ada penolakan out-of-range (di luar scope).
RTL commit yang diuji: b8ad9e3
