# Task 0 完整测试源码快照

原交付 `122d2a3` 没有持久保存当次完整历史源码，只有命令 SHA 与日志。这是 spec §7 的真实证据缺项，不能由最终通过豁免。本目录的 10 个历史版本是 **2026-10-03 fix round 1 从原始会话记录事后重建**，不是当时已经保存的文件。

`manifest.json` 映射全部 21 条原命令：18 条记录测试 SHA，3 条在测试源码创建前执行。每项列出完整快照路径、bytes、SHA、原始一基会话行号/call ID、恢复时间与方法。`recovery-inputs/provenance.json` 指向原始会话；这里只保留 1 次必要创建文本、7 次精确补丁，没有复制整份会话或无关凭据。

两个格式化步骤使用未变的 Ruff 0.11.4，在 stdin 上重放原格式化，未修改工作区测试。10 个独特源码 SHA 全部与原 command.json 逐字节匹配，旧 21 条命令/日志及 source-hashes 共 43 个文件与原提交保持一致，基线见 `original-records-baseline.json`。

恢复/静态核查源码与实际输出、exit 在 `../fix-round-1/{recover-snapshots,verify-snapshots}.*`。这两次静态命令发生在修复 fixture 之前；历史 `manifest.json` 的 current_test_sha256 表示当时仍为 `122d2a3` 的源码，不代表之后的工作区。历史恢复脚本含该时刻的工作区相等断言，因此在已修改 fixture 的 checkout 重跑应使用最终综合核查脚本，而非把旧 checkout 断言当成当前源码断言。

本轮新 RED/GREEN/format/门禁的每次完整源码在执行前即持久保存，路径同为 `<完整 SHA>.py.txt`，性质与历史重建分开标记。`../fix-round-1/source-manifest.json` 映射这些新命令、bytes、SHA、保存时间，包含最终当前源码；旧 10 版/21 命令 manifest 保持原样。最终综合核查脚本/输出/exit 见 `../fix-round-1/verify-all-snapshots-final.*`，只用 stdlib+Rich 校验文本、hash、映射及已记录门禁，不导入测试/app。

产品、公开签名和 EXP gate 均未修改；gate 保持 OPEN。原失败、首次新回归 harness 捕获重复 singleton 的失败、真实 cleanup RED 与 GREEN 均有独立日志与完整源码，不能把 harness 失配称为有效 RED。
