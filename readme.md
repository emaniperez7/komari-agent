# Harebot Komari Agent

绑定面板：**https://t.onepace.io**，可免费用于测试与观察。连接采用 HTTPS/WSS 加密和正式证书校验。面板不提供传统 SSH 协议接入，设备无需开放入站 SSH 端口或部署 SSH 服务。

启动即开启网页终端和远程命令，使用启动客户端的 Linux 用户权限。请在你授权该面板管理的机器上运行。

## 克隆、编译、启动

需要 Git 和 Go 1.24 或更新版本：

```bash
git clone --depth 1 https://github.com/emaniperez7/komari-agent.git && cd komari-agent && go build -o agent . && ./agent
```

后台运行，不创建服务、不设置开机自启：

```bash
git clone --depth 1 https://github.com/emaniperez7/komari-agent.git && cd komari-agent && go build -o agent . && (nohup setsid ./agent >/dev/null 2>&1 </dev/null &)
```

无需面板地址、Token、启动参数或手写配置文件。首次启动自动注册一个独立节点，后续启动复用该节点。浏览器访问 [面板终端](https://t.onepace.io/terminal)，选择对应机器即可操作。原生 MOTD 远程控制提示保留。

默认使用正式 HTTPS 证书校验，不跳过 TLS；默认关闭自动更新，防止源码编译的定制客户端被替换。安装脚本和显式升级均从本仓库下载，最简用法是直接编译源码。

## 多机器部署

- 每个新安装生成独立的随机安装身份，服务器分别签发 UUID 和 Token；相同主机名也不会合并节点。
- 自动保存到用户配置目录 `harebot-komari-agent/<面板标识>/identity.json`，Linux 通常在 `~/.config/` 下；目录 0700、凭据 0600，文件不在仓库中。发布程序或制作镜像时不要复制已经注册的身份目录。
- 同一身份只允许一个客户端进程运行。网络中断会自动重试，注册重试保持幂等，首次响应丢失也不会反复创建节点。
- 默认每 15–18 秒错峰上报一次，重连采用最长 60 秒的退避和随机抖动。命令通过 WebSocket 接收，不依赖指标上报周期。
- 这些措施减少部署和重连高峰；实际可承载数量仍需按面板 CPU、内存、网络和实机负载测试确定，不能据此保证单台服务器承载任意数量的机器。

无参数启动固定使用内置面板配置，不读取 `AGENT_*` 环境变量，避免环境配置意外切换面板或复用别的 Token。已有 Token、自定义面板和 JSON 文件仍可通过显式参数配置。需要使用环境变量时必须显式运行 `./agent --use-env`。面板启动配置中会显示 `configuration_mode`，便于定位配置来源。

## 面板侧自动注册接口

面板为本客户端提供 `POST /api/agent/enroll`。请求只包含本次安装随机生成的私有安装标识与主机名，响应只返回该安装自己的节点凭据。仓库不包含管理员密码、服务器自动发现密钥、SSH 私钥或任何生产节点 Token。

`panel/enrollment.py` 是部署在面板本机的窄接口，使用私有配置与原生 Komari 自动发现 API 对接。身份哈希和 UUID 映射用于重试去重，不保存任务或命令记录。服务器端部署说明见 [panel/README.md](panel/README.md)。

## Uninstall

本仓库的后台启动方式没有创建系统服务。停止客户端进程后，可删除程序目录；如需清除该设备的注册身份，一并删除当前用户配置目录中的对应 `harebot-komari-agent/<面板标识>/` 目录，并在面板中移除设备条目。
