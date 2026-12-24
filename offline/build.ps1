# build.ps1 - Dung lai APK offline tu dau: patch metadata -> dong goi -> ky.
# Chay:  powershell -ExecutionPolicy Bypass -File build.ps1 192.168.1.115:5000
# (doi IP:port cho khop may ban. IP la dia chi LAN cua PC chay server, xem bang: ipconfig)

param([string]$HostPort = "192.168.1.115:5000")

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$apk  = "E:\VUSA-HoiThoMatTroi.apk"                      # APK goc
$meta = Join-Path $root "..\apk_extract\assets\bin\Data\Managed\Metadata\global-metadata.dat"
$out  = Join-Path $root "out"
New-Item -ItemType Directory -Force -Path $out | Out-Null

Write-Host "== 1/3 Patch metadata -> $HostPort =="
python -I (Join-Path $root "patch_metadata.py") $meta (Join-Path $out "global-metadata.dat") $HostPort

Write-Host "== 2/3 Dong goi lai APK =="
python -I (Join-Path $root "repack_apk.py") $apk (Join-Path $out "global-metadata.dat") (Join-Path $out "HTMT-offline-unsigned.apk")

Write-Host "== 3/3 Ky APK =="
$ks = Join-Path $out "htmt.keystore"
if (-not (Test-Path $ks)) {
  keytool -genkeypair -keystore $ks -alias htmt -keyalg RSA -keysize 2048 -validity 10000 `
    -storepass htmt12345 -keypass htmt12345 -dname "CN=HTMT Offline, OU=Dev, O=Local, C=VN"
}
Copy-Item (Join-Path $out "HTMT-offline-unsigned.apk") (Join-Path $out "HTMT-offline.apk") -Force
jarsigner -keystore $ks -storepass htmt12345 -keypass htmt12345 `
  -sigalg SHA256withRSA -digestalg SHA-256 (Join-Path $out "HTMT-offline.apk") htmt

Write-Host ""
Write-Host "XONG. File: $out\HTMT-offline.apk"
Write-Host "Nho sua PUBLIC_URL trong server\server.py cho khop: http://$HostPort"
