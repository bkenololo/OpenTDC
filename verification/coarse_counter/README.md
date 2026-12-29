# Verifikasi coarse_counter (Issue #2)

## Cara menjalankan
Di dalam container IIC-OSIC-TOOLS 2026.12:

    cd /foss/designs/OpenTDC/verification/coarse_counter
    make

## Hasil
- RTL asli: 3/3 PASS (cocotb 2.1.0, Icarus Verilog 14.0 devel, host WSL2)
- Uji kepekaan: pre_low diubah dari 3'd5 ke 3'd6 pada salinan RTL, 3/3 FAIL
- Bug fungsional pada RTL asli: tidak ditemukan

## Batasan
Hanya simulasi RTL fungsional. Timing fisik dan pelepasan reset dekat tepi clock tidak diuji.
RTL commit yang diuji: b8ad9e3
