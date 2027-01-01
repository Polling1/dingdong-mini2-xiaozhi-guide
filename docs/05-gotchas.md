# 踩坑速查（报错原文 → 原因 → 修法）

按实际遇到的顺序整理。**每条都是真机上遇到并解决过的。**

---

## A. 下载 / 网络

### A1 `curl: (28) Operation timed out ... 2292352 out of 33535016 bytes received`

网吧/校园网对 30MB+ 的单条 HTTP 长连接会掐断。**整文件一次 `curl -o` 必挂**。
**修法**：改用 Range 分段（`-r 0-524287` …）+ 多线程 + 逐块校验，见 `scripts/chunk_dl.py`。
每块 512KB，8 线程；断了只重下那一块（`.parts\` 里已下的会 skip）。拼完 md5 校验。

### A2 `curl: (56) SSL channel closed abruptly`

同上，codeload 的 zip（45MB）下到一半被 Gateway 关通道。
**修法**：不要下 codeload 整包；按 GitHub API 的 `git/trees/main?recursive=1` 拿文件清单，逐文件 raw 拉。
`raw.githubusercontent.com/.../bin/alarm` 支持 `Range: bytes=…` 返回 206。

### A3 `Expand-Archive : ... New-Object ... 构造函数 ... InvocationException（找不到中央目录结尾记录）`

zip 没下完整（被 A2 掐断）→ 解压报这个。
**修法**：同 A2，别用 zip；文件逐个下并逐个 md5。

### A4 下载脚本 `SyntaxError: Non-UTF-8 code starting with '\x8b' ... line 1`

我先把脚本 gzip 压缩再 base64 写盘，Python 读到 gzip 二进制报这个。
**修法**：base64 写**纯文本源码**（`[IO.File]::WriteAllText(...[Text.Encoding]::UTF8.GetString(...))`），
或先写 .gz 再用 python gzip.decompress 解出来再跑。别直接当 .py 跑 gz。

### A5 多行 here-string 粘不完：`>>` 一直等着

多行块逐行贴到 PowerShell 时可能被中间打断（长行、窗口焦点丢了）。
**修法**：关键脚本用**单行 base64 单行命令**（`[IO.File]::WriteAllText(...FromBase64String(...))`）一次贴完；
单行太长（>4KB）也慢，尽量用 gzip+解压两步。
另外：Ctrl+C 在「python 正在跑」的窗口里会杀掉它 → **等**，别乱按。

### A6 `&` 运算符不允许 (AmpersandNotAllowed)

新命令贴到了上一行尾巴（`...Select-Object Id,StartTime& "C:\..."`）。
**修法**：先回车回到干净的 `PS C:\...>` 提示符，再单独贴一条。

---

## B. BROM / 驱动

### B1 备份走 COM 口，**不要先装 Zadig(WinUSB)**

`serial_backup.py` 走 usbser COM 口。先装 WinUSB 会让 BROM 枚举成 CDC echo 模式，握手失败（发 `a0` 回 `a0`）。
**顺序**：备份（COM，usbser）→ 之后一整套才用 WinUSB。

### B2 Zadig 换完 WinUSB，`fastboot devices` 是空的

`0E8D:201C`（Yocto）用了 WinUSB 但 AOSP fastboot 找不到：
Zadig 写的是随机 DeviceInterfaceGUIDs，fastboot 只认
`{F72FE0D4-CBCB-407D-8814-9ED673D0DD6B}`。
**修法**：给该设备的 `Device Parameters\DeviceInterfaceGUIDs` 追加这个 GUID（REG_MULTI_SZ），
再 `pnputil /restart-device <InstanceId>`。脚本见 `docs/02-flash.md`。

### B3 补完 GUID，`fastboot -s <serial> erase ...` 一直 `< waiting for XXXXXXXX >`

`fastboot devices` 能列出串号，但 `-s` 点名却永远等不到。
**修法**：**不带 `-s`**，直接 `fastboot erase USRDATA` / `flash` / `reboot`（当前只连了这一台）。

### B4 `Fetching super (offset=0, size=100000)` 卡死（最新版 fastboot）

fastboot 37.x 刷前先预读 `super` 分区，MT8516 没有这个分区 → 卡住（**不是**分区写坏了）。
**修法**：换 **platform-tools 34.0.5** 的 `fastboot.exe`（`platform-tools_r34.0.5-windows.zip`，5.9MB）。

### B5 `Microsoft.PowerShell.Archive` 解压旧 zip 报错 / `Expand-Archive` 失败

网络没下完的文件见 A3。
**修法**：`curl.exe -L --retry 5 ... -o`，之后 `Expand-Archive`。

### B6 Windows 的 UAC 提示框

`Start-Process ... -Verb RunAs` 会弹「是否允许此应用对你的设备进行更改」。
没有就是没权限运行 → 右键「以管理员身份运行」或 `Start-Process ... -Verb RunAs`。

### B7 屏幕上的「UAC 是啥」/「WID 为啥是错号」

- UAC = Windows 的权限确认弹窗，点「是」。
- Zadig 里 WCID 那一列红叉 → 正常，BROM 固件没写 WCID 标记，不影响 `WinUSB` 装驱动。

---

## C. 刷机阶段

### C1 `REFUSED TO FLASH /dev/mtd8 LIVE!`

刷完 USRDATA reboot 后回到**原厂 2019 固件**（Slot A 活动），向导（`align_slot_a_to_2018`）拒绝在活动分区上写。
**修法**：MISC(mtd5) 首 4 字节 `00 00 00 00` → `01 00 00 00`（Slot B）→ reboot → `ubi.mtd=9` → 重跑向导。

```powershell
$m = [IO.File]::ReadAllBytes("$w\backup\extracted\partitions\MISC.bin"); $m[0]=1
[IO.File]::WriteAllBytes("$w\flash\MISC_slotb.bin", $m)
& $adb push "$w\flash\firmware\2018_baseline\mtd_flasher" /tmp/mtd_flasher
& $adb push "$w\flash\MISC_slotb.bin" /tmp/MISC_slotb.bin
& $adb shell "chmod +x /tmp/mtd_flasher; /tmp/mtd_flasher /dev/mtd5 /tmp/MISC_slotb.bin; reboot"
```

### C2 向导 `Waiting up to 90s for Root ADB device... Timed out`

USRDATA 写完 reboot 后，USB 上是 `0E8D:2005`（ADB）。第一次可能认不到 → 再等一会儿 / `adb devices`。
若 `adb devices` 有串号但 state 不是 `device`，先 `adb kill-server; adb devices`。

### C3 状态 `ubi.mtd=8` 但 `uname -v` 不是 2018 → `REFUSED TO ALIGN SLOT A`

向导 `align_slot_a_to_2018` 的严格判据：`cmdline_mtd == "9"` 才允许对齐。
所以必须先按 C1 切到 Slot B 再跑。

### C4 `chpasswd: PAM: Authentication failure`

账号/口令都没错，是这个精简系统的 PAM 配置不全。
**修法**：改 `/data/etc/shadow` 的 root 哈希（SHA-512 `$6$`）；见 `docs/03-network-xiaozhi.md`。

### C5 改完 shadow 还是 `Permission denied`

`sed -i` 是「另写新文件 + rename」→ inode 变了；`/etc/shadow` 是 bind-mount 老的 inode 还在原处 →
**要用 `cat /data/etc/shadow > /etc/shadow`（原地写）**，再用 `head -1 /etc/shadow` 核对。
（也确认 shadow 权限 400，属主 root。）

### C6 `ssh: connect to host 10.x.x.x port 22: Connection timed out`

热点开了**客户端隔离**：同一热点下的设备互相不通（PC ping 音箱 100% 丢包）。
**修法**：走 USB `adb forward tcp:2222 tcp:22` → `ssh -p 2222 root@127.0.0.1`。
（`adb` 只要 USB 插着就行；热点只在配网那一步需要。）

### C7 `Warning: Permanently added '[127.0.0.1]:2222' ... to the list of known hosts.` 之后 `Permission denied`

看 C5 的 inode 坑。

---

## D. 小智 / 组件

### D1 `dd-wifi 'My Hotspot Name' '<热点密码>'` → `Invalid passphrase length 5 ... 'Turbo'`

**SSID 里有空格**被 sh 拆成词（`Redmi` + `Turbo 3`）。
无论怎么加引号都没用（PowerShell → adb → sh 三层转义）。
**修法**：热点名**改成不带空格**的（如 `<热点名>`）。

### D2 `dd-wifi` 成功 `Wi-Fi Connected!` 但 `ping 223.5.5.5` 100% 丢包

手机热点本身没网（手机没开移动数据），或热点频段是 5GHz（音箱只认 2.4G）。
**修法**：手机开移动数据；热点设 2.4GHz；改完关热点重开；重跑 dd-wifi。

### D3 校时失败：`date` 显示 2026-12-11 22:01:30

`00-time-sync.sh` 失败时的 fallback 日期。没有网时它只能设这个。
**修法**：先让 ping 通（D2），再 `sh /data/etc/boot.d/00-time-sync.sh` → `time sync OK (http): ... 2027`。

### D4 2018 最小基线刷完 **8080 没人听、也没有 alarm**

`build_userdata_universal.sh` 的 2018-v2.0.0-minimal 基线**把原厂 alarm 也精简掉了**。
**修法**：直接做第 ⑥ 步：把 sky 仓库的 `bin/alarm` 等 8 个二进制推到 `/data/opt`，`boot.d` 脚本推到 `/data/etc/boot.d`，reboot。

### D5 `hasToken` 一直是 **false**（`activated:true` 之后也是）

**这是改造版 alarm 的设计**：token 只放进程内存 endpointCache，不写回 `workdayAlarmClock.json`。
≠ 没绑上！看 `/xiaozhiactivate` 的 `activated:true` 就算绑好了；`/ai` 后 `state:listening` 也能证明。

### D6 配对码过期

`{"activated":false,"code":"...","ok":true}` 的 code 有时效（几分钟）。
过期再 `curl http://127.0.0.1:8080/xiaozhiactivate` 取新的。绑定成功后 `code` 变空、`activated:true`。

### D7 重启后 6 进程只有 5 个（比如缺 logfilter）

只看 `ps w | grep alarm` 会漏——`20-alarm.sh` 是 `sh -c './alarm 2>&1 | /data/opt/logfilter >> /data/opt/alarm.log'`：
在 ps 里是两行（sh -c、./alarm）加一行 `/data/opt/logfilter`。
另外手动 kill 后要 `sh /data/etc/boot.d/20-alarm.sh` 同时拉起 alarm + logfilter。

### D8 `adb shell 'kill $(pidof alarm)'` 报 `logfilter: command not found`

那是用了 `sh -c` 里 PATH 没带 `/data/opt`。用 20-alarm.sh（它 `cd /data/opt` + `PATH=/data/opt:$PATH`）即可。

### D9 `/data/opt` 只有 36MB，8 个二进制 41MB

UBIFS 有压缩（`compr=zlib`），实际占 22M，剩 13M。
**建议**：先 `md5sum` 校验；`df -h /data/opt` 看余量（60% 左右）。
压缩过就放得下；不要再往 `/data/opt` 塞音频。

### D10 上传/重启的仪式感

`adb push` 之后要 `chmod +x`；`boot.d/*.sh` 要 `chmod +x`，否则开机不自启。
`reboot` 后等 45 秒再看 `adb devices`（ADB 起来要 30~40 秒）。

---

## E. 其它

### E1 `Get-Process python` 是空的

先看 xz_dl 目录有没有东西：`(Get-ChildItem ... | Measure-Object Length -Sum)`；
python 被 Ctrl+C 杀掉后要重新跑（已下好的会 `cached` 跳过）。

### E2 `Get-PnpDevice` / `pnputil /restart-device` 需要管理员

在「管理员: Windows PowerShell」里跑。普通窗口会 `Access denied`。

### E3 长命令在 PowerShell 里被折行 / 引号乱掉

**建议**：把要远程执行的脚本写成文件 → `adb push` 到 `/tmp/x.sh` → `adb shell sh /tmp/x.sh`。
避免 PowerShell 双引号 → adb → sh 的三层转义（`$H` 会被 PowerShell 先吃掉）。

### D11 小智「一次只回三个字」就停 / 声断 —— talkInterrupt 回声自打断

现象：小智一开口就断，刚说几个字就没了（`/xiaozhi` 的 `lastKind` 在「llm / tts」间跳，`state` 回 `listening`）。
原因：`talkInterrupt`（播报中检测到有人说话就打断）把**自己的喇叭回声**当成了用户插话
（`interruptMinRMS=300` 阈值，喇叭一响麦克风就超阈 → 触发 `SigInterrupt`）。
修法（手机浏览器一条 URL 就行，不用电脑）：

```
http://<音箱IP>:8080/xiaozhiset?talkInterrupt=0
```

返回里 `"talkInterrupt":false` 后按 O 键再说一句，能说完整即解决。
（这是本机回声消除没做好的折中——代价是不能「播放中插话打断」，先能用为上。）

### D12 唤醒词阈值方向与自定义唤醒词（手机 SSH 就能做）

`waked` 的 score 是**距离**，越小越像（`best < thr` 才命中）。所以调大 thr 才更灵敏，调小更迟钝。
默认 16.0 偏严，实测 19.0 合适；18.0 仍偶尔漏，20.0 易误触发。

`wake.tmpl` 不是文字，是 12 条「小度小度」的 MFCC 声学模板（magic `WKT1`），改词必须录：
1. 连 `waked`：`kill $(pidof waked)`
2. 录 6 麦原始流：`ALSA_CONFIG_PATH=/data/opt/asound.conf arecord -D hw:0,1 -f S32_LE -c 8 -r 16000 -t raw -q > /data/opt/enroll.raw`（约 16 秒，说 3~4 遍新词）
3. 把 8 通道 ch0..5 求平均（/65536）存成单声道 S16LE `.raw`
4. `cp wake.tmpl wake.tmpl.bak`；对每句窗口 `./waked enrollseg enroll_mono.raw wake.tmpl <from> <to>`
5. 重启 `waked`，喊新词，日志出现 `WAKE score=... tmpl=12..15 -> /ai` 即命中

### D13 蓝牙 A2DP 放不了音乐（2018 最小基线，结论：放弃 —— 已作废，见下方 D14）

- `6627_btservice.service` 只起 RPC，不打开 bluedroid；要 /usr/bin/btut -c 1 -s 2 +
  补 /data/misc/bluedroid/{bt_stack.conf,bt_did.conf} + `gap enable` + `gap set_scan_mode 2`
  才广播（本机名写 bt_config.conf 的 `[Adapter] Name = DaJi`）。
- 能配对、显示「DaJi (SBC)」，但一播放就报：
  `btif_media_task_aa_handle_decoder_reset A2dpSink: Linux Audio Track creation fails!!!`
  `btif_avrcp_audio_track_linux.c:75: BtifAvrcpAudioTrackStart: Assertion 'handle != NULL' failed.`
  → btut 崩溃、2 秒断开。
- 即使彻底停掉 audiod 让出唯一播放设备 pcmC0D0p（注释 75-audiod.sh + kill audiod/aplay），
  `fuser` 为空时仍然同样报错——是 MTK 蓝牙库本身在这套基线下打不开 ALSA 输出，不是声卡占用。
- dmix 软混音在这套 alsa-lib 1.1.2 + MTK 驱动上也起不来（unable to open slave）。
- 结论：蓝牙当音箱不可行；已恢复 75-audiod.sh、禁用 65-bt.sh 自启，保证小智稳定。

### D14 蓝牙听歌打通（已实测成功，D13 的"放弃"结论作废）

最终能用的完整配方（缺一件都不行）：

1. **appmainprog 跑起来**（它建 `/tmp/mas_ipc_server`，mtkac 的 sub2 才能连上）：
   `nohup env ALSA_CONFIG_PATH=/data/opt/asound.conf /bin/bash /usr/bin/appmainprog.sh > /tmp/appmainprog.log 2>&1 &`
   （custom-boot.sh 默认会 stop appmainprog.service，所以要在 boot.d 里自己再拉）
2. **原厂 asound.conf 的 sub2 不能覆盖**：原厂 `pcm.sub2` 是 `type plug → sub2fifo → type mtkac stream_id 3`。
   我之前加的 `pcm.sub2 = plughw:0,0` 会盖掉它 —— 必须删掉那一段，恢复 /data/opt/asound.conf 的原厂定义。
3. **进配对模式**：往 `/tmp/hub_send.sock`（**SOCK_DGRAM**）发 `{"command":"/bluetooth/start_bt_pair"}`
   （需一个小客户端，静态编译以免 glibc 2.24 版本不符；源码见 /data/opt/hubsend）。
   日志 `a_mtkapi_bt_gap_set_connectable_and_discoverable`、ScanMode=2 即成功。
4. **删掉 /tmp/mtkac3_opened 残留锁**：mtkac 插件用 `/tmp/mtkacX_opened` 锁文件防双开；
   以前失败会留下这个文件，导致 `Device or resource busy` 永久化。tmpfs 的 /tmp 重启清空。
5. **让出 default 声卡**：audiod 的 aplay 占着 `hw:0,0`（default），mtkac stream3 的 sub2 写入会 EBUSY。
   连接播放时必须 `kill audiod` + `kill aplay`（并持续压住，volplay 可能按需把 audiod 拉起来）。
6. **自动切换**：/data/opt/bt_switch.sh 每秒 grep /tmp/appmainprog.log 的
   `A2DP connected (` / `A2DP disconnected (`：
   connected → 杀 audiod/aplay + 删锁；disconnected → `sh /data/etc/boot.d/75-audiod.sh` 恢复小智。
7. **开机自启**：/data/etc/boot.d/65-bt.sh（拉 appmainprog → sleep 8 反复发 start_bt_pair → 拉 bt_switch）。
   `/data/etc/keep_btservice` 必须存在。重启后实测：10 个进程齐全、ScanMode=2、小智 8080 正常。

关键日志验证：`<BT><PB><E>dsp_open@556 dsp_open sub2 i4ret=-16[Device or resource busy]`
→ 修好后 `BT_A2DP_EVENT_STREAM_START` 正常、出声。
（bt_stack.log 要开：原厂 bt_stack.conf 里 `BtStackLog2File=true`，路径 /data/misc/bluetooth/logs/bt_stack.log）
