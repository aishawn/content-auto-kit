# ComfyUI — 只在你真的需要时才上

## 什么时候值得

| 需求 | 用 provider API 够吗 | 需要 ComfyUI 吗 |
|---|---|---|
| 场景图（换背景/环境） | 够（image-to-image） | 不必 |
| 产品图去 Logo | 看 provider 有没有 inpaint | **需要**，或单独接 LaMa |
| 多步工作流（分割→补全→一致性校验） | 不够 | **需要** |
| 批量出几十个变体 | 按次付费即可 | 量大时才划算 |
| 固定风格模板（品牌沉淀） | 不够 | **需要** |

判断标准：当 provider 的单次调用表达不了你的流程时，才是 ComfyUI 上场的时候。

## 不要自建常驻 GPU

对个人开发者，常驻一张卡的月成本 + 运维时间，通常远高于按次调用。

推荐顺序：

1. **托管 API**（你先试这个）：现有 provider 的 image-to-image / inpaint。
2. **RunPod 按需 GPU**：跑 ComfyUI 容器，用时开、闲时关。你已有 `runpod_custom` 通道可接。
3. **自建常驻**：只在某个工作流每月跑够量、且你能接受运维时才考虑。

## 怎么把一个现成工作流变成生产接口

1. 从社区拿工作流：
   - https://openart.ai/workflows
   - https://comfyworkflows.com
   - https://github.com/Comfy-Org/ComfyUI_examples
2. 在本机 ComfyUI 里跑通，把模型都装上（缺模型是最常见的失败原因）。
3. 把要参数化的位置替换成占位节点值：输入图片、prompt、尺寸、mask。
4. **Export (API)** 导出 `*_api.json` —— 注意必须是 API 格式，不是普通工作流格式。
5. 用 `POST {COMFYUI_BASE_URL}/prompt` 提交，body 形状：

```json
{
  "prompt": { "3": { "class_type": "KSampler", "inputs": { "...": "..." } } },
  "client_id": "content-auto-kit"
}
```

6. 轮询 `GET {COMFYUI_BASE_URL}/history/{prompt_id}` 取结果。

## 参数化约定

把这三个值做成外部输入，其余固化成模板：

| 输入 | 来源 |
|---|---|
| 产品参考图 | `sku.json` → `product.images` |
| 场景 prompt | `pipelines/config.py` → `SCENE_PRESETS` |
| mask | 人工圈选（去 Logo 场景） |

不要在模板里写死客户 Logo 或人名。

## 许可

- **ComfyUI 本体是 GPL-3.0**。内部当服务用不触发分发义务；一旦打包交付给客户，就要重新评估。
- **模型 / LoRA / 自定义节点各有自己的许可**，逐个确认，不要假设"ComfyUI 免费所以生态都免费"。
- 商用前把用到的模型清单列出来，逐个标许可。

## 现在不用做

本仓库暂时没有接 ComfyUI。等你确实遇到"provider 表达不了"的工作流，再按上面的步骤接入，并通过 `COMFYUI_BASE_URL` 配置。提前接只会多一个要维护的服务。
