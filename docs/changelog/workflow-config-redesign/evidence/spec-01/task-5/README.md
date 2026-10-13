# Task 5 / N08

本地 branch `workflow-reimp`，基准 `0eeb37f1`。描述 DTO/API、加载重试/代次守卫、创建保护、六类默认生成、纯 catalog 和输出推导均消费服务端描述；专用面板保留。所生成 JSON 样本仅供测试，后端 drift 检查锁定六类全部字段，无生产 fallback 常量。重复显示名选项附类型/短 key，存储完整 key。

RED：`red.log.gz` 六个描述反例，`creation-red.log.gz` 是旧常量路径允许失败加载后创建节点的行为失败。`view-red.log.gz` 是接线中间状态，不作为纯 RED 证明。

GREEN：`frontend-final.log.gz` 1418 tests / 127 files，29.75s，exit 0；`backend-unit.log.gz` 4158 passed / 463 deselected / 5 warnings，193.75s，exit 0；`backend-check.log.gz` lint + pyright 0 errors/0 warnings，exit 0；`typecheck-2.log.gz` exit 0；`frontend-build.log.gz` exit 0（既有大 chunk 提示）；`frontend-acceptance-2.log.gz` 输出来源/设计 token 23 passed，exit 0。

保留真实中间失败：`frontend-full.log.gz` 测试公共 setup 过早导入 API，导致 mock 未接管和本机网络尝试被权限拒绝；已将 InjectionKey 提取到不导入 transport 的纯 context 文件。`frontend-full-2.log.gz` 3 failed，补入缺失描述 mock 并更新重复名新展示断言后全量通过。`frontend-acceptance.log.gz` 有临时子流 ID 引发被拒绝本机请求，已改为纯展示断言空子流 ID；`frontend-acceptance-2.log.gz` 无网络错误。没有真实 LLM/外部服务调用。

大日志为原文 gzip，manifest 记录解压 sha256；历史性能文件保留本轮观察副本并还原旧证据，未覆盖历史结果。独立复核和产品 PG/浏览器验收在 Task 6。
