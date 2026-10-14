# 测试准备边界

2026-10-14，本次一次性数据库初始化的宿主 api 导入触发公共 cl100k_base.tiktoken 分词缓存下载（HTTP200），发生于 pytest 之前；没有真实模型推理。原schema创建成功，后续PG RED3失败4通过来自预期历史装配拒绝。全量验收使用 private sitecustomize 阻断非回环 TCP；不改产品/测试代码，不触碰产品数据库。该准备时点不冒充零网络验证命令。
