# PI 数据导入

通过 文件 → 导入 → 导入 PI 数据 打开窗口。PIReader 默认优先使用 PI AF SDK 取数：未写 `Sdk`、写 `Sdk=AF` 或 `Sdk=AUTO` 时先尝试 AF SDK，若本机缺少 AF SDK 或调用失败则自动回退到经典 PI SDK。导入界面的“取数引擎”下拉框可切换“AF SDK（默认，失败回退 PI SDK）”或“PI SDK”；选择后点击“保存配置”写入 `Sdk=AF` 或 `Sdk=PI`，`Sdk=PI` 强制只使用 PI SDK。目标机须至少具备 PI AF Client（AF SDK，默认）或 PI SDK/PIPC（回退/强制 PI）之一并具有相应授权，且能够访问配置的服务器。MiniJMP 不需要启动 Dash 服务。

Windows 发布包在 MiniJMP.exe 同级附带 PIReader\PIReader.exe 与 PIReader\config.txt；PIReader 使用 .NET Framework 4.8、x86 构建。企业内部构建随附三个 PI SDK DLL（OSIsoft.PISDK.dll、OSIsoft.PISDKCommon.dll、OSIsoft.PITimeServer.dll），用于回退或强制 PI SDK 数据访问；公开包不随附任何 OSIsoft/AVEVA SDK DLL，AF SDK 同样不随包分发，由目标机安装的 PI AF Client 提供。PI Server 连接只能在企业内网验证。

程序固定从应用根目录下的 `PIReader/PIReader.exe` 运行：源码运行时以项目根目录为应用根目录，打包运行时以 `MiniJMP.exe` 所在目录为应用根目录（不是 `_internal`）。不能通过界面、注册表或环境变量改用其他程序；文件缺失时会提示组件缺失。默认配置为应用根目录下的 `PIReader/config.txt`；`PI_CONFIG` 环境变量可预置当前运行的配置路径。可直接编辑服务器、用户、密码和取数引擎，密码输入以遮罩显示；若配置文件不存在，仍可手动填写并点击「保存配置」创建该文件。点击「保存配置」会将连接参数和取数引擎写入当前配置文件。

每行输入一个 Tag（最多 30 个，忽略大小写去重），或输入 Tag Mask 搜索、勾选后添加。时间支持绝对时间及现有 PI 表达式（如 *、*-1h、*-1d）；采样间隔默认 1m，可选 30s、1m、5m、10m、30m、1h 或自定义。自定义使用正整数加单位 s、m、h、d 或 w，例如 45s。预计超过一百万个数据点或无法估算时会要求确认，不截断查询数据。搜索结果如被 PIReader 限制会明确提示缩小 Mask。

修改连接参数后，先点击「保存配置」再搜索或导入。查询期间连接配置暂不可编辑或切换。成功更换服务器或配置文件会清除旧搜索结果，待导入 Tag 会保留。已存在但无法读取的配置请检查路径、权限和 UTF-8 编码，恢复可读后可用同一路径重试。

成功后会新建并选中 PI 数据工作表，原工作表及其他工作表保留。结果包含 Timestamp 列及原始 Tag 列；若 Tag 名为 Timestamp，保留 Tag 原名，时间列使用 Timestamp (time 1)，编号递增避开已有 Tag 名。结果可继续统计、绘图和保存。空结果、错误、超时和取消不改变工作表。

查询在后台线程运行，最长等待 300 秒。取消会立即关闭窗口并丢弃迟到结果；已经启动的 PIReader 仍可能运行到完成或超时。另行选择的 config.txt 只在本程序运行期间有效；重启后恢复默认的 `PIReader/config.txt`。配置路径不写入注册表或其他用户设置文件。凭据只有点击「保存配置」才会写入当前配置文件。

查询状态和错误信息显示在底部按钮左侧，可选中复制。
