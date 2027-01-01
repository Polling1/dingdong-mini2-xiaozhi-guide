# ⑥ 部署改造版 alarm + 6 个常驻组件

> 2018 最小基线不带 `alarm`，:8080 没人在听。把 sky 仓库 `bin/` 的 8 个二进制 + `deploy/` 的配置 + `boot.d` 脚本推上去。

## 需要的东西（都在 sky 仓库里）

| 本地路径 | 设备路径 |
|---|---|
| `bin/alarm` `bin/aplay` `bin/audiod` `bin/keyd` `bin/ledd` `bin/logfilter` `bin/waked` `bin/mcpgo` | `/data/opt/` |
| `deploy/asound.conf` `deploy/wake.tmpl` `deploy/workdayAlarmClock.json` | `/data/opt/` |
| `deploy/boot.d/*.sh`（9 个） | `/data/etc/boot.d/` |

## 下载：不要用 codeload 整包 zip

45MB 的 zip 网吧会断（`curl: (56) SSL channel closed abruptly`）。
用 [scripts/chunk_dl.py](../scripts/chunk_dl.py)：**每 512KB 一个 Range 请求，8 线程，断了一块只重下那一块，md5 校验后拼回**。

```
xz_dl/
  bin/alarm ... (8)
  deploy/... (12)
```

md5 必须对上（MD5SUMS.txt）：

```
994bbb1e25bf93c58985e8dc8d2a8c9d  bin/alarm
992b40ba7a3003e30634877a0017f0f3  bin/aplay
a0237b9d9343d0eeadce2b85fc02b865  bin/audiod
81933121e5dc53298a42da3b94ffb27d  bin/keyd
8289d7d9fcb46754a32fca4428cc4dd8  bin/ledd
0ce208f8473bec66a178ee3a94971454  bin/logfilter
d775b21c7a29d0b6a0f2288db2878691  bin/mcpgo
34d715474fca9d7535b913c82031f948  bin/waked
bd2c5e8f8846fe61d43efdaa267a9f7c  deploy/asound.conf
dfdc6cf9636f7815981c0db400f77f68  deploy/wake.tmpl
b7e2876fcff809c0961667542f9a0133  deploy/workdayAlarmClock.json
```

## 推送（单行版，别让 PowerShell 引号打结）

```powershell
$w="C:\dd-work"; $adb="$w\platform-tools\adb.exe"; $r="$w\xz_dl"
foreach($f in @("alarm","aplay","audiod","keyd","ledd","logfilter","waked","mcpgo")){ & $adb push "$r\bin\$f" "/data/opt/$f" }
& $adb push "$r\deploy\asound.conf" /data/opt/asound.conf
& $adb push "$r\deploy\wake.tmpl" /data/opt/wake.tmpl
& $adb push "$r\deploy\workdayAlarmClock.json" /data/opt/workdayAlarmClock.json
Get-ChildItem "$r\deploy\boot.d\*.sh" | ForEach-Object { & $adb push $_.FullName "/data/etc/boot.d/$($_.Name)" }
& $adb shell "chmod +x /data/opt/alarm /data/opt/aplay /data/opt/audiod /data/opt/keyd /data/opt/ledd /data/opt/logfilter /data/opt/waked /data/opt/mcpgo /data/etc/boot.d/*.sh; mkdir -p /data/opt/alarm_music; md5sum /data/opt/alarm /data/opt/aplay /data/opt/audiod /data/opt/keyd /data/opt/ledd /data/opt/logfilter /data/opt/mcpgo /data/opt/waked; df -h /data/opt"
```

期望：8 个 md5 与上面一致；`ubi2:opt 36M 22M 13M 64% /data/opt`。

## 重启 → 验 6 进程

```powershell
& $adb reboot
Start-Sleep -Seconds 45
& $adb devices
& $adb shell "ps w | grep -E 'alarm|logfilter|ledd|keyd|waked|audiod' | grep -v grep"
& $adb shell "curl -s http://127.0.0.1:8080/status | head -c 200"
```

期望：
- 6 个进程：`alarm`（sh -c ./alarm 2>&1 | logfilter）、`logfilter`、`ledd`、`keyd`、`waked ... wake.tmpl 16.0`、`audiod`
- `netstat -ltn | grep 8080` → `LISTEN`
- `/status` 返回 JSON（`isAlarm:false,..."musicApi":"netease"`）

## boot.d 的 9 个脚本（按文件名序自启）

| 脚本 | 作用 |
|---|---|
| 00-time-sync.sh | HTTP Date 校时（TLS 依赖） |
| 10-audio-path.sh | 喇叭功放 GPIO3 + 出厂 amixer 通路（没它没声音） |
| 20-alarm.sh | `cd /data/opt; PATH=/data/opt:$PATH ALSA_CONFIG_PATH=... nohup sh -c './alarm 2>&1 \| /data/opt/logfilter >> /data/opt/alarm.log'` |
| 30-softvol-sync.sh | 网页假音量 → 内核 softvol |
| 40-mcp.sh | mcpgo（要 MCP token，第 5 步才开） |
| 50-ledd.sh / 60-keyd.sh / 70-waked.sh / 75-audiod.sh | 灯环 / 按键 / 唤醒 / 混音 |

## 可选：点歌（MCP token）

需要小智控制台里的 MCP token → 写到 `/data/opt/mcp-token`（600）→ 起 mcpgo。
不弄也不影响对话。

## 重启后的 8080 不通？

先看 `ps` 有没有 alarm；没有就手动 `sh /data/etc/boot.d/20-alarm.sh`。
注意 20-alarm.sh 用了 `if ! pidof alarm`，**手动重启要同停同启**：

```powershell
& $adb shell 'kill $(pidof alarm) $(pidof logfilter); sleep 1; sh /data/etc/boot.d/20-alarm.sh; sleep 3; ps w | grep -E "alarm|logfilter" | grep -v grep'
```
