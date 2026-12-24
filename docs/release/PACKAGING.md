# Windows 发布说明

当前 WebView2 构建、验证和发布条件见仓库根目录的[打包操作卡](../../PACKAGING.md)。本文原为旧版桌面程序的本机打包笔记，不再提供现行指令。旧版笔记（包括当时未完成的办公验收）保存在清理基线的同一路径；参见[历史证据与现行复验](../repository-evidence.md)。

以下保留原操作卡的现场核验清单；本次清理未执行这些检查。

## 必须在办公电脑验收

本机构建通过不代表企业环境可用，以下各项只能在办公电脑确认：

1. Defender 是否拦截 `MiniJMP.exe` 与 `PIReader.exe`。
2. TsdEncrypt 环境下能否启动、离线帮助能否正常打开。
3. CSV/Excel 导入导出、`.dexpl` 保存后在**另一台授权机**能否打开。
4. 普通用户权限下启动；确认重启后 PI 配置恢复为默认 `PIReader\config.txt`，且未写入 `HKCU\Software\MiniJMP\PIImport`。
5. PI 导入功能：包内 `PIReader\` 已就位，但还需要目标机装有 PIPC/PI SDK 运行时、
   且能连到 `config.txt` 中的 PI 服务器——本机无内网连接，无法预先验证这一步。
