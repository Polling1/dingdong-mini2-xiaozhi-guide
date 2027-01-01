# 叮咚 mini2（LS-TOP2）刷小智 AI · 全流程实录

京东 **叮咚 mini2（LS-TOP2，MediaTek MT8516）** 从原厂固件刷成「小智 AI 语音助手」的完整走通记录。

工具链来自两个上游仓库：

- [duanyudan86/mt8516-speaker-firmware](https://github.com/duanyudan86/mt8516-speaker-firmware) — BROM 只读备份、USRDATA 刷写、2018 出厂基线对齐、Root/ADB/SSH
- [sky007007007/dingdong-mini2-xiaozhi](https://github.com/sky007007007/dingdong-mini2-xiaozhi) — 小智包：改造版 alarm 与 6 个常驻组件、deploy 配置、boot.d 自启脚本

本文不是把上游教程再抄一遍，而是**实操走通后的记录**：顺序、命令、判据，以及我们实际踩到的坑和修法。
所有命令都在 Windows 10/11 的「管理员: Windows PowerShell」里执行。

> 本仓库不含任何个人凭据。文中 SSID、密码、IP、设备 MAC 全是占位符（`<...>`）。

## 最终状态

| 项 | 结果 |
|---|---|
| 固件 | 2018 出厂基线 Slot A（`/data/etc/baseline-version` = `2018-v2.0.0-minimal`） |
| 系统 | Yocto Linux 4.4.22，`ubi.mtd=8`，`/data` 13M、`/data/opt` 36M、`/data/models` 2.5M |
| 权限 | root ADB + dropbear SSH（22），root 密码已改 |
| 小智 | 已绑定 xiaozhi.me，`/ai` 后 state=listening，TTS 应答正常 |
| 组件 | alarm / logfilter / ledd / keyd / waked / audiod 六进程在线，:8080 接口可用 |

## 目录

- [docs/01-backup.md](docs/01-backup.md) — ① 128MB 只读备份（COM 口）
- [docs/02-flash.md](docs/02-flash.md) — ②③ 解包、硬件门禁、刷 USRDATA、对齐 2018 Slot A
- [docs/03-network-xiaozhi.md](docs/03-network-xiaozhi.md) — ④⑤ 配网、SSH、改密码、小智绑定
- [docs/04-components.md](docs/04-components.md) — ⑥ 改造版 alarm + 6 个组件（唤醒/灯/按键/点歌底座）
- [docs/05-gotchas.md](docs/05-gotchas.md) — 踩坑速查（含报错原文 → 原因 → 修法）
- [scripts/chunk_dl.py](scripts/chunk_dl.py) — 抗断线的分段下载器（断点续传 + md5 校验）

## 流程总览

```
① 只读备份 128MB（serial_backup.py，COM 口）        ~20 分钟
② 解包 + 硬件门禁（descramble_and_extract.py / --verify-only）
③ 刷 USRDATA → 对齐 2018 Slot A（dingdong_setup.py） ~10 分钟
④ 配网 dd-wifi → SSH → 改 root 密码
⑤ 小智：/xiaozhiset 开启 → /xiaozhiactivate 取配对码 → xiaozhi.me 绑定
⑥ 部署改造版 alarm + 6 组件（/data/opt、/data/etc/boot.d） → reboot → 6 进程
```

## 准备清单

| 东西 | 说明 |
|---|---|
| Windows 10/11 电脑 | 管理员 PowerShell |
| Python 3.12 | 便携版也行；`pip install pyserial pyusb pycryptodome` |
| Android platform-tools | `adb.exe` + **fastboot.exe 用 34.0.5 版**（新版有坑，见 gotchas） |
| Zadig 2.9 | `pbatard/libwdi` v1.5.1 的 `zadig-2.9.exe`（5334088 B，SHA256 `4ecaa95d…039b`） |
| micro-USB 数据线 | 原装线常只能充电，要能传数据的 |
| 2.4GHz 手机热点 | 手机要开着移动数据；热点名不要带空格 |
| mtkclient | 只要 BROM 用到的子集（可跳过 `mtkclient/Loader/` 的大文件） |

## 关键数字（2018 基线 manifest.json）

| 文件 | 大小 | SHA256 |
|---|---:|---|
| BOOTIMG1_2018.bin | 4849664 | 972c9fe91a5717836b9bfcbda20e21348c5e5a8206b2dbd388f1086c3a3564db |
| MISC_2018.bin | 2048 | 29bfbf14a1f7be7818a1a212a19155738aef83757962c979c3c907e0d9895a92 |
| ROOTFS1_2018.bin.gz | 33535016 | 3f556af637a2aafae0fc00f435ac2bf5c0a4d9fb2a3126898d31ee0f44f2eed5 |
| TEE1_2018.bin | 1310720 | 384ac08885c0e963f6b35eb37251ff57acef48d50bb8ce5e74952c384db509d1 |
| lk.bin | 184216 | c8fc879168814be202a0f4ae8841ed27d1ebd83ef404367c56afb8372b7b0e24 |
| manifest.json | 1460 | — |
| mtd_flasher | 663480 | 85a1b7dadbc970df5df46df44f1c9e155d97e5495fb9c264d0a3022247abbfd0 |
| userdata_universal.ubi | 2228224 | 5ebfe0f3fccacd7e9c85d6c9391be0fc1f1ea3fe7fa7b2ce54c77dd4a8d173d2 |

解压后：ROOTFS1_2018.bin 38273024，SHA256 `d94e2df3…b02e31`。

## 一句话避坑

1. **备份成功（`ALL DONE! spot_check=PASS`）之前绝不写入。** 颗粒是三星 `EC F1 00 95 42 C6` 就停。
2. **fastboot 用 34.0.5**：最新 platform-tools 的 fastboot 在 MT8516 上会卡 `Fetching super (offset=0, size=100000)`。
3. **0E8D:201C（RAM-boot fastboot）要 WinUSB + 手工补 DeviceInterfaceGUIDs** `{F72FE0D4-CBCB-407D-8814-9ED673D0DD6B}`，否则 `fastboot devices` 为空。
4. **刷完 USRDATA 重启会回到原厂 2019 固件（Slot A）**，向导会 `REFUSED TO FLASH /dev/mtd8 LIVE!` → 先把 MISC 首 4 字节改 1 切到 Slot B（`ubi.mtd=9`），再跑一次向导即可。
5. **dd-wifi 的 SSID 带空格会被拆词**（`Invalid passphrase length`）→ 热点名不要带空格。
6. **`chpasswd` 报 PAM 失败** → 直接把 SHA-512 哈希写 `/data/etc/shadow`，再 `cat /data/etc/shadow > /etc/shadow`（绑载 inode 的坑）。
7. **热点开了客户端隔离**：PC ping 不到音箱 → 用 `adb forward tcp:2222 tcp:22` 走 USB 线 SSH。
8. **改造版 alarm 的 `hasToken` 永远是 false** —— token 只在进程内存里，不写回配置文件。`activated:true` 就是绑好了。

细节见 [docs/05-gotchas.md](docs/05-gotchas.md)。

## 许可

文档内容 MIT。所引用的上游脚本与组件版权归各自作者（mt8516-speaker-firmware 为 MIT）。
