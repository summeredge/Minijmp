# PI 数据导入

通过 文件 → 导入 → 导入 PI 数据 打开窗口。PIReader 所需的 PI SDK 必须安装在本机，且能够访问配置的服务器。MiniJMP 不包含 PI SDK，也不需要启动 Dash 服务。

Windows 发布包在 MiniJMP.exe 同级附带 PIReader\PIReader.exe 与 PIReader\config.txt；PIReader 使用 .NET Framework 4.8、x86 构建，随包的 OSIsoft 组件以组织授权清单为准。目标机可能仍需安装 PIPC/PI SDK 运行时，PI Server 连接只能在企业内网验证。

程序固定从应用根目录下的 `PIReader/PIReader.exe` 运行：源码运行时以项目根目录为应用根目录，打包运行时以 `MiniJMP.exe` 所在目录为应用根目录（不是 `_internal`）。不能通过界面、注册表或环境变量改用其他程序；文件缺失时会提示组件缺失。导入窗口只选择 `config.txt`，可用 `PI_CONFIG` 环境变量预设路径；Windows 会保存有效配置路径供下次使用，但不会读取、保存或记录配置文件内容。

每行输入一个 Tag（最多 20 个，忽略大小写去重），或输入 Tag Mask 搜索、勾选后添加。时间支持绝对时间及现有 PI 表达式（如 *、*-1h、*-1d）；采样间隔支持 1m、5m、10m、30m、1h。预计超过一百万个数据点或无法估算时会要求确认，不截断查询数据。搜索结果如被 PIReader 限制会明确提示缩小 Mask。

成功后会新建并选中 PI 数据工作表，原工作表及其他工作表保留。结果包含 Timestamp 列及原始 Tag 列；若 Tag 名为 Timestamp，保留 Tag 原名，时间列使用 Timestamp (time 1)，编号递增避开已有 Tag 名。结果可继续统计、绘图和保存。空结果、错误、超时和取消不改变工作表。

查询在后台线程运行，最长等待 300 秒。取消会立即关闭窗口并丢弃迟到结果；已经启动的 PIReader 仍可能运行到完成或超时。窗口不保存 Tag 或凭据，只保存配置路径。

查询状态和完整错误信息显示在固定高度的只读文本框中，可滚动查看和复制。
