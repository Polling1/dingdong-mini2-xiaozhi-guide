# ②③ 解包 · 硬件门禁 · 刷 USRDATA · 对齐 2018 Slot A

## ② 解包 13 个分区

先拿 `descramble_and_extract.py`（mt8516-speaker-firmware 的 `tools/nand-reader/`）：

```powershell
& "$w\python\python.exe" "$w\flash\tools\nand-reader\descramble_and_extract.py" `
    --input "$w\backup\dingdong_mini2_nand_raw_2112.bin" `
    --out-dir "$w\backup\extracted"
```

输出：`GPT Header + CRC32 OK ... Partitions:` 13 个分区 → `backup\extracted\partitions\`
最后一行 `Active A/B Slot: ...`。

**判据**：`partitions\` 里必须有（缺一不可）：
`pgpt.bin UBOOT.bin NVRAM.bin BOOTIMG1.bin BOOTIMG2.bin SEC_RO.bin MISC.bin TEE1.bin TEE2.bin ROOTFS1.bin ROOTFS2.bin USRDATA.bin BMT_RSV.bin`

## ③ 硬件门禁核验（只读）

```powershell
& "$w\python\python.exe" "$w\flash\dingdong_setup.py" --verify-only "$w\backup"
```

期望：

```
Baseline manifest OK (7 files verified).
Hardware gate PASSED! Compatible LS-TOP2 UBOOT + RSA-2048 key verified (...\backup\extracted\partitions).
{"part_dir": "...", "active_slot": "Slot A", "already_2018_slot_a": ...}
```

## ③ 刷机前的前置件

1. `firmware\2018_baseline\` 8 个文件齐（大小/SHA256 见 README 表）。
2. `mtkclient`（BROM 依赖）：只需 `mtkclient\` 下的 py/dll/ico + `requirements.txt`，**跳过 `mtkclient\Loader\`（38MB）**。
   `pip install colorama pycryptodomex keystone-engine capstone unicorn mfusepy`
3. `fastboot.exe`：**platform-tools 34.0.5**（`platform-tools_r34.0.5-windows.zip`，5.9MB）。
   ⚠️ 最新版（37.x）会卡在 `Fetching super (offset=0, size=100000)`，见 gotchas。
4. WinUSB 驱动（Zadig）——见下一节。

## ③ 一键向导

```powershell
cmd.exe /c """$w\python\python.exe"" ""$w\flash\dingdong_setup.py"" --adb ""$w\platform-tools\adb.exe"" --fastboot ""$w\pt3405\platform-tools\fastboot.exe"" --skip-backup --backup-dir ""$w\backup"" --no-wifi --wait-timeout 300"
```

`--skip-backup` 需要 `--backup-dir`（门禁仍会跑）。看到 `Waiting for NEW 0E8D:0003 BROM connection` 时：
**拔线 → 按住 Vol+ + Vol- → 插线 → 2~3 秒松手**。

### 三个驱动节点（这一段的全部难点）

| 阶段 | USB ID | 驱动 | 做法 |
|---|---|---|---|
| BROM | `0E8D:0003` | usbser (COM) | 备份走这个；进入向导前用 Zadig 换 **WinUSB** |
| RAM-boot Fastboot | `0E8D:201C`（名字 Yocto） | WinUSB | Zadig → WinUSB，还要补 `DeviceInterfaceGUIDs` |
| 正常启动的 ADB | `0E8D:2005` | WinUSB | 系统自带驱动就认（adb devices 直接出） |

**Zadig 换 WinUSB 的步骤**（对 `0E8D:0003` 和 `0E8D:201C` 各来一次）：
Options → 勾 `List All Devices` → 下拉选对应 VID/PID 的项 → 右侧选 `WinUSB` → `Replace Driver`。
判据：那一行驱动变成 `WinUSB (v6.1.7600.16385)`；`The driver was installed successfully`。

### 0E8D:201C 还要补 GUID

WinUSB 装好了 `fastboot devices` 还是空 → 因为 Zadig 生成的 DeviceInterfaceGUIDs 是随机的，AOSP fastboot 只认固定 GUID
`{F72FE0D4-CBCB-407D-8814-9ED673D0DD6B}`。补上（管理员 PowerShell）：

```powershell
$d = Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like "USB\VID_0E8D&PID_201C*" } | Select-Object -First 1
$regKey = "HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Enum\$($d.InstanceId)\Device Parameters"
$p = "Registry::$regKey"
$cur = @((Get-ItemProperty -LiteralPath $p).DeviceInterfaceGUIDs)
New-ItemProperty -LiteralPath $p -Name DeviceInterfaceGUIDs -PropertyType MultiString `
    -Value (@($cur + '{F72FE0D4-CBCB-407D-8814-9ED673D0DD6B}') | Sort-Object -Unique) -Force | Out-Null
pnputil.exe /restart-device $d.InstanceId
Start-Sleep 3
& "$w\platform-tools\fastboot.exe" devices      # → XXXXXXXX	fastboot
```

**补了 GUID 之后，`fastboot -s <serial>` 会一直 `< waiting for XXXXXXXX >`**（序列号串对不上）。
直接**不带 `-s`** 用（当前只有这一台 fastboot 设备）：

```powershell
& "$w\pt3405\platform-tools\fastboot.exe" erase USRDATA
& "$w\pt3405\platform-tools\fastboot.exe" flash USRDATA "$w\flash\firmware\2018_baseline\userdata_universal.ubi"
& "$w\pt3405\platform-tools\fastboot.exe" reboot
```

## ③ 重启后卡在 `REFUSED TO FLASH /dev/mtd8 LIVE!`

USRDATA 写完 reboot 后，机器回**原厂 2019 固件（Slot A 活动）**。再跑向导会报：

```
REFUSED TO FLASH /dev/mtd8 LIVE!
  Active /proc/cmdline ubi.mtd = 8
Next step: boot the speaker into Slot B (ubi.mtd=9) first ...
```

**修法：把 MISC（mtd5）前 4 字节 00 00 00 00 → 01 00 00 00（= Slot B），reboot 后 `ubi.mtd=9`，再跑一次向导。**

```powershell
# 在设备上（adb shell，已 root）
$adb = "$w\platform-tools\adb.exe"
# 1) 用 MISC 备份做一份 slotb 版
$m = [IO.File]::ReadAllBytes("$w\backup\extracted\partitions\MISC.bin")
$m[0]=1; $m[1]=0; $m[2]=0; $m[3]=0
[IO.File]::WriteAllBytes("$w\flash\MISC_slotb.bin", $m)
& $adb push "$w\flash\firmware\2018_baseline\mtd_flasher" /tmp/mtd_flasher
& $adb push "$w\flash\MISC_slotb.bin" /tmp/MISC_slotb.bin
& $adb shell "chmod +x /tmp/mtd_flasher"
& $adb shell "/tmp/mtd_flasher /dev/mtd5 /tmp/MISC_slotb.bin"   # → OK: written_bytes=2048 ...
& $adb shell "reboot"
```

重启后判 `cat /proc/cmdline` 里是 **`ubi.mtd=9`** → 再跑一遍 `dingdong_setup.py`（同样 --skip-backup --backup-dir），
它会 `Confirmed Slot B is active ... aligning INACTIVE Slot A (TEE1/BOOTIMG1/ROOTFS1) + MISC...`
→ 写 TEE1(mtd6) / BOOTIMG1(mtd2) / ROOTFS1(mtd8) / MISC(mtd5) → 再 reboot 进 2018 Slot A。

## 成功判据（全部看到才算完）

```
Hardware gate PASSED!
BROM OK: hwcode=0x8167
FASTBOOT READY at +Ns: <serial>
USRDATA flashed cleanly!
ADB DEVICE DETECTED at +Ns
Confirmed Slot B is active (ubi.mtd=9) ...
Slot A alignment complete! Rebooting into 2018 Factory Baseline...
Confirmed boot into 2018 Factory Baseline (ubi.mtd=8)!
Confirmed /data is cleanly mounted rw UBIFS with 0 bad PEBs and 0 ECC errors.
DingDong mini2 已完成 2018 出厂基线对齐、极限清零与 Root 就绪！
EXIT=0
```

验收：

```powershell
& $adb shell "cat /proc/cmdline; uname -v; cat /data/etc/baseline-version; df -h /data /data/opt /data/models"
# ubi.mtd=8 / #1 SMP PREEMPT Thu Jul 26 17:07:54 CST 2018 / 2018-v2.0.0-minimal
```
