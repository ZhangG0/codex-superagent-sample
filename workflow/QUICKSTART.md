# 安装与整套启动

一个仓库包含 Workflow、Dashboard、Codex 适配器、技能和飞书入口。飞书模块位于 integrations/feishu/，不需要另外克隆 Bridge。

## 新电脑或其他人使用

推荐 macOS。先安装 Node.js 24.12+、Python 3.10+（推荐 3.12），安装并登录自己的 Codex，然后：

```sh
git clone https://github.com/ZhangG0/codex-superagent-sample.git
cd codex-superagent-sample
python3 manage.py install
python3 manage.py init
python3 manage.py skill
python3 manage.py chats
```

也可以解压源码分发包后进入其中的 codex-superagent-sample 目录。install 需要联网下载依赖；init 不覆盖已有配置，自动执行默认关闭。skill 安装到当前用户的 Codex 技能目录，已有技能不会覆盖。chats 列出已有聊天编号；先在 Codex 创建自己的项目入口聊天及另一个执行聊天，入口同时负责独立验证，执行聊天负责实施。

替换自己的项目路径和聊天编号：

```sh
python3 manage.py configure --project myproject --project-root /absolute/project/path --entry-thread ENTRY_ID --worker-thread WORKER_ID --enable-execution
```

不加 --enable-execution 时保持自动执行关闭。已有绑定不会被 configure 覆盖；后续编辑 workflow/config.local.json。

### 可选：飞书入口

如果首次安装就需要飞书，先完成这一步，再执行上面的 configure 命令，并一并附加 `--group-id CHAT_ID --bot-id BOT_OPEN_ID`。

```sh
python3 manage.py feishu-setup
```

使用自己的飞书应用或管理员已配置的应用，按 [飞书模块说明](../integrations/feishu/README.md)启用机器人、长连接订阅和群权限。命令在本机录入凭据，不要发到聊天。保持命令运行，在目标群 @机器人；按 Ctrl-C 退出后会显示已识别的机器人和群编号。凭据保存在 integrations/feishu/var/credentials.json，仅本人可读；群绑定配置在 integrations/feishu/config.json。

### 启动

```sh
python3 manage.py doctor
python3 manage.py start
python3 manage.py status
```

打开 http://127.0.0.1:4317/。启用飞书后，统一命令同时管理 Workflow 和飞书入口；只打开看板不代表飞书在线。首次配置后在绑定群 @机器人发送一条范围明确的测试需求，检查消息登记、执行及结果通知。Codex 直接输入需在入口调用工作流技能登记，不监听所有聊天。

## 日常管理

在仓库根目录运行：

```sh
python3 manage.py start
python3 manage.py restart
python3 manage.py stop
python3 manage.py status
```

macOS 在后台运行，关闭终端后继续；当前版本不自动配置开机启动。有工作执行或回收时，停止和重启会被拒绝，等交付后再操作。也可在 workflow 目录使用 suite.py 的相同命令。

看板显示飞书连接状态。连接在线表示长连接建立，不能代替真实群权限或收发验证。doctor 检查安装及绑定，status 检查服务和连接。其他 POSIX 系统可尝试 `python3 manage.py run` 前台运行，按 Ctrl-C 整套停止；目前未做 Linux 实机验收。Bridge 使用 POSIX 文件锁，Windows 暂不作为支持平台。

## 从旧版两个仓库迁移

先等待当前工作结束，在旧 workflow 目录运行 `python3 suite.py stop`，确认两个旧服务已停止。不要同时运行新旧服务。

在新主仓库安装依赖，尚未 init/configure 时执行：

```sh
python3 manage.py install
python3 manage.py migrate --legacy-workflow /absolute/old/workflow --legacy-bridge /absolute/old/feishu-codex-bridge
python3 manage.py doctor
python3 manage.py start
python3 manage.py status
```

迁移命令保留原项目和聊天绑定、调度开关、凭据、待处理消息及待发送记录，不重新建单。应用数据目录中的 Workflow 数据库保持原位置；明确存放在旧工作目录内的数据库和认证文件会迁到新目录。Bridge 数据库用 SQLite 备份接口迁移并校验；旧目录保留以便回退。新目录已有配置或运行数据时拒绝覆盖。回退前必须先停止新服务，核对迁移后是否产生新记录，不能直接启用旧数据库。

## 分发与数据

```sh
python3 manage.py package --output /tmp/codex-superagent-sample.zip
```

分发包保持单仓库目录，包含源码和许可证，不含依赖、私人配置、数据库和凭据。它是干净安装包，不迁移历史任务或正在执行的工作，不要直接分享整个运行目录。

Workflow 默认将数据库保存在当前用户应用数据目录；飞书状态在 integrations/feishu/var。统一启动对齐两者的地址和认证文件路径，变更前的配置备份在各配置目录的 .local/config-backups。后台日志在 workflow/.local/suite；不要公开分享含私人信息的日志。通过环境变量提供凭据时，私有托管配置也会保存这些值，分发包会排除该目录。

飞书接收掉线时，看板提示不可用；需要用户决定的通知会提示改在 Codex 入口回复。统一启动最多等待约 40 秒，未就绪会报错，不将只有看板运行当作整套成功。
