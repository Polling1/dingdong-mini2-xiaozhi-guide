# ① 128MB 只读备份（COM 口）

> 先备份，再刷机。备份没成功，绝不写入。

## 0. 准备

```powershell
$w = "C:\dd-work"       # 工作根目录（例子，按自己的改）
$w\python\python.exe --version               # 3.12
& "$w\python\python.exe" -m pip install pyserial pyusb pycryptodome
```

把 `dingdong-mini2-xiaozhi` 的 `flash\` 目录（`serial_backup.py` + `tools\`）准备好。
**不要下 codeload 的整包 zip**：网吧网络会把 45MB 的 zip 掐断（`curl: (56) SSL channel closed abruptly`）。
按 GitHub API 单文件拉即可。

## 1. 找 COM 口

音箱断电（不插线）→ 设备管理器里看「端口(COM 和 LPT)」：
按住 **Vol+ + Vol-** 插线那一瞬间会出现 `USB 串行设备 (COMx)`，记下号（例子：COM3）。

## 2. 运行备份

```powershell
$env:MT_BROM_PORT = "COM3"
$env:MT_BACKUP_OUT = "C:\dd-work\backup"
& "$w\python\python.exe" "$w\flash\serial_backup.py"
```

脚本提示的顺序：

1. `Waiting for UNPLUG` → 确认音箱没插线
2. `Waiting for PLUG` → **按住 Vol+ + Vol- 插数据线，2~3 秒松手**（灯不亮是正常的）
3. 自动读 128MB（约 20 分钟）

## 3. 成功判据

```
DUMP COMPLETE 321.8s
RAW  138412032 bytes SHA256=<RAW 128MB 备份的 SHA256>
DATA 138412728 bytes SHA256=<DATA 备份的 SHA256>
spot-check page 0 OK
...
ALL DONE! spot_check=PASS Safe to unplug.
```

看到 `ALL DONE! spot_check=PASS` 才算成功。备份在 `backup\dingdong_mini2_nand_raw_2112.bin`（138,412,032 字节，2112 字节/页）和 `dingdong_mini2_nand_data_2048.bin`。

## 4. 看颗粒（日志里的 NAND ID）

| NAND ID | 含义 | 动作 |
|---|---|---|
| `98 F1 …` | 东芝 | 可以继续 |
| `c8 d1 …` | 兆易 | 可以继续 |
| `EC F1 00 95 42 C6` | 三星 | **停**，别往下刷 |

## 5. 备份目录（后面全用这个）

```
backup\
  dingdong_mini2_nand_raw_2112.bin
  dingdong_mini2_nand_data_2048.bin
  checksums.sha256
  serial_backup_160954.log
  extracted\partitions\       ← ② 解包后的 13 个分区
```

## 坑

- 备份一半失败 → 拔线断电等 3 秒，整段重跑。
- `Waiting for PLUG` 一直等不到 → 换一根能传数据的线；先跑脚本，看到提示再按两键插线。
- 别在备份阶段就装 WinUSB（Zadig）：备份走 COM 口（usbser）。换成 WinUSB 反而握手失败。
