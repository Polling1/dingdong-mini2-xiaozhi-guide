# ④⑤ 配网 · SSH · 小智绑定

## ④ 配网（dd-wifi）

手机开 **2.4GHz 热点**（手机自己要有移动数据）。热点名不要带空格。

```powershell
$adb = "$w\platform-tools\adb.exe"
& $adb shell "dd-wifi 'YourSSID' 'YourPass'"
```

成功回显：

```
Wi-Fi Connected!
SSID       : YourSSID
IP Address : 10.x.x.x
SSH Command: ssh root@10.x.x.x
```

> **SSID 带空格会被 sh 拆词** → `Line 6: Invalid passphrase length 5 (expected: 8..63) 'Turbo'`。
> 把整个远程命令用双引号包、里面用单引号包 SSID 也一样会被拆。**改热点名，别带空格。**

## ④ 校时（重要，TLS 要用）

```powershell
& $adb shell "sh /data/etc/boot.d/00-time-sync.sh; date"
# time sync OK (http): Fri Jan 1 21:32:34 CST 2027
& $adb shell "ping -c 2 -W 2 223.5.5.5"
# 2 packets transmitted, 2 received
```

如果 `ping` 全丢 → 手机热点没网（手机上开移动数据）或热点客户端隔离。
- 热点隔离的表现：**PC ping 不到音箱**（`ping 10.x.x.x` 100% 丢包）。此时 SSH 走 USB：

```powershell
& $adb forward tcp:2222 tcp:22
ssh -p 2222 root@127.0.0.1
```

## ④ 改 root 密码（≠ chpasswd）

默认密码 `dingdong`。`chpasswd` 这台机器上会：

```
chpasswd: PAM: Authentication failure
```

改法：本地算一个 SHA-512 哈希写进 `/data/etc/shadow`（`/etc/shadow` 绑它）。

```python
# PC 上（python3）算哈希：
import crypt
print(crypt.crypt('你的新密码', crypt.mksalt(crypt.METHOD_SHA512)))
# → $6$xxxxxxxx$...
```

```powershell
$s = @'
#!/bin/sh
H='<上面算出来的 $6$... 整串>'
sed -i "s|^root:[^:]*:|root:$H:|" /data/etc/shadow
chmod 400 /data/etc/shadow
cut -c1-70 /data/etc/shadow | head -1
'@
[IO.File]::WriteAllText("$w\fixpw.sh", $s.Replace("`r`n","`n"))
& $adb push "$w\fixpw.sh" /tmp/fixpw.sh
& $adb shell "sh /tmp/fixpw.sh"
```

⚠️ **写完要 `cat /data/etc/shadow > /etc/shadow`**（in-place 覆盖，不要 sed -i / mv）：
`/etc/shadow` 是 bind-mount，`sed -i` 会换 inode，绑载还指旧文件 → SSH 还是 deny。

```powershell
& $adb shell "cat /data/etc/shadow > /etc/shadow; cut -c1-50 /etc/shadow | head -1"
```

然后 `ssh -p 2222 root@127.0.0.1`，输新密码 → `root@dingdong-mini2-xxxx:~#` 成功。
（SSH 首次连接要答 `yes` 接受指纹。）

## ⑤ 开小智客户端 + 取配对码

```powershell
$adb = "$w\platform-tools\adb.exe"
& $adb shell "curl -s 'http://127.0.0.1:8080/xiaozhiset?enabled=1&wakeEnabled=1&talkInterrupt=1&autoGain=1&pauseMedia=1&autoContinue=1&smartTrigger=1&silenceTimeoutMs=30000&disableWakeDuringPlayback=0'"
# → {"ok":true,...}
& $adb shell "curl -s http://127.0.0.1:8080/xiaozhi"
# → "enabled":true,"hasToken":false,status.state:"idle"
& $adb shell "curl -s http://127.0.0.1:8080/xiaozhiactivate"
# → {"activated":false,"code":"504970","message":"...","ok":true}
```

拿 6 位 code 去 https://xiaozhi.me 控制台 → 设备管理/添加设备 → 输入配对码 → 提交。

**配对成功判据**（再调一次）：

```powershell
& $adb shell "curl -s http://127.0.0.1:8080/xiaozhiactivate"
# → {"activated":true,"code":"","message":"","ok":true}
```

> 改造版 alarm 的 `hasToken` 永远 false（token 只在进程内存 cache，不写回 `workdayAlarmClock.json`）。
> 别纠结 hasToken，看 `activated:true` 和 `/ai` 后的状态。

## ⑤ 试话

```powershell
& $adb shell "curl -s http://127.0.0.1:8080/ai"          # {"ok":true}
& $adb shell "curl -s http://127.0.0.1:8080/xiaozhi | tail -c 200"
# → "state":"listening","backend":"arecord","lastKind":"tts","lastText":"..."
& $adb shell "curl -s http://127.0.0.1:8080/aistop"       # 结束这一轮
```

`lastKind:"tts"` + `lastText` 有文字 = 端到端通了（录音 → 云 → 应答）。
也可以按顶部 **O 键** 或喊「**小度小度**」。
