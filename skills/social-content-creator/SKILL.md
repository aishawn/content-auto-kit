# social-content-creator

## 何时使用

需要为 Facebook / Instagram / TikTok 生成可直接发布的英文文案时。也可用于重写已经写好的中文卖点。

## 输入

1. 产品事实块（来自 `clients/<client>/` 与 SKU manifest，**不得新增事实**）
2. 品牌档案（`brand-profile.md`）
3. 文案风格（`content-style.md`）
4. 平台规格（见下表）

## 平台规格

| 平台 | 标题 | 正文 | Hashtag | 关键约束 |
|---|---|---|---|---|
| Facebook | ≤70 字符 | 320–600 字符，2–4 句 | 3 | 首句必须落在场合或收礼人，不落在产品 |
| Instagram | ≤60 字符 | 首行钩子 ≤125 字符，后接 3–5 短行 | 5–8 | 正文不放链接；靠换行制造节奏 |
| TikTok | ≤40 字符（即屏幕钩子） | ≤150 字符，口语 | 3–5 | 钩子像说话不像广告 |

## 流程

1. 先从产品事实里挑出**一个**可验证的细节（刻字工艺、材质、交期、包装）。
2. 用这个细节写钩子，再补场景与 CTA。
3. 写完做一次自检（见检查表）。
4. 输出 JSON：`{"title": ..., "body": ..., "hashtags": ...}`。

## 钩子写法（可选方向，不要照抄）

- 场景：`A retirement gift that does not look like a plaque.`
- 反差：`Most awards get thrown away. This one sits on a desk.`
- 工艺：`The engraving is cut, not printed.`
- 具体：`Proof before production. Every time.`

## 禁止

- `Introducing our new...` / `We are proud to announce...` / `Looking for the perfect gift?`
- 无法证明的最高级：best / world-class / guaranteed / luxury / exclusive
- 编造尺寸、材质、交期、认证、折扣
- 出现客户公司名、人名、订单号、刻字原文

## 自检表

- [ ] 首句能让陌生人停下来吗？
- [ ] 每一句都能在产品事实里找到依据吗？
- [ ] 有没有出现禁用词？
- [ ] 把品牌名遮住，这段文案只能属于这个产品吗？
- [ ] Hashtag 数量与平台规格一致吗？
