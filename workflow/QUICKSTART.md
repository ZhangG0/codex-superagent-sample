# 安装与整套启动

Workflow 是主服务，飞书 Bridge 是可选消息入口。启用飞书后，统一命令同时管理两者；看板单独打开不代表飞书接收在线。

## 当前电脑

在 workflow 目录运行：

```sh
python3 suite.py start
python3 suite.py status
python3 suite.py restart
python3 suite.py stop
```

macOS 后台运行，退出终端后继续；当前版本不自动配置开机启动。有工作正在执行或回收时，重启和停止会被拒绝，等交付后再操作。看板右上角显示飞书连接状态。连接在线只表示长连接已建立，首次配置仍需在绑定群 @机器人验证收发。

## 迁移或交给其他人

在原电脑导出源码：

```sh
python3 suite.py package --output /tmp/codex-workflow.zip
```

分发包包含 workflow、feishu-codex-bridge 和技能源码，不含依赖、私人配置、数据库和凭据。它是干净安装包，不会迁移历史任务或正在执行的工作。不要直接复制整个项目文件夹给其他人。

新电脑目前推荐 macOS。安装 Node.js 24.12+、Python 3.10+（推荐 3.12），安装并登录 Codex。解压后保留三个同级目录，进入 workflow。直接使用主仓库源码时，将 feishu-codex-bridge 克隆到主仓库同级，再进入主仓库内的 workflow；统一入口同时支持这两种目录布局：

```sh
python3 suite.py install
python3 suite.py init
python3 suite.py skill
python3 suite.py chats
```

install 需要联网下载依赖。skill 安装到当前用户的 Codex 技能目录；已有技能不会被覆盖。chats 列出现有聊天编号。在 Codex 中先创建项目入口聊天和另一个执行聊天，二者使用自己的项目目录；入口同时负责独立验证，执行聊天负责修改。

首次绑定时二选一：仅接 Codex 可运行以下命令；如果也要接飞书，先完成后面的飞书配置，再将群和机器人编号一并加到这条命令中。替换下列值：

```sh
python3 suite.py configure --project myproject --project-root /absolute/project/path --entry-thread ENTRY_ID --worker-thread WORKER_ID --enable-execution
```

同时接飞书时，先运行下列命令，在本机录入凭据，保持命令运行并在目标群 @机器人。按 Ctrl-C 退出后会显示机器人及已发现的群编号：

```sh
python3 suite.py feishu-setup
```

再在 configure 命令上增加 `--group-id CHAT_ID --bot-id BOT_OPEN_ID`（首次绑定时一并填写）。使用者需要自己的飞书应用或经管理员配置的应用，按 Bridge 文档配置机器人、长连接订阅和群权限。飞书应用凭据仅在本机录入，不发到聊天。不加 --enable-execution 时自动执行默认关闭，确认本地研发范围后再开启。configure 不会覆盖已有聊天绑定；后续调整编辑本机 config.local.json 与 Bridge config.json。

```sh
python3 suite.py doctor
python3 suite.py start
python3 suite.py status
```

打开 http://127.0.0.1:4317/。doctor 只检查安装及绑定；status 检查服务及飞书连接。最后在绑定群 @机器人发送一条明确的测试需求，确认消息登记、执行及结果通知。Codex 直接输入需在入口调用工作流技能登记，不会监听所有聊天。

其他 POSIX 系统可尝试 `python3 suite.py run` 前台运行，按 Ctrl-C 整套停止；目前未做 Linux 实机验收。Bridge 使用 POSIX 文件锁，Windows 暂不作为支持平台。

## 数据与故障

Workflow 数据默认保存在当前用户应用数据目录；Bridge 数据在其 var 目录。本机配置只保存本机路径和绑定。统一启动会对齐两者的地址、数据库引用和认证文件路径；变更前的配置备份在各配置目录的 .local/config-backups 中。

飞书接收掉线时，看板显示“飞书接收不可用”，需要用户决定的通知会提示改在 Codex 入口回复。统一启动最多等待约 40 秒；未就绪会报错，不把只有看板启动当作整套成功。若通过环境变量提供飞书凭据，后台托管配置也会以仅本人可读权限保存这些值；分发包会排除此目录。后台日志在 workflow/.local/suite/，不要公开分享含私人信息的日志。

旧版单独启动命令仍可用于排查；日常使用以上统一入口。重新部署或重装前先确认没有活动任务，备份自己的配置和数据，不在不同电脑间同时运行同一组任务。
