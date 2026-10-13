# Task 3 — N04/N05

RED：red.log（8 个行为失败）、page-red.log（四入口/旧删除缺陷）、selection-red.log（自动删除关闭后的选中状态）、io-draft-red.log（未确认文本被清掉、语义/语法状态未分离）。体积较大的完整日志以 gzip 保存，逐字节校验及原始 SHA256 见 compression-manifest.json；各 summary 保留命令末尾。

GREEN：纯删除与页面/表单/Loop/真实 VueFlow 专项通过；最终全量 frontend 1407 通过/126 files，24.21 秒、exit 0（frontend-complete）；之后移除 VueFlow 已弃用的 options 入参，相关画布/路由/composable/token 专项 60 通过（delivery-targeted），exit 0。最终交付再用 task-done 运行完整前端。frontend type-check 0（typecheck-delivery）、build 0（build-delivery，6.57 秒，沿用基线已有大 chunk 提示）。backend unit 4126 通过/463 deselected，152.69 秒、exit 0（backend-unit），make check 0（backend-check）。原历史性能 JSON 不覆盖，本次副本独立保存在此。

行为：右键/面板/键盘/批量共用 planNodeDeletion→useConfirm→replaceDefinition；VueFlow 禁止自动删除，选择/尺寸/边状态显式适配。同次计算 nodes/edges/body/entry/layout/output source，无补边；入口清空有提示，最后节点可留空本地编辑。Loop 明确保留/删除成员/取消；确认等待期间文档或路由改变不安装旧结果。纯函数保留原 ref/模板/字段草稿/工作流 outputs，并给结果文档路径。

草稿：父 mounted 汇总子 invalid，事件携 node key 所有权，销毁只清原 owner；JSON 语法无效可修复或 useConfirm 明确放弃。IO 字段语法草稿也不因关闭/重开清掉。语义失效 ref 不锁编辑；输出原阻断级类型冲突单独阻断保存，原 UNRESOLVED/空行警告不升级。

自查：没有换 DSL/新节点/撤销框架/DB/V-23；既有 replaceDefinition/project 已支持完整文档和空数组，新增 composable 回归证明无需另写安装接口。特殊无效 output draft 的 raw 字段保留，解绑仅改 source，避免 sanitize 重写用户文本。真实浏览器鼠标/键盘体验仍待 Task 6，happy-dom 不冒充浏览器验收。
