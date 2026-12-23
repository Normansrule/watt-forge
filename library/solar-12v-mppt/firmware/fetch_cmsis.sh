#!/bin/sh
# Fetch the CMSIS headers the STM32G474 build needs, pinned by tag AND by SHA-256 (build time only;
# nothing is fetched at run time). Apache-2.0, from STMicroelectronics and Arm. Safe to re-run.
set -eu
dest="${1:-.cache/cmsis}"
mkdir -p "$dest"
st=https://raw.githubusercontent.com/STMicroelectronics/cmsis-device-g4/v1.2.6/Include
arm=https://raw.githubusercontent.com/ARM-software/CMSIS_5/5.9.0/CMSIS/Core/Include
while read -r sum base file; do
  [ "$base" = st ] && url="$st/$file" || url="$arm/$file"
  curl -fsSL -o "$dest/$file" "$url"
  echo "$sum  $dest/$file" | sha256sum -c --quiet -
done <<'LIST'
e7e5851721452c415c627e233d0a617b72ba891718a4f12a495b20dee25d82b0 st stm32g474xx.h
493603c55af538bc431713b4f9880b5e242447cea232ca7459d3ca59c71dd48d st stm32g4xx.h
36304c07e9cee84064015ebd7ae517af6f466c466c1bbf5e342c57a296601db2 st system_stm32g4xx.h
b51963d271c1571ca3463654c76aa7ea50c4eac5d0a2710df10414ac64d9e0f8 arm cmsis_compiler.h
43bfd1fe69fbbc2ca70aaf7d43cc3e20f16e0c7f66e1bdef9b51af6dc14b2617 arm cmsis_gcc.h
184c19fd3ee73632edf35a0b4d49cd48be75fbf49e6ccb19d9db05fa83bea4b3 arm cmsis_version.h
f5b63d52dd1557b15ca414cb59c264f595a7b5669db2a5878dffe22f4caedc8c arm core_cm4.h
29206b52ee02290ed6f5a5415ebd4187de802cf176d9b3cb844390d8e5571372 arm mpu_armv7.h
LIST
touch "$dest/.ok"
