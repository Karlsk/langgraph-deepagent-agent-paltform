# Spec 06：模型提供商与模型管理界面

> 状态：待 review、未实施；预算：2–3 人天。前置：[共同门槛](README.md#2-强制前置门槛)、[spec 03](spec-03-form-surfaces.md)、[spec 04](spec-04-application-cards.md)。

## 1. 交付

提供商卡片化，收敛模型管理/发现/回收站的视觉层级。模型明细和批量选择继续使用紧凑表格，不创建第二套模型资源契约。

## 2. 约束

T06-01：卡片展示名称、类型、endpoint、enabled、health和接口已有计数；只显示已有masked API key，明文不取回也不写缓存。名称进入模型管理，更多菜单保留编辑、测试连接、软删除；disabled provider不可测试的原约束保持。

T06-02：列表复用真实分页。当前若无关键词控件且API未暴露查询，则本轮不新增搜索；有已交付keyword时按服务端契约使用。回收站保留本地筛选/分页及恢复/永久删除原确认，不将其改成营销卡片。

T06-03：提供商短表单依spec03，labels中文业务化并保留编辑时name不可变、API key留空保持原值。模型表单、发现、批量勾选保持字段和payload，模型ref始终使用正式身份，不根据显示名制造绑定。

T06-04：模型管理外层与模型编辑内层若仍为嵌套dialog，统一清晰的标题、大小和关闭顺序，内层不覆盖外层全部操作；较长列表独立scroll。关闭发现/编辑后恢复父层焦点与选中，不重置模型管理数据。调用成功仅按原规则刷新对应数据。

T06-05：计数和健康未知显示未知，不加载每个provider详情来拼卡片；连接测试真实凭据只由原请求路径处理，浏览器验收用fake。主题覆盖表格header/行hover、选中、禁用和浮层。

## 3. 触点

`ProviderList.vue`、`ProviderModelDialog.vue`、`ModelDiscoverDialog.vue`、`ProviderTrashList.vue`、`ProviderTrashDetailDialog.vue`及相关组件测试。request、provider解析与模型装配不变。

## 4. 任务

- [ ] UI06-A：RED覆盖菜单/disabled/留空凭据/模型批量和回收站原行为。
- [ ] UI06-B：接公共卡片与表单外观，保留计数、身份与健康区别。
- [ ] UI06-C：收敛模型管理/发现/回收站的scroll与浮层层级。
- [ ] UI06-D：全门禁、双主题与键盘浏览器验收。

## 5. 验收

1. 编辑时API key留空仍保持凭据，masked值不进入提交字段，卡片不显示明文。
2. 禁用/未知健康provider可区分，测试loading与结果正确归属；模型管理入口可用。
3. 模型创建编辑、发现勾选、取消/提交与重新刷新保持原payload和选项身份。
4. 回收站恢复、永久删除取消及失败均正确，双主题表格可读。
5. 长endpoint、多模型、小屏内层浮层、Escape关闭顺序与焦点实际浏览器通过。

## 6. 范围外

模型能力探测、provider默认/节点覆盖语义、SDK升级、凭据服务、价格/费用目录和后端搜索。
